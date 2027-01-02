"""Read-only unconfirmed native purchase commitments, never physical receipts.

Diagnostic only; not imported by the ORM or used to change an order.
Complete visibility, direct route reconciliation and scope locking are still
required before combining these rows with a minimum-stock plan.
"""
from typing import NamedTuple

from .sab_minimum_stock_plan import Scope, _id, _quantity


OPEN_RFQ_STATES = ('draft', 'sent', 'to approve')


class RFQCommitment(NamedTuple):
    scope: Scope
    line_id: int
    order_id: int
    requirement_id: int | None
    quantity: object


def _record_id(record):
    return _id(record.id) if record else None


def read_native_rfq_commitments(warehouse, product):
    """Return distinct planned purchases in the explicit one-step stock scope.

    No sudo, context defaults, writes or automatic warehouse assignment.
    Open RFQs with no SAB-P requirement are still purchase commitments.
    The result is deliberately not an Incoming record: an RFQ cannot prove
    that stock will arrive or authorize a reservation.
    """
    warehouse.ensure_one()
    product.ensure_one()
    env = warehouse.env
    if product.env is not env:
        raise ValueError('RFQ scope must use the same environment')
    warehouse.check_access('read')
    product.check_access('read')
    company = _record_id(warehouse.company_id)
    if company is None or company not in env.companies.ids:
        raise ValueError('RFQ company not allowed')
    if product.company_id and _record_id(product.company_id) != company:
        raise ValueError('Product belongs to a different company')
    if warehouse.reception_steps != 'one_step':
        raise ValueError('Multi-step RFQ routes require reconciliation')
    root, target = warehouse.lot_stock_id, product.uom_id
    if not root or not target:
        raise ValueError('Missing stock location or reference unit')
    root.check_access('read')
    target.check_access('read')
    if root.usage != 'internal' or _record_id(root.company_id) != company:
        raise ValueError('Invalid company stock location')
    scope = Scope(company, _id(warehouse.id), _id(product.id), _id(target.id))
    locations = env['stock.location'].search([
        ('id', 'child_of', root.id), ('usage', '=', 'internal'),
        ('company_id', '=', company),
    ])
    location_ids = set(locations.ids)
    if root.id not in location_ids:
        raise ValueError('Stock location is not visible')
    lines = env['purchase.order.line'].search([
        ('order_id.company_id', '=', company), ('product_id', '=', product.id),
        ('display_type', '=', False), ('order_id.state', 'in', OPEN_RFQ_STATES),
        ('order_id.picking_type_id.warehouse_id', '=', warehouse.id),
        ('order_id.picking_type_id.code', '=', 'incoming'),
        ('order_id.dest_address_id', '=', False),
    ], order='id')
    seen, bound, result = set(), set(), []
    for line in lines:
        line.check_access('read')
        identity = _id(line.id)
        if identity in seen:
            raise ValueError('Duplicate RFQ line')
        seen.add(identity)
        order = line.order_id
        if not order:
            raise ValueError('Missing RFQ order')
        order.check_access('read')
        picking = order.picking_type_id
        if not picking:
            raise ValueError('Missing RFQ delivery route')
        picking.check_access('read')
        destination = picking.default_location_dest_id
        if not destination:
            raise ValueError('Missing RFQ destination')
        destination.check_access('read')
        if (order.state not in OPEN_RFQ_STATES or line.display_type
                or _record_id(order.company_id) != company
                or _record_id(line.product_id) != product.id
                or picking.code != 'incoming'
                or _record_id(picking.warehouse_id) != warehouse.id
                or order.dest_address_id or destination.id not in location_ids
                or destination.usage != 'internal'
                or _record_id(destination.company_id) != company):
            raise ValueError('Inconsistent RFQ scope')
        if _quantity(line.qty_received) or any(move.state != 'cancel' for move in line.move_ids):
            raise ValueError('Unconfirmed RFQ has physical receipt history')
        source = line.product_uom_id
        if not source:
            raise ValueError('Missing RFQ unit')
        source.check_access('read')
        if source.id != target.id and not source._has_common_reference(target):
            raise ValueError('Incompatible RFQ unit')
        a, b = _quantity(source.factor), _quantity(target.factor)
        if not a or not b:
            raise ValueError('Invalid RFQ conversion factor')
        requirement = line.sab_purchase_requirement_id
        requirement_id = _record_id(requirement)
        if requirement:
            requirement.check_access('read')
            if (requirement_id in bound or requirement.optional
                    or requirement.state not in ('open', 'ordered')
                    or _record_id(requirement.odoo_product_id) != product.id
                    or not requirement.order_id
                    or _record_id(requirement.order_id.company_id) != company
                    or _record_id(requirement.odoo_purchase_line_id) != identity):
                raise ValueError('Inconsistent RFQ requirement binding')
            bound.add(requirement_id)
        result.append(RFQCommitment(scope, identity, _id(order.id), requirement_id,
                                    _quantity(line.product_qty) * a / b))
    return tuple(result)
