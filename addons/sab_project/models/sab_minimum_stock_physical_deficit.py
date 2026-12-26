"""Read-only pooled physical deficit for explicitly scoped, unbound needs.

Never an allocation or order authorization. The caller must establish complete
ledger and demand visibility and a common transaction boundary before using
these figures operationally. No priority between requirements is inferred.
"""
from fractions import Fraction
from typing import NamedTuple


class PhysicalDeficit(NamedTuple):
    per_requirement: tuple
    native_free: Fraction
    unreserved_need: Fraction
    pooled_deficit: Fraction
    remaining_free: Fraction


def _id(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Invalid requirement identity')
    return value


def _qty(value):
    # The upstream evidence adapters normalize quantities to exact Fractions.
    if not isinstance(value, Fraction) or value < 0:
        raise ValueError('Invalid or negative stock evidence')
    return value


def reconcile_physical_deficit(quant, match, audit, demands):
    """One stock pool, one subtraction of native reservations, no legacy guess.

    All evidence belongs to a single explicit physical scope, except the
    product-wide legacy audit. Reject any visible legacy history (including
    zero balances) until its warehouse and overlap are established.
    demands consists of (requirement ID, total required reference quantity).
    Per-requirement remainder is BEFORE sharing free stock, not an order quantity.
    """
    if audit.row_count != 0 or audit.balances or audit.unowned_ids:
        raise ValueError('Legacy reservation history requires reconciliation')
    if match.differences:
        raise ValueError('Native reservation evidence does not match')
    on_hand, reserved, free = map(_qty, (quant.on_hand, quant.native_reserved, quant.native_free))
    if on_hand - reserved != free:
        raise ValueError('Inconsistent native quant totals')
    needs, assigned = {}, {}
    for identity, quantity in demands:
        identity, quantity = _id(identity), _qty(quantity)
        if identity in needs or not quantity:
            raise ValueError('Duplicate or empty requirement')
        needs[identity] = quantity
    if not needs:
        raise ValueError('No scoped requirements')
    for identity, quantity in match.matched_requirements:
        identity, quantity = _id(identity), _qty(quantity)
        if identity in assigned or identity not in needs or not quantity or quantity > needs[identity]:
            raise ValueError('Unmatched or excessive requirement reservation')
        assigned[identity] = quantity
    if sum(assigned.values(), _qty(match.unrelated)) != reserved:
        raise ValueError('Incomplete native reservation totals')
    rows = tuple((identity, needs[identity], assigned.get(identity, Fraction(0)),
                  needs[identity] - assigned.get(identity, Fraction(0))) for identity in sorted(needs))
    unreserved = sum((row[3] for row in rows), Fraction(0))
    return PhysicalDeficit(rows, free, unreserved, max(unreserved - free, Fraction(0)),
                           max(free - unreserved, Fraction(0)))


def read_scoped_physical_deficit(warehouse, product, requirement_revisions):
    """Compose existing read-only adapters for explicitly selected requirements.

    The current-scope reader checks purchasing rights and revision validity.
    No sudo here, no automatic warehouse, no allocation, no write or lock.
    Selected records and visible audit rows do NOT prove scope completeness.
    """
    from .sab_minimum_stock_native_quants import read_native_quant_evidence
    from .sab_minimum_stock_reservation_audit import read_legacy_reservation_audit
    from .sab_minimum_stock_reservation_match import read_native_reservation_match
    from .sab_minimum_stock_scope_current import read_current_requirement_scope

    quant = read_native_quant_evidence(warehouse, product)
    demands = []
    for requirement, expected_revision in requirement_revisions:
        if requirement.env is not warehouse.env:
            raise ValueError('Requirement environment differs from stock scope')
        current = read_current_requirement_scope(requirement, expected_revision)
        if current.candidate.scope != quant.scope:
            raise ValueError('Requirement differs from stock scope')
        demands.append((current.candidate.requirement_id, current.candidate.required))
    match = read_native_reservation_match(warehouse, product)
    audit = read_legacy_reservation_audit(product)
    return reconcile_physical_deficit(quant, match, audit, demands)
