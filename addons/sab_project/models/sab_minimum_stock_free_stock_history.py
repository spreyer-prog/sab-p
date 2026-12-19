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
            or not line.sab_free_stock_article_id or line.sab_purchase_requirement_id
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
    """Accept only the existing explicit free-stock mirror, not a legacy guess."""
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


def _reconcile_reserved_receipts(expected_receipts, expected_reservations, journal, on_hand, *, expected_free=None):
    """Match every project/free mirror and reserve; count physical stock once.

    Journal tuples: (move ID or None, event or None, requirement ID or None,
    movement kind, positive quantity). Free receipts/returns require distinct
    exact native proof. Other issues, releases and unmatched history stay blocked.
    """
    remaining = dict(expected_receipts)
    free_remaining = dict(expected_free or {})
    free_net = _free_net(free_remaining)
    reserved = dict.fromkeys(expected_reservations, Fraction(0))
    for move, event, owner, kind, quantity in journal:
        if quantity <= 0:
            raise ValueError('SAB-P-Lagerhistorie muss zuerst abgeglichen werden.')
        if owner is None:
            if free_remaining.pop((move, event, kind), None) != quantity:
                raise ValueError(_ERROR)
            continue
        if owner not in reserved:
            raise ValueError('SAB-P-Lagerhistorie muss zuerst abgeglichen werden.')
        if kind == 'receipt' and event == 'receipt':
            if remaining.pop((move, owner), None) != quantity:
                raise ValueError('SAB-P-Lagerhistorie stimmt nicht mit dem nativen Zugang überein.')
        elif kind == 'reserve' and not move and not event:
            reserved[owner] += quantity
        else:
            raise ValueError('SAB-P-Lagerhistorie muss zuerst abgeglichen werden.')
    total_reserved = sum(reserved.values(), Fraction(0))
    if (remaining or free_remaining or reserved != expected_reservations
            or sum(expected_receipts.values(), Fraction(0)) + free_net != on_hand
            or total_reserved > on_hand):
        raise ValueError('SAB-P-Lagerhistorie und physische Reservierungen sind nicht abgeglichen.')
    return on_hand - total_reserved
