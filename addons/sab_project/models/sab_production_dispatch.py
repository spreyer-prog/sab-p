"""Readiness and row locks for explicit cabinet dispatch approval."""

APPROVAL_FIELDS = frozenset({'sab_dispatch_approved_at', 'sab_dispatch_approved_by_id'})
LOCK_TABLES = frozenset({'sab_production_order', 'sale_order', 'project_project',
                         'sab_project_bom', 'sab_offer_calculation_line', 'sab_production_step'})


def dispatch_state(production):
    """An approval is not a delivery; recheck current physical/contract scope."""
    bom, order, project = production.bom_id, production.order_id, production.project_id
    if not bom or not order or not project:
        return 'blocked'
    cabinet = bom.cabinet_line_id
    if (production.state != 'done' or not production.finished_at
            or bom.state != 'released' or bom.bom_scope != 'cabinet'
            or not cabinet or cabinet.line_type != 'cabinet' or cabinet.order_id != order
            or bom.order_id != order or bom.project_id != project
            or order.sab_project_id != project or order.state not in ('sale', 'done')
            or order.sab_purchase_ntg_review or order.company_id != production.env.company
            or (project.company_id and project.company_id != order.company_id)):
        return 'blocked'
    steps = production.step_ids
    if (not steps or not any(step.state == 'done' for step in steps)
            or any(step.state not in ('done', 'skipped') or not step.finished_at for step in steps)):
        return 'blocked'
    approved = bool(production.sab_dispatch_approved_at)
    if approved != bool(production.sab_dispatch_approved_by_id):
        return 'blocked'
    return 'released' if approved else 'ready'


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
