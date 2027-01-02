"""Warehouse article details, purchase prices and stock counts."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_minimum_stock_transaction_gate import acquire_company_product_gates
from .sab_stock_ledger_gate import acquire_stock_ledger_gates
from .sab_supplier_product import net_purchase_amount


def _check_role(env):
    if not (env.is_superuser() or env.user.has_group("base.group_system")
            or env.user.has_group("sab_project.group_sab_warehouse")):
        raise AccessError(env._("Nur Lager und Administration dürfen Lagerartikel bearbeiten."))


class WarehouseProduct(models.Model):
    _inherit = "product.template"

    def action_sab_warehouse_price(self):
        self.ensure_one()
        return self.env["sab.warehouse.price"]._open(self, self.env["sab.supplier.product"])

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


class WarehouseSupplierArticle(models.Model):
    _inherit = "sab.supplier.product"

    def action_sab_warehouse_price(self):
        self.ensure_one()
        _check_role(self.env)
        self.check_access("read")
        return self.env["sab.warehouse.price"]._open(self.odoo_product_id.product_tmpl_id, self)


class WarehousePrice(models.TransientModel):
    _name = "sab.warehouse.price"
    _description = "SAB-P Einkaufspreis im Lager"

    template_id = fields.Many2one("product.template", string="Artikel", readonly=True, required=True, ondelete="cascade")
    article_id = fields.Many2one("sab.supplier.product", string="Lieferantenartikel", readonly=True, ondelete="cascade")
    supplier_id = fields.Many2one(related="article_id.supplier_id", string="Lieferant")
    price_mode = fields.Selection(related="template_id.sab_price_mode")
    list_price = fields.Float(string="Listenpreis", digits=(16, 4))
    purchase_price = fields.Float(string="EK vor Rabatt", digits=(16, 4))
    discount_percent = fields.Float(string="Rabatt (%)", digits=(16, 3))
    net_price = fields.Float(string="Netto-EK nach Rabatt", digits=(16, 4), compute="_compute_net_price")
    fixed_price = fields.Float(string="Fixpreis EK", digits=(16, 4))
    confirm_fixed = fields.Boolean(string="Fixpreis als Preisquelle verwenden")
    original_terms = fields.Json(string="Preisstand beim Öffnen", readonly=True)

    @api.depends("purchase_price", "discount_percent")
    def _compute_net_price(self):
        for wizard in self:
            wizard.net_price = net_purchase_amount(wizard.purchase_price, wizard.discount_percent)

    @api.model
    def _price_terms(self, template, article):
        # Compare only the source and prices affected by this dialog. A stock
        # count or a change to an unrelated supplier must not block editing.
        terms = [self.env.company.id, template.id, template.sab_price_mode]
        if article:
            return terms + [article.id, article.supplier_id.id, article.unit, article.list_price,
                            article.purchase_price, article.discount_percent]
        return terms + [template.sab_fixed_purchase_price]

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_("Bitte die Preisbearbeitung über den Lagerartikel öffnen."))

    @api.model
    def _open(self, template, article):
        self._check_target(template, article)
        editor = self.with_context({}, allowed_company_ids=[self.env.company.id])
        wizard = super(WarehousePrice, editor).create({
            "template_id": template.id, "article_id": article.id,
            "original_terms": self._price_terms(template, article),
            "fixed_price": template.sab_fixed_purchase_price,
            "list_price": article.list_price, "purchase_price": article.purchase_price,
            "discount_percent": article.discount_percent,
        })
        return {
            "type": "ir.actions.act_window", "name": _("Einkaufspreis bearbeiten"),
            "res_model": self._name, "res_id": wizard.id, "target": "new",
            "views": [(self.env.ref("sab_project.view_sab_warehouse_price").id, "form")],
            "view_mode": "form",
        }

    @api.model
    def _check_target(self, template, article):
        _check_role(self.env)
        template.check_access("read")
        if (not template or not template.active or template.type != "consu"
                or template.sab_is_finished_switchboard or template.sab_is_montage_time
                or template.company_id and template.company_id != self.env.company
                or len(template.product_variant_ids) != 1 or template.sab_price_mode == "assembly"):
            raise ValidationError(_("Bitte einen aktiven Einzelartikel der aktuellen Firma auswählen."))
        if article:
            article.check_access("write")
            partner = article.supplier_id.partner_id
            if (not article.active or article.odoo_product_id != template.product_variant_id
                    or not article.supplier_id.active or not partner.active
                    or partner.company_id and partner.company_id != self.env.company):
                raise ValidationError(_("Lieferant und Artikel müssen zur Auswahl und zur aktuellen Firma gehören."))
        elif template.sab_price_mode != "fixed" and template.sab_supplier_product_ids:
            raise ValidationError(_("Bitte den Preis direkt beim zugehörigen Lieferanten bearbeiten."))

    def write(self, vals):
        _check_role(self.env)
        if set(vals) - {"fixed_price", "confirm_fixed", "purchase_price", "list_price", "discount_percent"}:
            raise AccessError(_("Nur die angezeigten Preise und der Rabatt dürfen geändert werden."))
        return super().write(vals)

    def action_apply(self):
        self.ensure_one()
        self.check_access("write")
        template, article = self.template_id, self.article_id
        self._check_target(template, article)
        if self.original_terms != self._price_terms(template, article):
            raise ValidationError(_("Der Preis oder die Preisquelle hat sich seit dem Öffnen geändert. "
                                    "Bitte den Dialog schließen und die aktuellen Preise erneut öffnen."))
        context = {"allowed_company_ids": [self.env.company.id]}
        if article:
            values = {"list_price": self.list_price, "purchase_price": self.purchase_price,
                      "discount_percent": self.discount_percent}
            if any(not isfinite(v) or v < 0 for v in values.values()) or self.discount_percent > 100:
                raise ValidationError(_("Preise dürfen nicht negativ sein. Der Rabatt muss zwischen 0 und 100 % liegen."))
            article.with_context(context).write(values)
        else:
            if not isfinite(self.fixed_price) or self.fixed_price < 0:
                raise ValidationError(_("Bitte einen gültigen, nicht negativen Einkaufspreis eingeben."))
            values = {"sab_fixed_purchase_price": self.fixed_price}
            if template.sab_price_mode != "fixed":
                if not self.confirm_fixed:
                    raise ValidationError(_("Die Umstellung auf Fixpreis bitte ausdrücklich bestätigen."))
                values["sab_price_mode"] = "fixed"
            # Warehouse users have no general product write permission.
            template.with_context(context).sudo().write(values)
        return {"type": "ir.actions.client", "tag": "reload"}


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
