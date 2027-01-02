"""Diagnostic native purchasing coverage, never physical availability.

All rows must describe one complete, locked snapshot with gross physical
shortages. Legacy receipts/mirrors and ambiguous warehouse assignments must
be reconciled separately before use. No ordering or reservation side effects.
"""
from fractions import Fraction
from typing import NamedTuple

from .sab_minimum_stock_plan import Incoming, Projection, _id, _quantity, _scope, plan_minimum_stock
from .sab_minimum_stock_native_receipts import NativeReceiptEvidence
from .sab_minimum_stock_native_rfqs import RFQCommitment


class Coverage(NamedTuple):
    confirmed: Projection
    draft_quantity: Fraction
    uncovered_confirmed: Fraction
    uncovered_if_drafts_confirmed: Fraction
    projected_free_if_drafts_confirmed: Fraction
    top_up_if_drafts_confirmed: Fraction


def plan_native_purchase_coverage(balances, demands, confirmed, drafts):
    """Show confirmed and conditional draft scenarios without allocating orders.

    Drafts cannot change the confirmed scenario or the gross physical deficit.
    Repeated confirmed backorders may share a purchase line; the same line or
    order cannot simultaneously be confirmed and an RFQ. No owner or new
    order quantity is assigned by this diagnostic (pooled scope quantities
    are not authority to redirect a particular project's incoming material).
    """
    balances, demands = tuple(balances), tuple(demands)
    incoming, line_keys, order_keys, draft_lines, bound = [], {}, {}, set(), set()

    def register(scope, line, order, state):
        _scope(scope)
        _id(line)
        _id(order)
        line_key = (scope, order, state)
        order_key = (scope.company_id, scope.warehouse_id, state)
        if line_keys.setdefault(line, line_key) != line_key:
            raise ValueError('Conflicting purchase line evidence')
        if order_keys.setdefault(order, order_key) != order_key:
            raise ValueError('Conflicting purchase order evidence')

    for row in confirmed:
        if (not isinstance(row, NativeReceiptEvidence) or not isinstance(row.incoming, Incoming)
                or row.incoming.source != 'native'):
            raise ValueError('Native receipt evidence required')
        register(row.incoming.scope, row.line_id, row.order_id, 'confirmed')
        incoming.append(row.incoming)
    physical = plan_minimum_stock(balances, demands, incoming)
    requirements = {row.requirement_id: row.scope for row in demands}
    pending = dict.fromkeys(physical, Fraction(0))
    for row in drafts:
        if not isinstance(row, RFQCommitment) or _scope(row.scope) not in physical:
            raise ValueError('Unknown RFQ scope')
        register(row.scope, row.line_id, row.order_id, 'draft')
        if row.line_id in draft_lines:
            raise ValueError('Duplicate RFQ line')
        draft_lines.add(row.line_id)
        if row.requirement_id is not None:
            identity = _id(row.requirement_id)
            if identity in bound or requirements.get(identity) != row.scope:
                raise ValueError('Duplicate or unmatched RFQ requirement')
            bound.add(identity)
        pending[row.scope] += _quantity(row.quantity)

    result = {}
    for balance in balances:
        scope = balance.scope
        current, draft = physical[scope], pending[scope]
        total = current.incoming + draft
        conditional_free = _quantity(balance.free) + max(total - current.shortage, 0)
        result[scope] = Coverage(current, draft, max(current.shortage - current.incoming, 0),
                                 max(current.shortage - total, 0), conditional_free,
                                 max(_quantity(balance.minimum) - conditional_free, 0))
    return result
