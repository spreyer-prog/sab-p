"""Read-only candidate adapter for confirmed direct native purchase receipts.

Not imported by the ORM and not used by ordering. The caller must establish
complete visibility, lock the stock scope and reconcile all other demand,
legacy receipts and unconfirmed purchase commitments before using a plan.
"""
from typing import NamedTuple

from .sab_minimum_stock_plan import Incoming, Scope, _id, _quantity


OPEN_MOVE_STATES = ('waiting', 'confirmed', 'partially_available', 'assigned')


def _record_id(record):
    return _id(record.id) if record else None


def _reference_quantity(move, target):
    source = move.product_uom
    if not source or not target:
        raise ValueError('Missing receipt unit')
    source.check_access('read')
    target.check_access('read')
    if source.id != target.id and not source._has_common_reference(target):
        raise ValueError('Incompatible receipt unit')
    a, b = _quantity(source.factor), _quantity(target.factor)
    if not a or not b:
        raise ValueError('Invalid receipt conversion factor')
    return _quantity(move.product_uom_qty) * a / b


class NativeReceiptEvidence(NamedTuple):
    incoming: Incoming
    line_id: int
    order_id: int


def read_confirmed_native_receipts(warehouse, product):
    """Compatibility projection of the native evidence, without identity links."""
    return tuple(row.incoming for row in read_confirmed_native_receipt_evidence(warehouse, product))


def read_confirmed_native_receipt_evidence(warehouse, product):
    """Return stock.move identities and outstanding physical quantities.

    This deliberately supports only one-step incoming routes into company-owned
    internal stock locations. It does not infer a future replacement from
    qty_received, subtract unvalidated move-line quantities, or count RFQs.
    No sudo, writes, flushes, lock acquisition or context-based defaults.
    Results are diagnostic, not proof of completeness or permission to order.
    """
    warehouse.ensure_one()
    product.ensure_one()
    env = warehouse.env
    if product.env is not env:
        raise ValueError('Receipt scope must use the same environment')
    warehouse.check_access('read')
    product.check_access('read')
    company = _record_id(warehouse.company_id)
    if company is None or company not in env.companies.ids:
        raise ValueError('Receipt company not allowed')
    if product.company_id and _record_id(product.company_id) != company:
        raise ValueError('Product belongs to a different company')
    if warehouse.reception_steps != 'one_step':
        raise ValueError('Multi-step receipts are not supported by this adapter')
    root = warehouse.lot_stock_id
    target = product.uom_id
    if not root or not target:
        raise ValueError('Missing stock location or reference unit')
    root.check_access('read')
    target.check_access('read')
    if root.usage != 'internal' or _record_id(root.company_id) != company:
        raise ValueError('Invalid company stock location')
    scope = Scope(company, _record_id(warehouse), _record_id(product), _record_id(target))
    locations = env['stock.location'].search([
        ('id', 'child_of', root.id), ('usage', '=', 'internal'),
        ('company_id', '=', company),
    ])
    location_ids = set(locations.ids)
    if root.id not in location_ids:
        raise ValueError('Stock location is not visible')
    moves = env['stock.move'].search([
        ('company_id', '=', company), ('product_id', '=', product.id),
        ('state', 'in', OPEN_MOVE_STATES), ('location_id.usage', '=', 'supplier'),
        ('location_dest_id', 'in', sorted(location_ids)),
        ('purchase_line_id', '!=', False), ('purchase_line_id.order_id.state', '=', 'purchase'),
    ], order='id')
    result, seen = [], set()
    for move in moves:
        move.check_access('read')
        identity = _record_id(move)
        if identity is None or identity in seen:
            raise ValueError('Duplicate or missing stock move identity')
        seen.add(identity)
        line = move.purchase_line_id
        if not line:
            raise ValueError('Missing native purchase line')
        line.check_access('read')
        order = line.order_id
        if not order:
            raise ValueError('Missing native purchase order')
        order.check_access('read')
        if (move.state not in OPEN_MOVE_STATES or order.state != 'purchase'
                or _record_id(move.company_id) != company
                or _record_id(order.company_id) != company
                or _record_id(move.product_id) != product.id
                or _record_id(line.product_id) != product.id
                or move.location_id.usage != 'supplier'
                or move.location_dest_id.id not in location_ids
                or move.location_dest_id.usage != 'internal'
                or _record_id(move.location_dest_id.company_id) != company
                or not move.picking_type_id or move.picking_type_id.code != 'incoming'
                or _record_id(move.picking_type_id.warehouse_id) != warehouse.id
                or not order.picking_type_id
                or _record_id(order.picking_type_id.warehouse_id) != warehouse.id):
            raise ValueError('Inconsistent direct receipt scope')
        if (move.location_final_id and move.location_final_id.id not in location_ids
                or any(next_move.state not in ('done', 'cancel') for next_move in move.move_dest_ids)):
            raise ValueError('Chained receipt needs separate route reconciliation')
        remaining = _reference_quantity(move, target)
        result.append(NativeReceiptEvidence(Incoming(scope, 'native', identity, remaining),
                                            _id(line.id), _id(order.id)))
    return tuple(result)
