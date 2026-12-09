"""Read-only preflight for an explicitly selected requirement warehouse.

A candidate is not an allocation or a persistent warehouse assignment. No
fallback warehouse, stock reservation, purchase authorization or write occurs.
Existing material history needs a separate warehouse reconciliation. Access
checks on visible records do not establish completeness under record rules.
"""
from typing import NamedTuple

from .sab_minimum_stock_plan import Scope, _id, _quantity


class RequirementScopeCandidate(NamedTuple):
    scope: Scope
    requirement_id: int
    incoming_type_id: int
    required: object


def _read(record):
    if not record:
        raise ValueError('Missing scope record')
    record.ensure_one()
    record.check_access('read')
    return _id(record.id)


def resolve_unbound_requirement_scope(requirement, warehouse):
    """Validate a proposed direct warehouse route before any allocation.

    Only material units with unambiguous canonical Odoo mappings are accepted.
    The quantity is the total need, not a physical shortage or order quantity.
    Reject even cancelled links and visible historical stock movements rather
    than silently reassign them. No completeness or concurrency claim is made.
    """
    identity = _read(requirement)
    warehouse_id = _read(warehouse)
    env = requirement.env
    if warehouse.env is not env:
        raise ValueError('Scope must use the same environment')
    if requirement.state != 'open' or requirement.optional:
        raise ValueError('Only open mandatory requirements can be scoped')
    if (requirement.odoo_purchase_line_id or requirement.purchase_order_line_id
            or requirement.stock_movement_id or requirement.stock_movement_ids):
        raise ValueError('Existing material history requires reconciliation')
    bom = requirement.bom_id
    _read(bom)
    if (bom.state != 'released' or bom.purchase_release_state != 'released'
            or bom.bom_scope not in ('total', 'procurement')):
        raise ValueError('Requirement is not released for purchasing')
    order = requirement.order_id
    order_id = _read(order)
    if _read(bom.order_id) != order_id:
        raise ValueError('Inconsistent requirement order')
    company = _read(order.company_id)
    if company not in env.companies.ids or _read(warehouse.company_id) != company:
        raise ValueError('Warehouse must belong to the authorized order company')
    product = requirement.odoo_product_id
    product_id = _read(product)
    if not product.active or (product.company_id and _read(product.company_id) != company):
        raise ValueError('Invalid product for order company')
    if not warehouse.active or warehouse.reception_steps != 'one_step':
        raise ValueError('An active one-step warehouse is required')
    location = warehouse.lot_stock_id
    location_id = _read(location)
    if not location.active or location.usage != 'internal' or _read(location.company_id) != company:
        raise ValueError('Invalid warehouse stock location')
    incoming = warehouse.in_type_id
    incoming_id = _read(incoming)
    if (not incoming.active or incoming.code != 'incoming'
            or _read(incoming.company_id) != company
            or _read(incoming.warehouse_id) != warehouse_id
            or _read(incoming.default_location_dest_id) != location_id):
        raise ValueError('Invalid direct warehouse receiving route')
    if requirement.unit not in ('pcs', 'm', 'kg'):
        raise ValueError('Unmapped material unit')
    expected = requirement._sab_expected_odoo_uom()
    unit = product.uom_id
    unit_id = _read(unit)
    if _read(expected) != unit_id:
        raise ValueError('Material unit differs from product reference unit')
    quantity = _quantity(requirement.quantity)
    if not quantity:
        raise ValueError('Positive requirement quantity needed')
    return RequirementScopeCandidate(Scope(company, warehouse_id, product_id, unit_id),
                                     identity, incoming_id, quantity)
