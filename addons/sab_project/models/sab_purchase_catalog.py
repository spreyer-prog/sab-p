"""Supplier-first order entry with an explicit, optional product master lookup."""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

from .sab_minimum_stock_transaction_gate import acquire_company_product_gates
from .sab_native_stock_extra import _ledger_unit


def _catalog_domain(env, company):
    return [
        ("active", "=", True), ("purchase_ok", "=", True), ("type", "=", "consu"),
        ("is_storable", "=", True), ("sab_is_montage_time", "=", False),
        ("company_id", "in", [False, company.id]),
        ("uom_id", "in", [env.ref("uom.product_uom_" + unit).id for unit in ("unit", "meter", "kgm")]),
    ]


class SupplierArticleSearch(models.Model):
    _inherit = "sab.supplier.product"

    @api.depends_context("sab_order_article_search")
    @api.depends("supplier_article_number", "odoo_product_id.name", "datanorm_type_name")
    def _compute_display_name(self):
        super()._compute_display_name()
        if self.env.context.get("sab_order_article_search"):
            for row in self:
                row.display_name = " · ".join(filter(None, (
                    row.supplier_article_number, row.datanorm_type_name, row.odoo_product_id.name,
                )))

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        if not self.env.context.get("sab_order_article_search") or operator != "ilike":
            return super().name_search(name=name, domain=domain, operator=operator, limit=limit)
        # Keep the exact SAB-P supplier even when looking up a type or product name.
        query = Domain(domain or [])
        if name.strip():
            query &= Domain.OR(Domain(field, "ilike", name.strip()) for field in (
                "supplier_article_number", "datanorm_type_name", "datanorm_number",
                "odoo_product_id.name", "odoo_product_id.default_code",
                "odoo_product_id.sab_manufacturer_article_number",
                "odoo_product_id.sab_datanorm_number", "odoo_product_id.barcode",
            ))
        return [(row.id, row.display_name) for row in self.search(query, limit=limit)]


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    sab_order_vendor_label = fields.Char(string="Bestelllieferant", compute="_compute_order_vendor_label")

    @api.depends("sab_supplier_id.name", "sab_supplier_id.supplier_number", "partner_id.name")
    def _compute_order_vendor_label(self):
        for order in self:
            supplier = order.sab_supplier_id
            order.sab_order_vendor_label = (" · ".join(filter(None, (
                supplier.supplier_number, supplier.name))) if supplier else order.partner_id.name)

    def _sab_check_order_vendor(self):
        for order in self.filtered("sab_vendor_link_error"):
            raise ValidationError(_(
                "Der SAB-P-Lieferant %(supplier)s und der Bestellkontakt %(contact)s passen nicht zusammen. "
                "Bei einem leeren Entwurf bitte „Lieferant ändern“ wählen. "
                "Bei bestehenden Positionen die Verknüpfung im Lieferantenstamm prüfen.",
                supplier=order.sab_order_vendor_label, contact=order.partner_id.display_name,
            ))


class PurchaseCatalog(models.TransientModel):
    _inherit = "sab.native.stock.extra"

    order_vendor_label = fields.Char(related="order_id.sab_order_vendor_label", string="Lieferant")
    catalog_product_id = fields.Many2one(
        "product.product", string="Produktdatenbank", ondelete="restrict",
        domain=lambda self: _catalog_domain(self.env, self.env.company))
    catalog_mode = fields.Selection(
        [("existing", "Bereits zugeordnet"), ("alternative", "Alternativlieferant"),
         ("primary", "Bevorzugter Lieferant"), ("blocked", "Zuordnung prüfen")],
        compute="_compute_catalog_match")
    catalog_article_ids = fields.Many2many("sab.supplier.product", compute="_compute_catalog_match")
    catalog_uom_id = fields.Many2one(related="catalog_product_id.uom_id", string="Einheit")
    new_supplier_number = fields.Char(string="Lieferantenartikelnummer")
    confirm_primary = fields.Boolean(string="Als bevorzugten Lieferanten hinterlegen")
    confirm_alternative = fields.Boolean(string="Als Alternativlieferanten hinzufügen")

    def _catalog_match(self):
        self.ensure_one()
        product, supplier = self.catalog_product_id, self.order_id.sab_supplier_id
        empty = self.env["sab.supplier.product"]
        if not product or not self.order_id:
            return False, empty
        company = self.order_id.company_id
        if not supplier or not supplier.active or not supplier.partner_id.active or supplier.partner_id != self.order_id.partner_id:
            return "blocked", empty
        articles = product.sab_supplier_product_ids.filtered("active")
        matching = self.env["sab.supplier.assignment.wizard"]._candidates(product, company).filtered(
            lambda row: row.supplier_id == supplier)
        if matching:
            return "existing", matching
        if articles.filtered(lambda row: row.supplier_id == supplier):
            # Do not silently duplicate expired records or incompatible units.
            return "blocked", empty
        # Also respect vendor prices maintained directly in Odoo, including
        # template-wide prices. Never turn a second vendor into the preferred one.
        other = articles or self.env["product.supplierinfo"].search_count([
            ("product_tmpl_id", "=", product.product_tmpl_id.id),
            ("product_id", "in", [False, product.id]),
            ("company_id", "in", [False, company.id]),
            ("partner_id", "!=", supplier.partner_id.id),
        ], limit=1)
        return ("alternative" if other else "primary"), empty

    @api.depends("catalog_product_id", "order_id.sab_supplier_id", "order_id.partner_id")
    def _compute_catalog_match(self):
        for wizard in self:
            wizard.catalog_mode, wizard.catalog_article_ids = wizard._catalog_match()

    @api.onchange("catalog_product_id")
    def _onchange_catalog_product_id(self):
        self.new_supplier_number = False
        self.confirm_primary = self.confirm_alternative = False
        matches = self.catalog_article_ids
        self.article_id = matches if len(matches) == 1 else False
        self.price_unit = self.article_id.net_purchase_price or 0.0
        if self.catalog_product_id and self.order_id and not self.available_package_ids:
            self.usage = "stock"

    def _resolve_catalog_article(self, order):
        """Called inside the same savepoint as the line, after the draft lock."""
        self.ensure_one()
        product = self.catalog_product_id
        product.check_access("read")
        company = order.company_id
        if not order.sab_is_suite_order or not product.filtered_domain(_catalog_domain(self.env, company)):
            raise ValidationError(_("Bitte einen aktiven, bestellbaren Lagerartikel der aktuellen Firma auswählen."))
        acquire_company_product_gates(self.env.cr, [(company.id, product.id)])
        mode, matches = self._catalog_match()
        if mode == "existing":
            if self.article_id not in matches or self.confirm_primary or self.confirm_alternative:
                raise ValidationError(_("Bitte den passenden vorhandenen Lieferantenartikel auswählen."))
            return
        if mode == "blocked" or self.article_id:
            raise ValidationError(_("Bitte Lieferant, Kontakt und Gültigkeit der bestehenden Zuordnung prüfen."))
        if (self.confirm_primary, self.confirm_alternative) != (mode == "primary", mode == "alternative"):
            raise ValidationError(_("Bitte die angezeigte Lieferantenzuordnung ausdrücklich bestätigen."))
        number = (self.new_supplier_number or "").strip()
        if not number or number.splitlines() != [number]:
            raise ValidationError(_("Bitte die Artikelnummer dieses Lieferanten eingeben."))
        supplier = order.sab_supplier_id
        if self.env["sab.supplier.product"].with_context(active_test=False).search_count([
                ("supplier_id", "=", supplier.id), ("supplier_article_number", "=", number),
                ("odoo_product_id", "!=", product.id)], limit=1):
            raise ValidationError(_("Diese Lieferantenartikelnummer gehört bereits zu einem anderen Produkt."))
        # Reuse the guarded assignment path. No master data is written during lookup.
        line = self.env["sab.supplier.assignment.wizard.line"].with_context(
            {}, allowed_company_ids=[company.id]).new({
                "odoo_product_id": product.id, "supplier_id": supplier.id,
                "supplier_article_number": number, "purchase_price": self.price_unit,
                "unit": _ledger_unit(self.env, product.uom_id),
            })
        values = line._prepare_assignment(company)
        values["preferred"] = mode == "primary"
        article = line._create_assignment(company, values)
        self.write({"article_id": article.id, "price_unit": self.price_unit})
