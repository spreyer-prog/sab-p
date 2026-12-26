"""Read-only current scope for a native purchase line, not an approval gate."""
from decimal import Decimal, InvalidOperation, localcontext, ROUND_CEILING

from odoo import models
from odoo.exceptions import ValidationError

from .sab_purchase_signal_policy import approval_key_v2, required_role


def reference_quantity(quantity, source_factor, target_factor):
    """Use Odoo 19's factor ratio without rounding away an excess.

    ORM inputs are finite float values. Decimal arithmetic avoids binary
    multiplication artifacts; a recurring quotient is rounded upwards.
    """
    try:
        values = [Decimal(str(value)) for value in (quantity, source_factor, target_factor)]
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValueError('Ungültige Menge oder Mengeneinheit') from error
    if any(not value.is_finite() or value <= 0 for value in values):
        raise ValueError('Menge und Umrechnungsfaktoren müssen positiv sein')
    qty, source, target = values
    with localcontext() as context:
        context.prec = max(50, len(qty.as_tuple().digits) + len(source.as_tuple().digits))
        context.rounding = ROUND_CEILING
        return qty * source / target


class PurchaseOrderLineSignalScope(models.Model):
    _inherit = 'purchase.order.line'

    def _sab_current_signal_scope(self):
        """Return the current key or None for a line not requiring approval.

        This is a read-only resolver, NOT an authorization check. Future
        callers must lock and refresh all scope records before persisting or
        using decisions. Never accept scope values from context or clients.
        """
        self.ensure_one()
        self.check_access('read')
        if self.display_type:
            return None
        order = self.order_id
        product = self.product_id
        if not (order and order.company_id and product and self.product_uom_id and product.uom_id):
            raise ValidationError('Artikel, Firma, Bestellung oder Mengeneinheit fehlen.')
        order.check_access('read')
        product.check_access('read')
        template = product.product_tmpl_id
        template.check_access('read')
        order_uom, reference_uom = self.product_uom_id, product.uom_id
        (order_uom | reference_uom).check_access('read')
        if order_uom != reference_uom and not order_uom._has_common_reference(reference_uom):
            raise ValidationError('Bestell- und Artikelmengeneinheit sind nicht kompatibel.')
        try:
            converted = reference_quantity(self.product_qty, order_uom.factor, reference_uom.factor)
            signal, maximum = template.sab_purchase_signal, template.sab_purchase_max_quantity
            if not required_role(signal, converted, maximum):
                return None
            return approval_key_v2(
                company_id=order.company_id.id, order_id=order.id, line_id=self.id,
                product_id=product.id, order_uom_id=order_uom.id,
                reference_uom_id=reference_uom.id, quantity=self.product_qty,
                reference_quantity=converted, signal=signal, maximum=maximum,
                rule_revision=template.sab_purchase_rule_revision,
                line_revision=self.sab_purchase_line_revision,
                order_revision=order.sab_purchase_order_revision,
                order_uom_chain=order_uom._sab_signal_revision_chain(),
                reference_uom_chain=reference_uom._sab_signal_revision_chain(),
            )
        except ValueError as error:
            raise ValidationError(str(error)) from error
