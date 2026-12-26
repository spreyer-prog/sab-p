"""Read-only reservation evidence; never a release, allocation or stock balance."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import NamedTuple


class StockKey(NamedTuple):
    location: int
    lot: int | None
    package: int | None


class QuantReservation(NamedTuple):
    identity: int
    key: StockKey
    quantity: object


class MoveReservation(NamedTuple):
    identity: int
    key: StockKey
    requirement: int | None
    quantity: object


class ReservationMatch(NamedTuple):
    matched_requirements: tuple
    unrelated: Fraction
    differences: tuple


def _id(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Invalid reservation identity')
    return value


def _key(value):
    if not isinstance(value, StockKey):
        raise ValueError('Invalid stock key')
    _id(value.location)
    for identity in (value.lot, value.package):
        if identity is not None:
            _id(identity)
    return value


def _qty(value):
    if isinstance(value, bool):
        raise ValueError('Invalid reservation quantity')
    if not isinstance(value, Fraction):
        try:
            value = Fraction(Decimal(str(value)))
        except (InvalidOperation, ValueError, TypeError, OverflowError) as error:
            raise ValueError('Invalid reservation quantity') from error
    if value < 0:
        raise ValueError('Negative reservation quantity')
    return value


def match_native_reservations(quants, lines):
    """Compare own-stock quant and active move-line reservations by exact key.

    Input belongs to ONE company, warehouse, product and reference UoM.
    Only eligible reservation lines (not done, cancelled or bypassed) count.
    A mismatch anywhere invalidates attribution for the entire snapshot.
    Matching totals are diagnostic only: they do not prove ledger overlap,
    full record-rule visibility or concurrent snapshot consistency.
    """
    totals, movements = defaultdict(Fraction), defaultdict(Fraction)
    by_requirement, unrelated = defaultdict(Fraction), Fraction(0)
    for rows, cls, target in ((quants, QuantReservation, totals),
                              (lines, MoveReservation, movements)):
        seen = set()
        for row in rows:
            if not isinstance(row, cls) or _id(row.identity) in seen:
                raise ValueError('Duplicate or invalid reservation row')
            seen.add(row.identity)
            quantity = _qty(row.quantity)
            target[_key(row.key)] += quantity
            if cls is MoveReservation:
                if row.requirement is None:
                    unrelated += quantity
                else:
                    requirement_id = _id(row.requirement)
                    if quantity:
                        by_requirement[requirement_id] += quantity
    keys = sorted(totals.keys() | movements.keys(),
                  key=lambda k: (k.location, k.lot or 0, k.package or 0))
    differences = tuple((key, totals[key], movements[key]) for key in keys
                        if totals[key] != movements[key])
    return ReservationMatch(() if differences else tuple(sorted(by_requirement.items())),
                            unrelated, differences)


def _read(record):
    if not record:
        raise ValueError('Missing reservation record')
    record.ensure_one()
    record.check_access('read')
    return _id(record.id)


def _optional(record):
    return _read(record) if record else None


def read_native_reservation_match(warehouse, product):
    """Inspect visible own-stock native reservation rows, without sudo or writes."""
    warehouse_id, product_id = _read(warehouse), _read(product)
    env = warehouse.env
    company = _read(warehouse.company_id)
    if (product.env is not env or company not in env.companies.ids
            or not warehouse.active or not product.active or not product.is_storable
            or (product.company_id and _read(product.company_id) != company)):
        raise ValueError('Invalid reservation scope')
    _read(product.uom_id)
    root = warehouse.lot_stock_id
    root_id = _read(root)
    if not root.active or root.usage != 'internal' or _read(root.company_id) != company:
        raise ValueError('Invalid stock root')
    locations = env['stock.location'].with_context(active_test=False).search([
        ('id', 'child_of', root_id), ('usage', '=', 'internal'), ('company_id', '=', company)])
    location_ids = set(locations.ids)
    if root_id not in location_ids:
        raise ValueError('Stock root is not visible')
    domain = [('company_id', '=', company), ('product_id', '=', product_id),
              ('location_id', 'in', sorted(location_ids)), ('owner_id', '=', False)]

    def key(row):
        location = row.location_id
        loc = _read(location)
        if (_read(row.company_id) != company or _read(row.product_id) != product_id
                or row.owner_id or loc not in location_ids or location.usage != 'internal'
                or _read(location.company_id) != company or not location.active):
            raise ValueError('Inconsistent reservation scope')
        return StockKey(loc, _optional(row.lot_id), _optional(row.package_id))

    quants, lines = [], []
    for quant in env['stock.quant'].search(domain + [('reserved_quantity', '!=', 0)], order='id'):
        quants.append(QuantReservation(_read(quant), key(quant), quant.reserved_quantity))
    for line in env['stock.move.line'].search(domain + [
            ('state', 'not in', ('done', 'cancel', 'draft')),
            ('quantity_product_uom', '!=', 0)], order='id'):
        identity, stock_key = _read(line), key(line)
        move = line.move_id
        _read(move)
        if (_read(move.company_id) != company or _read(move.product_id) != product_id
                or line.state != move.state or move.state not in
                ('waiting', 'confirmed', 'partially_available', 'assigned')):
            raise ValueError('Inconsistent reservation move')
        if move._should_bypass_reservation(line.location_id):
            continue
        requirement = move.sab_purchase_requirement_id
        req_id = _optional(requirement)
        if requirement and (_read(requirement.odoo_product_id) != product_id
                or _read(requirement.order_id.company_id) != company):
            raise ValueError('Inconsistent requirement reservation binding')
        lines.append(MoveReservation(identity, stock_key, req_id, line.quantity_product_uom))
    return match_native_reservations(quants, lines)
