"""Bind a receipt dialog to the reviewed commercial and material identities."""
from hashlib import sha256
from json import dumps


def receipt_commercial_signature(line):
    """Return an opaque, deterministic snapshot; do not expose EK in the wizard."""
    def ident(record):
        return getattr(record, 'id', False) or False

    order = line.order_id
    requirement = line.sab_purchase_requirement_id
    stock = line.sab_free_stock_article_id
    article = requirement.supplier_product_id if requirement else stock
    rows = line._sab_allocation_rows() if line.sab_material_allocation_tracked else ()
    allocation = sorted([
        [row.id, row.allocation_key, ident(row.requirement_id), ident(row.stock_article_id),
         ident(row.product_id), ident(row.uom_id), row.quantity,
         ident(row.initial_uom_id), row.initial_quantity]
        for row in rows
    ], key=lambda row: row[0])
    payload = [
        [ident(getattr(order, name)) for name in (
            'company_id', 'partner_id', 'currency_id', 'sab_supplier_id',
            'picking_type_id', 'dest_address_id')],
        line.name, line.price_unit, line.discount, str(line.date_planned),
        line.qty_received_method, ident(requirement), ident(stock), ident(article),
        [ident(getattr(requirement, name)) for name in (
            'project_id', 'bom_id', 'source_cabinet_bom_id')] if requirement else [],
        [(name, sorted(getattr(line, name).ids)) for name in ('tax_ids', 'taxes_id')
         if name in line._fields],
        bool(line.sab_material_allocation_tracked), allocation,
    ]
    return sha256(dumps(payload, ensure_ascii=False, separators=(',', ':'),
                        allow_nan=False).encode('utf-8')).hexdigest()
