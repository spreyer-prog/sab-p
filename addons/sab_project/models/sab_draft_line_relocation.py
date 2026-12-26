"""Preserve reviewed non-stock draft lines during supplier-order consolidation."""

_FIELDS = (
    'display_type', 'product_id', 'product_uom_id', 'product_qty', 'name',
    'price_unit', 'discount', 'date_planned', 'tax_ids', 'taxes_id',
    'currency_id', 'price_subtotal', 'price_tax', 'price_total',
    'analytic_distribution', 'product_description_variants', 'propagate_cancel',
    'qty_received_method', 'move_dest_ids', 'orderpoint_id', 'sale_line_id',
    'route_id', 'product_packaging_id', 'packaging_uom_id',
    'product_no_variant_attribute_value_ids', 'sab_purchase_requirement_id',
    'sab_free_stock_article_id',
)
_HISTORY = ('move_ids', 'invoice_lines', 'qty_received', 'qty_invoiced')


def _snapshot(line):
    values = []
    for name in _FIELDS:
        if name in line._fields:
            value = line[name]
            values.append((name, dict(value) if isinstance(value, dict) else value))
    return tuple(values)


def _check_line(line, order):
    if (line.order_id != order or order.state != 'draft'
            or not order.sab_is_suite_order or line.sab_free_stock_article_id
            or any(line[name] for name in _HISTORY if name in line._fields)):
        raise ValueError('Nur unversendete Bestellpositionen ohne Buchungshistorie dürfen verschoben werden.')
    requirement = line.sab_purchase_requirement_id
    if requirement and requirement.odoo_purchase_line_id != line:
        raise ValueError('Die Materialzuordnung der Bestellposition ist nicht eindeutig.')


def relocate_nonstock_draft_lines(lines, target):
    """Called exclusively inside the locked supplier merge and its savepoint.

    Do not merge distinct material identities; preserve them and commercial
    terms exactly. Odoo's native compute guard avoids repricing on order_id.
    Any residual change aborts the complete supplier merge.
    """
    target.ensure_one()
    lines.flush_recordset()
    snapshots = []
    for line in lines:
        _check_line(line, line.order_id)
        snapshots.append((line, _snapshot(line)))
    if target.state != 'draft' or not target.sab_is_suite_order:
        raise ValueError('Ziel muss ein unversendeter SAB-P-Bestellvorschlag sein.')
    relocated = lines.with_context(skip_uom_conversion=True)
    relocated.write({'order_id': target.id})
    relocated.flush_recordset()
    for line, before in snapshots:
        _check_line(line, target)
        if _snapshot(line) != before:
            raise ValueError('Beim Zusammenführen würden sich Bestellkonditionen oder Materialzuordnungen ändern.')
