"""Private, read-only evidence for a direct native purchase-line history.

This is not a stock balance, reservation or purchase authorization. All business
records are read as the caller; sudo is restricted to scoped completeness
counts. The caller still needs a shared transaction boundary before using the
result operationally. No existing receipt, order or SAB-P ledger is changed.
"""
from typing import NamedTuple

from .sab_minimum_stock_bound_receipt_history import (
    HistoryMove, ReceiptHistory, reconcile_bound_receipts,
)
from .sab_minimum_stock_native_receipts import OPEN_MOVE_STATES
from .sab_minimum_stock_plan import Scope, _id, _quantity


class NativeBoundReceiptHistory(NamedTuple):
    scope: Scope
    line_id: int
    order_id: int
    history: ReceiptHistory
    moves: tuple[HistoryMove, ...]


def _read(record):
    if not record:
        raise ValueError('Missing native history record')
    record.ensure_one()
    record.check_access('read')
    return _id(record.id)


def _complete_search(model, domain):
    """Return caller-visible records, never elevated business data or counts."""
    records = model.search(domain, order='id')
    identities = tuple(_id(identity) for identity in records.ids)
    if len(set(identities)) != len(identities):
        raise ValueError('Duplicate native history identity')
    if len(identities) != model.sudo().search_count(domain):
        raise ValueError('Complete native history is not visible')
    records.check_access('read')
    return records


def _reference_quantity(quantity, source, target):
    source_id, target_id = _read(source), _read(target)
    if source_id != target_id and not source._has_common_reference(target):
        raise ValueError('Incompatible native history unit')
    source_factor, target_factor = _quantity(source.factor), _quantity(target.factor)
    if not source_factor or not target_factor:
        raise ValueError('Invalid native history conversion factor')
    return _quantity(quantity) * source_factor / target_factor


def _supplier_location(location, company_id):
    identity = _read(location)
    if (location.usage != 'supplier'
            or location.company_id and _read(location.company_id) != company_id):
        raise ValueError('Invalid native supplier location')
    return identity


def _internal_location(location, company_id, location_ids):
    identity = _read(location)
    if (identity not in location_ids or location.usage != 'internal'
            or not location.active or _read(location.company_id) != company_id):
        raise ValueError('Native history leaves the selected stock location tree')
    return identity


def _history_moves(model, line_id):
    """Include reverse returns even when purchase_line_id was not retained."""
    moves = {}
    for move in _complete_search(model, [('purchase_line_id', '=', line_id)]):
        moves[_read(move)] = move
    if not moves:
        raise ValueError('No native purchase history')
    frontier = sorted(moves)
    while frontier:
        discovered = []
        for move in _complete_search(model, [('origin_returned_move_id', 'in', frontier)]):
            identity = _read(move)
            if identity not in moves:
                moves[identity] = move
                discovered.append(identity)
        frontier = sorted(discovered)

    # A route chain can have no purchase-line link. Check both relation
    # directions independently of the caller-visible relational fields.
    identities = sorted(moves)
    for field in ('move_orig_ids', 'move_dest_ids'):
        for related in _complete_search(model, [(field, 'in', identities)]):
            if _read(related) not in moves:
                raise ValueError('Chained native history needs separate route reconciliation')
    return moves


def _verified_recovery_reported_quantity(line, target, ordered):
    from .sab_odoo_purchase_project_status import _entry_stock_quantities
    unit, verified_ordered, received = _entry_stock_quantities(line)
    if unit != target or _quantity(verified_ordered) != ordered:
        raise ValueError('Exact recovery quantity does not match native order scope')
    return _quantity(received)


def read_bound_native_receipt_history(warehouse, line, *, exact_stock_quantity=False):
    """Reconcile a confirmed native line in one explicit one-step warehouse.

    Done moves use their actual quantity; open incoming moves use their planned
    quantity. Canceled moves are retained as evidence without contributing
    supply. Unfinished returns, return chains and unrelated route chains fail
    closed. A physical/commercial receipt mismatch, including a return without
    commercial refund adjustment or incompatible rounding, also fails closed.

    Ordinary native orders are supported without requiring a SAB-P link.
    The result describes the purchase line, never fulfillment of a material
    requirement or the current ownership/availability of received stock.
    """
    warehouse_id, line_id = _read(warehouse), _read(line)
    env = warehouse.env
    if line.env is not env:
        raise ValueError('Native history must use the same environment')
    # Odoo's stored qty_received compute delegates to a reader that honors
    # this accounting context. Reject it before a pending recomputation can
    # substitute an at-date receipt total for the current complete history.
    if env.context.get('accrual_entry_date'):
        raise ValueError('Dated accounting context is not supported for current receipt history')
    company_id = _read(warehouse.company_id)
    if company_id not in env.companies.ids or not warehouse.active:
        raise ValueError('Native history warehouse company is not allowed')
    if warehouse.reception_steps != 'one_step':
        raise ValueError('Multi-step native history requires reconciliation')
    order = line.order_id
    order_id = _read(order)
    if (order.state not in ('purchase', 'done') or line.display_type
            or line.qty_received_method != 'stock_moves'
            or _read(order.company_id) != company_id
            or _read(line.company_id) != company_id or order.dest_address_id):
        raise ValueError('Unsupported native purchase history scope')
    product = line.product_id
    product_id = _read(product)
    if (not product.active or not product.is_storable
            or product.company_id and _read(product.company_id) != company_id):
        raise ValueError('Invalid native history product')
    target = product.uom_id
    target_id = _read(target)
    scope = Scope(company_id, warehouse_id, product_id, target_id)
    root = warehouse.lot_stock_id
    root_id = _read(root)
    if not root.active or root.usage != 'internal' or _read(root.company_id) != company_id:
        raise ValueError('Invalid native history stock root')
    locations = _complete_search(env['stock.location'].with_context(active_test=False), [
        ('id', 'child_of', root_id), ('usage', '=', 'internal'),
        ('company_id', '=', company_id),
    ])
    location_ids = set(locations.ids)
    _internal_location(root, company_id, location_ids)
    incoming_type = order.picking_type_id
    incoming_type_id = _read(incoming_type)
    if (incoming_type.code != 'incoming'
            or _read(incoming_type.warehouse_id) != warehouse_id
            or _read(incoming_type.company_id) != company_id):
        raise ValueError('Invalid native history receiving operation')
    _internal_location(incoming_type.default_location_dest_id, company_id, location_ids)

    moves = _history_moves(env['stock.move'].with_context(active_test=False), line_id)
    rows = []
    for identity, move in sorted(moves.items()):
        if (_read(move.company_id) != company_id or _read(move.product_id) != product_id
                or move.purchase_line_id and _read(move.purchase_line_id) != line_id
                or move.restrict_partner_id or move.scrap_id):
            raise ValueError('Native move is outside purchase history scope')
        picking = move.picking_id
        _read(picking)
        operation = move.picking_type_id
        operation_id = _read(operation)
        if (_read(picking.company_id) != company_id
                or _read(picking.picking_type_id) != operation_id
                or _read(operation.company_id) != company_id
                or _read(operation.warehouse_id) != warehouse_id):
            raise ValueError('Inconsistent native history picking')
        origin = move.origin_returned_move_id
        origin_id = _read(origin) if origin else None
        if origin_id:
            # Only direct returns of a verified, completed supplier receipt.
            if (origin_id not in moves or origin.origin_returned_move_id
                    or origin.state != 'done' or not origin.purchase_line_id
                    or _read(origin.purchase_line_id) != line_id):
                raise ValueError('Return has no direct verified receipt origin')
            _internal_location(move.location_id, company_id, location_ids)
            supplier_id = _supplier_location(move.location_dest_id, company_id)
            if supplier_id != _supplier_location(origin.location_id, company_id):
                raise ValueError('Return has a different supplier location')
            original_type = origin.picking_type_id
            _read(original_type)
            # Native Odoo uses the original type when no return type is set.
            return_type = original_type.return_picking_type_id or original_type
            if operation_id != _read(return_type) or operation.code not in ('incoming', 'outgoing'):
                raise ValueError('Invalid native return operation')
            if move.state not in ('done', 'cancel'):
                raise ValueError('Unfinished supplier return requires reconciliation')
            kind = 'return' if move.state == 'done' else 'cancel'
        else:
            if not move.purchase_line_id or _read(move.purchase_line_id) != line_id:
                raise ValueError('Receipt is not linked to the native purchase line')
            _supplier_location(move.location_id, company_id)
            _internal_location(move.location_dest_id, company_id, location_ids)
            if operation_id != incoming_type_id or operation.code != 'incoming':
                raise ValueError('Invalid direct native receipt operation')
            if move.state == 'done':
                kind = 'receipt'
            elif move.state in OPEN_MOVE_STATES:
                kind = 'incoming'
            elif move.state == 'cancel':
                kind = 'cancel'
            else:
                raise ValueError('Unsupported native receipt state')

        # Direct returns introduce origin/destination links themselves. Permit
        # precisely those edges, never an unrelated internal/MTO route chain.
        for previous in move.move_orig_ids:
            if _read(previous) != origin_id:
                raise ValueError('Native history has an unsupported origin chain')
        for following in move.move_dest_ids:
            if (_read(following) not in moves or not following.origin_returned_move_id
                    or _read(following.origin_returned_move_id) != identity):
                raise ValueError('Native history has an unsupported destination chain')
        if move.location_final_id:
            final_id = _read(move.location_final_id)
            allowed = location_ids if not origin_id else {move.location_dest_id.id}
            if final_id not in allowed:
                raise ValueError('Native history has an unsupported final destination')
        quantity = move.quantity if move.state == 'done' else move.product_uom_qty
        rows.append(HistoryMove(scope, line_id, identity, kind,
                                _reference_quantity(quantity, move.product_uom, target),
                                origin_id if kind == 'return' else None))

    ordered = _reference_quantity(line.product_qty, line.product_uom_id, target)
    # Only the explicit receipt recovery path requests this mode. The normal
    # minimum-stock reader retains its existing stricter commercial check.
    reported = (_verified_recovery_reported_quantity(line, target, ordered)
                if exact_stock_quantity else
                _reference_quantity(line.qty_received, line.product_uom_id, target))
    rows = tuple(rows)
    history = reconcile_bound_receipts(scope, line_id, ordered, reported, rows)
    return NativeBoundReceiptHistory(scope, line_id, order_id, history, rows)
