"""Explicit material usage for additional native SAB-P purchase draft lines."""
from contextvars import ContextVar
from datetime import timedelta
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_bom_material_control import _purchaser, _service
from .sab_free_stock_aggregation import (
    consolidate_new_free_stock_line, free_stock_draft_move_allowed,
)
from .sab_minimum_stock_transaction_gate import acquire_company_product_gates
from .sab_receipt_cost import check_receipt_company_currency


def _ledger_unit(env, uom):
    for unit, xmlid in (("pcs", "uom.product_uom_unit"),
                        ("m", "uom.product_uom_meter"),
                        ("kg", "uom.product_uom_kgm")):
        if uom == env.ref(xmlid):
            return unit
    raise ValidationError(_("Lagerzusatz: Nur eindeutige Lagereinheiten Stück, Meter und kg sind unterstützt."))


def _exact_quantity(quantity):
    if not isfinite(quantity) or quantity <= 0 or abs(quantity - round(quantity, 3)) > 1e-8:
        raise ValidationError(_("Lagerzusatz: Die positive Menge muss mit drei Nachkommastellen darstellbar sein."))
    return round(quantity, 3)


def _check_stock_source(order, article, product):
    warehouse = order.picking_type_id.warehouse_id
    if (not order.sab_is_suite_order or not warehouse
            or order.picking_type_id.code != "incoming" or order.dest_address_id
            or order.picking_type_id.default_location_dest_id != warehouse.lot_stock_id
            or warehouse.company_id != order.company_id
            or order.currency_id != order.company_id.currency_id):
        raise ValidationError(_("Lagerzusatz erfordert einen direkten Lieferanteneingang ins eigene Lager in Firmenwährung."))
    number = _check_extra_article(order.env, order.company_id, article, product)
    if article.supplier_id != order.sab_supplier_id or article.supplier_id.partner_id != order.partner_id:
        raise ValidationError(_("Lagerzusatz: Artikel, Lieferant und gültige Lieferantenartikelnummer müssen übereinstimmen."))
    return number


def _check_extra_article(env, company, article, product):
    """Same supplier/product validity rules for pre-order project demand."""
    today = fields.Date.today()
    supplier = article.supplier_id if article else False
    partner = supplier.partner_id if supplier else False
    if not supplier or not supplier.active or not partner or not partner.active:
        raise ValidationError(_("Lagerzusatz: Lieferant oder Lieferantenkontakt ist inaktiv oder fehlt."))
    if partner.company_id and partner.company_id != company:
        raise ValidationError(_("Lagerzusatz: Lieferantenkontakt gehört zu einem anderen Unternehmen."))
    number = article.supplier_article_number or ""
    if (not product or not product.active or not product.purchase_ok or not product.is_storable
            or (product.company_id and product.company_id != company)
            or not article.active or article.odoo_product_id != product
            or (article.valid_from and article.valid_from > today)
            or (article.valid_until and article.valid_until < today)
            or not number.strip() or number.splitlines() != [number]):
        raise ValidationError(_("Lagerzusatz: Artikel, Lieferant und gültige Lieferantenartikelnummer müssen übereinstimmen."))
    _ledger_unit(env, product.uom_id)
    if article._sab_odoo_uom() != product.uom_id:
        raise ValidationError(_("Lagerzusatz: Lieferanten- und Lagereinheit stimmen nicht überein."))
    return number.strip()


def _stock_supplier_line_description(product, partner, user_lang, number):
    description = product.with_context(lang=partner.lang or user_lang,
                                       partner_id=False, seller_id=False, display_default_code=True).display_name
    if any(part.strip().startswith("Lieferanten-Art.-Nr.:") for part in description.splitlines()):
        raise ValidationError(_("Der Artikeltext enthält bereits eine Lieferantenartikelnummer."))
    return description + "\nLieferanten-Art.-Nr.: " + number


def _free_stock_net_cost(line):
    price, discount = line.price_unit, line.discount
    if not isfinite(price) or price < 0:
        raise ValidationError(_("Ungültiger Einkaufspreis für Lagerzusatz."))
    if not isfinite(discount) or discount > 100:
        raise ValidationError(_("Ungültiger Rabatt für Lagerzusatz."))
    cost = price * (1 - discount / 100.0)
    if not isfinite(cost) or cost < 0:
        raise ValidationError(_("Ungültiger Netto-EK für Lagerzusatz."))
    return cost


def _stock_extra_price_values(env, vals):
    if "article_id" not in vals or "price_unit" in vals:
        return vals
    article = env["sab.supplier.product"].browse(vals["article_id"]) if vals["article_id"] else False
    return dict(vals, price_unit=(article.net_purchase_price or 0.0) if article else 0.0)


def _stock_extra_write_values(env, vals):
    vals = _stock_extra_price_values(env, vals)
    if {"article_id", "catalog_product_id", "price_unit"}.intersection(vals) and "zero_price_confirmed" not in vals:
        return dict(vals, zero_price_confirmed=False)
    return vals


def _check_extra_unit_price(price, zero_confirmed):
    if not isfinite(price) or price < 0:
        raise ValidationError(_("Ungültiger Einkaufspreis für Zusatzmaterial."))
    if price == 0 and not zero_confirmed:
        raise ValidationError(_("Netto-EK fehlt oder ist 0. Bitte Preis eingeben oder den tatsächlichen Nullpreis ausdrücklich bestätigen."))


def _material_usage_scope(order):
    """Only actual SAB-P material sourcing; leave unrelated native orders alone."""
    return bool(order.sab_is_suite_order and (
        order.sab_supplier_id or order.sab_project_ids or order.sab_procurement_bom_ids
        or any(line.sab_purchase_requirement_id or line.sab_free_stock_article_id
               for line in order.order_line)))


def _material_usage_state(line):
    if line.display_type or not line.product_id or not _material_usage_scope(line.order_id):
        return False
    if line.sab_purchase_requirement_id and line.sab_free_stock_article_id:
        return 'unclassified'
    if line.sab_purchase_requirement_id:
        return 'project'
    if line.sab_free_stock_article_id:
        return 'stock'
    return 'unclassified'


def _check_material_usage(order):
    if order.state not in ('draft', 'sent', 'to approve') or not _material_usage_scope(order):
        return
    missing = [line.product_id.display_name for line in order.order_line
               if _material_usage_state(line) == 'unclassified']
    if missing:
        raise ValidationError(_(
            "Materialverwendung ungeklärt: %s. Bitte zusätzliche Artikel über "
            "die Materialanforderung oder den Dialog 'Artikel ergänzen' zuordnen. "
            "Ungeklärte Entwurfszeilen gegebenenfalls löschen und korrekt neu anlegen."
        ) % ', '.join(missing))


def _consolidate_added_free_stock_line(line, *, same_timestamp=False):
    """Use native mixed grouping for an explicitly matching delivery time."""
    order, env = line.order_id, line.env
    if same_timestamp and len(order.order_line) > 1:
        rows = line._sab_allocation_rows()
        if len(rows) != 1 or not rows.stock_article_id:
            raise ValidationError(_('Lagerzusatz benötigt genau eine persistierte Lagerzuordnung.'))
        if order._sab_consolidate_material_lines(only_line_id=line.id):
            rows.invalidate_recordset(['purchase_line_id'])
            survivor = rows.purchase_line_id.with_env(env)
            survivor.check_access('read')
            if survivor.order_id != order or not survivor.sab_material_allocation_grouped:
                raise ValidationError(_('Die gemeinsame Bestellposition ist nicht eindeutig nachgewiesen.'))
            survivor._sab_check_persisted_material_allocations()
            return survivor
    return consolidate_new_free_stock_line(line, same_timestamp=same_timestamp)


def _check_extra_order_material_identity(order, result=None):
    """Keep every existing source intact, including rows a merge may absorb."""
    order.invalidate_recordset(['order_line'])
    lines = order.order_line
    lines._sab_check_current_material_identity()
    lines._sab_check_bound_material_line()
    if result is not None and (result not in lines or not result.sab_material_allocation_tracked):
        raise ValidationError(_('Zusatzmaterial benötigt eine persistierte Materialzuordnung in dieser Bestellung.'))


def _check_extra_usage(usage, package, cabinet):
    if usage == 'stock':
        if package or cabinet:
            raise ValidationError(_('Freier Lagerbestand darf keine Projektzuordnung besitzen.'))
    elif usage in ('project_internal', 'project_ntg'):
        if not package or not cabinet:
            raise ValidationError(_('Bitte Beschaffungspaket und Verteiler ausdrücklich auswählen.'))
    else:
        raise ValidationError(_('Bitte die Materialverwendung ausdrücklich auswählen.'))


def _check_project_extra_target(order, package, cabinet, *, require_membership=True):
    if ((require_membership and (package not in order.sab_procurement_bom_ids
                                  or package.project_id not in order.sab_project_ids))
            or not package.sab_cabinet_first or package.bom_scope != 'procurement'
            or package.state != 'released' or package.purchase_release_state != 'released'
            or cabinet not in package.source_cabinet_bom_ids
            or cabinet.sab_handover_package_id != package
            or cabinet.state != 'released'):
        raise ValidationError(_('Zusatzmaterial erfordert ein freigegebenes Beschaffungspaket und einen zugehörigen Verteiler dieser Bestellung.'))
    if package._sab_purchase_workflow_order().company_id != order.company_id:
        raise ValidationError(_('Das Beschaffungspaket gehört zu einer anderen Firma.'))


def _check_project_extra_shortage(requirement, quantity):
    if abs(requirement.shortage_quantity - quantity) > 1e-8:
        raise ValidationError(_('Für das Zusatzmaterial ist bereits Lagerbestand verfügbar. Bitte den Bedarf über die Gesamtstückliste erfassen, statt die Menge zusätzlich zu bestellen.'))


_NTG_METADATA_WRITE = ContextVar('sab_purchase_ntg_metadata_write', default=False)
_NTG_METADATA_FIELDS = {'sab_purchase_ntg_review', 'sab_purchase_ntg_open_review_id',
                        'sab_purchase_ntg_review_ids', 'sab_purchase_ntg_source_ids'}


def _check_purchase_ntg_origin(source, cabinet, purchase):
    if (not source or source.state not in ('sale', 'done')
            or source.sab_offer_release_state != 'released'
            or not source.sab_project_id or source.company_id != purchase.company_id
            or cabinet.order_id != source or cabinet.project_id != source.sab_project_id
            or not cabinet.cabinet_line_id or cabinet.cabinet_line_id.order_id != source
            or cabinet.cabinet_line_id.line_type != 'cabinet'):
        raise ValidationError(_('Der Nachtrag benötigt den eindeutig beauftragten Ursprung und seinen Verteiler.'))


def _check_purchase_ntg_review(source, revision):
    if (revision.sab_revision_of_id != source or revision.state != 'draft'
            or revision.sab_purchase_ntg_approved_at
            or revision.sab_offer_release_state != 'draft'
            or revision.sab_project_id != source.sab_project_id
            or revision.company_id != source.company_id
            or revision.partner_id != source.partner_id
            or revision.currency_id != source.currency_id
            or revision.sab_bom_ids or revision.invoice_ids):
        raise ValidationError(_('Die Nachtragsrevision ist nicht eindeutig ein interner Entwurf des beauftragten Angebots.'))


def _check_purchase_ntg_review_write(review, vals):
    if not review.sab_purchase_ntg_review:
        return
    if vals.get('state', review.state) not in ('draft', 'cancel') or vals.get('sab_offer_release_state', review.sab_offer_release_state) != 'draft':
        raise ValidationError(_('Nachtragsentwurf: Erst Nachtragskalkulation und verbindliche Abrechnungsgrundlage prüfen.'))
    if review.state == 'cancel' and vals.get('state', 'cancel') != 'cancel':
        raise ValidationError(_('Stornierte Nachtragsentwürfe dürfen nicht ungeprüft wieder geöffnet werden.'))
    for key in ('sab_revision_of_id', 'sab_project_id', 'company_id', 'partner_id', 'currency_id', 'pricelist_id'):
        if key in vals and (vals[key] or False) != (getattr(review, key).id or False):
            raise ValidationError(_('Die Herkunft eines technischen Nachtragsentwurfs ist festgeschrieben.'))


class SaleOrderPurchaseNtgReview(models.Model):
    _inherit = 'sale.order'

    sab_purchase_ntg_review = fields.Boolean(string='Technischer Nachtragsentwurf – Kalkulation offen',
        readonly=True, copy=False, index=True)
    sab_purchase_ntg_open_review_id = fields.Many2one('sale.order',
        string='Letzter technischer Nachtragsentwurf', readonly=True, copy=False, ondelete='restrict')
    sab_purchase_ntg_review_ids = fields.One2many('sale.order', 'sab_revision_of_id',
        string='Technische Nachtragsentwürfe', domain=[('sab_purchase_ntg_review', '=', True)],
        readonly=True, copy=False)
    sab_purchase_ntg_source_ids = fields.One2many('sab.project.bom.line', 'sab_purchase_ntg_revision_id',
        string='Zusatzmaterial zur Nachtragskalkulation', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if (any(any(vals.get(key) for key in _NTG_METADATA_FIELDS) for vals in vals_list)
                or any(self.env.context.get('default_' + key) for key in _NTG_METADATA_FIELDS)):
            raise AccessError(_('Technische Nachtragsverweise werden ausschließlich durch den Einkaufsworkflow erzeugt.'))
        return super().create(vals_list)

    def write(self, vals):
        if _NTG_METADATA_FIELDS.intersection(vals) and not _NTG_METADATA_WRITE.get():
            raise AccessError(_('Die technischen Nachtragsverweise sind festgeschrieben.'))
        for review in self:
            _check_purchase_ntg_review_write(review, vals)
        return super().write(vals)

    def _sab_write_purchase_ntg_metadata(self, vals):
        self.ensure_one()
        if not self.env.is_superuser() or set(vals) - {'sab_purchase_ntg_review', 'sab_purchase_ntg_open_review_id'}:
            raise AccessError(_('Unzulässige Nachtragsmetadaten.'))
        token = _NTG_METADATA_WRITE.set(True)
        try:
            return self.write(vals)
        finally:
            _NTG_METADATA_WRITE.reset(token)

    def _sab_require_purchase_ntg_review_complete(self):
        if self.filtered('sab_purchase_ntg_review'):
            raise ValidationError(_('Technischer Nachtragsentwurf. Zum Versand im Angebot „Angebot versenden“ wählen. Der Hauptauftrag besteht bereits.'))

    def action_sab_release_offer(self):
        self._sab_require_purchase_ntg_review_complete()
        return super().action_sab_release_offer()

    def _sab_check_offer_released(self):
        self._sab_require_purchase_ntg_review_complete()
        return super()._sab_check_offer_released()

    def _sab_check_offer_output_release(self):
        if self.filtered('sab_purchase_ntg_review'):
            raise ValidationError(_('Technischer Nachtragsentwurf. Für das vollständige Nachtragsangebot '
                                    'bitte den Beleg öffnen und „SAB-P Angebot drucken“ wählen.'))
        return super()._sab_check_offer_output_release()

    def action_quotation_send(self, *args, **kwargs):
        # Older clients may still expose the standard Send button on an approved revision.
        # Open the guarded preview only. Never invoke the native sale composer for an NTG.
        if len(self) == 1 and self.sab_purchase_ntg_review and self.sab_purchase_ntg_approved_at:
            if self.sab_ntg_offer_mail_status in ('sent', 'external'):
                return self.action_sab_resend_ntg_offer()
            return self.action_sab_send_ntg_offer()
        self._sab_require_purchase_ntg_review_complete()
        return super().action_quotation_send(*args, **kwargs)

    def _create_invoices(self, *args, **kwargs):
        self._sab_require_purchase_ntg_review_complete()
        return super()._create_invoices(*args, **kwargs)

    def copy_data(self, default=None):
        self._sab_require_purchase_ntg_review_complete()
        return super().copy_data(default)

    def unlink(self):
        if self.filtered('sab_purchase_ntg_review'):
            raise ValidationError(_('Technische Nachtragsentwürfe bleiben nachvollziehbar. Bitte stornieren statt löschen.'))
        return super().unlink()

    def action_sab_open_purchase_ntg_reviews(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Technische Überarbeitung / Nachtragsangebot vorhanden'),
                'res_model': 'sale.order', 'view_mode': 'list,form', 'target': 'current',
                'domain': [('id', 'in', self.sab_purchase_ntg_review_ids.ids)],
                'context': {'create': False}}


class PurchaseOrderSabFreeStock(models.Model):
    _inherit = "purchase.order"

    def _sab_check_nonempty_purchase(self):
        result = super()._sab_check_nonempty_purchase()
        for order in self:
            _check_material_usage(order)
        return result

    def action_sab_add_free_stock(self):
        self.ensure_one()
        self.check_access("write")
        self._sab_check_purchase_action_user()
        if not self.sab_is_suite_order or self.state != "draft":
            raise ValidationError(_("Lagerartikel können nur einem unversendeten SAB-P-Bestellentwurf hinzugefügt werden."))
        self._sab_check_order_vendor()
        wizard = self.env["sab.native.stock.extra"].create({"order_id": self.id, "price_unit": 0.0, "usage": "stock"})
        return {"type": "ir.actions.act_window", "name": _("Lagerartikel ergänzen"),
                "res_model": wizard._name, "res_id": wizard.id, "view_mode": "form", "target": "new",
                "views": [(False, "form")]}

    def action_sab_add_material(self):
        self.ensure_one()
        self.check_access("write")
        self._sab_check_purchase_action_user()
        if not self.sab_is_suite_order or self.state != "draft":
            raise ValidationError(_("Zusatzartikel können nur einem unversendeten SAB-P-Bestellentwurf hinzugefügt werden."))
        self._sab_check_order_vendor()
        wizard = self.env["sab.native.stock.extra"].create({"order_id": self.id, "price_unit": 0.0, "usage": False})
        return {"type": "ir.actions.act_window", "name": _("Artikel ergänzen"),
                "res_model": wizard._name, "res_id": wizard.id, "view_mode": "form", "target": "new",
                "views": [(False, "form")]}

    def action_add_from_catalog(self):
        self.ensure_one()
        if self.sab_is_suite_order:
            return self.action_sab_add_material()
        return super().action_add_from_catalog()

    def _update_order_line_info(self, product_id, quantity, *, section_id=False,
                                child_field='order_line', **kwargs):
        self.ensure_one()
        if self.sab_is_suite_order:
            self.check_access('write')
            raise ValidationError(_('SAB-P-Materialverwendung muss ausdrücklich zugeordnet werden. '
                                    'Bitte Artikel ergänzen oder die Gesamtstückliste verwenden.'))
        return super()._update_order_line_info(product_id, quantity, section_id=section_id,
                                               child_field=child_field, **kwargs)

    def _sab_check_bound_purchase_sources(self):
        result = super()._sab_check_bound_purchase_sources()
        for order in self.filtered(lambda row: row.sab_is_suite_order and row.state in ("draft", "sent", "to approve")):
            for line in order.order_line.filtered("sab_free_stock_article_id"):
                line._sab_check_free_stock_line()
        return result


class PurchaseOrderLineSabFreeStock(models.Model):
    _inherit = "purchase.order.line"

    sab_free_stock_article_id = fields.Many2one("sab.supplier.product", string="Lagerartikel (Lieferantenartikel)",
                                               copy=False, ondelete="restrict", readonly=True)

    sab_extra_material_usage = fields.Selection(related="sab_purchase_requirement_id.bom_line_id.sab_extra_material_usage",
        string="Zusatzmaterial", readonly=True)
    sab_purchase_ntg_revision_id = fields.Many2one(related="sab_purchase_requirement_id.bom_line_id.sab_purchase_ntg_revision_id",
        string="NTG-Entwurf (Kalkulation offen)", readonly=True)

    sab_material_usage_state = fields.Selection(
        [('project', 'Projektmaterial'), ('stock', 'Freier Lagerbestand'),
         ('unclassified', 'Ungeklärt')],
        string="Materialverwendung", compute="_compute_sab_material_usage_state", readonly=True)

    def action_sab_add_material_from_list(self):
        order = self.env['purchase.order'].browse(self.env.context.get('order_id'))
        order.ensure_one()
        if self and self.order_id != order:
            raise ValidationError(_('Die Bestellpositionen gehören nicht zu diesem Bestellentwurf.'))
        return order.action_sab_add_material()

    @api.depends("order_id.sab_is_suite_order", "order_id.sab_supplier_id",
                 "order_id.sab_project_ids", "order_id.sab_procurement_bom_ids",
                 "order_id.order_line.sab_purchase_requirement_id",
                 "order_id.order_line.sab_free_stock_article_id",
                 "display_type", "product_id", "sab_purchase_requirement_id", "sab_free_stock_article_id")
    def _compute_sab_material_usage_state(self):
        for line in self:
            line.sab_material_usage_state = _material_usage_state(line)

    @api.constrains("sab_free_stock_article_id", "sab_purchase_requirement_id", "product_id", "product_uom_id", "display_type", "order_id")
    def _sab_check_free_stock_line(self):
        for line in self.filtered("sab_free_stock_article_id"):
            if line.display_type or line.sab_purchase_requirement_id:
                raise ValidationError(_("Ein Lagerartikel darf keine Projektmaterialzuordnung besitzen."))
            _check_stock_source(line.order_id, line.sab_free_stock_article_id, line.product_id)
            if line.product_uom_id != line.product_id.uom_id:
                raise ValidationError(_("Lagerzusatz muss in der eindeutigen Lagereinheit bestellt werden."))
            _exact_quantity(line.product_qty)
            _free_stock_net_cost(line)
            prefix = "Lieferanten-Art.-Nr.:"
            codes = [part.strip()[len(prefix):].strip() for part in (line.name or "").splitlines()
                     if part.strip().startswith(prefix)]
            if codes != [line.sab_free_stock_article_id.supplier_article_number.strip()]:
                raise ValidationError(_("Die Lieferantenartikelnummer des Lagerzusatzes stimmt nicht mit dem Bestelltext überein."))

    @api.constrains("price_unit", "discount")
    def _sab_check_free_stock_terms(self):
        for line in self.filtered(lambda row: row.sab_free_stock_article_id
                                  and row.order_id.state in ("draft", "sent", "to approve")):
            _free_stock_net_cost(line)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines.filtered("sab_free_stock_article_id"):
            line.order_id._sab_check_purchase_action_user()
            if line.order_id.state != "draft":
                raise ValidationError(_("Lagerzusatz nur in unversendeten Entwürfen."))
            line._sab_check_free_stock_line()
        return lines

    def write(self, vals):
        if "sab_free_stock_article_id" in vals:
            raise ValidationError(_("Die Materialverwendung ist festgeschrieben. Entwurfsposition ggf. löschen und neu anlegen."))
        protected = {"order_id", "product_id", "product_uom_id", "sab_purchase_requirement_id", "display_type"}
        for line in self.filtered("sab_free_stock_article_id"):
            for name in protected.intersection(vals):
                current = getattr(line, name)
                if (getattr(current, "id", current) or False) != (vals[name] or False):
                    if name == "order_id" and free_stock_draft_move_allowed(line, vals):
                        continue
                    raise ValidationError(_("Die Artikelidentität eines Lagerzusatzes darf nicht geändert werden."))
        return super().write(vals)


class SabProjectBomNativeExtra(models.Model):
    _inherit = "sab.project.bom"

    def action_open_extra_line_wizard(self):
        self.ensure_one()
        if not self.sab_cabinet_first:
            return super().action_open_extra_line_wizard()
        _purchaser(self.env)
        self.check_access("write")
        if (self.bom_scope != "procurement" or self.state != "released"
                or self.purchase_release_state != "released"
                or self._sab_purchase_workflow_order().company_id != self.env.company):
            raise ValidationError(_("Zusatzmaterial benötigt ein freigegebenes Beschaffungspaket der aktiven Firma."))
        wizard = self.env["sab.native.stock.extra"].create({
            "source_package_id": self.id, "package_id": self.id, "price_unit": 0.0,
        })
        return {"type": "ir.actions.act_window", "name": _("Zusätzlichen Projektbedarf erfassen"),
                "res_model": wizard._name, "res_id": wizard.id, "view_mode": "form", "target": "new",
                "views": [(False, "form")]}


def _extra_delivery_at(article, requested_delivery_at):
    return requested_delivery_at or fields.Datetime.now() + timedelta(
        days=max(article.delivery_time_days or 0, 0))


class SabNativeStockExtra(models.TransientModel):
    _name = "sab.native.stock.extra"
    _description = "SAB-P Lagerartikel zu Bestellentwurf ergänzen"

    order_id = fields.Many2one("purchase.order", readonly=True, ondelete="cascade")
    source_package_id = fields.Many2one("sab.project.bom", string="Ausgangs-Beschaffungspaket",
                                       readonly=True, ondelete="cascade", copy=False)
    # Freeze the selection while this dialog is open in another tab.
    supplier_id = fields.Many2one(related="order_id.sab_supplier_id", store=True, depends=["order_id"])
    article_id = fields.Many2one("sab.supplier.product", string="Lieferantenartikel")
    product_id = fields.Many2one(related="article_id.odoo_product_id", readonly=True)
    uom_id = fields.Many2one(related="product_id.uom_id", readonly=True)
    usage = fields.Selection([('stock', 'Freier Lagerbestand'),
        ('project_internal', 'Projektposition – interne Mehrkosten'),
        ('project_ntg', 'Projektposition – kundenabrechenbarer Nachtrag')],
        string="Materialverwendung")
    package_usage = fields.Selection([("project_internal", "Projektposition – interne Mehrkosten"),
        ("project_ntg", "Projektposition – kundenabrechenbarer Nachtrag")],
        string="Verwendung des Zusatzbedarfs")
    available_package_ids = fields.Many2many("sab.project.bom", compute="_compute_available_packages")
    package_id = fields.Many2one("sab.project.bom", string="Beschaffungspaket", ondelete="cascade")
    project_id = fields.Many2one(related="package_id.project_id", readonly=True)
    available_cabinet_ids = fields.Many2many(related="package_id.source_cabinet_bom_ids", readonly=True)
    cabinet_id = fields.Many2one("sab.project.bom", string="Verteiler / Schaltschrank", ondelete="cascade")
    reason = fields.Char(string="Begründung")
    quantity = fields.Float(string="Zusätzliche Bestellmenge", required=True, default=1, digits=(16, 3))
    price_unit = fields.Float(string="Netto-EK je Einheit", required=True, default=0.0, digits=(16, 4))
    zero_price_confirmed = fields.Boolean(string="Tatsächlichen Nullpreis bestätigen", copy=False,
        help="Nur bei bewusst kostenfreier Lieferung setzen, nicht bei unbekanntem Einkaufspreis.")
    requested_delivery_at = fields.Datetime(string="Gewünschter Liefertermin", copy=False,
        help="Leer lassen: Lieferzeit des Lieferantenartikels verwenden. Ein ausdrücklich gewählter Termin wird exakt übernommen.")
    result_line_id = fields.Many2one("purchase.order.line", readonly=True, copy=False, ondelete="set null")
    result_requirement_id = fields.Many2one("sab.purchase.requirement", readonly=True, copy=False,
                                            ondelete="set null")
    completed = fields.Boolean(readonly=True, copy=False)

    @api.depends("order_id.company_id", "order_id.sab_is_suite_order", "order_id.state", "source_package_id")
    @api.depends_context("uid", "company")
    def _compute_available_packages(self):
        Package = self.env["sab.project.bom"]
        for wizard in self:
            order = wizard.order_id
            if wizard.source_package_id:
                wizard.available_package_ids = wizard.source_package_id
            elif order and order.sab_is_suite_order and order.state == "draft" and order.company_id == self.env.company:
                wizard.available_package_ids = Package.search([
                    ("sab_cabinet_first", "=", True), ("bom_scope", "=", "procurement"),
                    ("state", "=", "released"), ("purchase_release_state", "=", "released"),
                    ("order_id.company_id", "=", order.company_id.id),
                    ("order_id.state", "in", ["sale", "done"]),
                ])
            else:
                wizard.available_package_ids = Package.browse()

    @api.onchange("usage")
    def _onchange_usage(self):
        if self.usage == "stock":
            self.package_id = False
            self.cabinet_id = False

    @api.onchange("package_id")
    def _onchange_package_id(self):
        if self.cabinet_id and self.cabinet_id not in self.available_cabinet_ids:
            self.cabinet_id = False

    @api.onchange("article_id")
    def _onchange_article_id(self):
        self.zero_price_confirmed = False
        self.price_unit = self.article_id.net_purchase_price or 0.0

    @api.onchange("price_unit")
    def _onchange_price_unit(self):
        if self.price_unit != 0:
            self.zero_price_confirmed = False

    @api.model_create_multi
    def create(self, vals_list):
        protected = {"result_line_id", "result_requirement_id", "completed", "supplier_id"}
        if any(protected.intersection(vals) for vals in vals_list) or any("default_" + name in self.env.context for name in protected):
            raise ValidationError(_("Das Ergebnis wird ausschließlich bei der Übernahme gesetzt."))
        records = super().create([_stock_extra_price_values(self.env, vals) for vals in vals_list])
        for record in records:
            if bool(record.order_id) == bool(record.source_package_id):
                raise ValidationError(_("Bitte genau einen Bestellentwurf oder ein Beschaffungspaket wählen."))
        return records

    def write(self, vals):
        if {"result_line_id", "result_requirement_id", "completed", "order_id", "source_package_id", "supplier_id"}.intersection(vals):
            raise ValidationError(_("Bestellbezug und Ergebnis dürfen nicht verändert werden."))
        return super().write(_stock_extra_write_values(self.env, vals))

    def action_add(self):
        self.ensure_one()
        self.check_access("write")
        # Lock this dialog before reading the selected scope. For project
        # additions follow the existing BOM lock order before the native PO.
        self.env.cr.execute("SELECT id FROM sab_native_stock_extra WHERE id = %s FOR UPDATE", (self.id,))
        self.invalidate_recordset()
        if self.source_package_id:
            if self.catalog_product_id:
                raise ValidationError(_("Die alternative Lieferantenzuordnung benötigt einen Bestellentwurf."))
            return self._sab_add_package_extra()
        order = self.order_id
        order.check_access("write")
        order._sab_check_purchase_action_user()
        if self.completed:
            return {"type": "ir.actions.act_window_close"}
        if self.package_usage:
            raise ValidationError(_("Bitte die Materialverwendung des Bestellentwurfs auswählen."))
        _check_extra_usage(self.usage, self.package_id, self.cabinet_id)
        if self.usage in ("project_internal", "project_ntg"):
            self.package_id.check_access("write")
            self.cabinet_id.check_access("write")
            _check_project_extra_target(order, self.package_id, self.cabinet_id, require_membership=False)
            self.package_id._sab_lock_material_edit()
        order._sab_lock_membership_heads()
        order.invalidate_recordset()
        if order.state != "draft" or order.company_id != self.env.company:
            raise ValidationError(_("Zusatzmaterial benötigt einen unversendeten Entwurf der aktiven Firma."))
        if self.supplier_id != order.sab_supplier_id:
            raise ValidationError(_("Lieferant geändert. Bitte „Artikel ergänzen“ erneut öffnen."))
        _check_extra_order_material_identity(order)
        # Do not let the wizard's default zero price create a supplier link,
        # a project demand or a native order line without explicit confirmation.
        _check_extra_unit_price(self.price_unit, self.zero_price_confirmed)
        # A new supplier link and the draft line must succeed or roll back together.
        with self.env.cr.savepoint():
            if self.usage in ("project_internal", "project_ntg"):
                self._sab_attach_project_package(order)
            if self.catalog_product_id:
                self._resolve_catalog_article(order)
            return self._add_draft_material(order)

    def _sab_attach_project_package(self, order):
        package, cabinet = self.package_id, self.cabinet_id
        package.check_access('write')
        cabinet.check_access('write')
        _check_project_extra_target(order, package, cabinet, require_membership=False)
        if package not in order.sab_procurement_bom_ids or package.project_id not in order.sab_project_ids:
            source = package._sab_purchase_workflow_order()
            if source.state not in ('sale', 'done') or source.sab_project_id.id != package.project_id.id:
                raise ValidationError(_('Die zusätzliche Projektposition benötigt einen verbindlichen Kundenauftrag.'))
            package.project_id.check_access('read')
            order.write({'sab_project_ids': [Command.link(package.project_id.id)],
                         'sab_procurement_bom_ids': [Command.link(package.id)]})
        _check_project_extra_target(order, package, cabinet)

    def _add_draft_material(self, order):
        article, product = self.article_id, self.product_id
        number = _check_stock_source(order, article, product)
        quantity = _exact_quantity(self.quantity)
        _check_extra_unit_price(self.price_unit, self.zero_price_confirmed)
        # Cooperate with shared minimum-stock planning and native receipt writers.
        if not self.catalog_product_id:
            acquire_company_product_gates(self.env.cr, [(order.company_id.id, product.id)])
        if self.usage in ("project_internal", "project_ntg"):
            with self.env.cr.savepoint():
                line = self._sab_add_project_purchase_extra(self.package_id, self.cabinet_id, order, article, product, quantity)
                _check_extra_order_material_identity(order, line)
                super(SabNativeStockExtra, self).write({"result_line_id": line.id, "completed": True})
            return {"type": "ir.actions.act_window_close"}
        description = _stock_supplier_line_description(product, order.partner_id, self.env.user.lang, number)
        with self.env.cr.savepoint():
            line = self.env["purchase.order.line"].create({
                "order_id": order.id, "product_id": product.id, "product_uom_id": product.uom_id.id,
                "product_qty": quantity, "price_unit": self.price_unit, "discount": 0.0,
                "name": description,
                "date_planned": _extra_delivery_at(article, self.requested_delivery_at),
                "sab_free_stock_article_id": article.id,
            })
            line = _consolidate_added_free_stock_line(line, same_timestamp=bool(self.requested_delivery_at))
            _check_extra_order_material_identity(order, line)
            super(SabNativeStockExtra, self).write({"result_line_id": line.id, "completed": True})
        return {"type": "ir.actions.act_window_close"}


    def _sab_check_package_extra_target(self):
        _purchaser(self.env)
        package = self.source_package_id
        package.check_access("write")
        cabinet = self.cabinet_id
        if (self.order_id or self.usage or self.package_id != package
                or self.package_usage not in ("project_internal", "project_ntg")
                or not package.sab_cabinet_first or package.bom_scope != "procurement"
                or package.state != "released" or package.purchase_release_state != "released"
                or not cabinet or cabinet not in package.source_cabinet_bom_ids
                or cabinet.sab_handover_package_id != package or cabinet.state != "released"):
            raise ValidationError(_("Bitte Materialverwendung und einen freigegebenen Verteiler dieses Beschaffungspakets auswählen."))
        cabinet.check_access("write")
        source = package._sab_purchase_workflow_order()
        if source.company_id != self.env.company:
            raise ValidationError(_("Das Beschaffungspaket gehört zu einer anderen Firma."))
        return package, cabinet, source

    def _sab_add_package_extra(self):
        # The transient row is already locked by action_add. Unlike a direct
        # PO addition this is demand; reserve available stock and leave only
        # the calculated shortage for the standard order proposal.
        _purchaser(self.env)
        self.source_package_id.check_access("write")
        if self.completed:
            return {"type": "ir.actions.act_window_close"}
        package, cabinet, source = self._sab_check_package_extra_target()
        package._sab_lock_material_edit()
        package, cabinet, source = self._sab_check_package_extra_target()
        article, product = self.article_id, self.product_id
        article.check_access("read")
        product.check_access("read")
        _check_extra_article(self.env, source.company_id, article, product)
        quantity = _exact_quantity(self.quantity)
        _check_extra_unit_price(self.price_unit, self.zero_price_confirmed)
        acquire_company_product_gates(self.env.cr, [(source.company_id.id, product.id)])
        with self.env.cr.savepoint():
            requirement = self._sab_add_project_material_requirement(
                package, cabinet, article, product, quantity, self.package_usage)
            super(SabNativeStockExtra, self).write({
                "result_requirement_id": requirement.id, "completed": True,
            })
        return {"type": "ir.actions.act_window_close"}

    def _sab_purchase_ntg_review_for_extra(self, package, cabinet, order):
        # Caller already checked purchasing role, exact package/cabinet and
        # acquired the existing source-order/BOM locks. Never accept a sale
        # order id from the client or grant general sales rights.
        source = package._sab_purchase_workflow_order().sudo().with_context(
            {}, allowed_company_ids=[order.company_id.id], tracking_disable=True,
            mail_create_nosubscribe=True, mail_create_nolog=True, mail_notrack=True)
        _check_purchase_ntg_origin(source, cabinet.sudo(), order)
        source.invalidate_recordset(['sab_purchase_ntg_open_review_id'])
        revision = source.sab_purchase_ntg_open_review_id
        if revision and revision.state != 'cancel' and not revision.sab_purchase_ntg_approved_at:
            if not revision.sab_purchase_ntg_review:
                raise ValidationError(_('Der technische Nachtragsverweis ist nicht eindeutig.'))
            _check_purchase_ntg_review(source, revision)
            return revision
        # The source pointer is an actual versioned write under the existing
        # source-order lock, not a check-then-insert on a stale read snapshot.
        other = source.search([('sab_revision_of_id', '=', source.id),
                               ('sab_purchase_ntg_review', '=', True), ('state', '=', 'draft'),
                               ('sab_purchase_ntg_approved_at', '=', False)])
        if other:
            raise ValidationError(_('Es besteht ein nicht eindeutig zugeordneter technischer Nachtragsentwurf.'))
        action = source.action_create_sab_revision()
        revision = source.browse(action['res_id']).exists()
        revision.ensure_one()
        _check_purchase_ntg_review(source, revision)
        revision._sab_write_purchase_ntg_metadata({'sab_purchase_ntg_review': True})
        revision.write({'sab_revision_reason': _('Technisch veranlasster Nachtrag aus Einkauf – Kalkulation offen')})
        source._sab_write_purchase_ntg_metadata({'sab_purchase_ntg_open_review_id': revision.id})
        return revision

    def _sab_add_project_purchase_extra(self, package, cabinet, order, article, product, quantity):
        _check_project_extra_target(order, package, cabinet)
        requirement = self._sab_add_project_material_requirement(
            package, cabinet, article, product, quantity, self.usage, order=order)
        return self.env['purchase.order.line'].create({
            'order_id': order.id, 'product_id': product.id, 'product_uom_id': product.uom_id.id,
            'product_qty': quantity, 'price_unit': self.price_unit, 'discount': 0.0,
            'name': requirement._sab_native_supplier_line_description(order.partner_id),
            'date_planned': _extra_delivery_at(article, self.requested_delivery_at),
            'sab_purchase_requirement_id': requirement.id,
        })

    def _sab_add_project_material_requirement(self, package, cabinet, article, product, quantity,
                                              usage, *, order=None):
        package._sab_check_material_production(cabinet)
        reason = (self.reason or '').strip()
        if not reason:
            raise ValidationError(_('Für Zusatzmaterial ist eine Begründung erforderlich.'))
        if usage not in ("project_internal", "project_ntg"):
            raise ValidationError(_("Bitte die Materialverwendung ausdrücklich auswählen."))
        is_ntg = usage == 'project_ntg'
        # For a pre-order demand, the verified originating sale order supplies
        # company identity; the revision helper never uses purchase details.
        scope_order = order or package._sab_purchase_workflow_order()
        revision = self._sab_purchase_ntg_review_for_extra(package, cabinet, scope_order) if is_ntg else False
        unit = _ledger_unit(self.env, product.uom_id)
        values = {'product_id': False, 'odoo_product_id': product.id,
                  'quantity': quantity, 'unit': unit, 'optional': False,
                  'unit_purchase_price': self.price_unit, 'supplier_product_id': article.id,
                  'note': (_('Kundenabrechenbarer Nachtrag – Kalkulation offen: %s') if is_ntg else _('Interne Mehrkosten: %s')) % reason,
                  'sab_extra_material_usage': 'ntg' if is_ntg else 'internal'}
        before_rows = package._sab_material_rows()
        before_ek = package.sab_material_current_ek
        Line = self.env['sab.project.bom.line'].sudo()
        with _service():
            source = Line._sab_create_controlled_values(dict(values,
                bom_id=cabinet.id, sequence=max(cabinet.line_ids.mapped('sequence') or [0]) + 10))
            new_line = Line._sab_create_controlled_values(dict(values,
                bom_id=package.id, sequence=max(package.line_ids.mapped('sequence') or [0]) + 10,
                source_cabinet_bom_id=cabinet.id, source_cabinet_line_id=source.id,
                sab_purchase_ntg_revision_id=revision.id if revision else False))
            cabinet._sab_check_technical_content()
            for bom in package | cabinet:
                bom._sab_material_metadata({'sab_material_revision': bom.sab_material_revision + 1})
            package._sab_sync_material_groups()
            requirement = package._sab_sync_changed_material_requirements(new_line, reset_quantity_lines=new_line)
            requirement.ensure_one()
            if order:
                _check_project_extra_shortage(requirement, quantity)
                # This is an explicitly entered purchase quantity, not another minimum-stock proposal.
                requirement.write({'quantity_to_order': quantity, 'quantity_to_order_manual': True})
                requirement._sab_standard_purchase_requirements()
            self.env['sab.bom.material.change'].sudo().create({
                'bom_id': package.id, 'reason': values['note'],
                'before_values': before_rows, 'after_values': package._sab_material_rows(),
                'changed_by_id': self.env.user.id, 'cabinet_ids': [Command.set(cabinet.ids)],
                'before_ek': before_ek, 'after_ek': package.sab_material_current_ek})
            for bom in package | cabinet:
                bom.message_post(body=(_('Zusätzliches Projektmaterial als kundenabrechenbarer Nachtrag zur Kalkulation vorgemerkt. Angebots- und Technikbasis bleiben unverändert.') if is_ntg else _('Zusätzliches Projektmaterial als interne Mehrkosten erfasst. Angebots- und Technikbasis bleiben unverändert.')))
        return requirement


class CalculationItemLinePurchaseNtgCandidate(models.Model):
    _inherit = 'sab.calculation.item.line'

    sab_ntg_candidate_material_ek = fields.Float(related='calculation_item_id.purchase_total',
        string='Kalkulationsartikel Material-EK', readonly=True)
    sab_ntg_candidate_time_minutes = fields.Float(related='calculation_item_id.total_time_minutes',
        string='Kalkulationsartikel Zeit (min)', readonly=True)


class StockPickingSabFreeStock(models.Model):
    _inherit = "stock.picking"

    def _sab_free_stock_purchase_line(self, move):
        """Resolve a direct native receipt/return, including unlinked return moves."""
        def free_stock_source(record):
            line = record.purchase_line_id
            if line and getattr(line, 'sab_material_allocation_grouped', False) is True:
                # The commercial line may also contain project stock. Only a
                # proven move without a project belongs to the free portion.
                if record.sab_purchase_requirement_id:
                    return False
                line._sab_check_persisted_material_allocations()
                if not line._sab_material_stock_article():
                    raise ValidationError(_("Keine freie Lagerzuordnung für diese Sammelposition."))
                return True
            return bool(line.sab_free_stock_article_id)

        own = move.purchase_line_id
        origin = move.origin_returned_move_id
        current = origin
        seen = set()
        inherited = False
        while current:
            if current.id in seen:
                raise ValidationError(_("Zyklische Retourenherkunft."))
            seen.add(current.id)
            line = current.purchase_line_id
            if free_stock_source(current):
                if current != origin or current.origin_returned_move_id:
                    raise ValidationError(_("Lagerzusatz: Mehrstufige Retouren müssen gesondert geprüft werden."))
                inherited = line
                break
            current = current.origin_returned_move_id
        if inherited and own and own != inherited:
            raise ValidationError(_("Lagerzusatz: widersprüchliche Retouren-Bestellposition."))
        own_free = free_stock_source(move)
        if origin and own_free and not inherited:
            raise ValidationError(_("Lagerzusatz: Retoure ohne nachgewiesenen ursprünglichen Zugang."))
        return inherited or (own if own_free else self.env["purchase.order.line"])

    def _sab_validate_free_stock_move(self, move, line):
        from odoo.exceptions import AccessError
        if not (self.env.is_superuser() or self.env.user.has_group("sab_project.group_sab_warehouse")
                or self.env.user.has_group("sab_project.group_sab_purchasing")):
            raise AccessError(_("Lagerzusatz darf nur durch Lager oder Einkauf gebucht werden."))
        warehouse = line.order_id.picking_type_id.warehouse_id
        if (not warehouse or move.company_id != line.order_id.company_id
                or move.product_id != line.product_id or move.product_uom != line.product_uom_id
                or move.product_id.uom_id != line.product_uom_id
                or move.sab_purchase_requirement_id or move.sab_project_id
                or move.sab_procurement_bom_id or move.sab_source_cabinet_bom_id):
            raise ValidationError(_("Lagerzusatz: Lagerbewegung und freie Materialverwendung stimmen nicht überein."))
        unit = _ledger_unit(self.env, move.product_uom)
        origin = move.origin_returned_move_id
        if origin:
            if (origin.state != "done" or origin.product_id != move.product_id
                    or origin.company_id != move.company_id or origin.product_uom != move.product_uom
                    or origin.location_dest_id != warehouse.lot_stock_id
                    or move.location_id != warehouse.lot_stock_id or move.location_dest_id.usage != "supplier"):
                raise ValidationError(_("Lagerzusatz: Nur direkte Retouren aus dem ursprünglichen Lager sind unterstützt."))
        elif move.location_id.usage != "supplier" or move.location_dest_id != warehouse.lot_stock_id:
            raise ValidationError(_("Lagerzusatz: Nur direkte Lieferanteneingänge ins eigene Lager sind unterstützt."))
        elif move.state != "done":
            # Validate the actual pending receipt before native quant changes.
            # Do not reprice completed moves or prevent a historical return.
            check_receipt_company_currency(line, move.company_id)
            _free_stock_net_cost(line)
        return unit

    def _sab_mirror_free_stock_move(self, move, line):
        unit = self._sab_validate_free_stock_move(move, line)
        quantity = _exact_quantity(move.quantity)
        Movement = self.env["sab.stock.movement"].sudo()
        returning = bool(move.origin_returned_move_id)
        event = "return_issue" if returning else "receipt"
        kind = "issue" if returning else "receipt"
        existing = Movement.search([("odoo_stock_move_id", "=", move.id)])
        if existing:
            if (len(existing) != 1 or existing.odoo_bridge_event != event or existing.movement_type != kind
                    or existing.purchase_requirement_id or existing.project_id or existing.odoo_product_id != move.product_id
                    or existing.unit != unit or abs(existing.quantity - quantity) > 1e-8):
                raise ValidationError(_("Lagerzusatz: widersprüchliche Spiegelbuchung."))
            return
        if returning:
            original = Movement.search([("odoo_stock_move_id", "=", move.origin_returned_move_id.id)])
            if (len(original) != 1 or original.odoo_bridge_event != "receipt"
                    or original.purchase_requirement_id or original.project_id or original.unit != unit
                    or original.odoo_product_id != move.product_id
                    or not original.sab_receipt_allocation_known or original.sab_receipt_project_quantity):
                raise ValidationError(_("Lagerzusatz: ursprünglicher freier Zugang ist nicht eindeutig nachgewiesen."))
            prior = Movement.search([("odoo_stock_move_id.origin_returned_move_id", "=", move.origin_returned_move_id.id),
                                     ("odoo_bridge_event", "=", "return_issue")])
            if sum(prior.mapped("quantity")) + quantity > original.quantity + 1e-8:
                raise ValidationError(_("Lagerzusatz: Rücksendung überschreitet den ursprünglichen freien Zugang."))
        values = {"odoo_product_id": move.product_id.id, "quantity": quantity, "unit": unit,
                  "movement_type": kind, "odoo_stock_move_id": move.id, "odoo_bridge_event": event,
                  "project_id": False, "purchase_requirement_id": False,
                  "note": "Freier Lagerbestand – Odoo: %s" % move.picking_id.name}
        if not returning:
            check_receipt_company_currency(line, move.company_id)
            values["unit_cost"] = _free_stock_net_cost(line)
        # The native Odoo move already changed the quant. Only mirror it in the
        # existing SAB-P ledger; never create a second stock.move or quant.
        record = Movement.create(values)
        if not returning:
            record._sab_set_receipt_allocation(0.0)
