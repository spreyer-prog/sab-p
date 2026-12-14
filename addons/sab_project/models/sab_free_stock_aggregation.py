"""Consolidate only a freshly added, compatible free-stock draft line."""
from math import isclose, isfinite


# No project or procurement routes, packaging or analytic allocation may be lost.
_SPECIAL = ('move_dest_ids', 'orderpoint_id', 'sale_line_id', 'route_id',
            'product_packaging_id', 'packaging_uom_id', 'analytic_distribution',
            'product_no_variant_attribute_value_ids')
_TERMS = ('tax_ids', 'taxes_id', 'currency_id', 'product_description_variants',
          'propagate_cancel', 'qty_received_method')
_AMOUNTS = ('price_subtotal', 'price_tax', 'price_total')


def _key(line):
    if (line.order_id.state != 'draft' or line.display_type
            or not line.sab_free_stock_article_id or line.sab_purchase_requirement_id
            or not line.product_id or not line.product_uom_id or not line.date_planned
            or line.move_ids or line.invoice_lines or line.qty_received or line.qty_invoiced
            or any(getattr(line, name) for name in _SPECIAL if name in line._fields)
            or not all(isfinite(value) for value in (line.product_qty, line.price_unit, line.discount))
            or line.product_qty <= 0):
        return None
    # The new wizard row has an automatically calculated delivery DAY, no
    # time input. Retain the existing row's exact delivery timestamp on merge.
    return (line.order_id, line.sab_free_stock_article_id, line.product_id,
            line.product_uom_id, line.name, line.price_unit, line.discount,
            line.date_planned.date(),
            tuple((name, getattr(line, name)) for name in _TERMS if name in line._fields))


class _IncompatibleAfterWrite(Exception):
    pass


def consolidate_new_free_stock_line(new_line):
    """Called under the existing order/member and company/product gates.

    Never merge project material, confirmed orders, or pre-existing duplicates.
    If native computation changes commercial terms, roll back only the merge.
    """
    new_line.ensure_one()
    key = _key(new_line)
    order = new_line.order_id
    if key is None or any(row.display_type for row in order.order_line):
        return new_line
    candidates = (order.order_line - new_line).filtered(lambda row: _key(row) == key)
    if len(candidates) != 1:
        return new_line
    target = candidates
    planned = target.date_planned
    amounts = {name: getattr(target, name) + getattr(new_line, name)
               for name in _AMOUNTS if name in target._fields}
    total = target.product_qty + new_line.product_qty
    if (not isfinite(total) or not isclose(total, round(total, 3), rel_tol=0, abs_tol=1e-8)):
        return new_line
    try:
        with new_line.env.cr.savepoint():
            target.write({'product_qty': round(total, 3), 'price_unit': target.price_unit,
                          'discount': target.discount, 'date_planned': planned})
            target.flush_recordset()
            if (_key(target) != key or target.date_planned != planned
                    or not isclose(target.product_qty, total, rel_tol=0, abs_tol=1e-8)
                    or any(not isclose(getattr(target, name), amount, rel_tol=0, abs_tol=1e-8)
                           for name, amount in amounts.items())):
                raise _IncompatibleAfterWrite()
            target._sab_check_free_stock_line()
            new_line.unlink()
    except _IncompatibleAfterWrite:
        return new_line
    return target
