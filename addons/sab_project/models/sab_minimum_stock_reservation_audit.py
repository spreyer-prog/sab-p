"""Read-only evidence of legacy reservations without a provable warehouse.

This is not a stock balance or a permission to allocate. Record rules can
hide ledger rows; even a zero result is not proof of complete history.
"""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import NamedTuple


class ReservationRow(NamedTuple):
    movement_id: int
    requirement_id: int | None
    unit: str
    kind: str
    quantity: object


class ReservationAudit(NamedTuple):
    row_count: int
    balances: tuple
    unowned_ids: tuple


def _identity(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Invalid ledger identity')
    return value


def summarize_reservations(rows):
    """Keep signed balances per requirement AND historical unit; never net owners.

    Anonymous rows are individually unresolved, even if they offset. Zero
    balances are retained as evidence, not used to certify a warehouse.
    """
    seen, unowned, balances = set(), [], {}
    for row in rows:
        if not isinstance(row, ReservationRow):
            raise ValueError('Invalid ledger row')
        identity = _identity(row.movement_id)
        if identity in seen:
            raise ValueError('Duplicate ledger movement')
        seen.add(identity)
        if row.kind not in ('reserve', 'release') or not isinstance(row.unit, str) or not row.unit:
            raise ValueError('Invalid reservation kind or unit')
        try:
            quantity = Decimal(str(row.quantity))
        except (InvalidOperation, ValueError, TypeError) as error:
            raise ValueError('Invalid reservation quantity') from error
        if not quantity.is_finite() or quantity <= 0:
            raise ValueError('Invalid reservation quantity')
        if row.requirement_id is None:
            unowned.append(identity)
            continue
        key = (_identity(row.requirement_id), row.unit)
        signed = Fraction(quantity) * (1 if row.kind == 'reserve' else -1)
        balances[key] = balances.get(key, Fraction(0)) + signed
    return ReservationAudit(len(seen), tuple((key, balances[key]) for key in sorted(balances)),
                            tuple(sorted(unowned)))


def read_legacy_reservation_audit(product):
    """Audit visible legacy reserve/release rows for an explicit product variant.

    Include old product links even when the native reference is missing. Do
    not infer a warehouse from a later purchase order, the current company,
    or the requirement's current product. No writes or elevated access.
    """
    product.ensure_one()
    product.check_access('read')
    product_id = _identity(product.id)
    movements = product.env['sab.stock.movement'].search([
        ('movement_type', 'in', ('reserve', 'release')),
        '|', ('odoo_product_id', '=', product_id),
        ('product_id.odoo_product_id', '=', product_id),
    ], order='id')
    rows = []
    for movement in movements:
        movement.check_access('read')
        native, legacy = movement.odoo_product_id, movement.product_id
        matches = []
        if native:
            native.check_access('read')
            matches.append(_identity(native.id))
        if legacy:
            legacy.check_access('read')
            if legacy.odoo_product_id:
                legacy.odoo_product_id.check_access('read')
                matches.append(_identity(legacy.odoo_product_id.id))
        if not matches or any(identity != product_id for identity in matches):
            raise ValueError('Conflicting reservation product links')
        requirement = movement.purchase_requirement_id
        if requirement:
            requirement.check_access('read')
        rows.append(ReservationRow(movement.id, requirement.id if requirement else None,
                                   movement.unit, movement.movement_type, movement.quantity))
    return summarize_reservations(rows)
