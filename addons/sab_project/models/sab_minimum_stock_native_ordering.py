"""Operative shared top-up for a verified direct stock scope.

Admit empty stock and exactly reconciled direct project receipts, including
completed deliveries and their verified free surplus, and explicit free-stock
receipts/returns with matched native evidence and ledger entries. Project returns
require exact origin splits, issues and releases. Completed direct suite
commissioning requires exact native and journal evidence; ambiguous routes
and unmatched history remain blocked.
Explicit quantities are not silently changed.
"""
from fractions import Fraction

from .sab_minimum_stock_plan import Balance, Demand, Incoming, Scope, _id, _quantity, plan_minimum_stock
from .sab_minimum_stock_transaction_gate import acquire_transaction_gates
from .sab_minimum_stock_free_stock_history import (
    _reconcile_reserved_receipts, free_stock_journal_row, record_free_stock_history,
)


def allocate_shared_topup(scope, minimum, needs, prior, selected, free_stock=0):
    """Return corrected automatic quantities; retain all manual commitments.

    Prior tuples: (native line ID, requirement ID or None, outstanding qty).
    Selected tuples: (requirement ID, entered qty, automatic top-up boolean).
    Every quantity is in the same verified requirement/product reference unit.
    The existing receipt bridge allocates a bound purchase to its own project
    first; its remaining excess is planned as conditional free stock. This
    cannot be used to reserve stock or to cover a second project's material.
    """
    needs = {_id(identity): _quantity(qty) for identity, qty in needs.items()}
    residual = dict(needs)
    free_stock = _quantity(free_stock)
    owners, line_ids, automatic = set(), set(), set()
    surplus = Fraction(0)
    general = []

    def dedicate(owner, quantity):
        nonlocal surplus
        if owner not in needs or owner in owners:
            raise ValueError('Unklare oder doppelte Bedarfszuordnung.')
        owners.add(owner)
        residual[owner] = max(needs[owner] - quantity, Fraction(0))
        surplus += max(quantity - needs[owner], Fraction(0))

    for line_id, owner, raw in prior:
        quantity = _quantity(raw)
        _id(line_id)
        if line_id in line_ids:
            raise ValueError('Doppelte native Bestellposition.')
        line_ids.add(line_id)
        if isinstance(owner, tuple):
            rows = [(identity, _quantity(amount)) for identity, amount in owner]
            if (len(rows) < 2 or len({identity for identity, _ in rows}) != len(rows)
                    or sum(amount for _, amount in rows) != quantity):
                raise ValueError('Ungültige gebündelte Bestellzuteilung.')
            for identity, amount in rows:
                if identity is None:
                    general.append(Incoming(scope, 'native', line_id, amount))
                else:
                    dedicate(_id(identity), amount)
        elif owner is None:
            general.append(Incoming(scope, 'native', line_id, quantity))
        else:
            dedicate(owner, quantity)

    entered = {}
    for identity, raw, auto in selected:
        _id(identity)
        if type(auto) is not bool:
            raise ValueError('Ungültige Auffüllentscheidung.')
        entered[identity] = _quantity(raw)
        if identity not in needs or not entered[identity]:
            raise ValueError('Ungültiger ausgewählter Materialbedarf.')
        if auto:
            automatic.add(identity)
        dedicate(identity, needs[identity] if auto else entered[identity])

    # A free physical balance is only safe for the minimum-stock budget if
    # all remaining demands are already covered by explicit commitments.
    # Otherwise allocating it would require a separate reservation decision.
    if free_stock and sum(residual.values(), Fraction(0)) > sum(
            (row.remaining for row in general), Fraction(0)):
        raise ValueError('Freier Bestand und ungedeckter Projektbedarf müssen zuerst zugeordnet werden.')
    plan = plan_minimum_stock(
        [Balance(scope, surplus + free_stock, minimum)],
        [Demand(scope, identity, qty) for identity, qty in residual.items()],
        general, sorted(automatic),
    )[scope]
    result = {identity: needs[identity] + (plan.top_up if plan.owner_id == identity else 0)
              for identity in automatic}
    if any(qty > entered[identity] for identity, qty in result.items()):
        raise ValueError('Mindestbestandsvorschlag hat sich erhöht; bitte neu prüfen.')
    return result


def _complete(model, domain):
    records = model.search(domain, order='id')
    if len(records) != model.sudo().search_count(domain):
        raise ValueError('Der vollständige Planungsumfang ist nicht prüfbar.')
    records.check_access('read')
    return records


def _verified_open_incoming(scope, evidence, bound):
    """Admit only reconciled, fully outstanding supply in an empty scope.

    An unbound native line may have a completed, fully reversed receipt.
    Count only real replacement moves, never the gross receipt or return.
    Bound history still requires the separate SAB-P ledger reconciliation.
    """
    history = evidence.history
    if (evidence.scope != scope or history.net_received or history.uncovered_order
            or history.excess_order or (bound and (history.received or history.returned))):
        raise ValueError('Bestell-/Wareneingangshistorie muss zuerst abgeglichen werden.')
    return history.open_incoming


def _verified_bound_incoming(scope, evidence, state, shortage, *, allow_verified_returns=False):
    """Use only outstanding moves; a completed receipt is not incoming supply."""
    history = evidence.history
    if (evidence.scope != scope
            or (not history.net_received and not (allow_verified_returns and history.received and history.returned))
            or (history.returned and not allow_verified_returns)
            or history.uncovered_order or history.excess_order
            or state not in ('ordered', 'received')
            or (state == 'ordered' and not history.open_incoming)
            or (state == 'received' and (history.open_incoming or shortage))):
        raise ValueError('Bestell-/Wareneingangshistorie muss zuerst abgeglichen werden.')
    return history.open_incoming


def _verified_native_commissions(warehouse, product, owners, commissioned):
    """Prove direct completed suite commissioning; never infer consumption from the ledger."""
    env = warehouse.env
    company = warehouse.company_id
    model = env['stock.move'].with_context(active_test=False)
    moves = _complete(model, [
        ('product_id', '=', product.id), ('company_id', '=', company.id),
        ('state', '=', 'done'), '|', ('picking_id.sab_is_suite_commissioning', '=', True),
        '&', ('location_id.usage', '=', 'internal'), ('location_dest_id.usage', '=', 'production'),
    ])
    error = 'Native Kommissionierung und SAB-P-Lagerhistorie sind nicht abgeglichen.'
    expected, totals = {}, dict.fromkeys(owners, Fraction(0))
    if moves:
        related = _complete(model, [
            ('state', '!=', 'cancel'), '|', '|',
            ('origin_returned_move_id', 'in', moves.ids),
            ('move_orig_ids', 'in', moves.ids), ('move_dest_ids', 'in', moves.ids),
        ])
        if related:
            raise ValueError(error)
        for move in moves:
            owner = owners.get(move.sab_purchase_requirement_id.id)
            picking = move.picking_id
            if not owner or not picking:
                raise ValueError(error)
            picking.check_access('read')
            # Odoo 19 selects a company production location when commissioning.
            # Reconcile the actual completed route, not a legacy XML ID or
            # today's default location (which may differ from historical moves).
            destination = picking.location_dest_id
            if not destination:
                raise ValueError(error)
            destination.check_access('read')
            operation = picking.picking_type_id
            if (not picking.sab_is_suite_commissioning or picking.state != 'done'
                    or picking.company_id != company or operation.code != 'internal'
                    or operation.warehouse_id != warehouse or operation.company_id != company
                    or picking.sab_procurement_bom_id != owner.bom_id
                    or move.state != 'done' or move.picking_type_id != operation
                    or move.company_id != company or move.product_id != product
                    or move.sab_project_id != owner.project_id
                    or move.sab_procurement_bom_id != owner.bom_id
                    or move.sab_source_cabinet_bom_id != owner.source_cabinet_bom_id
                    or picking.location_id != warehouse.lot_stock_id
                    or move.location_id != warehouse.lot_stock_id
                    or move.location_dest_id != destination or destination.usage != 'production'
                    or destination.company_id and destination.company_id != company
                    or move.product_uom != product.uom_id or move.purchase_line_id
                    or move.origin_returned_move_id or move.move_orig_ids or move.move_dest_ids
                    or move.restrict_partner_id or move.scrap_id):
                raise ValueError(error)
            quantity = _quantity(move.quantity)
            key = (move.id, owner.id)
            if not quantity or key in expected:
                raise ValueError(error)
            expected[key] = quantity
            totals[owner.id] += quantity
    if totals != commissioned:
        raise ValueError(error)
    return expected


def _grouped_commitments(scope, line, owners, needs, drafts, expected_receipts,
                         expected_free, expected_bound_returns, warehouse):
    """Split only the proven outstanding share of each direct commercial line."""
    from .sab_minimum_stock_bound_receipt_adapter import read_bound_native_receipt_history
    from .sab_minimum_stock_bound_receipt_history import reconcile_bound_receipts
    from .sab_minimum_stock_native_rfqs import OPEN_RFQ_STATES

    line._sab_check_current_material_identity()
    allocations = line._sab_allocation_rows()
    if line.product_uom_id != line.product_id.uom_id:
        raise ValueError('Gemischte Bestelleinheiten erfordern eine gesonderte Prüfung.')
    quantities = {}
    for allocation in allocations:
        identity = allocation.requirement_id.id or None
        if identity in quantities or (identity is not None and identity not in owners):
            raise ValueError('Mehrfache oder unbekannte Materialquelle in der Sammelbestellung.')
        quantities[identity] = _quantity(allocation.quantity)
    if sum(quantities.values()) != _quantity(line.product_qty):
        raise ValueError('Zuordnungssumme und Bestellmenge stimmen nicht überein.')
    if line.order_id.state in OPEN_RFQ_STATES:
        row = drafts.pop(line.id, None)
        if (row is None or row.scope != scope or row.quantity != sum(quantities.values())
                or any(owners[identity].state not in ('open', 'ordered')
                       for identity in quantities if identity is not None)):
            raise ValueError('Uneindeutige Bedarfszuordnung im Bestellentwurf.')
        return tuple(quantities.items()), row.quantity

    evidence = read_bound_native_receipt_history(warehouse, line)
    by_owner = {identity: [] for identity in quantities}
    for movement in evidence.moves:
        move = line.env['stock.move'].browse(movement.move_id)
        identity = move.sab_purchase_requirement_id.id or None
        owner = owners.get(identity)
        if (identity not in by_owner or (owner and (
                move.sab_project_id != owner.project_id or move.sab_procurement_bom_id != owner.bom_id
                or move.sab_source_cabinet_bom_id != owner.source_cabinet_bom_id))
                or (not owner and (move.sab_project_id or move.sab_procurement_bom_id
                                   or move.sab_source_cabinet_bom_id))):
            raise ValueError('Lagerhistorie gehört nicht zur gebündelten Materialquelle.')
        by_owner[identity].append(movement)
    outstanding = []
    for identity, rows in by_owner.items():
        counted = sum((row.quantity if row.kind == 'receipt' else -row.quantity)
                      for row in rows if row.kind in ('receipt', 'return')) if rows else Fraction(0)
        history = reconcile_bound_receipts(scope, line.id, quantities[identity], Fraction(counted), rows)
        part = evidence._replace(moves=tuple(rows), history=history)
        if identity is None:
            incoming = record_free_stock_history(scope, part, line, expected_free)
        elif history.received:
            incoming = _verified_bound_incoming(
                scope, part, owners[identity].state, needs[identity], allow_verified_returns=True)
            for row in rows:
                key = (row.move_id, identity)
                if row.kind == 'receipt':
                    if key in expected_receipts:
                        raise ValueError('Doppelter gebündelter Zugang.')
                    expected_receipts[key] = row.quantity
                elif row.kind == 'return':
                    move = line.env['stock.move'].browse(row.move_id)
                    if (key in expected_bound_returns or not row.origin_id
                            or move.origin_returned_move_id.id != row.origin_id
                            or move.location_id != warehouse.lot_stock_id
                            or move.origin_returned_move_id.location_dest_id != warehouse.lot_stock_id):
                        raise ValueError('Gebündelte Projektretoure ist nicht eindeutig.')
                    expected_bound_returns[key] = (row.origin_id, row.quantity)
        else:
            if owners[identity].state == 'received':
                raise ValueError('Gelieferter Bedarf ohne nachgewiesenen Zugang.')
            incoming = _verified_open_incoming(scope, part, True)
        outstanding.append((identity, incoming))
    if sum(qty for _, qty in outstanding) != evidence.history.open_incoming:
        raise ValueError('Die offenen Einzelmengen stimmen nicht mit der Bestellposition überein.')
    return tuple(outstanding), evidence.history.open_incoming


def _fresh_scope(warehouse, product, selected):
    """Establish a complete direct scope; refuse unsupported history, not guesses."""
    from .sab_minimum_stock_native_quants import read_native_quant_evidence
    from .sab_minimum_stock_native_rfqs import OPEN_RFQ_STATES, read_native_rfq_commitments
    from .sab_minimum_stock_bound_receipt_adapter import read_bound_native_receipt_history

    env = selected.env
    company = warehouse.company_id
    scope = Scope(company.id, warehouse.id, product.id, product.uom_id.id)
    product_domain = ['|', ('odoo_product_id', '=', product.id),
                      ('product_id.odoo_product_id', '=', product.id)]
    ledger = _complete(env['sab.stock.movement'], product_domain)
    if env['sab.purchase.order.line'].sudo().search_count(
            product_domain + [('order_id.state', '!=', 'cancel')], limit=1):
        raise ValueError('Bisherige SAB-P-Bestellungen müssen zuerst abgeglichen werden.')
    for model_name in ('sab.minimum.stock.scope.binding', 'sab.minimum.stock.scope.revision'):
        if env[model_name].sudo().search_count([
                ('company_snapshot_id', '=', company.id),
                ('product_snapshot_id', '=', product.id),
                '|', ('warehouse_snapshot_id', '!=', warehouse.id),
                ('uom_snapshot_id', '!=', product.uom_id.id),
        ], limit=1):
            raise ValueError('Abweichender Lagerplanungsnachweis muss zuerst abgeglichen werden.')
    quant = read_native_quant_evidence(warehouse, product)
    nonempty_quants = _complete(env['stock.quant'], [
        ('product_id', '=', product.id), ('company_id', 'in', [False, company.id]),
        ('location_id.usage', 'in', ['internal', 'transit']),
        '|', ('quantity', '!=', 0), ('reserved_quantity', '!=', 0),
    ])
    if (quant.scope != scope or quant.native_reserved or quant.on_hand < 0
            or set(nonempty_quants.ids) - set(quant.quant_ids)
            or any(q.quantity <= 0 or q.reserved_quantity for q in nonempty_quants)):
        raise ValueError('Physischer Bestand oder Reservierungen müssen zuerst abgeglichen werden.')
    demands = _complete(env['sab.purchase.requirement'].with_context(active_test=False), [
        ('odoo_product_id', '=', product.id), ('optional', '=', False),
        ('state', 'in', ['open', 'ordered', 'received']),
        '|', ('order_id.company_id', '=', company.id), ('order_id', '=', False),
    ])
    needs, links, reservations, owners, commissioned = {}, {}, {}, {}, {}
    for requirement in demands:
        if (not requirement.order_id or requirement.order_id.company_id != company
                or requirement.unit not in ('pcs', 'm', 'kg')
                or requirement._sab_expected_odoo_uom() != product.uom_id):
            raise ValueError('Bedarfsfirma oder Referenzeinheit ist nicht eindeutig.')
        quantity = _quantity(requirement.quantity)
        reserved = _quantity(requirement.project_reserved_quantity)
        shortage = _quantity(requirement.shortage_quantity)
        issued = _quantity(requirement.commissioned_quantity)
        if not quantity or reserved + shortage + issued != quantity:
            raise ValueError('Bedarf und offene physische Menge sind nicht abgeglichen.')
        needs[requirement.id] = shortage
        reservations[requirement.id] = reserved
        commissioned[requirement.id] = issued
        owners[requirement.id] = requirement
        linked = requirement.odoo_purchase_line_id
        if requirement.state == 'received' and (shortage or not linked
                or linked.order_id.state not in ('purchase', 'done')):
            raise ValueError('Gelieferter Bedarf ist nicht vollständig abgeglichen.')
        if linked and linked.order_id.state != 'cancel':
            if linked.id in links and not linked.sab_material_allocation_grouped:
                raise ValueError('Mehrfach verknüpfte native Bestellposition.')
            links.setdefault(linked.id, set()).add(requirement.id)
    expected_commissions = _verified_native_commissions(warehouse, product, owners, commissioned)
    lines = _complete(env['purchase.order.line'], [
        ('product_id', '=', product.id), ('order_id.company_id', '=', company.id),
        ('display_type', '=', False), ('order_id.state', 'in',
                                       list(OPEN_RFQ_STATES) + ['purchase', 'done']),
    ])
    if set(links) - set(lines.ids):
        raise ValueError('Native Bedarfsverknüpfung liegt außerhalb des Planungsumfangs.')
    lines._sab_check_persisted_material_allocations()
    drafts = {row.line_id: row for row in read_native_rfq_commitments(warehouse, product)}
    prior, expected_receipts, expected_free, expected_bound_returns = [], {}, {}, {}
    for line in lines:
        owner = line.sab_purchase_requirement_id
        if owner:
            owner.check_access('read')
        if line.sab_material_allocation_grouped:
            if links.get(line.id) != set(line._sab_material_requirements().ids):
                raise ValueError('Gebündelte Bedarfszuordnung ist nicht eindeutig.')
            commitments, outstanding = _grouped_commitments(
                scope, line, owners, needs, drafts, expected_receipts,
                expected_free, expected_bound_returns, warehouse)
            prior.append((line.id, commitments, outstanding))
            continue
        if links.get(line.id, set()) != ({owner.id} if owner else set()):
            raise ValueError('Native Bedarfszuordnung ist nicht eindeutig.')
        if line.order_id.state in OPEN_RFQ_STATES:
            row = drafts.pop(line.id, None)
            if row is None or row.scope != scope:
                raise ValueError('Bestellentwurf hat keinen eindeutigen Lagerweg.')
            quantity = row.quantity
        else:
            evidence = read_bound_native_receipt_history(warehouse, line)
            history = evidence.history
            if not owner and line.sab_free_stock_article_id:
                quantity = record_free_stock_history(scope, evidence, line, expected_free)
            elif owner and history.received:
                quantity = _verified_bound_incoming(
                    scope, evidence, owner.state, needs[owner.id], allow_verified_returns=True)
                for row in evidence.moves:
                    if row.kind not in ('receipt', 'return'):
                        continue
                    move = env['stock.move'].browse(row.move_id)
                    if (move.sab_purchase_requirement_id != owner
                            or move.sab_project_id != owner.project_id
                            or move.sab_procurement_bom_id != owner.bom_id
                            or move.sab_source_cabinet_bom_id != owner.source_cabinet_bom_id):
                        raise ValueError('Native Projektzuordnung der Lagerhistorie ist nicht eindeutig.')
                    key = (row.move_id, owner.id)
                    if row.kind == 'return':
                        if (key in expected_bound_returns or not row.origin_id
                                or move.origin_returned_move_id.id != row.origin_id
                                or move.location_id != warehouse.lot_stock_id
                                or move.origin_returned_move_id.location_dest_id != warehouse.lot_stock_id):
                            raise ValueError('Native Projektretoure ist nicht eindeutig.')
                        expected_bound_returns[key] = (row.origin_id, row.quantity)
                    else:
                        if key in expected_receipts:
                            raise ValueError('Doppelter nativer Zugang.')
                        expected_receipts[key] = row.quantity
            else:
                if owner and owner.state == 'received':
                    raise ValueError('Gelieferter Bedarf hat keinen bestätigten Nettozugang.')
                quantity = _verified_open_incoming(scope, evidence, bool(owner))
        prior.append((line.id, owner.id if owner else None, quantity))
    if drafts:
        raise ValueError('Widersprüchliche native Bestellnachweise.')
    journal = []
    receipt_splits = {}
    returned_origins = {(origin, owner) for (_, owner), (origin, _) in expected_bound_returns.items()}
    stock_unit = next((owner.unit for owner in owners.values()), None)
    for movement in ledger:
        if not movement.purchase_requirement_id:
            journal.append(free_stock_journal_row(
                movement, product, stock_unit, _quantity(movement.quantity)))
            continue
        owner = owners.get(movement.purchase_requirement_id.id)
        if (not owner or movement.odoo_product_id != product
                or (movement.product_id and movement.product_id.odoo_product_id != product)
                or movement.unit != owner.unit or movement.project_id != owner.project_id):
            raise ValueError('SAB-P-Lagerhistorie muss zuerst abgeglichen werden.')
        key = (movement.odoo_stock_move_id.id, owner.id)
        if (key in returned_origins and movement.movement_type == 'receipt'
                and movement.odoo_bridge_event == 'receipt' and movement.sab_receipt_allocation_known):
            if key in receipt_splits:
                raise ValueError('Doppelter Nachweis der Projektzuordnung.')
            receipt_splits[key] = _quantity(movement.sab_receipt_project_quantity)
        journal.append((movement.odoo_stock_move_id.id or None, movement.odoo_bridge_event or None,
                        owner.id, movement.movement_type, _quantity(movement.quantity)))
    free_stock = _reconcile_reserved_receipts(expected_receipts, reservations, journal, quant.on_hand,
                                               expected_free=expected_free,
                                               expected_bound_returns=expected_bound_returns,
                                               receipt_splits=receipt_splits,
                                               expected_commissions=expected_commissions)
    if any(_quantity(owner.warehouse_available) != free_stock
           for owner in owners.values()):
        raise ValueError('SAB-P-Verfügbarkeit und physischer freier Bestand sind nicht abgeglichen.')
    return scope, needs, prior, free_stock


def apply_native_shared_topup(requirements):
    """Recalculate at native order creation, including concurrent suite RFQs.

    The transaction fence coordinates calls to this native creation path. It
    also covers the normal picking completion path for configured products.
    Unrelated order edits, direct stock/quant writes and legacy writers are not
    yet fully enrolled.
    No history is updated. Return the verified picking type only for an
    automatic top-up, so the subsequent actual order uses exactly that scope.
    """
    from odoo.exceptions import ValidationError

    env = requirements.env
    configured = requirements.filtered(
        lambda r: r.odoo_product_id.product_tmpl_id.sab_minimum_stock_quantity > 0)
    automatic = configured.filtered(
        lambda r: r.include_minimum_stock_replenishment and not r.quantity_to_order_manual)
    if not configured:
        return False
    try:
        warehouses = _complete(env['stock.warehouse'], [('company_id', '=', env.company.id)])
        if len(warehouses) != 1:
            if automatic:
                raise ValueError('Automatische Auffüllung benötigt eine eindeutige Lagerzuordnung.')
            return False
        warehouse = warehouses
        incoming = warehouse.in_type_id
        if (not incoming or warehouse.reception_steps != 'one_step'
                or incoming.company_id != env.company or incoming.code != 'incoming'
                or incoming.warehouse_id != warehouse
                or incoming.default_location_dest_id != warehouse.lot_stock_id
                or env.context.get('default_picking_type_id') not in (None, False, incoming.id)
                or env.context.get('default_dest_address_id')):
            if automatic:
                raise ValueError('Automatische Auffüllung benötigt einen direkten Lagerzugang.')
            return False
        scopes = [Scope(env.company.id, warehouse.id, p.id, p.uom_id.id)
                  for p in configured.odoo_product_id]
        acquire_transaction_gates(env.cr, scopes)
        if not automatic:
            return False
        env.invalidate_all()
        updates = {}
        for product in automatic.odoo_product_id:
            group = requirements.filtered(lambda r: r.odoo_product_id == product)
            scope, needs, prior, free_stock = _fresh_scope(warehouse, product, group)
            quantities = allocate_shared_topup(
                scope, product.product_tmpl_id.sab_minimum_stock_quantity, needs, prior,
                [(r.id, r.quantity_to_order, r.id in automatic.ids) for r in group],
                free_stock=free_stock,
            )
            for identity, qty in quantities.items():
                if _quantity(round(float(qty), 3)) != qty:
                    raise ValueError('Auffüllmenge ist nicht ohne Rundung darstellbar.')
                updates[identity] = float(qty)
        # Only selected, unbound proposals are changed, and only after all
        # planning scopes pass. Explicit manual quantities are never reduced.
        for requirement in automatic:
            quantity = updates[requirement.id]
            if requirement.quantity_to_order != quantity:
                requirement.with_context(sab_prepare_order_quantity=True).write({
                    'quantity_to_order': quantity, 'quantity_to_order_manual': False,
                })
        return incoming.id
    except ValueError as error:
        raise ValidationError(
            'Automatische gemeinsame Mindestbestandsauffüllung nicht sicher möglich: %s '
            'Bitte den Lager-/Bestellstand prüfen oder die Bestellmenge ausdrücklich manuell festlegen.'
            % error) from error
