"""Validate the cost of a new native material receipt, never revalue history."""
from math import isfinite

from odoo import _
from odoo.exceptions import ValidationError


def check_receipt_company_currency(line, company):
    """The SAB-P ledger has no foreign currency or exchange-rate field."""
    order = line.order_id if line else False
    if (not order or not company or not company.currency_id
            or order.company_id != company or order.currency_id != company.currency_id):
        raise ValidationError(_(
            'Wareneingang gesperrt: Die Bestellposition benötigt eine eindeutige '
            'Bewertung in Firmenwährung. Bitte die Einkaufskonditionen klären.'))


def project_purchase_net_cost(line, requirement):
    """Check the actual commercial price in the requirement unit before ordering or receiving."""
    price, discount = line.price_unit, line.discount
    if not isfinite(price) or price < 0 or not isfinite(discount) or discount > 100:
        raise ValidationError(_('Ungültiger Einkaufspreis oder Rabatt. Bitte die Einkaufskonditionen klären.'))
    net = price * (1 - discount / 100.0)
    if not isfinite(net) or net < 0:
        raise ValidationError(_('Ungültiger Netto-EK. Bitte die Einkaufskonditionen klären.'))
    target = requirement._sab_check_stock_uoms(line.product_uom_id)
    converted = line.product_uom_id._compute_price(net, target)
    if not isfinite(converted) or converted < 0:
        raise ValidationError(_('Ungültiger umgerechneter Netto-EK. Bitte die Einkaufskonditionen klären.'))
    return converted


def project_receipt_net_cost(move, requirement):
    """Use the reviewed purchase price and convert to the requirement unit."""
    line = move.purchase_line_id or requirement.odoo_purchase_line_id
    check_receipt_company_currency(line, move.company_id)
    if line.product_id != move.product_id or move.product_id != requirement.odoo_product_id:
        raise ValidationError(_('Wareneingang gesperrt: Artikel der EK-Quelle stimmt nicht überein.'))
    return project_purchase_net_cost(line, requirement)
