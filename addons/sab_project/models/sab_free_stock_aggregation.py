"""Consolidate compatible free-stock draft lines without losing commercial terms."""
from contextvars import ContextVar
from math import isclose, isfinite


# No project or procurement routes, packaging or analytic allocation may be lost.
_SPECIAL = ('move_dest_ids', 'orderpoint_id', 'sale_line_id', 'route_id',
            'product_packaging_id', 'packaging_uom_id', 'analytic_distribution',
            'product_no_variant_attribute_value_ids')
_TERMS = ('tax_ids', 'taxes_id', 'currency_id', 'product_description_variants',
          'propagate_cancel', 'qty_received_method')
_AMOUNTS = ('price_subtotal', 'price_tax', 'price_total')
_ORDER_AMOUNTS = ('amount_untaxed', 'amount_tax', 'amount_total')
_MOVE_SCOPE = ContextVar('sab_free_stock_draft_move', default=None)


def _key(line):
    if (line.order_id.state != 'draft' or line.display_type
            or not line.sab_free_stock_article_id or line.sab_purchase_requirement_id
            or not line.product_id or not line.product_uom_id or not line.date_planned
            or line.move_ids or line.invoice_lines or line.qty_received or line.qty_invoiced
            or any(getattr(line, name) for name in _SPECIAL if name in line._fields)
            or not all(isfinite(value) for value in (line.product_qty, line.price_unit, line.discount))
            or line.product_qty <= 0):
        return None
    # The default wizard uses a calculated delivery day. Explicit timestamps
    # are protected separately by the same_timestamp option on consolidation.
    return (line.order_id, line.sab_free_stock_article_id, line.product_id,
            line.product_uom_id, line.name, line.price_unit, line.discount,
            line.date_planned.date(),
            bool(getattr(line, "sab_material_allocation_tracked", False)),
            tuple((name, getattr(line, name)) for name in _TERMS if name in line._fields))


class _IncompatibleAfterWrite(Exception):
    pass


def order_has_booking_history(order):
    """An unrelated position or a header picking also makes a draft historical."""
    return bool(order.picking_ids or order.invoice_ids
                or any(row.move_ids or row.invoice_lines or row.qty_received or row.qty_invoiced
                       for row in order.order_line))


def order_commercial_totals(orders):
    """Use native order totals, including company-wide tax rounding."""
    totals = [0.0] * len(_ORDER_AMOUNTS)
    for order in orders:
        order.flush_recordset(list(_ORDER_AMOUNTS))
        for index, name in enumerate(_ORDER_AMOUNTS):
            totals[index] += getattr(order, name)
    return tuple(totals)


def same_commercial_totals(left, right):
    return (len(left) == len(right) == len(_ORDER_AMOUNTS)
            and all(isfinite(a) and isfinite(b) and isclose(a, b, rel_tol=0, abs_tol=1e-8)
                    for a, b in zip(left, right)))


def _check_merged_line(target, key, planned, total, amounts):
    target.flush_recordset()
    if (_key(target) != key or target.date_planned != planned
            or not isclose(target.product_qty, total, rel_tol=0, abs_tol=1e-8)
            or any(not isclose(getattr(target, name), amount, rel_tol=0, abs_tol=1e-8)
                   for name, amount in amounts.items())):
        raise _IncompatibleAfterWrite()
    target._sab_check_free_stock_line()


def consolidate_new_free_stock_line(new_line, *, same_timestamp=False):
    """Called under the existing order/member gates.

    Never merge project material or orders with dispatch/booking history.
    Ordinary additions require one unambiguous existing delivery timestamp.
    For an explicit delivery timestamp or draft relocation, exact agreement is required;
    consolidate the complete compatible group, including existing duplicates.
    If native computation changes commercial terms, roll back only the merge.
    """
    new_line.ensure_one()
    key = _key(new_line)
    order = new_line.order_id
    if (key is None or order_has_booking_history(order)
            or any(row.display_type for row in order.order_line)):
        return new_line
    candidates = (order.order_line - new_line).filtered(
        lambda row: _key(row) == key
        and (not same_timestamp or row.date_planned == new_line.date_planned))
    if len(candidates) == 1:
        target = candidates
        absorbed = [new_line]
    elif len(candidates) > 1 and len({row.date_planned for row in candidates}) == 1:
        # All existing candidates share the same exact reviewed timestamp.
        # The ordinary wizard only supplies an automatically calculated day;
        # never choose between different reviewed timestamps. Both callers
        # hold the order/member gates. Keep a deterministic existing survivor.
        target, *other_candidates = sorted(candidates, key=lambda row: row.id)
        absorbed = other_candidates + [new_line]
    else:
        return new_line
    planned = target.date_planned
    group = [target, *absorbed]
    amounts = {name: sum(getattr(row, name) for row in group)
               for name in _AMOUNTS if name in target._fields}
    total = sum(row.product_qty for row in group)
    if (not isfinite(total) or not isclose(total, round(total, 3), rel_tol=0, abs_tol=1e-8)):
        return new_line
    try:
        with new_line.env.cr.savepoint():
            for row in group:
                row._sab_check_free_stock_line()
            before = order_commercial_totals([order])
            target.write({'product_qty': round(total, 3), 'price_unit': target.price_unit,
                          'discount': target.discount, 'date_planned': planned})
            _check_merged_line(target, key, planned, total, amounts)
            for row in absorbed:
                row.unlink()
            # Deleting native rows can trigger another recompute, and global
            # tax rounding is not necessarily the sum of rounded line taxes.
            # Validate the final document inside the same savepoint.
            _check_merged_line(target, key, planned, total, amounts)
            if not same_commercial_totals(before, order_commercial_totals([order])):
                raise _IncompatibleAfterWrite()
    except _IncompatibleAfterWrite:
        return new_line
    return target


def consolidate_existing_free_stock_draft_lines(order):
    """Normalize exact stock-only duplicates already in a selected RFQ.

    The caller holds the order/member gates and the complete merge savepoint.
    Never collapse project requirements, sections or any order with history.
    Use reviewed timestamps, not the wizard's looser delivery-day rule.
    """
    order.ensure_one()
    if (order.state != 'draft' or not order.sab_is_suite_order
            or order_has_booking_history(order)
            or any(row.display_type for row in order.order_line)):
        return False
    rows = sorted((row for row in order.order_line if row.sab_free_stock_article_id),
                  key=lambda row: row.id, reverse=True)
    seen = set()
    changed = validated = False
    for line in rows:
        if line.id in seen:
            continue
        key = _key(line)
        if key is None:
            continue
        members = [row for row in rows if row.id not in seen and _key(row) == key
                   and row.date_planned == line.date_planned]
        seen.update(row.id for row in members)
        if len(members) < 2:
            continue
        if not validated:
            order.order_line._sab_check_current_material_identity()
            order.order_line._sab_check_bound_material_line()
            validated = True
        # Start from the highest ID so the existing helper keeps the lowest
        # reviewed row. Never retry a rejected monetary merge via another row.
        target = consolidate_new_free_stock_line(line, same_timestamp=True)
        if target != line:
            changed = True
    if changed:
        order.invalidate_recordset(['order_line'])
        order.order_line._sab_check_current_material_identity()
        order.order_line._sab_check_bound_material_line()
    return changed


def free_stock_draft_move_allowed(line, vals):
    """An RPC context or an unrelated line cannot authorize a reassignment."""
    scope = _MOVE_SCOPE.get()
    return bool(scope and set(vals) == {'order_id'}
                and scope[0] is line.env.cr and scope[1] == line.env.uid
                and scope[2:] == (line.id, line.order_id.id, vals['order_id']))


def _relocation_snapshot(line):
    key = _key(line)
    if key is None:
        raise ValueError('Lagerzusatz hat nicht zusammenführbare Zuordnungen oder eine Buchungshistorie.')
    return (key[1:], line.product_qty, line.date_planned,
            tuple((name, getattr(line, name)) for name in _AMOUNTS if name in line._fields))


def relocate_free_stock_draft_line(line, target):
    """Private relocation after the supplier merge has locked and checked heads.

    The authorization covers exactly one line and order-only write, not a
    source change, quantity edit or direct RPC. Verify commercial terms after
    native recomputation; never silently reprice an existing reviewed draft.
    """
    line.ensure_one()
    target.ensure_one()
    source = line.order_id
    if (source == target or source.state != 'draft' or target.state != 'draft'
            or not source.sab_is_suite_order or not target.sab_is_suite_order
            or order_has_booking_history(source) or order_has_booking_history(target)
            or any(getattr(source, name) != getattr(target, name) for name in (
                'company_id', 'partner_id', 'currency_id', 'picking_type_id',
                'dest_address_id', 'sab_supplier_id'))):
        raise ValueError('Lagerzusatz kann nur zwischen passenden unversendeten SAB-P-Entwürfen verschoben werden.')
    with line.env.cr.savepoint():
        line._sab_check_free_stock_line()
        before = _relocation_snapshot(line)
        token = _MOVE_SCOPE.set((line.env.cr, line.env.uid, line.id, source.id, target.id))
        try:
            # Native Odoo 19 recalculates the date, name and price when the
            # order relation changes, even for the same company and partner.
            # This is a relocation of reviewed terms, not a new price request.
            # Use Odoo's own compute guard only for this exact private write.
            relocated = line.with_context(skip_uom_conversion=True)
            relocated.write({'order_id': target.id})
            relocated.flush_recordset()
        finally:
            _MOVE_SCOPE.reset(token)
        line.flush_recordset()
        if line.order_id != target or _relocation_snapshot(line) != before:
            raise ValueError('Beim Zusammenführen würden sich Bestellkonditionen eines Lagerartikels ändern.')
        line._sab_check_free_stock_line()
        return consolidate_new_free_stock_line(line, same_timestamp=True)
