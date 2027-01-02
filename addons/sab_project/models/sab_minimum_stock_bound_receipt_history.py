"""Private purchase-line history reconciliation in the product reference UoM.

Only direct supplier receipts/returns and open incoming moves are supported.
The caller must prove completeness, scope and native move direction. No ORM,
stock writes, automatic replacement, or deduction from project demand here.
"""
from fractions import Fraction
from typing import NamedTuple


class HistoryMove(NamedTuple):
    scope: tuple
    line_id: int
    move_id: int
    kind: str
    quantity: Fraction
    origin_id: int | None = None


class ReceiptHistory(NamedTuple):
    received: Fraction
    returned: Fraction
    net_received: Fraction
    open_incoming: Fraction
    uncovered_order: Fraction
    excess_order: Fraction


def _id(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Invalid history identity')
    return value


def _qty(value):
    if not isinstance(value, Fraction) or value < 0:
        raise ValueError('Invalid reference quantity')
    return value


def reconcile_bound_receipts(scope, line_id, ordered, reported_received, rows):
    """Reconcile a confirmed purchase line, not a material requirement.

    Completed receipts are already in physical stock (or consumed); only
    actual open incoming moves count as future supply. A return does not
    invent a replacement. A short-closed line is uncovered but this is not
    an order recommendation. A mismatch to Odoo qty_received fails closed,
    including returns excluded from its commercial receipt computation.
    """
    if not isinstance(scope, tuple) or len(scope) != 4:
        raise ValueError('Invalid history scope')
    for key in scope:
        _id(key)
    _id(line_id)
    ordered, reported_received = map(_qty, (ordered, reported_received))
    seen, receipts, returns = set(), {}, []
    incoming = Fraction(0)
    for row in rows:
        if not isinstance(row, HistoryMove) or row.scope != scope or _id(row.line_id) != line_id:
            raise ValueError('History outside purchase line scope')
        identity, quantity = _id(row.move_id), _qty(row.quantity)
        if identity in seen:
            raise ValueError('Duplicate history move')
        seen.add(identity)
        if row.kind == 'return':
            if not quantity:
                raise ValueError('Empty completed return')
            returns.append((_id(row.origin_id), quantity))
        elif row.kind in ('receipt', 'incoming', 'cancel'):
            if row.origin_id is not None:
                raise ValueError('Chained move requires separate reconciliation')
            if row.kind == 'receipt':
                if not quantity:
                    raise ValueError('Empty completed receipt')
                receipts[identity] = quantity
            elif row.kind == 'incoming':
                incoming += quantity
        else:
            raise ValueError('Unsupported purchase history move')
    returned_by_receipt = {}
    for origin, quantity in returns:
        if origin not in receipts:
            raise ValueError('Return has no verified receipt origin')
        balance = returned_by_receipt.get(origin, Fraction(0)) + quantity
        if balance > receipts[origin]:
            raise ValueError('Returns exceed original receipt')
        returned_by_receipt[origin] = balance
    received = sum(receipts.values(), Fraction(0))
    returned = sum(returned_by_receipt.values(), Fraction(0))
    net = received - returned
    if net != reported_received:
        raise ValueError('Native and reported receipt history differ')
    delta = ordered - net - incoming
    return ReceiptHistory(received, returned, net, incoming,
                          max(delta, Fraction(0)), max(-delta, Fraction(0)))
