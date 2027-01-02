"""Pure minimum-stock planning; no ORM, ordering or reservation side effects.

Inputs must be a complete, locked, server-derived snapshot in the product's
reference UoM. Optional/cancelled demands and ineligible incoming quantities
must be excluded by the adapter. Legacy mirrors of native receipts must use
one canonical source identity, not two. This function cannot establish those
preconditions and must not be used alone as a purchase authorization.
"""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import NamedTuple


class Scope(NamedTuple):
    company_id: int
    warehouse_id: int
    product_id: int
    uom_id: int


class Balance(NamedTuple):
    scope: Scope
    free: object
    minimum: object


class Demand(NamedTuple):
    scope: Scope
    requirement_id: int
    shortage: object


class Incoming(NamedTuple):
    scope: Scope
    source: str
    source_id: int
    remaining: object


class Projection(NamedTuple):
    shortage: Fraction
    incoming: Fraction
    projected_free: Fraction
    top_up: Fraction
    owner_id: int | None


def _quantity(value):
    if isinstance(value, bool):
        raise ValueError('Invalid quantity')
    if not isinstance(value, Fraction):
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as error:
            raise ValueError('Invalid quantity') from error
        if not number.is_finite():
            raise ValueError('Invalid quantity')
        value = Fraction(number)
    if value < 0:
        raise ValueError('Negative quantity')
    return value


def _id(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Invalid identity')
    return value


def _scope(value):
    if not isinstance(value, Scope):
        raise ValueError('Invalid stock scope')
    for identity in value:
        _id(identity)
    return value


def plan_minimum_stock(balances, demands, incoming, requested_ids=()):
    """Return one top-up budget and at most one owner per physical scope.

    Free stock is already net of project reservations. Shortages are gross
    physical deficits, not net of open incoming orders. Requested IDs are
    explicitly selected eligible automatic top-up proposals, not manual
    quantities. Lowest persistent requirement ID breaks ties deterministically.
    A budget without an owner is informational only; it creates no order.
    """
    stock, units = {}, {}
    for row in balances:
        if not isinstance(row, Balance):
            raise ValueError('Invalid stock scope')
        _scope(row.scope)
        if row.scope in stock or units.setdefault(row.scope[:3], row.scope.uom_id) != row.scope.uom_id:
            raise ValueError('Duplicate scope or inconsistent reference unit')
        stock[row.scope] = (_quantity(row.free), _quantity(row.minimum))

    shortages = dict.fromkeys(stock, Fraction(0))
    receipts = dict.fromkeys(stock, Fraction(0))
    requirement_scopes, sources, owners = {}, set(), {}
    for row in demands:
        if not isinstance(row, Demand) or _scope(row.scope) not in stock:
            raise ValueError('Unknown demand scope')
        identity = _id(row.requirement_id)
        if identity in requirement_scopes:
            raise ValueError('Duplicate requirement')
        requirement_scopes[identity] = row.scope
        shortages[row.scope] += _quantity(row.shortage)
    for row in incoming:
        if not isinstance(row, Incoming) or _scope(row.scope) not in stock:
            raise ValueError('Unknown incoming scope')
        if row.source not in ('native', 'legacy'):
            raise ValueError('Unknown incoming source')
        identity = (row.source, _id(row.source_id))
        if identity in sources:
            raise ValueError('Duplicate incoming source')
        sources.add(identity)
        receipts[row.scope] += _quantity(row.remaining)
    selected = set()
    for identity in requested_ids:
        _id(identity)
        if identity not in requirement_scopes or identity in selected:
            raise ValueError('Unknown or duplicate top-up request')
        selected.add(identity)
        scope = requirement_scopes[identity]
        owners[scope] = min(identity, owners.get(scope, identity))

    result = {}
    for scope, (free, minimum) in sorted(stock.items()):
        projected = free + max(receipts[scope] - shortages[scope], 0)
        top_up = max(minimum - projected, Fraction(0))
        result[scope] = Projection(shortages[scope], receipts[scope], projected,
                                   top_up, owners.get(scope) if top_up else None)
    return result
