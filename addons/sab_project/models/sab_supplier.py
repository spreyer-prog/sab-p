from odoo import fields, models, _
from odoo.exceptions import AccessError, ValidationError


class SabSupplier(models.Model):
    _name = "sab.supplier"
    _description = "SAB-P Lieferant"
    _order = "name"
    _rec_name = "name"
    _rec_names_search = ["name", "supplier_number"]

    active = fields.Boolean(string="Aktiv", default=True)
    name = fields.Char(string="Lieferant", required=True, index=True)
    supplier_number = fields.Char(string="Lieferantennummer", index=True)
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Kontakt-/Adressstamm",
        ondelete="restrict",
        index=True,
        help="Verknüpfter Odoo-Kontakt für Adresse, Ansprechpartner und Bankverbindungen.",
    )
    datanorm_identifier = fields.Char(string="DATANORM-Kennung", index=True)
    datanorm_price_as_purchase_price = fields.Boolean(
        string="DATANORM-Preis als EK übernehmen",
        default=False,
        help=(
            "Nur aktivieren, wenn fachlich geklärt ist, dass der im DATANORM-"
            "A-Satz gelieferte Preis für diesen Lieferanten als kalkulationswirksamer "
            "Einkaufspreis verwendet werden darf. Der rohe DATANORM-Preis wird "
            "unabhängig davon immer gespeichert."
        ),
    )
    website = fields.Char(string="Website")
    note = fields.Text(string="Interne Hinweise")

    def _sab_free_purchase_values(self):
        """Resolve the selected supplier and its commercial terms in the active company."""
        self.ensure_one()
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sab_project.group_sab_purchasing')):
            raise AccessError(_('Neue Bestellungen sind dem Einkauf vorbehalten.'))
        self.check_access('read')
        company = self.env.company
        partner = self.partner_id
        if (not self.active or not partner or not partner.active
                or (partner.company_id and partner.company_id != company)):
            raise ValidationError(_('Bitte einen aktiven Lieferanten mit gültigem Kontakt der aktiven Firma auswählen.'))
        partner.check_access('read')
        preferred_currency = partner.with_company(company).property_purchase_currency_id
        if preferred_currency and preferred_currency != company.currency_id:
            raise ValidationError(_('Abweichende Bestellwährung des Lieferanten bitte vor der Bestellung klären.'))
        return {
            'partner_id': partner.id,
            'sab_supplier_id': self.id,
            'currency_id': company.currency_id.id,
            'payment_term_id': partner.with_company(company).commercial_partner_id.property_supplier_payment_term_id.id,
            'fiscal_position_id': self.env['account.fiscal.position']._get_fiscal_position(partner).id,
        }

    def action_sab_create_free_purchase_order(self):
        """Start a real native draft without fabricating a project or a BOM."""
        values = self._sab_free_purchase_values()
        company = self.env.company
        # Do not inherit caller-supplied defaults (lines, project, state, route).
        Purchase = self.env['purchase.order'].with_context({}, allowed_company_ids=[company.id])
        # The native purchase_stock field is required at INSERT time. Its fallback
        # can also be a warehouse-less receipt type, unusable for SAB-P stock.
        receipt_id = Purchase.default_get(['picking_type_id']).get('picking_type_id')
        receipt = Purchase.env['stock.picking.type'].browse(receipt_id).exists()
        warehouse = receipt.warehouse_id
        if (not receipt or not receipt.active or receipt.code != 'incoming'
                or not warehouse or not warehouse.active or warehouse.company_id != company
                or receipt.default_location_dest_id != warehouse.lot_stock_id):
            raise ValidationError(_(
                'Für die Firma „%s“ fehlt ein direkter Wareneingang ins eigene Lager. '
                'Bitte unter Lager → Konfiguration → Lagerhäuser das Lager und den '
                'einstufigen Wareneingang prüfen. Es wurde keine Bestellung angelegt.'
            ) % company.display_name)
        with self.env.cr.savepoint():
            order = Purchase.create({
                **values,
                'company_id': company.id,
                'picking_type_id': receipt.id,
                'sab_is_suite_order': True,
                'state': 'draft',
                'user_id': self.env.user.id,
            })
            picking_type = order.picking_type_id
            warehouse = picking_type.warehouse_id
            if (not warehouse or warehouse.company_id != company
                    or picking_type.code != 'incoming' or order.dest_address_id
                    or picking_type.default_location_dest_id != warehouse.lot_stock_id
                    or order.currency_id != company.currency_id):
                raise ValidationError(_('Freie Lagerbestellungen benötigen einen direkten Lieferanteneingang ins eigene Lager in Firmenwährung.'))
            order._sab_check_purchase_action_user()
        return {'type': 'ir.actions.act_window', 'name': _('Neue Bestellung'),
                'res_model': 'purchase.order', 'res_id': order.id,
                'views': [(self.env.ref('purchase.purchase_order_form').id, 'form')],
                'view_mode': 'form', 'target': 'current', 'context': {'create': False, 'sab_order_dashboard': True}}
