"""Readiness and row locks for explicit cabinet dispatch approval."""

import math

APPROVAL_FIELDS = frozenset({'sab_dispatch_approved_at', 'sab_dispatch_approved_by_id',
                             'sab_dispatch_approved_scope', 'sab_dispatch_draft_generation'})
LOCK_TABLES = frozenset({'sab_production_order', 'sale_order', 'project_project',
                         'sab_project_bom', 'sab_offer_calculation_line', 'sab_production_step'})

LEGACY_STEP_FIELDS = frozenset({'work_area_id', 'responsible_employee_id', 'responsible_user_id'})


def dispatch_quantity(quantity):
    """Cabinets are physical units; do not round or invent an ordered count."""
    if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
        return 0
    if not math.isfinite(quantity) or quantity <= 0 or quantity != int(quantity):
        return 0
    return int(quantity)


def step_parent_mutation_allowed(parents, operation, field_names=(), legacy_metadata=False):
    """Closed production permits only the existing trusted assignment enrichment."""
    if not any(parent.state in ('done', 'cancel') for parent in parents):
        return True
    return (operation == 'write' and legacy_metadata
            and set(field_names).issubset(LEGACY_STEP_FIELDS))


def dispatch_scope(production):
    """Bind approval to the actual cabinet identity and count, not mutable labels alone."""
    bom, order, project = production.bom_id, production.order_id, production.project_id
    cabinet = bom.cabinet_line_id
    return {'version': 1, 'production_id': production.id, 'bom_id': bom.id,
            'order_id': order.id, 'project_id': project.id, 'company_id': order.company_id.id,
            'cabinet_id': cabinet.id, 'cabinet_name': cabinet.description or '',
            'cabinet_product_id': cabinet.odoo_product_id.id or False,
            'quantity': dispatch_quantity(cabinet.quantity)}


def dispatch_step_problem(steps):
    """The same actual step evidence is required for closure and dispatch."""
    if not steps:
        return 'empty'
    if any(step.state not in ('done', 'skipped') for step in steps):
        return 'open'
    if not any(step.state == 'done' for step in steps):
        return 'skipped'
    if any(not step.finished_at for step in steps):
        return 'timestamp'
    return False


def dispatch_state(production):
    """An approval is not a delivery; recheck current physical/contract scope."""
    bom, order, project = production.bom_id, production.order_id, production.project_id
    if not bom or not order or not project:
        return 'blocked'
    cabinet = bom.cabinet_line_id
    if (production.state != 'done' or not production.finished_at
            or bom.state != 'released' or bom.bom_scope != 'cabinet'
            or not cabinet or cabinet.line_type != 'cabinet' or cabinet.order_id != order
            or not dispatch_quantity(cabinet.quantity)
            or bom.order_id != order or bom.project_id != project
            or order.sab_project_id != project or order.state not in ('sale', 'done')
            or order.sab_purchase_ntg_review or order.company_id != production.env.company
            or (project.company_id and project.company_id != order.company_id)):
        return 'blocked'
    if dispatch_step_problem(production.step_ids):
        return 'blocked'
    approved = bool(production.sab_dispatch_approved_at)
    if approved != bool(production.sab_dispatch_approved_by_id):
        return 'blocked'
    snapshot = production.sab_dispatch_approved_scope
    if approved:
        return 'released' if snapshot == dispatch_scope(production) else 'review'
    return 'blocked' if snapshot else 'ready'


def lock_dispatch_rows(cr, table, ids):
    """Only the fixed business scope, no writes or commits, fail on contention."""
    if table not in LOCK_TABLES:
        raise ValueError('Unzulässige Sperrtabelle für Auslieferungsfreigabe.')
    ids = tuple(ids)
    if any(type(value) is not int or value <= 0 for value in ids):
        raise ValueError('Ungültiger Datensatz für Auslieferungsfreigabe.')
    ordered = tuple(sorted(set(ids)))
    if not ordered:
        return
    cr.execute(f'SELECT id FROM {table} WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [ordered])
    if tuple(row[0] for row in cr.fetchall()) != ordered:
        raise ValueError('Datensatz für Auslieferungsfreigabe fehlt oder wurde gelöscht.')
