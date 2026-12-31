from markupsafe import Markup

from odoo import api, fields, models


_SEPARATORS = str.maketrans(",.", ".,")


def _money(value, currency):
    amount = f"{value:,.{currency.decimal_places}f}".translate(_SEPARATORS)
    return f"{amount} {'€' if currency.name == 'EUR' else currency.name}"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    sab_offer_amount_check = fields.Html(
        string="Angebotssumme prüfen",
        compute="_compute_sab_offer_amount_check",
        groups="sales_team.group_sale_salesman,project.group_project_manager,base.group_system",
    )

    @api.depends(
        "currency_id.name", "currency_id.decimal_places",
        "sab_offer_subtotal", "sab_offer_net_total",
        "sab_calculation_line_ids.line_type", "sab_calculation_line_ids.recommended_net_price",
    )
    def _compute_sab_offer_amount_check(self):
        for order in self:
            order.sab_offer_amount_check = False
            currency = order.currency_id
            if not currency or not order.sab_calculation_line_ids:
                continue
            # Cabinet and section rows display subtotals of these same items.
            subtotal = sum(
                line.recommended_net_price for line in order.sab_calculation_line_ids
                if line.line_type == "item"
            )
            if currency.compare_amounts(subtotal, order.sab_offer_subtotal):
                order.sab_offer_amount_check = Markup(
                    "<div><strong>Summe der Positionen weicht vom Nettobetrag ab.</strong> "
                    "Ausgewiesen vor Nachlass und Transport sind %s.</div>"
                    "<div>Summe aller Positionen %s · <strong>Netto-Angebotssumme %s</strong></div>"
                ) % (
                    _money(order.sab_offer_subtotal, currency),
                    _money(subtotal, currency),
                    _money(order.sab_offer_net_total, currency),
                )
