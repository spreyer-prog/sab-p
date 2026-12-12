"""Explicit material usage for additional native SAB-P purchase draft lines."""
from datetime import timedelta
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.fields import Command

from .sab_bom_material_control import _service
from .sab_minimum_stock_transaction_gate import acquire_company_product_gates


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
    today = fields.Date.today()
    warehouse = order.picking_type_id.warehouse_id
    if (not order.sab_is_suite_order or not warehouse
            or order.picking_type_id.code != "incoming" or order.dest_address_id
            or order.picking_type_id.default_location_dest_id != warehouse.lot_stock_id
            or warehouse.company_id != order.company_id
            or order.currency_id != order.company_id.currency_id):
        raise ValidationError(_("Lagerzusatz erfordert einen direkten Lieferanteneingang ins eigene Lager in Firmenwährung."))
    if (not product or not product.active or not product.purchase_ok or not product.is_storable
            or (product.company_id and product.company_id != order.company_id)
            or not article.active or article.odoo_product_id != product
            or article.supplier_id != order.sab_supplier_id
            or article.supplier_id.partner_id != order.partner_id
            or (article.valid_from and article.valid_from > today)
            or (article.valid_until and article.valid_until < today)
            or not (article.supplier_article_number or "").strip()
            or "\n" in article.supplier_article_number or "\r" in article.supplier_article_number):
        raise ValidationError(_("Lagerzusatz: Artikel, Lieferant und gültige Lieferantenartikelnummer müssen übereinstimmen."))
    _ledger_unit(order.env, product.uom_id)
    if article._sab_odoo_uom() != product.uom_id:
        raise ValidationError(_("Lagerzusatz: Lieferanten- und Lagereinheit stimmen nicht überein."))


def _stock_extra_price_values(env, vals):
    if "article_id" not in vals or "price_unit" in vals:
        return vals
    article = env["sab.supplier.product"].browse(vals["article_id"]) if vals["article_id"] else False
    return dict(vals, price_unit=(article.net_purchase_price or 0.0) if article else 0.0)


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


def _check_extra_usage(usage, package, cabinet):
    if usage == 'stock':
        if package or cabinet:
            raise ValidationError(_('Freier Lagerbestand darf keine Projektzuordnung besitzen.'))
    elif usage == 'project_internal':
        if not package or not cabinet:
            raise ValidationError(_('Bitte Beschaffungspaket und Verteiler ausdrücklich auswählen.'))
    elif usage == 'project_ntg':
        raise ValidationError(_('Abrechenbare Nachträge benötigen den noch nicht integrierten Nachtragsworkflow. Keine Position angelegt.'))
    else:
        raise ValidationError(_('Bitte die Materialverwendung ausdrücklich auswählen.'))


def _check_project_extra_target(order, package, cabinet):
    if (package not in order.sab_procurement_bom_ids
            or package.project_id not in order.sab_project_ids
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
        wizard = self.env["sab.native.stock.extra"].create({"order_id": self.id, "price_unit": 0.0, "usage": "stock"})
        return {"type": "ir.actions.act_window", "name": _("Lagerartikel ergänzen"),
                "res_model": wizard._name, "res_id": wizard.id, "view_mode": "form", "target": "new"}

    def action_sab_add_material(self):
        self.ensure_one()
        self.check_access("write")
        self._sab_check_purchase_action_user()
        if not self.sab_is_suite_order or self.state != "draft":
            raise ValidationError(_("Zusatzartikel können nur einem unversendeten SAB-P-Bestellentwurf hinzugefügt werden."))
        wizard = self.env["sab.native.stock.extra"].create({"order_id": self.id, "price_unit": 0.0, "usage": False})
        return {"type": "ir.actions.act_window", "name": _("Artikel ergänzen"),
                "res_model": wizard._name, "res_id": wizard.id, "view_mode": "form", "target": "new"}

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

    sab_material_usage_state = fields.Selection(
        [('project', 'Projektmaterial'), ('stock', 'Freier Lagerbestand'),
         ('unclassified', 'Ungeklärt')],
        string="Materialverwendung", compute="_compute_sab_material_usage_state", readonly=True)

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
            if not isfinite(line.price_unit) or line.price_unit < 0:
                raise ValidationError(_("Ungültiger Einkaufspreis für Lagerzusatz."))
            prefix = "Lieferanten-Art.-Nr.:"
            codes = [part.strip()[len(prefix):].strip() for part in (line.name or "").splitlines()
                     if part.strip().startswith(prefix)]
            if codes != [line.sab_free_stock_article_id.supplier_article_number.strip()]:
                raise ValidationError(_("Die Lieferantenartikelnummer des Lagerzusatzes stimmt nicht mit dem Bestelltext überein."))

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
                    raise ValidationError(_("Die Artikelidentität eines Lagerzusatzes darf nicht geändert werden."))
        return super().write(vals)


class SabNativeStockExtra(models.TransientModel):
    _name = "sab.native.stock.extra"
    _description = "SAB-P Lagerartikel zu Bestellentwurf ergänzen"

    order_id = fields.Many2one("purchase.order", required=True, readonly=True, ondelete="cascade")
    supplier_id = fields.Many2one(related="order_id.sab_supplier_id")
    article_id = fields.Many2one("sab.supplier.product", string="Lieferantenartikel")
    product_id = fields.Many2one(related="article_id.odoo_product_id", readonly=True)
    uom_id = fields.Many2one(related="product_id.uom_id", readonly=True)
    usage = fields.Selection([('stock', 'Freier Lagerbestand'),
        ('project_internal', 'Projektposition – interne Mehrkosten'),
        ('project_ntg', 'Projektposition – abrechenbarer Nachtrag (noch nicht verfügbar)')],
        string="Materialverwendung")
    available_package_ids = fields.Many2many(related="order_id.sab_procurement_bom_ids", readonly=True)
    package_id = fields.Many2one("sab.project.bom", string="Beschaffungspaket", ondelete="cascade")
    project_id = fields.Many2one(related="package_id.project_id", readonly=True)
    available_cabinet_ids = fields.Many2many(related="package_id.source_cabinet_bom_ids", readonly=True)
    cabinet_id = fields.Many2one("sab.project.bom", string="Verteiler / Schaltschrank", ondelete="cascade")
    reason = fields.Char(string="Begründung")
    quantity = fields.Float(string="Zusätzliche Bestellmenge", required=True, default=1, digits=(16, 3))
    price_unit = fields.Float(string="Netto-EK je Einheit", required=True, default=0.0, digits="Product Price")
    result_line_id = fields.Many2one("purchase.order.line", readonly=True, copy=False, ondelete="set null")
    completed = fields.Boolean(readonly=True, copy=False)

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
        self.price_unit = self.article_id.net_purchase_price or 0.0

    @api.model_create_multi
    def create(self, vals_list):
        if any({"result_line_id", "completed"}.intersection(vals) for vals in vals_list) or any("default_" + name in self.env.context for name in ("result_line_id", "completed")):
            raise ValidationError(_("Das Ergebnis wird ausschließlich bei der Übernahme gesetzt."))
        return super().create([_stock_extra_price_values(self.env, vals) for vals in vals_list])

    def write(self, vals):
        if {"result_line_id", "completed", "order_id"}.intersection(vals):
            raise ValidationError(_("Bestellbezug und Ergebnis dürfen nicht verändert werden."))
        return super().write(_stock_extra_price_values(self.env, vals))

    def action_add(self):
        self.ensure_one()
        self.check_access("write")
        order = self.order_id
        order.check_access("write")
        order._sab_check_purchase_action_user()
        # Lock this dialog before reading the selected scope. For project
        # additions follow the existing BOM lock order before the native PO.
        self.env.cr.execute("SELECT id FROM sab_native_stock_extra WHERE id = %s FOR UPDATE", (self.id,))
        self.invalidate_recordset()
        if self.completed:
            return {"type": "ir.actions.act_window_close"}
        _check_extra_usage(self.usage, self.package_id, self.cabinet_id)
        if self.usage == "project_internal":
            _check_project_extra_target(order, self.package_id, self.cabinet_id)
            self.package_id._sab_lock_material_edit()
        order._sab_lock_membership_heads()
        order.invalidate_recordset()
        if order.state != "draft" or order.company_id != self.env.company:
            raise ValidationError(_("Zusatzmaterial benötigt einen unversendeten Entwurf der aktiven Firma."))
        article, product = self.article_id, self.product_id
        _check_stock_source(order, article, product)
        quantity = _exact_quantity(self.quantity)
        if not isfinite(self.price_unit) or self.price_unit < 0:
            raise ValidationError(_("Ungültiger Einkaufspreis für Lagerzusatz."))
        # Cooperate with shared minimum-stock planning and native receipt writers.
        acquire_company_product_gates(self.env.cr, [(order.company_id.id, product.id)])
        if self.usage == "project_internal":
            with self.env.cr.savepoint():
                line = self._sab_add_internal_purchase_extra(self.package_id, self.cabinet_id, order, article, product, quantity)
                super(SabNativeStockExtra, self).write({"result_line_id": line.id, "completed": True})
            return {"type": "ir.actions.act_window_close"}
        description = product.with_context(lang=order.partner_id.lang or self.env.user.lang,
                                           partner_id=False, seller_id=False, display_default_code=True).display_name
        line = self.env["purchase.order.line"].create({
            "order_id": order.id, "product_id": product.id, "product_uom_id": product.uom_id.id,
            "product_qty": quantity, "price_unit": self.price_unit, "discount": 0.0,
            "name": description + "\nLieferanten-Art.-Nr.: " + article.supplier_article_number.strip(),
            "date_planned": fields.Datetime.now() + timedelta(days=max(article.delivery_time_days or 0, 0)),
            "sab_free_stock_article_id": article.id,
        })
        super(SabNativeStockExtra, self).write({"result_line_id": line.id, "completed": True})
        return {"type": "ir.actions.act_window_close"}


    def _sab_add_internal_purchase_extra(self, package, cabinet, order, article, product, quantity):
        _check_project_extra_target(order, package, cabinet)
        package._sab_check_material_production(cabinet)
        reason = (self.reason or '').strip()
        if not reason:
            raise ValidationError(_('Für interne Mehrkosten ist eine Begründung erforderlich.'))
        unit = _ledger_unit(self.env, product.uom_id)
        values = {'product_id': False, 'odoo_product_id': product.id,
                  'quantity': quantity, 'unit': unit, 'optional': False,
                  'unit_purchase_price': self.price_unit, 'supplier_product_id': article.id,
                  'note': _('Interne Mehrkosten: %s') % reason,
                  'sab_extra_material_usage': 'internal'}
        before_rows = package._sab_material_rows()
        before_ek = package.sab_material_current_ek
        Line = self.env['sab.project.bom.line'].sudo()
        with _service():
            source = Line._sab_create_controlled_values(dict(values,
                bom_id=cabinet.id, sequence=max(cabinet.line_ids.mapped('sequence') or [0]) + 10))
            new_line = Line._sab_create_controlled_values(dict(values,
                bom_id=package.id, sequence=max(package.line_ids.mapped('sequence') or [0]) + 10,
                source_cabinet_bom_id=cabinet.id, source_cabinet_line_id=source.id))
            cabinet._sab_check_technical_content()
            for bom in package | cabinet:
                bom._sab_material_metadata({'sab_material_revision': bom.sab_material_revision + 1})
            package._sab_sync_material_groups()
            requirement = package._sab_sync_changed_material_requirements(new_line, reset_quantity_lines=new_line)
            requirement.ensure_one()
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
                bom.message_post(body=_('Zusätzliches Projektmaterial als interne Mehrkosten erfasst. Angebots- und Technikbasis bleiben unverändert.'))
        return self.env['purchase.order.line'].create({
            'order_id': order.id, 'product_id': product.id, 'product_uom_id': product.uom_id.id,
            'product_qty': quantity, 'price_unit': self.price_unit, 'discount': 0.0,
            'name': requirement._sab_native_supplier_line_description(order.partner_id),
            'date_planned': fields.Datetime.now() + timedelta(days=max(article.delivery_time_days or 0, 0)),
            'sab_purchase_requirement_id': requirement.id,
        })


class StockPickingSabFreeStock(models.Model):
    _inherit = "stock.picking"

    def _sab_free_stock_purchase_line(self, move):
        """Resolve a direct native receipt/return, including unlinked return moves."""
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
            if line.sab_free_stock_article_id:
                if current != origin or current.origin_returned_move_id:
                    raise ValidationError(_("Lagerzusatz: Mehrstufige Retouren müssen gesondert geprüft werden."))
                inherited = line
                break
            current = current.origin_returned_move_id
        if inherited and own and own != inherited:
            raise ValidationError(_("Lagerzusatz: widersprüchliche Retouren-Bestellposition."))
        if origin and own.sab_free_stock_article_id and not inherited:
            raise ValidationError(_("Lagerzusatz: Retoure ohne nachgewiesenen ursprünglichen Zugang."))
        return inherited or (own if own.sab_free_stock_article_id else self.env["purchase.order.line"])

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
            values["unit_cost"] = line.price_unit * (1 - line.discount / 100.0)
        # The native Odoo move already changed the quant. Only mirror it in the
        # existing SAB-P ledger; never create a second stock.move or quant.
        record = Movement.create(values)
        if not returning:
            record._sab_set_receipt_allocation(0.0)
