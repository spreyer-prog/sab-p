"""Reconcile explicit native free-stock receipts with the existing SAB-P journal.

Only direct, persisted free-stock lines are admitted. This is read-only and
never assigns stock to a project, recreates a receipt or edits its history.
"""
from fractions import Fraction


_ERROR = 'SAB-P-Lagerhistorie freier Lagerartikel muss zuerst abgeglichen werden.'
_FREE_EVENTS = {'receipt': ('receipt', 'receipt'), 'return': ('return_issue', 'issue')}


def record_free_stock_history(scope, evidence, line, expected):
    """Record exact completed native moves; return only outstanding supply."""
    history = evidence.history
    if (evidence.scope != scope or evidence.line_id != line.id
            or evidence.order_id != line.order_id.id
            or not line.order_id.sab_is_suite_order
            or not line.sab_material_allocation_tracked
            or (not (getattr(line, 'sab_material_allocation_grouped', False) is True
                     and line._sab_material_stock_article())
                and (not line.sab_free_stock_article_id or line.sab_purchase_requirement_id))
            or line.product_uom_id != line.product_id.uom_id
            or history.uncovered_order or history.excess_order):
        raise ValueError(_ERROR)
    stock = line.order_id.picking_type_id.warehouse_id.lot_stock_id
    additions = {}
    for row in evidence.moves:
        if row.kind not in _FREE_EVENTS:
            continue
        move = line.env['stock.move'].browse(row.move_id)
        move.check_access('read')
        event, kind = _FREE_EVENTS[row.kind]
        key = (row.move_id, event, kind)
        if (row.scope != scope or row.line_id != line.id or row.quantity <= 0
                or key in expected or key in additions
                or move.state != 'done' or move.product_id != line.product_id
                or move.company_id != line.company_id or move.product_uom != line.product_uom_id
                or move.sab_purchase_requirement_id or move.sab_project_id
                or move.sab_procurement_bom_id or move.sab_source_cabinet_bom_id):
            raise ValueError(_ERROR)
        if row.kind == 'receipt':
            if (move.origin_returned_move_id or move.purchase_line_id != line
                    or move.location_id.usage != 'supplier' or move.location_dest_id != stock):
                raise ValueError(_ERROR)
        elif (not move.origin_returned_move_id or move.origin_returned_move_id.id != row.origin_id
              or move.origin_returned_move_id.purchase_line_id != line
              or move.location_id != stock or move.location_dest_id.usage != 'supplier'):
            raise ValueError(_ERROR)
        additions[key] = row.quantity
    if _free_net(additions) != history.net_received:
        raise ValueError(_ERROR)
    expected.update(additions)
    return history.open_incoming


def free_stock_journal_row(movement, product, unit, quantity):
    """Normalize an unassigned receipt or return issue; provenance is checked later."""
    event, kind = movement.odoo_bridge_event, movement.movement_type
    if (not movement.odoo_stock_move_id or movement.purchase_requirement_id
            or movement.project_id or movement.purchase_order_line_id
            or movement.odoo_product_id != product
            or (movement.product_id and movement.product_id.odoo_product_id != product)
            or movement.unit != unit or quantity <= 0
            or (event, kind) not in _FREE_EVENTS.values()
            or (event == 'receipt' and (not movement.sab_receipt_allocation_known
                                       or movement.sab_receipt_project_quantity))):
        raise ValueError(_ERROR)
    return (movement.odoo_stock_move_id.id, event, None, kind, quantity)


def _free_net(expected):
    net = Fraction(0)
    for (_, event, kind), quantity in expected.items():
        if (event, kind) not in _FREE_EVENTS.values() or quantity <= 0:
            raise ValueError(_ERROR)
        net += quantity if event == 'receipt' else -quantity
    if net < 0:
        raise ValueError(_ERROR)
    return net


def _reconcile_reserved_receipts(expected_receipts, expected_reservations, journal, on_hand, *,
                                 expected_free=None, expected_bound_returns=None, receipt_splits=None,
                                 expected_commissions=None):
    """Reconcile exact native receipts/returns and the current reserved balance.

    Return tuples keyed by (native return move, requirement): (origin move, qty).
    The original receipt's persisted project split is required for every returned
    receipt. Never infer a return release from the current reservation alone.
    """
    remaining = dict(expected_receipts)
    free_remaining = dict(expected_free or {})
    free_net = _free_net(free_remaining)
    bound_returns = dict(expected_bound_returns or {})
    splits = dict(receipt_splits or {})
    issue_remaining, release_by_return, returned_by_origin = {}, {}, {}
    bound_by_move, processed_by_origin = {}, {}
    for (move, owner), (origin, quantity) in bound_returns.items():
        source = (origin, owner)
        original = expected_receipts.get(source)
        split = splits.get(source)
        if (move in issue_remaining or owner not in expected_reservations or quantity <= 0
                or original is None or split is None or not 0 <= split <= original
                or (move, 'return_issue', 'issue') in free_remaining):
            raise ValueError(_ERROR)
        issue_remaining[move] = quantity
        bound_by_move[move] = (owner, source)
        returned_by_origin[source] = returned_by_origin.get(source, Fraction(0)) + quantity
        if returned_by_origin[source] > original:
            raise ValueError(_ERROR)
    bound_net_returned = sum(issue_remaining.values(), Fraction(0))
    commission_issues = dict(expected_commissions or {})
    commission_releases = dict(commission_issues)
    commission_total = sum(commission_issues.values(), Fraction(0))
    seen_moves = {move for move, _ in expected_receipts} | set(issue_remaining) | {
        move for move, _, _ in free_remaining}
    for (move, owner), quantity in commission_issues.items():
        if move in seen_moves or owner not in expected_reservations or quantity <= 0:
            raise ValueError(_ERROR)
        seen_moves.add(move)
    reserved = dict.fromkeys(expected_reservations, Fraction(0))
    for move, event, owner, kind, quantity in journal:
        if quantity <= 0:
            raise ValueError('SAB-P-Lagerhistorie muss zuerst abgeglichen werden.')
        if owner is None:
            if event == 'return_issue' and kind == 'issue' and move in issue_remaining:
                if issue_remaining.pop(move) != quantity:
                    raise ValueError(_ERROR)
                bound_owner, source = bound_by_move[move]
                free_share = expected_receipts[source] - splits[source]
                previous = processed_by_origin.get(source, Fraction(0))
                current = previous + quantity
                release = max(current - free_share, Fraction(0)) - max(previous - free_share, Fraction(0))
                if release_by_return.get((move, bound_owner), Fraction(0)) != release:
                    raise ValueError(_ERROR)
                processed_by_origin[source] = current
            elif free_remaining.pop((move, event, kind), None) != quantity:
                raise ValueError(_ERROR)
            continue
        if owner not in reserved:
            raise ValueError('SAB-P-Lagerhistorie muss zuerst abgeglichen werden.')
        if kind == 'receipt' and event == 'receipt':
            if remaining.pop((move, owner), None) != quantity:
                raise ValueError('SAB-P-Lagerhistorie stimmt nicht mit dem nativen Zugang überein.')
        elif kind == 'reserve' and not move and not event:
            reserved[owner] += quantity
        elif kind == 'release' and event == 'commission_release':
            key = (move, owner)
            if commission_releases.pop(key, None) != quantity or quantity > reserved[owner]:
                raise ValueError(_ERROR)
            reserved[owner] -= quantity
        elif kind == 'issue' and event == 'commission_issue':
            key = (move, owner)
            if key in commission_releases or commission_issues.pop(key, None) != quantity:
                raise ValueError(_ERROR)
        elif kind == 'release' and event == 'return_release':
            key = (move, owner)
            if (key not in bound_returns or key in release_by_return or move not in issue_remaining
                    or quantity > bound_returns[key][1] or quantity > reserved[owner]):
                raise ValueError(_ERROR)
            release_by_return[key] = quantity
            reserved[owner] -= quantity
        else:
            raise ValueError('SAB-P-Lagerhistorie muss zuerst abgeglichen werden.')
    released_by_origin = {}
    for (move, owner), quantity in release_by_return.items():
        source = (bound_returns[(move, owner)][0], owner)
        released_by_origin[source] = released_by_origin.get(source, Fraction(0)) + quantity
    for source, quantity in returned_by_origin.items():
        free_share = expected_receipts[source] - splits[source]
        if released_by_origin.get(source, Fraction(0)) != max(quantity - free_share, Fraction(0)):
            raise ValueError(_ERROR)
    total_reserved = sum(reserved.values(), Fraction(0))
    if (remaining or free_remaining or issue_remaining or commission_issues or commission_releases
            or reserved != expected_reservations
            or sum(expected_receipts.values(), Fraction(0)) - bound_net_returned
            - commission_total + free_net != on_hand
            or total_reserved > on_hand):
        raise ValueError('SAB-P-Lagerhistorie und physische Reservierungen sind nicht abgeglichen.')
    return on_hand - total_reserved
