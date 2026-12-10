"""Read-only coverage after pooling physical stock, never an order proposal."""
from fractions import Fraction
from typing import NamedTuple


class Supply(NamedTuple):
    scope: tuple
    order_id: int
    line_id: int
    move_id: int | None
    requirement_id: int | None
    quantity: Fraction


class Scenario(NamedTuple):
    uncovered: Fraction
    projected_free: Fraction
    top_up: Fraction
    bound_surplus: Fraction


class PooledCoverage(NamedTuple):
    physical_deficit: Fraction
    confirmed: Scenario
    conditional: Scenario


def _id(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Invalid identity')
    return value


def _qty(value):
    if not isinstance(value, Fraction) or value < 0:
        raise ValueError('Invalid reference quantity')
    return value


def project_pooled_coverage(scope, physical, minimum, confirmed, drafts):
    """Apply dedicated receipts before the common free pool, only once.

    Excess dedicated supply is not free stock. Drafts remain hypothetical.
    Caller must prove full scope, supply ownership and snapshot completeness.
    No project priority, top-up owner, rounding or purchase authorization.
    """
    if not isinstance(scope, tuple) or len(scope) != 4:
        raise ValueError('Invalid stock scope')
    for key in scope:
        _id(key)
    minimum, free = _qty(minimum), _qty(physical.native_free)
    needs = {}
    for identity, total, reserved, remaining in physical.per_requirement:
        identity = _id(identity)
        total, reserved, remaining = map(_qty, (total, reserved, remaining))
        if identity in needs or not total or total != reserved + remaining:
            raise ValueError('Invalid physical requirement')
        needs[identity] = remaining
    total_need = sum(needs.values(), Fraction(0))
    deficit = max(total_need - free, Fraction(0))
    if (total_need != _qty(physical.unreserved_need)
            or deficit != _qty(physical.pooled_deficit)
            or max(free - total_need, Fraction(0)) != _qty(physical.remaining_free)):
        raise ValueError('Inconsistent physical totals')
    lines, orders, moves, owners = {}, {}, set(), {}
    dedicated, general = {}, Fraction(0)

    def add(rows, is_draft):
        nonlocal general
        for row in rows:
            if not isinstance(row, Supply) or row.scope != scope:
                raise ValueError('Supply outside scope')
            order, line, quantity = _id(row.order_id), _id(row.line_id), _qty(row.quantity)
            owner = row.requirement_id
            if owner is not None:
                _id(owner)
                if owner not in needs or owners.setdefault(owner, line) != line:
                    raise ValueError('Unknown or conflicting dedicated supply')
            key = (order, owner, is_draft)
            if (line in lines and (is_draft or lines[line] != key)
                    or orders.setdefault(order, is_draft) != is_draft):
                raise ValueError('Conflicting purchase evidence')
            lines[line] = key
            if is_draft:
                if row.move_id is not None:
                    raise ValueError('RFQ has physical move identity')
            else:
                move = _id(row.move_id)
                if move in moves:
                    raise ValueError('Duplicate receipt move')
                moves.add(move)
            if owner is None:
                general += quantity
            else:
                dedicated[owner] = dedicated.get(owner, Fraction(0)) + quantity

    def scenario():
        residual = sum((max(q - dedicated.get(i, 0), 0) for i, q in needs.items()), Fraction(0))
        surplus = sum((max(q - needs[i], 0) for i, q in dedicated.items()), Fraction(0))
        available = free + general
        projected = max(available - residual, Fraction(0))
        return Scenario(max(residual - available, Fraction(0)), projected,
                        max(minimum - projected, Fraction(0)), surplus)

    add(confirmed, False)
    firm = scenario()
    add(drafts, True)
    return PooledCoverage(deficit, firm, scenario())


def read_discovered_pooled_coverage(warehouse, product):
    """Compose current private readers without writes or elevated business reads.

    Historical/bound requirements still fail at discovery until reconciled.
    This adapter does not prove complete visible receipt or RFQ evidence.
    """
    from .sab_minimum_stock_demand_set import read_discovered_physical_deficit
    from .sab_minimum_stock_native_receipts import read_confirmed_native_receipt_evidence
    from .sab_minimum_stock_native_rfqs import read_native_rfq_commitments
    from .sab_minimum_stock_plan import Scope, _quantity

    physical = read_discovered_physical_deficit(warehouse, product)
    scope = Scope(warehouse.company_id.id, warehouse.id, product.id, product.uom_id.id)
    confirmed = []
    for row in read_confirmed_native_receipt_evidence(warehouse, product):
        line = warehouse.env['purchase.order.line'].browse(row.line_id).exists()
        line.ensure_one()
        line.check_access('read')
        owner = line.sab_purchase_requirement_id
        if owner:
            owner.check_access('read')
            if (owner.odoo_purchase_line_id.id != line.id or owner.optional
                    or owner.odoo_product_id.id != product.id
                    or owner.order_id.company_id.id != scope[0]):
                raise ValueError('Inconsistent receipt requirement binding')
        confirmed.append(Supply(row.incoming.scope, row.order_id, row.line_id,
                                row.incoming.source_id, owner.id if owner else None,
                                row.incoming.remaining))
    drafts = [Supply(row.scope, row.order_id, row.line_id, None, row.requirement_id, row.quantity)
              for row in read_native_rfq_commitments(warehouse, product)]
    template = product.product_tmpl_id
    template.check_access('read')
    return project_pooled_coverage(scope, physical, _quantity(template.sab_minimum_stock_quantity),
                                   confirmed, drafts)
