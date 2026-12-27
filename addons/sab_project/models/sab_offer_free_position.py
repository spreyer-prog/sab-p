"""One-off commercial items, without a catalog identity or stock components."""
from math import isfinite

from odoo import api, fields, models
from odoo.exceptions import ValidationError


TRADE_FIELDS = tuple(f"sab_trade_factor_{i}" for i in range(1, 7))
FREE_INPUTS = {"sab_free_ek", "sab_free_minutes", "sab_free_space"}
FREE_SNAPSHOT = {"unit_material_purchase", "unit_auxiliary_purchase", "unit_total_minutes",
                 "unit_space_units", "unit_mechanical_minutes", "unit_wiring_minutes",
                 "unit_testing_minutes", "source_write_date"}


class SabFreeOfferPosition(models.Model):
    _inherit = "sab.offer.calculation.line"

    sab_free_position = fields.Boolean(string="Freie Position", copy=True)
    sab_free_mode = fields.Selection(
        [("standard", "Normale Kalkulation")] + [(f"H{i}", f"Handelsware {i}") for i in range(1, 7)],
        string="Preisbildung", default="standard", copy=True)
    sab_free_ek = fields.Float(string="Netto-EK je Einheit", digits=(16, 4), copy=True)
    sab_free_minutes = fields.Float(string="Minuten je Einheit", digits=(16, 2), copy=True)
    sab_free_space = fields.Float(string="Platzeinheiten je Einheit", digits=(16, 2), copy=True)

    def _sab_free_snapshot(self, values):
        """Use the same unit inputs for onchanges, stored lines and revisions."""
        def amount(key):
            return values[key] if key in values else self[key] if self else 0.0

        return {
            "unit_material_purchase": amount("sab_free_ek"),
            "unit_auxiliary_purchase": 0.0,
            "unit_total_minutes": amount("sab_free_minutes"),
            "unit_space_units": amount("sab_free_space"),
            "unit_mechanical_minutes": 0.0, "unit_wiring_minutes": 0.0,
            "unit_testing_minutes": 0.0, "source_write_date": False,
        }

    @api.onchange("sab_free_position", "sab_free_ek", "sab_free_minutes", "sab_free_space")
    def _onchange_sab_free_inputs(self):
        for line in self:
            if line.sab_free_position and line._sab_preview_is_editable():
                line.update(line._sab_free_snapshot({}))

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            values = dict(vals)
            if values.get("sab_free_position", self.env.context.get("default_sab_free_position")):
                for key in FREE_INPUTS:
                    values.setdefault(key, self.env.context.get("default_" + key, 0.0))
                values.update(self.browse()._sab_free_snapshot(values))
            prepared.append(values)
        return super().create(prepared)

    def write(self, vals):
        if "sab_free_position" in vals and any(
                bool(vals["sab_free_position"]) != line.sab_free_position for line in self):
            raise ValidationError("Zum Wechsel zwischen freier Position und Artikel bitte eine neue Zeile anlegen.")
        if (FREE_INPUTS | FREE_SNAPSHOT | {"sab_free_mode", "description", "quantity"}).intersection(vals):
            free = self.filtered("sab_free_position")
            if free.filtered("order_id.sab_purchase_ntg_review"):
                raise ValidationError("Die freie Ursprungsposition ist im technischen Nachtrag gesperrt.")
            if free and (FREE_INPUTS | FREE_SNAPSHOT).intersection(vals):
                for line in free:
                    super(SabFreeOfferPosition, line).write({**vals, **line._sab_free_snapshot(vals)})
                self = self - free
                if not self:
                    return True
        return super().write(vals)

    @api.constrains("sab_free_position", "sab_free_mode", "sab_free_ek", "sab_free_minutes",
                    "sab_free_space", "description", "quantity", "line_type", "order_id",
                    "calculation_item_id", "odoo_product_id", "component_snapshot_ids")
    def _check_sab_free_position(self):
        for line in self.filtered("sab_free_position"):
            if (line.line_type != "item" or line.calculation_item_id or line.odoo_product_id
                    or line.component_snapshot_ids):
                raise ValidationError("Eine freie Position darf keinen Artikel und keine Stücklistenteile enthalten.")
            if line.order_id.sab_purchase_ntg_review and not line.sab_purchase_ntg_origin_line_id:
                raise ValidationError("Im technischen Nachtrag bitte die zugeordnete Materialposition kalkulieren.")
            if not (line.description or "").strip() or not line.sab_free_mode:
                raise ValidationError("Bitte Bezeichnung und Preisbildung für die freie Position angeben.")
            if not isfinite(line.quantity) or line.quantity <= 0:
                raise ValidationError("Die Menge der freien Position muss größer als null sein.")
            if any(not isfinite(line[key]) or line[key] < 0 for key in FREE_INPUTS):
                raise ValidationError("EK, Minuten und Platzeinheiten müssen gültige Werte ab 0 sein.")
