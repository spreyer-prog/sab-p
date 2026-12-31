from markupsafe import Markup

from odoo import api, fields, models


_SEPARATORS = str.maketrans(",.", ".,")


def _number(value):
    return f"{value:,.3f}".rstrip("0").rstrip(".").translate(_SEPARATORS)


def _money(value, currency):
    amount = f"{value:,.{currency.decimal_places}f}".translate(_SEPARATORS)
    return f"{amount} {'€' if currency.name == 'EUR' else currency.name}"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    sab_offer_amount_check = fields.Html(
        string="Angebotssumme und Arbeitszeiten prüfen",
        compute="_compute_sab_offer_amount_check",
        groups="sales_team.group_sale_salesman,project.group_project_manager,base.group_system",
    )

    @api.depends(
        "currency_id.name", "currency_id.decimal_places",
        "sab_offer_subtotal", "sab_offer_net_total",
        "sab_calculation_line_ids.sequence", "sab_calculation_line_ids.line_type",
        "sab_calculation_line_ids.parent_cabinet_id.description",
        "sab_calculation_line_ids.lv_position", "sab_calculation_line_ids.description",
        "sab_calculation_line_ids.calculation_item_id.name", "sab_calculation_line_ids.odoo_product_id",
        "sab_calculation_line_ids.unit_total_minutes", "sab_calculation_line_ids.quantity",
        "sab_calculation_line_ids.unit_recommended_net_price", "sab_calculation_line_ids.recommended_net_price",
    )
    def _compute_sab_offer_amount_check(self):
        for order in self:
            order.sab_offer_amount_check = False
            currency = order.currency_id
            if not currency or not order.sab_calculation_line_ids:
                continue
            rows = []
            subtotal = 0.0
            position = 0
            for line in order.sab_calculation_line_ids.sorted("sequence"):
                # Cabinet and section rows display subtotals of these same items.
                if line.line_type != "item":
                    continue
                subtotal += line.recommended_net_price
                position += 1
                if line.unit_total_minutes <= 8 * 60:
                    continue
                rows.append(Markup(
                    "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                    "<td>%s</td><td>%s</td><td>%s</td></tr>"
                ) % (
                    line.parent_cabinet_id.description or "Ohne Verteiler",
                    line.lv_position or f"Pos. {position}",
                    line.description or line.calculation_item_id.name or line.odoo_product_id.display_name or "–",
                    _number(line.unit_total_minutes), _number(line.quantity),
                    _money(line.unit_recommended_net_price, currency), _money(line.recommended_net_price, currency),
                ))
            parts = []
            if currency.compare_amounts(subtotal, order.sab_offer_subtotal):
                parts.append(Markup(
                    "<div><strong>Summe der Positionen weicht vom Nettobetrag ab.</strong> "
                    "Ausgewiesen vor Nachlass und Transport sind %s.</div>"
                ) % _money(order.sab_offer_subtotal, currency))
            if rows:
                parts.append(Markup(
                    "<div><strong>Mehr als 8 Stunden pro Stück.</strong> "
                    "Bitte Arbeitszeit und Dezimalkomma prüfen.</div>"
                    '<div class="table-responsive"><table class="table table-sm mb-1">'
                    "<thead><tr><th>Verteiler</th><th>Position</th><th>Artikel</th>"
                    "<th>Min./Stück</th><th>Menge</th><th>VK/Stück netto</th>"
                    "<th>VK gesamt netto</th></tr></thead><tbody>%s</tbody></table></div>"
                ) % Markup("").join(rows))
            if parts:
                parts.append(Markup(
                    "<div>Summe aller Positionen %s · <strong>Netto-Angebotssumme %s</strong></div>"
                ) % (_money(subtotal, currency), _money(order.sab_offer_net_total, currency)))
                order.sab_offer_amount_check = Markup("").join(parts)
