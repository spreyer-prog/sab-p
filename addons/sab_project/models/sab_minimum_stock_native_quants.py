"""Read-only native quant evidence; not a SAB-P balance or allocation.

Quant quantities are in the product reference unit. Native reservations may
already represent SAB-P requirements. Do not subtract the legacy ledger here.
Visible records alone do not prove complete coverage or a locked snapshot.
"""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import NamedTuple

from .sab_minimum_stock_plan import Scope, _id


class QuantEvidence(NamedTuple):
    scope: Scope
    quant_ids: tuple
    on_hand: Fraction
    native_reserved: Fraction
    native_free: Fraction


def _read(record):
    if not record:
        raise ValueError('Missing quant scope record')
    record.ensure_one()
    record.check_access('read')
    return _id(record.id)


def _signed(value):
    if isinstance(value, bool):
        raise ValueError('Invalid quant quantity')
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValueError('Invalid quant quantity') from error
    if not number.is_finite():
        raise ValueError('Invalid quant quantity')
    return Fraction(number)


def read_native_quant_evidence(warehouse, product):
    """Sum company-owned internal quants beneath the explicit stock root.

    Keep signed quantities, including negative stock/free stock. Exclude
    consignment, transit, production and supplier stock. Never use a default
    warehouse, sudo, quantity cache, or silently clamp a negative total.
    Archived internal locations with stock require explicit reconciliation.
    """
    warehouse_id, product_id = _read(warehouse), _read(product)
    env = warehouse.env
    if product.env is not env:
        raise ValueError('Quant scope must use the same environment')
    company = _read(warehouse.company_id)
    if company not in env.companies.ids or not warehouse.active:
        raise ValueError('Warehouse company not allowed or inactive')
    if not product.active or not product.is_storable or (
            product.company_id and _read(product.company_id) != company):
        raise ValueError('Invalid stock product for company')
    root = warehouse.lot_stock_id
    root_id, unit_id = _read(root), _read(product.uom_id)
    if not root.active or root.usage != 'internal' or _read(root.company_id) != company:
        raise ValueError('Invalid internal stock root')
    scope = Scope(company, warehouse_id, product_id, unit_id)
    locations = env['stock.location'].with_context(active_test=False).search([
        ('id', 'child_of', root_id), ('usage', '=', 'internal'),
        ('company_id', '=', company),
    ])
    location_ids = set(locations.ids)
    if root_id not in location_ids:
        raise ValueError('Stock root is not visible')
    quants = env['stock.quant'].search([
        ('location_id', 'in', sorted(location_ids)), ('company_id', '=', company),
        ('product_id', '=', product_id), ('owner_id', '=', False),
    ], order='id')
    seen, on_hand, reserved = set(), Fraction(0), Fraction(0)
    for quant in quants:
        identity = _read(quant)
        location = quant.location_id
        if (identity in seen or _read(quant.company_id) != company
                or _read(quant.product_id) != product_id or quant.owner_id
                or _read(location) not in location_ids or location.usage != 'internal'
                or _read(location.company_id) != company):
            raise ValueError('Duplicate or inconsistent quant scope')
        quantity, reservation = _signed(quant.quantity), _signed(quant.reserved_quantity)
        if reservation < 0 or (not location.active and (quantity or reservation)):
            raise ValueError('Invalid reservation or archived stock requires reconciliation')
        seen.add(identity)
        on_hand += quantity
        reserved += reservation
    return QuantEvidence(scope, tuple(sorted(seen)), on_hand, reserved, on_hand - reserved)
