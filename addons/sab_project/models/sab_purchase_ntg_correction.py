"""Correct the text or labor of a pending purchasing NTG without replacing material."""
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_offer_project_price_binding import BINDING_FIELDS
from .sab_purchase_ntg_approval import _APPROVAL_WRITE, _PROPOSAL, _approved_delta_row
from .sab_purchase_ntg_billing import _acquire_billing_gates, _lock_ntg_source_rows
from .sab_purchase_ntg_calculation import _assert_ntg_transferred_price
from .sab_purchase_ntg_manual import (
    _check_manual_user, _manual_pricing_snapshot, _manual_snapshot, _manual_source_review, _manual_values,
)


def _correction_scope(source):
    origin, review = _manual_source_review(source)
    line = source.sab_purchase_ntg_calculation_ids
    if (review.sab_purchase_ntg_no_bill_at or len(line) != 1 or line.order_id != review
            or not line.calculation_item_id or not line.component_snapshot_ids):
        raise ValidationError(_('Nur eine kalkulierte Position im offenen Nachtragsentwurf kann korrigiert werden.'))
    line.check_access('write')
    # Reuse the approval checks on this individual position. Other distributors
    # may still be awaiting calculation.
    row = _approved_delta_row(source, line, line.component_snapshot_ids)
    sale = review.order_line.filtered(lambda item: item.sab_calculation_source_line_id == line)
    if (len(sale) != 1 or not sale.sab_generated_from_calculation or sale.display_type
            or sale.is_downpayment or sale.discount or sale.invoice_lines or not sale.product_id
            or sale.product_uom_qty != line.quantity or sale.name != line.description
            or review.currency_id.compare_amounts(sale.price_unit, line.unit_recommended_net_price)):
        raise ValidationError(_('Die Verkaufsposition stimmt nicht mit der Nachtragskalkulation überein.'))
    sale.check_access('write')
    snapshot = [_manual_snapshot(source), _manual_pricing_snapshot(review), row, line.calculation_item_id.id,
                line.component_snapshot_ids.ids, line.parent_cabinet_id.id, line.unit_material_purchase,
                sale.id, sale.product_id.id, sale.product_uom_id.id]
    return origin, review, line, sale, snapshot


def _price_for_time(line, minutes):
    # A calculation unit may contain several purchased parts. Always use the
    # frozen offer-line EK and offer quantity, never a current catalogue price.
    draft = line.new({
        'order_id': line.order_id.id, 'line_type': 'item', 'calculation_item_id': line.calculation_item_id.id,
        'quantity': line.quantity, 'is_ntg': True, 'sab_position_choice': 'new_ntg', 'sab_ntg_factor_v1': True,
        'lv_position': False, 'unit_material_purchase': line.unit_material_purchase,
        'unit_auxiliary_purchase': 0.0, 'unit_total_minutes': minutes,
    })
    preview = (line.unit_material_purchase, line.quantity, draft.unit_recommended_net_price, draft.recommended_net_price)
    if not all(isfinite(n) and n > 0 for n in preview):
        raise ValidationError(_('Der korrigierte Nachtrag benötigt positive, gültige Mengen und Preise.'))
    return preview


def _money(currency, amount):
    return '%.*f %s' % (currency.decimal_places, currency.round(amount), currency.name)


class PurchaseNtgTimeSource(models.Model):
    _inherit = 'sab.project.bom.line'

    def action_sab_correct_ntg_time(self):
        self.ensure_one()
        wizard = self.env['sab.purchase.ntg.time.correction'].create({'source_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Text und Zeit korrigieren'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}


class PurchaseNtgTimeCorrection(models.TransientModel):
    _name = 'sab.purchase.ntg.time.correction'
    _description = 'Angebotstext und Arbeitszeit im technischen Nachtragsentwurf korrigieren'

    source_id = fields.Many2one('sab.project.bom.line', required=True, readonly=True, ondelete='cascade')
    line_id = fields.Many2one('sab.offer.calculation.line', required=True, readonly=True, ondelete='cascade')
    snapshot = fields.Json(readonly=True, copy=False)
    cabinet_id = fields.Many2one(related='source_id.source_cabinet_bom_id', readonly=True)
    position = fields.Char(related='line_id.lv_position', readonly=True)
    technical_product_id = fields.Many2one('product.product', readonly=True)
    old_description = fields.Text(readonly=True)
    description = fields.Text(string='Angebotstext')
    quantity = fields.Float(related='line_id.quantity', readonly=True)
    old_minutes = fields.Float(readonly=True)
    old_unit_vk = fields.Char(readonly=True)
    old_total_vk = fields.Char(readonly=True)
    work_minutes = fields.Float(string='Minuten je Kalkulationseinheit')
    confirm_time = fields.Boolean(string='Ohne Arbeitszeit kalkulieren')
    preview_ready = fields.Boolean(compute='_compute_preview')
    preview_status = fields.Char(compute='_compute_preview')
    preview_unit_vk = fields.Char(compute='_compute_preview')
    preview_total_vk = fields.Char(compute='_compute_preview')
    preview_minutes = fields.Float(compute='_compute_preview')

    @api.model_create_multi
    def create(self, vals_list):
        _check_manual_user(self.env)
        prepared = []
        for vals in vals_list:
            if set(vals) != {'source_id'} or type(vals['source_id']) is not int:
                raise AccessError(_('Die Ausgangswerte der Korrektur legt das System fest.'))
            source = self.env['sab.project.bom.line'].browse(vals['source_id']).exists()
            if not source:
                raise ValidationError(_('Das Zusatzmaterial ist nicht mehr vorhanden.'))
            _origin, review, line, _sale, snapshot = _correction_scope(source)
            prepared.append({
                'source_id': source.id, 'line_id': line.id, 'snapshot': snapshot,
                'technical_product_id': (source.odoo_product_id or source.product_id.odoo_product_id).id,
                'old_description': line.description, 'description': line.description,
                'work_minutes': line.unit_total_minutes, 'confirm_time': False,
                'old_minutes': line.unit_total_minutes,
                'old_unit_vk': _money(review.currency_id, line.unit_recommended_net_price),
                'old_total_vk': _money(review.currency_id, line.recommended_net_price),
            })
        return super().create(prepared)

    def write(self, vals):
        if set(vals) - {'description', 'work_minutes', 'confirm_time'}:
            raise AccessError(_('Nur Angebotstext und Arbeitszeit können geändert werden.'))
        if 'work_minutes' in vals and (vals['work_minutes'] or 'confirm_time' not in vals):
            vals = dict(vals, confirm_time=False)
        return super().write(vals)

    @api.onchange('work_minutes')
    def _onchange_work_minutes(self):
        if self.work_minutes:
            self.confirm_time = False

    def _validated_preview(self):
        _origin, review, line, sale, snapshot = _correction_scope(self.source_id)
        if self.line_id != line or snapshot != self.snapshot:
            raise ValidationError(_('Die Nachtragsposition hat sich geändert. Bitte die Korrektur erneut öffnen.'))
        if not (self.description or '').strip():
            raise ValidationError(_('Bitte einen Angebotstext eingeben.'))
        text = self.description.strip() if self.description != line.description else line.description
        if self.work_minutes == line.unit_total_minutes:
            if text == line.description:
                raise ValidationError(_('Bitte den Angebotstext oder die Arbeitszeit ändern.'))
            # A previously confirmed zero duration is valid. Do not recalculate
            # the price or require a second time decision for a wording change.
            preview = (line.unit_material_purchase, line.quantity,
                       line.unit_recommended_net_price, line.recommended_net_price)
        else:
            _text, minutes = _manual_values(text, self.work_minutes, self.confirm_time)
            preview = _price_for_time(line, minutes)
        return review, line, sale, text, preview

    @api.depends('description', 'work_minutes', 'confirm_time', 'line_id', 'source_id', 'snapshot')
    @api.depends_context('uid', 'company')
    def _compute_preview(self):
        for wizard in self:
            wizard.preview_ready = False
            wizard.preview_status = False
            wizard.preview_unit_vk = False
            wizard.preview_total_vk = False
            wizard.preview_minutes = 0.0
            try:
                review, _line, _sale, _text, preview = wizard._validated_preview()
                wizard.preview_unit_vk = _money(review.currency_id, preview[2])
                wizard.preview_total_vk = _money(review.currency_id, preview[3])
                wizard.preview_minutes = preview[1] * wizard.work_minutes
                wizard.preview_ready = True
            except (ValidationError, AccessError) as error:
                wizard.preview_status = str(error)

    def action_apply(self):
        self.ensure_one()
        _check_manual_user(self.env)
        self.check_access('write')
        with self.env.cr.savepoint():
            self.env.flush_all()
            cr = self.env.cr
            cr.execute('SELECT id FROM sab_purchase_ntg_time_correction WHERE id = %s FOR UPDATE', [self.id])
            self.invalidate_recordset()
            origin, review, line, sale, _snapshot = _correction_scope(self.source_id)
            (origin | review)._sab_lock_bom_order()
            _acquire_billing_gates(cr, origin.ids)
            cr.execute('SELECT id FROM sab_offer_calculation_line WHERE id = %s FOR UPDATE', [line.id])
            cr.execute('SELECT id FROM sab_offer_calculation_component WHERE offer_calculation_line_id = %s ORDER BY id FOR UPDATE', [line.id])
            _lock_ntg_source_rows(self.source_id | self.source_id.source_cabinet_line_id)
            cr.execute('SELECT id FROM sale_order_line WHERE id = %s FOR UPDATE', [sale.id])
            self.env.invalidate_all(flush=False)
            review, line, sale, text, preview = self._validated_preview()
            time_changed = self.work_minutes != line.unit_total_minutes
            values, sale_values = {}, {}
            if text != line.description:
                values['description'] = text
                sale_values['name'] = text
            if time_changed:
                # Only a new labor calculation needs a new registered project price.
                number = self.env['sab.project.lv.mapping'].next_ntg_number(review.sab_project_id)
                values.update(dict.fromkeys(BINDING_FIELDS, False))
                values.update(lv_position='NTG %s' % number, unit_total_minutes=self.work_minutes,
                              unit_mechanical_minutes=0.0, unit_wiring_minutes=0.0, unit_testing_minutes=0.0)
            # Strictly server-built fields on one locked, checked draft row. Use
            # the base ORM writer as in _sab_bind_project_prices to avoid a new
            # catalogue snapshot or rebuilding unrelated native sale lines.
            models.Model.write(line, values)
            if time_changed:
                line._sab_bind_project_prices()
                sale_values['price_unit'] = line.unit_recommended_net_price
            _assert_ntg_transferred_price(line, preview)
            sale.write(sale_values)
            _correction_scope(self.source_id)
            # A salesperson may invalidate, never read or create, the manager's
            # checked scope. Reverting the wording must not restore old evidence.
            if review.sudo()[_PROPOSAL]:
                token = _APPROVAL_WRITE.set(True)
                try:
                    review.sudo().write({_PROPOSAL: False})
                finally:
                    _APPROVAL_WRITE.reset(token)
            review.invalidate_recordset(['sab_purchase_ntg_commercial_html'])
            return self.env['sab.calculation.item.line']._sab_ntg_open_review(review)
