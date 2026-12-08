"""Pure order/article aggregation for the future article approval gate.

Input is a complete, server-derived set of non-display lines, already converted
into the product's reference UoM. This module grants no permission and cannot
establish completeness or lock the underlying order.
"""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import NamedTuple


class SignalDemand(NamedTuple):
    company_id: int
    order_id: int
    line_id: int
    product_id: int
    reference_uom_id: int
    signal: str
    maximum: object
    reference_quantity: object


class SignalGroup(NamedTuple):
    reference_uom_id: int
    signal: str
    maximum: Fraction | None
    total: Fraction
    line_ids: tuple
    required_role: str | None


def _positive(value):
    if isinstance(value, Fraction):
        if value <= 0:
            raise ValueError('Menge muss positiv und endlich sein')
        return value
    if isinstance(value, bool):
        raise ValueError('Ungültige Menge')
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValueError('Ungültige Menge') from error
    if not number.is_finite() or number <= 0:
        raise ValueError('Menge muss positiv und endlich sein')
    # Exact addition independent of Decimal context precision and rounding.
    return Fraction(number)


def aggregate_signal_demand(rows):
    """Group by (company, order, product variant), not by supplier line/UoM.

    All members of an over-limit yellow group require a purchasing-manager
    decision, including individual lines below the limit. The limit is
    inclusive. Conflicting rules, units or duplicate line identities fail
    closed. Cross-order purchasing policy is not implied by this function.
    """
    groups = {}
    seen = set()
    order_companies = {}
    for row in rows:
        if not isinstance(row, SignalDemand):
            raise ValueError('Ungültiger Artikelbedarf')
        if any(type(value) is not int or value <= 0 for value in row[:5]):
            raise ValueError('Ungültige Artikelzuordnung')
        if row.line_id in seen:
            raise ValueError('Doppelte Bestellposition')
        seen.add(row.line_id)
        if order_companies.setdefault(row.order_id, row.company_id) != row.company_id:
            raise ValueError('Widersprüchliche Bestellfirma')
        if row.signal not in ('green', 'yellow', 'red'):
            raise ValueError('Unbekannte Artikel-Ampel')
        limit = _positive(row.maximum) if row.signal == 'yellow' else None
        qty = _positive(row.reference_quantity)
        key = (row.company_id, row.order_id, row.product_id)
        rule = (row.reference_uom_id, row.signal, limit)
        previous_rule, total, members = groups.setdefault(key, (rule, Fraction(0), []))
        if previous_rule != rule:
            raise ValueError('Widersprüchliche Artikelregel oder Referenzeinheit')
        groups[key] = (rule, total + qty, members + [row.line_id])
    result = {}
    for key, ((unit, signal, limit), total, members) in sorted(groups.items()):
        role = ('management' if signal == 'red' else
                'purchasing_manager' if signal == 'yellow' and total > limit else None)
        result[key] = SignalGroup(unit, signal, limit, total, tuple(sorted(members)), role)
    return result
