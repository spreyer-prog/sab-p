"""Explicit manual single-material fallback for purchasing NTG reviews."""
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_native_stock_extra import _check_purchase_ntg_review
from .sab_purchase_ntg_calculation import _exact_ntg_quantity


def _manual_values(description, minutes, confirmed):
    description = (description or '').strip()
    if not description:
        raise ValidationError(_('Bitte einen Angebotstext für den neuen Kalkulationsartikel eingeben.'))
    if not confirmed or not isfinite(minutes) or minutes < 0:
        raise ValidationError(_('Bitte die nichtnegative Arbeitszeit je Materialeinheit ausdrücklich bestätigen.'))
    return description, minutes


def _manual_snapshot(source):
    product = source.odoo_product_id or source.product_id.odoo_product_id
    return [source.id, source.sab_purchase_ntg_revision_id.id, source.bom_id.id,
            source.source_cabinet_bom_id.id, source.source_cabinet_line_id.id,
            product.id, source.supplier_product_id.id or False, source.quantity,
            source.unit, source.unit_purchase_price, source.optional,
            source.sab_material_removed, source.sab_extra_material_usage, source.note or False]


def _manual_item_values(source, description, minutes):
    product = source.odoo_product_id or source.product_id.odoo_product_id
    # The explicitly entered total time replaces the product's standard times;
    # the existing candidate transfer supplies the actual project purchase EK.
    return {'name': description, 'quotation_text': description,
            'standard_odoo_product_id': product.id,
            'mechanical_factor': 0.0, 'wiring_factor': 0.0, 'testing_factor': 0.0,
            'additional_time_minutes': minutes,
            'notes': _('Manuell aus Einkaufsnachtrag erzeugt; ursprüngliche Materialreferenz: %s') % source.id,
            'product_line_ids': [Command.create({'position_type': 'normal',
                'odoo_product_id': product.id, 'quantity': 1.0, 'unit': source.unit,
                'fixed_quantity': False, 'optional': False})]}


def _check_manual_user(env):
    if not (env.is_superuser() or env.user.has_group('base.group_system')
            or env.user.has_group('sales_team.group_sale_salesman')):
        raise AccessError(_('Die manuelle Nachtragskalkulation benötigt Vertriebsrechte.'))


def _manual_source_review(source):
    source.ensure_one()
    _check_manual_user(source.env)
    source.check_access('read')
    review = source.sab_purchase_ntg_revision_id
    if not review or not review.sab_purchase_ntg_review:
        raise ValidationError(_('Kein technischer Nachtragsentwurf zugeordnet.'))
    review.check_access('write')
    origin = review.sab_revision_of_id
    origin.check_access('read')
    _check_purchase_ntg_review(origin, review)
    product = source.odoo_product_id or source.product_id.odoo_product_id
    if (not origin or origin.state not in ('sale', 'done')
            or origin.sab_offer_release_state != 'released'
            or origin.sab_purchase_ntg_open_review_id != review
            or review.company_id != source.env.company
            or review.currency_id != review.company_id.currency_id
            or source.sab_material_removed or source.optional
            or source.sab_extra_material_usage != 'ntg' or not product
            or source.bom_id.order_id != origin
            or source.unit not in ('pcs', 'm', 'kg')
            or not isfinite(source.unit_purchase_price) or source.unit_purchase_price <= 0):
        raise ValidationError(_('Zusatzmaterial ist nicht eindeutig manuell kalkulierbar.'))
    # Manual fallback must pass the same physical and active procurement
    # preflight as a catalogue candidate, before creating any master item.
    source.env['sab.calculation.item.line']._sab_ntg_checked_source_product(source, origin, review)
    _exact_ntg_quantity(source.quantity, 1.0)
    return origin, review


class PurchaseNtgManualSource(models.Model):
    _inherit = 'sab.project.bom.line'

    def action_sab_manual_purchase_ntg(self):
        self.ensure_one()
        _manual_source_review(self)
        if self.sab_purchase_ntg_calculation_ids:
            raise ValidationError(_('Für dieses Zusatzmaterial ist bereits eine Nachtragsposition vorhanden.'))
        wizard = self.env['sab.purchase.ntg.manual'].create({'source_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Manuelle Nachtragskalkulation'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new'}


class PurchaseNtgManual(models.TransientModel):
    _name = 'sab.purchase.ntg.manual'
    _description = 'Manuelle Einkaufs-Nachtragskalkulation'

    source_id = fields.Many2one('sab.project.bom.line', required=True, readonly=True, ondelete='cascade')
    source_snapshot = fields.Json(readonly=True, copy=False)
    cabinet_id = fields.Many2one(related='source_id.source_cabinet_bom_id', readonly=True)
    product_id = fields.Many2one('product.product', compute='_compute_product_id', readonly=True)
    quantity = fields.Float(related='source_id.quantity', readonly=True)
    unit = fields.Selection(related='source_id.unit', readonly=True)
    unit_ek = fields.Float(related='source_id.unit_purchase_price', readonly=True)
    description = fields.Char(string='Angebotstext / neuer Kalkulationsartikel', required=True)
    work_minutes = fields.Float(string='Gesamte Arbeitszeit je Materialeinheit (min)', default=0.0)
    confirm_time = fields.Boolean(string='Arbeitszeit bewusst festgelegt (auch 0 Minuten)', default=False)
    result_line_id = fields.Many2one('sab.offer.calculation.line', readonly=True, copy=False, ondelete='set null')

    @api.depends('source_id.odoo_product_id', 'source_id.product_id.odoo_product_id')
    def _compute_product_id(self):
        for wizard in self:
            wizard.product_id = wizard.source_id.odoo_product_id or wizard.source_id.product_id.odoo_product_id

    @api.model_create_multi
    def create(self, vals_list):
        _check_manual_user(self.env)
        if any({'source_snapshot', 'result_line_id'}.intersection(vals) for vals in vals_list) or any(
                'default_' + key in self.env.context for key in ('source_snapshot', 'result_line_id')):
            raise AccessError(_('Nachtragsquelle und Ergebnis werden ausschließlich serverseitig festgeschrieben.'))
        prepared = []
        for vals in vals_list:
            source = self.env['sab.project.bom.line'].browse(vals.get('source_id')).exists()
            if not source:
                raise ValidationError(_('Kein eindeutiges Zusatzmaterial ausgewählt.'))
            _manual_source_review(source)
            if source.sab_purchase_ntg_calculation_ids:
                raise ValidationError(_('Für dieses Zusatzmaterial ist bereits eine Nachtragsposition vorhanden.'))
            product = source.odoo_product_id or source.product_id.odoo_product_id
            prepared.append(dict(vals, source_snapshot=_manual_snapshot(source),
                                 description=vals.get('description') or product.display_name))
        return super().create(prepared)

    def write(self, vals):
        if {'source_id', 'source_snapshot', 'result_line_id'}.intersection(vals):
            raise AccessError(_('Nachtragsquelle und Ergebnis sind festgeschrieben.'))
        if self.filtered('result_line_id'):
            raise ValidationError(_('Diese Nachtragskalkulation wurde bereits übernommen.'))
        return super().write(vals)

    def action_apply(self):
        self.ensure_one()
        _check_manual_user(self.env)
        self.check_access('write')
        with self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('SELECT id FROM sab_purchase_ntg_manual WHERE id = %s FOR UPDATE', [self.id])
            self.invalidate_recordset()
            source = self.source_id
            origin, review = _manual_source_review(source)
            (origin | review)._sab_lock_bom_order()
            self.env.cr.execute('SELECT id FROM sab_project_bom_line WHERE id = %s FOR UPDATE', [source.id])
            source.invalidate_recordset()
            (origin | review).invalidate_recordset()
            if _manual_source_review(source) != (origin, review) or self.source_snapshot != _manual_snapshot(source):
                raise ValidationError(_('Der Materialstand wurde geändert. Bitte den Dialog erneut öffnen.'))
            existing = source.sab_purchase_ntg_calculation_ids
            if existing:
                if existing == self.result_line_id and existing.order_id == review:
                    return {'type': 'ir.actions.act_window', 'res_model': 'sale.order',
                            'res_id': review.id, 'view_mode': 'form', 'target': 'current'}
                raise ValidationError(_('Für dieses Zusatzmaterial ist bereits eine Nachtragsposition vorhanden.'))
            if self.result_line_id:
                raise ValidationError(_('Das Ergebnis ist nicht mehr eindeutig zugeordnet.'))
            description, minutes = _manual_values(self.description, self.work_minutes, self.confirm_time)
            # Deliberately create a new ordinary master item only on this explicit
            # action; do not mutate a shared article or bypass its normal ACL.
            item = self.env['sab.calculation.item'].create(_manual_item_values(source, description, minutes))
            candidate = item.product_line_ids.ensure_one()
            action = candidate.with_context(sab_ntg_source_id=source.id).action_sab_select_purchase_ntg_candidate()
            line = source.sab_purchase_ntg_selected_line_id
            if (not line or line.order_id != review or line.calculation_item_id != item
                    or line.sab_purchase_ntg_candidate_line_id != candidate
                    or abs(line.unit_total_minutes - minutes) > 1e-8
                    or abs(line.unit_material_purchase - source.unit_purchase_price) > 1e-8):
                raise ValidationError(_('Die neue Nachtragsposition stimmt nicht mit der manuellen Kalkulation überein.'))
            super(PurchaseNtgManual, self).write({'result_line_id': line.id})
            return action
