"""Unit-first selling-price rounding for new quotation families only.

Existing orders keep the old algorithm on upgrade. Their copies and new
suboffers keep the same version, even when other projects use the new rule.
This changes neither customer factors nor the stored hourly cost rate.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from math import isfinite

from .sab_offer_free_position import TRADE_FIELDS


def _trade_unit_price(order, currency, mode, ek):
    """H1–H6 always round the unit price before multiplying by quantity."""
    factor = order["sab_trade_factor_" + mode[1:]]
    if not isfinite(factor) or factor <= 0:
        raise ValidationError("Bitte für %s einen positiven Handelsfaktor hinterlegen." % mode)
    return currency.round(ek * factor)


class SaleOrderUnitRounding(models.Model):
    _inherit = "sale.order"

    sab_price_rounding_version = fields.Selection(
        [("legacy", "Bestand: bisherige Rundung"),
         ("unit_v1", "Einzelpreis runden, dann Menge")],
        string="Preisrundung", default="legacy", required=True,
        copy=True, readonly=True,
        help="Bestehende Angebote behalten ihre Rechenregel. Neue Projekte "
             "runden zuerst den Einzelpreis. Unterangebote übernehmen dieselbe Regel.",
    )

    @api.model
    def _sab_rounding_for_project(self, project_id):
        if not project_id:
            return "legacy"
        previous = self.sudo().with_context(active_test=False).search(
            [("sab_project_id", "=", project_id)], order="id", limit=1,
        )
        return (previous.sab_price_rounding_version or "legacy") if previous else "unit_v1"

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if "sab_price_rounding_version" in fields_list:
            project_id = values.get("sab_project_id") or self.env.context.get("default_sab_project_id")
            if project_id:
                values["sab_price_rounding_version"] = self._sab_rounding_for_project(project_id)
        return values

    @api.onchange("sab_project_id")
    def _onchange_sab_rounding_project(self):
        for order in self:
            if not order._origin.id:
                order.sab_price_rounding_version = self._sab_rounding_for_project(order.sab_project_id.id)

    @api.model_create_multi
    def create(self, vals_list):
        prepared = [dict(values) for values in vals_list]
        project_ids = sorted({
            values.get("sab_project_id", self.env.context.get("default_sab_project_id"))
            for values in prepared
        } - {False, None})
        # Prevent two simultaneous first offers of one project choosing different rules.
        if project_ids:
            self.env.cr.execute(
                "SELECT id FROM project_project WHERE id IN %s ORDER BY id FOR UPDATE",
                [tuple(project_ids)],
            )
        policies = {}
        for project_id in project_ids:
            previous = self.sudo().with_context(active_test=False).search(
                [("sab_project_id", "=", project_id)], order="id", limit=1,
            )
            if previous:
                policies[project_id] = previous.sab_price_rounding_version or "legacy"
        for values in prepared:
            project_id = values.get("sab_project_id", self.env.context.get("default_sab_project_id"))
            requested = values.get("sab_price_rounding_version")
            if project_id in policies:
                policy = policies[project_id]
                if requested and requested != policy:
                    raise ValidationError(
                        "Haupt- und Unterangebote eines Projekts müssen dieselbe Preisrundung verwenden."
                    )
            else:
                policy = requested or ("unit_v1" if project_id else "legacy")
                if project_id:
                    policies[project_id] = policy
            values["sab_price_rounding_version"] = policy
        return super().create(prepared)

    def _sab_has_special_pricing(self):
        return any(line.sab_free_position or line.sab_placeholder_snapshot
                   for line in self.sab_calculation_line_ids)

    def write(self, vals):
        if "sab_price_rounding_version" in vals:
            for order in self:
                if vals["sab_price_rounding_version"] != order.sab_price_rounding_version:
                    raise ValidationError(
                        "Die Preisrundung bestehender Angebote darf nicht nachträglich geändert werden."
                    )
        changed_trade = set(TRADE_FIELDS).intersection(vals)
        if changed_trade and any(order.state not in ("draft", "sent")
                                 or order.sab_purchase_ntg_approved_at for order in self):
            raise ValidationError("Die Handelsfaktoren eines festgeschriebenen Angebots sind gesperrt.")
        result = super().write(vals)
        # Normal Odoo order lines must show the same unit prices as the SAB-P lines.
        price_fields = {
            "sab_material_factor", "sab_aux_material_factor", "sab_hourly_rate",
            "sab_time_factor", "sab_difficulty_factor", "sab_packaging_factor",
            "sab_skonto_factor", "sab_margin_factor", "sab_rebate_factor",
            "sab_additional_order_factor", "sab_object_discount_percent",
        }
        if price_fields.intersection(vals) or changed_trade:
            orders = self.filtered(lambda order: (order.sab_price_rounding_version == "unit_v1"
                                    or "sab_additional_order_factor" in vals
                                    or ("sab_object_discount_percent" in vals
                                        and order.sab_project_id and not order.sab_purchase_ntg_review)
                                    or order._sab_has_special_pricing())
                                   and order.state in ("draft", "sent")
                                   and order.sab_offer_release_state != "released")
            if not price_fields.intersection(vals):
                orders = orders.filtered(lambda order: order._sab_has_special_pricing())
            orders.mapped("sab_calculation_line_ids")._sync_customer_order_lines()
        return result

    @api.model
    def _sab_released_offer_protected_fields(self):
        return super()._sab_released_offer_protected_fields().union(TRADE_FIELDS)

    @api.depends("sab_price_rounding_version",
                 "sab_calculation_line_ids.sab_free_position",
                 "sab_calculation_line_ids.sab_placeholder_snapshot",
                 "sab_calculation_line_ids.recommended_net_price",
                 "sab_calculation_line_ids.line_type",
                 "sab_calculation_line_ids.is_ntg",
                 "sab_calculation_line_ids.sab_ntg_factor_v1",
                 "sab_calculation_line_ids.sab_position_choice")
    def _compute_sab_calculation_totals(self):
        super()._compute_sab_calculation_totals()
        for order in self:
            if (order.sab_price_rounding_version == "unit_v1"
                    or order._sab_has_special_pricing()
                    or order.sab_calculation_line_ids.filtered(
                        lambda line: line.line_type == "item" and line.is_ntg
                        and line._sab_ntg_factor_enabled())):
                # For current NTG rows the quote total must include the same
                # surcharge as its lines. Untouched legacy offers keep their total.
                order.sab_recommended_net_price = sum(
                    order.sab_calculation_line_ids.filtered(
                        lambda line: line.line_type == "item"
                    ).mapped("recommended_net_price")
                )


class SabOfferLineUnitRounding(models.Model):
    _inherit = "sab.offer.calculation.line"

    @api.depends("order_id.sab_price_rounding_version", "unit_material_purchase",
                 "unit_auxiliary_purchase", "unit_total_minutes", "currency_id",
                 "currency_id.rounding", "is_ntg", "sab_ntg_factor_v1", "sab_position_choice",
                 "order_id.sab_additional_order_factor", "sab_free_position", "sab_free_ek",
                 "sab_free_mode", "sab_placeholder_snapshot",
                 *("order_id." + name for name in TRADE_FIELDS))
    def _compute_price(self):
        # Like Excel H1–H6, trade pricing replaces the whole commercial formula.
        # Minutes and space still count for production planning.
        trade = self.filtered(lambda line: line.sab_free_position and line.sab_free_mode
                              and line.sab_free_mode != "standard")
        for line in trade:
            order = line.order_id
            currency = line.currency_id or order.company_id.currency_id or self.env.company.currency_id
            unit = _trade_unit_price(order, currency, line.sab_free_mode, line.sab_free_ek)
            line.unit_recommended_net_price = unit
            line.recommended_net_price = currency.round(unit * line.quantity)
        standard = self - trade
        legacy = standard.filtered(lambda line: line.order_id.sab_price_rounding_version != "unit_v1"
                                   and not line.sab_placeholder_snapshot)
        if legacy:
            # Keep historical calculation, including its rounding, unchanged.
            super(SabOfferLineUnitRounding, legacy)._compute_price()
        for line in standard - legacy:
            if line.line_type != "item":
                line.unit_recommended_net_price = 0.0
                line.recommended_net_price = 0.0
                continue
            order = line.order_id
            currency = line.currency_id or order.company_id.currency_id or self.env.company.currency_id
            placeholders = line.sab_placeholder_snapshot or ()
            # The catalog EK includes the placeholders. Remove their cost before
            # applying any standard factors, and add their H prices after NTG.
            normal_ek = line.unit_material_purchase - sum(row["cost"] for row in placeholders)
            trade_vk = sum(currency.round(
                _trade_unit_price(order, currency, row["factor"], row["ek"]) * row["qty"]
            ) for row in placeholders)
            material = (normal_ek * order.sab_material_factor
                        + line.unit_auxiliary_purchase * order.sab_material_factor
                        * order.sab_aux_material_factor)
            labor = (line.unit_total_minutes / 60.0 * order.sab_hourly_rate
                     * order.sab_time_factor * order.sab_difficulty_factor)
            factor = (order.sab_packaging_factor * order.sab_skonto_factor
                      * order.sab_margin_factor * order.sab_rebate_factor)
            unit_price = (material + labor) * factor
            if order.sab_price_rounding_version == "unit_v1":
                # Excel reference AC is rounded before the supplement multiplier.
                unit_price = currency.round(currency.round(unit_price) * line._sab_ntg_multiplier())
                unit_price = currency.round(unit_price + trade_vk)
            else:
                # The standard share of a legacy quote retains total-first rounding.
                unit_price = unit_price * line._sab_ntg_multiplier() + trade_vk
            line.unit_recommended_net_price = unit_price
            line.recommended_net_price = currency.round(unit_price * line.quantity)
