"""Count one warehouse bin, preserving both the native stock and SAB-P ledger."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_minimum_stock_transaction_gate import acquire_company_product_gates
from .sab_stock_ledger_gate import acquire_stock_ledger_gates


def _check_role(env):
    if not (env.is_superuser() or env.user.has_group("base.group_system")
            or env.user.has_group("sab_project.group_sab_warehouse")):
        raise AccessError(env._("Nur Lager und Administration dürfen Lagerartikel bearbeiten."))


class WarehouseProduct(models.Model):
    _inherit = "product.template"

    def action_sab_warehouse_movements(self):
        self.ensure_one()
        _check_role(self.env)
        self.check_access("read")
        return {
            "type": "ir.actions.act_window", "name": _("Lagerbewegungen – %s") % self.name,
            "res_model": "sab.stock.movement", "view_mode": "list",
            "views": [(self.env.ref("sab_project.view_sab_warehouse_movements").id, "list")],
            "domain": [("odoo_product_id", "in", self.product_variant_ids.ids)],
            "context": {"create": False}, "target": "current",
        }

    def action_sab_warehouse_count(self):
        self.ensure_one()
        _check_role(self.env)
        self.check_access("read")
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], order="id", limit=1)
        if not warehouse:
            raise ValidationError(_("In dieser Firma fehlt ein Lager."))
        wizard = self.env["sab.warehouse.count"].create({
            "product_id": self.product_variant_id.id, "location_id": warehouse.lot_stock_id.id,
        })
        return {
            "type": "ir.actions.act_window", "name": _("Bestand zählen"),
            "res_model": wizard._name, "res_id": wizard.id, "target": "new",
            "views": [(self.env.ref("sab_project.view_sab_warehouse_count").id, "form")],
            "view_mode": "form",
        }


class WarehouseCount(models.TransientModel):
    _name = "sab.warehouse.count"
    _description = "SAB-P Lagerzählung"

    product_id = fields.Many2one("product.product", required=True, readonly=True, string="Artikel")
    location_id = fields.Many2one("stock.location", required=True, string="Lagerort")
    uom_id = fields.Many2one(related="product_id.uom_id", string="Einheit")
    expected = fields.Float(string="Bisher an diesem Lagerort", readonly=True, digits=(16, 3))
    counted = fields.Float(string="Gezählter Gesamtbestand am Lagerort", required=True, digits=(16, 3))
    note = fields.Char(string="Bemerkung")
    posted = fields.Boolean(readonly=True)

    @api.model
    def _checked_quant(self, product, location):
        _check_role(self.env)
        product.check_access("read")
        location.check_access("read")
        if (not product or not product.active or not product.is_storable or product.tracking != "none"
                or product.sab_is_finished_switchboard or len(product.product_tmpl_id.product_variant_ids) != 1
                or (product.company_id and product.company_id != self.env.company)):
            raise ValidationError(_("Bitte einen lagergeführten Einzelartikel ohne Chargen- oder Seriennummer auswählen."))
        if (not location or not location.active or location.usage != "internal"
                or location.company_id != self.env.company):
            raise ValidationError(_("Bitte einen internen Lagerort der aktuellen Firma auswählen."))
        quants = self.env["stock.quant"].search([
            ("product_id", "=", product.id), ("location_id", "=", location.id),
        ])
        if len(quants) > 1 or quants.lot_id or quants.package_id or quants.owner_id or quants.inventory_quantity_set:
            raise ValidationError(_("Am Lagerort bestehen getrennte Bestände oder eine offene Inventur. Bitte zuerst klären."))
        return quants

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            product = self.env["product.product"].browse(vals.get("product_id")).exists()
            location = self.env["stock.location"].browse(vals.get("location_id")).exists()
            quant = self._checked_quant(product, location)
            previous = quant.quantity or 0.0
            prepared.append(dict(vals, expected=previous, counted=vals.get("counted", previous), posted=False))
        return super().create(prepared)

    @api.onchange("location_id")
    def _onchange_location(self):
        if self.product_id and self.location_id:
            quant = self._checked_quant(self.product_id, self.location_id)
            self.expected = self.counted = quant.quantity or 0.0

    def write(self, vals):
        if set(vals) - {"counted", "note", "location_id"} or any(self.mapped("posted")):
            raise AccessError(_("Eine bestätigte Lagerzählung darf nicht geändert werden."))
        if "location_id" in vals:
            self.ensure_one()
            location = self.env["stock.location"].browse(vals["location_id"]).exists()
            quant = self._checked_quant(self.product_id, location)
            vals = dict(vals, expected=quant.quantity or 0.0)
        return super().write(vals)

    def action_apply(self):
        self.ensure_one()
        _check_role(self.env)
        self.check_access("write")
        with self.env.cr.savepoint():
            self.env.cr.execute("SELECT id FROM sab_warehouse_count WHERE id = %s FOR UPDATE", [self.id])
            self.invalidate_recordset()
            if self.posted:
                raise ValidationError(_("Diese Zählung wurde bereits gebucht."))
            self._apply_count()
            super().write({"posted": True})
        return {"type": "ir.actions.client", "tag": "reload"}

    def _apply_count(self):
        product, location, count = self.product_id, self.location_id, self.counted
        company = self.env.company
        unit = {self.env.ref("uom.product_uom_unit").id: "pcs",
                self.env.ref("uom.product_uom_meter").id: "m",
                self.env.ref("uom.product_uom_kgm").id: "kg"}.get(product.uom_id.id)
        if (not unit or not isfinite(count) or count < 0 or (unit == "pcs" and count != round(count))
                or abs(product.uom_id.round(count) - count) > 1e-8):
            raise ValidationError(_("Bitte eine gültige Menge in Stück, Meter oder Kilogramm eingeben."))
        acquire_company_product_gates(self.env.cr, [(company.id, product.id)])
        acquire_stock_ledger_gates(self.env.cr, [("native", product.id)])
        self.env.cr.execute("SELECT id FROM stock_quant WHERE product_id = %s AND location_id = %s "
                            "ORDER BY id FOR UPDATE", [product.id, location.id])
        self.env["stock.quant"].browse([row[0] for row in self.env.cr.fetchall()]).invalidate_recordset()
        quant = self._checked_quant(product, location)
        if abs(quant.quantity - self.expected) > 1e-8:
            raise ValidationError(_("Der Bestand hat sich seit der Zählung geändert. Bitte neu zählen."))
        if count + 1e-8 < quant.reserved_quantity:
            raise ValidationError(_("Die Zählmenge unterschreitet den in Odoo reservierten Bestand."))
        template = product.product_tmpl_id
        stock_fields = ["sab_stock_on_hand", "sab_stock_reserved", "sab_stock_available", "sab_stock_movement_ids"]
        template.invalidate_recordset(stock_fields)
        # SAB-P records one balance per product, not per warehouse. Reconcile
        # all owned internal bins, but adjust only the bin that was counted.
        owned = self.env["stock.quant"].sudo().with_context(active_test=False).search([
            ("product_id", "=", product.id), ("owner_id", "=", False),
            ("location_id.usage", "=", "internal"), ("quantity", "!=", 0),
        ])
        if (any(q.company_id != company for q in owned)
                or abs(sum(owned.mapped("quantity")) - template.sab_stock_on_hand) > 1e-8
                or any(row.unit != unit for row in template.sab_stock_movement_ids)):
            raise ValidationError(_("Odoo-Bestand, SAB-P-Bewegungen oder Einheiten sind nicht eindeutig. Bitte zuerst abstimmen."))
        delta = count - self.expected
        if template.sab_stock_available + delta < -1e-8:
            raise ValidationError(_("Die Zählung unterschreitet den für Projekte reservierten Bestand."))
        if abs(delta) < 1e-8:
            return
        reference = _("SAB-P Inventur %s") % self.id
        # No client defaults or stock context may inject move destinations.
        context = {"allowed_company_ids": [company.id], "inventory_mode": True, "inventory_name": reference}
        if not quant:
            quant = self.env["stock.quant"].with_context(context).create({
                "product_id": product.id, "location_id": location.id,
            })
        quant = quant.with_context(context)
        quant.inventory_quantity = count
        if quant.action_apply_inventory():
            raise ValidationError(_("Odoo meldet einen Inventurkonflikt. Bitte neu zählen."))
        moves = self.env["stock.move"].search([
            ("company_id", "=", company.id), ("product_id", "=", product.id),
            ("is_inventory", "=", True), ("state", "=", "done"), ("inventory_name", "=", reference),
        ])
        if len(moves) != 1 or abs(quant.quantity - count) > 1e-8:
            raise ValidationError(_("Die Bestandskorrektur konnte nicht eindeutig geprüft werden."))
        values = {"odoo_product_id": product.id, "movement_type": "receipt" if delta > 0 else "issue",
                  "quantity": abs(delta), "unit": unit, "odoo_stock_move_id": moves.id,
                  "note": "%s · %s · %s" % (reference, location.display_name, self.note or ""),
                  "user_id": self.env.uid}
        if delta > 0:
            values["unit_cost"] = product.with_company(company).standard_price
        expected_total = template.sab_stock_on_hand + delta
        self.env["sab.stock.movement"].with_context({}, allowed_company_ids=[company.id]).create(values)
        template.invalidate_recordset(stock_fields)
        if abs(template.sab_stock_on_hand - expected_total) > 1e-8:
            raise ValidationError(_("SAB-P-Buchung und Odoo-Bestand stimmen nicht überein."))
