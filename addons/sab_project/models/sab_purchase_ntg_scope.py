"""Conservative material identity checks for commercial NTG non-billing decisions."""
from math import isfinite


# Also consumed by the existing order/revision computed field dependencies.
PHYSICAL_SCOPE_DEPENDS = (
    'bom_id.order_id', 'bom_id.bom_scope', 'bom_id.source_cabinet_bom_ids',
    'source_cabinet_bom_id.order_id', 'source_cabinet_bom_id.bom_scope',
    'product_id.odoo_product_id',
    'source_cabinet_line_id.bom_id', 'source_cabinet_line_id.sab_material_removed',
    'source_cabinet_line_id.sab_extra_material_usage', 'source_cabinet_line_id.optional',
    'source_cabinet_line_id.odoo_product_id', 'source_cabinet_line_id.product_id.odoo_product_id',
    'source_cabinet_line_id.quantity', 'source_cabinet_line_id.unit',
    'source_cabinet_line_id.unit_purchase_price',
)


def review_has_active_material(review):
    # Removing a procurement row is not evidence that the actual cabinet
    # material was removed. An inconsistent pair must remain unresolved.
    if any(getattr(row, "sab_increase_material_id", False)
           for row in getattr(review, "sab_calculation_line_ids", ())):
        return True
    return any(not row.sab_material_removed or (
        row.source_cabinet_line_id and not row.source_cabinet_line_id.sab_material_removed)
        for row in review.sab_purchase_ntg_source_ids)


def nonbilling_scope_aligned(review):
    """Verify the live physical side of each exact procurement snapshot row."""
    origin = review.sab_revision_of_id
    if not origin:
        return False
    seen = set()
    for row in review.sab_purchase_ntg_source_ids:
        physical = row.source_cabinet_line_id
        if row.sab_material_removed:
            if physical and not physical.sab_material_removed:
                return False
            continue
        cabinet = row.source_cabinet_bom_id
        package = row.bom_id
        if (not cabinet or not package or not physical or physical.id in seen
                or package.order_id != origin or package.bom_scope != 'procurement'
                or cabinet.order_id != origin or cabinet.bom_scope != 'cabinet'
                or cabinet not in package.source_cabinet_bom_ids
                or physical.bom_id != cabinet or physical.sab_material_removed
                or row.sab_extra_material_usage != 'ntg' or physical.sab_extra_material_usage != 'ntg'
                or row.optional or physical.optional):
            return False
        product = row.odoo_product_id or row.product_id.odoo_product_id
        physical_product = physical.odoo_product_id or physical.product_id.odoo_product_id
        if (not product or physical_product != product
                or not isfinite(row.quantity) or row.quantity <= 0
                or not isfinite(row.unit_purchase_price) or row.unit_purchase_price < 0
                or not row.unit or physical.unit != row.unit
                or physical.quantity != row.quantity
                or physical.unit_purchase_price != row.unit_purchase_price):
            return False
        seen.add(physical.id)
    return bool(seen) or any(getattr(row, "sab_increase_material_id", False)
                             for row in getattr(review, "sab_calculation_line_ids", ()))


def invoice_customer_matches(order, move):
    """Use the contractual invoice recipient, allowing addresses of the same legal customer."""
    expected = order.partner_invoice_id.commercial_partner_id
    actual = move.partner_id.commercial_partner_id
    return bool(expected and actual and expected == actual)


def invoice_warnings(orders):
    """Native wizard flags; no prices or invoice writes involved."""
    return (any(order.sab_purchase_ntg_review for order in orders),
            any(order.sab_purchase_ntg_pending_billing and not order.sab_purchase_ntg_review
                for order in orders))
