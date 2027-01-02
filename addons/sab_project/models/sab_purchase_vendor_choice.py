"""Correct the supplier of a still-empty, standalone purchase draft."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_free_stock_aggregation import order_has_booking_history


class PurchaseOrderVendorChoice(models.Model):
    _inherit = 'purchase.order'

    sab_can_choose_supplier = fields.Boolean(compute='_compute_sab_vendor_choice')
    sab_vendor_link_error = fields.Boolean(compute='_compute_sab_vendor_choice')

    @api.depends('state', 'sab_is_suite_order', 'partner_id', 'sab_supplier_id.partner_id', 'sab_supplier_id.active',
                 'order_line', 'sab_project_ids', 'sab_procurement_bom_ids', 'sab_order_dispatch_state',
                 'sab_order_sent_at', 'company_id', 'locked', 'date_approve', 'partner_ref', 'origin')
    @api.depends_context('company')
    def _compute_sab_vendor_choice(self):
        for order in self:
            order.sab_vendor_link_error = bool(order.sab_is_suite_order and order.sab_supplier_id and (
                not order.sab_supplier_id.active or order.sab_supplier_id.partner_id != order.partner_id))
            order.sab_can_choose_supplier = bool(order.id and order.sab_is_suite_order
                and order.state == 'draft' and order.company_id == self.env.company
                and not (order.locked or order.order_line or order.date_approve or order.sab_project_ids
                         or order.sab_procurement_bom_ids or order.sab_order_dispatch_state
                         or order.sab_order_sent_at or order.partner_ref or order.origin))

    def _sab_check_vendor_choice(self):
        self.ensure_one()
        self.check_access('write')
        self._sab_check_purchase_action_user()
        self._sab_lock_membership_heads()
        self.invalidate_recordset()
        picking = self.picking_type_id
        warehouse = picking.warehouse_id
        if (not self.sab_can_choose_supplier or self.acknowledged or self.sab_order_mail_id
                or self.sab_supplier_confirmation_number or self.sab_supplier_confirmation_date
                or self.sab_supplier_confirmation_state not in (False, 'none')
                or not warehouse or warehouse.company_id != self.company_id or self.dest_address_id
                or picking.code != 'incoming' or picking.default_location_dest_id != warehouse.lot_stock_id
                or self.currency_id != self.company_id.currency_id or order_has_booking_history(self.sudo())):
            raise ValidationError(_('Nur bei einem leeren, unversendeten Bestellentwurf ohne Projekt kann der Lieferant geändert werden.'))
        # Approval and dispatch snapshots deliberately survive removal of draft lines.
        for model in ('sab.purchase.signal.request', 'sab.purchase.signal.group.request', 'sab.purchase.dispatch.binding'):
            if self.env[model].sudo().search_count([('order_snapshot_id', '=', self.id)], limit=1):
                raise ValidationError(_('Für diesen Entwurf liegt bereits eine Artikelprüfung oder Versandvorbereitung vor.'))

    def action_sab_choose_supplier(self):
        self._sab_check_vendor_choice()
        wizard = self.env['sab.purchase.vendor.choice']._for_order(self)
        return {'type': 'ir.actions.act_window', 'name': _('Lieferant auswählen'),
                'res_model': wizard._name, 'res_id': wizard.id, 'target': 'new',
                'view_mode': 'form', 'views': [(self.env.ref('sab_project.view_sab_purchase_vendor_choice').id, 'form')]}

    def write(self, vals):
        if {'partner_id', 'sab_supplier_id'} & vals.keys():
            for order in self:
                if (order.sab_is_suite_order and not order.sab_procurement_bom_ids and not order.sab_project_ids
                        and (vals.get('partner_id', order.partner_id.id) != order.partner_id.id
                             or vals.get('sab_supplier_id', order.sab_supplier_id.id) != order.sab_supplier_id.id)):
                    raise ValidationError(_('Bitte den Lieferanten über „Lieferant auswählen“ ändern.'))
        return super().write(vals)

    def _sab_apply_vendor_choice(self, wizard):
        self._sab_check_vendor_choice()
        if (self.sab_supplier_id.id != wizard.original_supplier_id.id
                or self.partner_id.id != wizard.original_partner_id.id or str(self.write_date) != wizard.revision):
            raise ValidationError(_('Der Entwurf hat sich geändert. Bitte die Lieferantenauswahl neu öffnen.'))
        values = wizard.supplier_id._sab_free_purchase_values()
        super(PurchaseOrderVendorChoice, self).write(values)


class SabPurchaseVendorChoice(models.TransientModel):
    _name = 'sab.purchase.vendor.choice'
    _description = 'Lieferant für leeren Bestellentwurf auswählen'

    order_id = fields.Many2one('purchase.order', required=True, readonly=True, ondelete='cascade', string='Bestellentwurf')
    original_supplier_id = fields.Many2one('sab.supplier', readonly=True, string='Bisheriger Lieferant')
    original_partner_id = fields.Many2one('res.partner', readonly=True, string='Bisheriger Kontakt')
    revision = fields.Char(readonly=True)
    supplier_id = fields.Many2one('sab.supplier', string='Lieferant')
    supplier_number = fields.Char(related='supplier_id.supplier_number', string='Lieferantennummer')
    partner_id = fields.Many2one(related='supplier_id.partner_id', string='Odoo-Kontakt')

    @api.model
    def _for_order(self, order):
        model = self.with_context({'allowed_company_ids': [order.company_id.id], 'lang': self.env.lang})
        return super(SabPurchaseVendorChoice, model).create({
            'order_id': order.id, 'original_supplier_id': order.sab_supplier_id.id,
            'original_partner_id': order.partner_id.id, 'revision': str(order.write_date),
            'supplier_id': False,
        })

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Bitte die Lieferantenauswahl aus dem Bestellentwurf öffnen.'))

    def write(self, vals):
        if set(vals) - {'supplier_id'}:
            raise AccessError(_('Der Bestellentwurf ist fest zugeordnet.'))
        return super().write(vals)

    def action_apply(self):
        self.ensure_one()
        self.check_access('write')
        if not self.supplier_id:
            raise ValidationError(_('Bitte einen Lieferanten auswählen.'))
        with self.env.cr.savepoint():
            self.order_id._sab_apply_vendor_choice(self)
            self.unlink()
        return {'type': 'ir.actions.act_window_close'}
