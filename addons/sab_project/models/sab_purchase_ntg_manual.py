"""Explicit manual single-material fallback for purchasing NTG reviews."""
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command, Domain

from .sab_native_stock_extra import _check_purchase_ntg_review
from .sab_purchase_ntg_scope import review_has_active_material
from .sab_purchase_ntg_calculation import _exact_ntg_quantity, _assert_ntg_transferred_price


_PRICING_FIELDS = (
    'sab_price_rounding_version', 'sab_additional_order_factor', 'sab_material_factor',
    'sab_aux_material_factor', 'sab_hourly_rate', 'sab_time_factor', 'sab_difficulty_factor',
    'sab_packaging_factor', 'sab_skonto_factor', 'sab_margin_factor', 'sab_rebate_factor',
)


def _manual_pricing_snapshot(review):
    return [review.id, review.currency_id.id, review.currency_id.rounding,
            *[review[key] for key in _PRICING_FIELDS]]


def _manual_check_pricing_snapshot(wizard, review):
    if wizard.pricing_snapshot != _manual_pricing_snapshot(review):
        raise ValidationError(_('Die Kalkulationsfaktoren wurden geändert. Bitte den Dialog erneut öffnen.'))


def _manual_values(description, minutes, confirmed):
    description = (description or '').strip()
    if not description:
        raise ValidationError(_('Bitte einen Angebotstext für den neuen Kalkulationsartikel eingeben.'))
    if not isfinite(minutes) or minutes < 0:
        raise ValidationError(_('Bitte eine gültige Arbeitszeit ab 0 Minuten eingeben.'))
    if minutes == 0 and not confirmed:
        raise ValidationError(_('Bitte Minuten je Einheit eingeben oder „Ohne Arbeitszeit kalkulieren“ auswählen.'))
    return description, minutes



def _manual_preview_values(Line, review, source, minutes):
    """Use the offer's real price compute without creating a catalogue article."""
    quantity = _exact_ntg_quantity(source.quantity, 1.0)
    price = source.unit_purchase_price
    if not isfinite(price) or price <= 0 or not isfinite(minutes) or minutes < 0:
        raise ValidationError(_('Ungültige Nachtragskosten oder Arbeitszeit.'))
    product = source.odoo_product_id or source.product_id.odoo_product_id
    line = Line.new({'order_id': review.id, 'line_type': 'item',
                     'odoo_product_id': product.id, 'quantity': quantity,
                     'sab_position_choice': 'new_ntg', 'is_ntg': True,
                     'sab_ntg_factor_v1': True, 'lv_position': False,
                     'unit_material_purchase': price, 'unit_auxiliary_purchase': 0.0,
                     'unit_mechanical_minutes': 0.0, 'unit_wiring_minutes': 0.0,
                     'unit_testing_minutes': 0.0, 'unit_total_minutes': minutes})
    preview = (price, quantity, line.unit_recommended_net_price, line.recommended_net_price)
    if not all(isfinite(n) and n > 0 for n in preview):
        raise ValidationError(_('Ungültiger Nachtragsverkaufspreis.'))
    if any(review.currency_id.compare_amounts(n, 0) <= 0 for n in preview[2:]):
        raise ValidationError(_('Der Nachtragsverkaufspreis ist nach Währungsrundung nicht positiv.'))
    return preview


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


class PurchaseNtgEmptyDraft(models.Model):
    _inherit = 'sale.order'

    sab_ntg_empty_draft = fields.Boolean(compute='_compute_ntg_empty_draft', compute_sudo=False)

    @api.depends('state', 'sab_purchase_ntg_review', 'sab_purchase_ntg_source_ids.sab_material_removed',
                 'sab_calculation_line_ids.sab_increase_material_id',
                 'sab_purchase_ntg_source_ids.source_cabinet_line_id.sab_material_removed')
    def _compute_ntg_empty_draft(self):
        for review in self:
            review.sab_ntg_empty_draft = bool(review.sab_purchase_ntg_review and review.state == 'draft'
                and not review_has_active_material(review))


class PurchaseNtgManualSource(models.Model):
    _inherit = 'sab.project.bom.line'

    def _sab_ntg_unpriced_source(self):
        self.ensure_one()
        _manual_source_review(self)
        if self.sab_purchase_ntg_calculation_ids:
            raise ValidationError(_('Für dieses Zusatzmaterial ist bereits eine Nachtragsposition vorhanden.'))

    def action_sab_open_ntg_catalogue(self):
        self._sab_ntg_unpriced_source()
        return {'type': 'ir.actions.act_window', 'name': _('Kalkulationsdatenbank · %s') % self.sab_cabinet_label,
                'res_model': 'sab.calculation.item', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.sab_ntg_catalogue_list').id, 'list')],
                'search_view_id': (self.env.ref('sab_project.sab_ntg_catalogue_search').id, 'search'),
                'domain': [('active', '=', True)], 'target': 'new',
                'context': {'sab_ntg_source_id': self.id}}

    def action_sab_manual_purchase_ntg(self):
        return self._sab_open_ntg_manual()

    def _sab_open_ntg_manual(self, template=None):
        self._sab_ntg_unpriced_source()
        vals = {'source_id': self.id, 'work_minutes': 0.0, 'confirm_time': False}
        if template:
            template.check_access('read')
            vals.update(template_id=template.id, description=template.quotation_text or template.name,
                        work_minutes=template.total_time_minutes)
        wizard = self.env['sab.purchase.ntg.manual'].create(vals)
        return {'type': 'ir.actions.act_window', 'name': _('Manuelle Nachtragskalkulation'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}


class PurchaseNtgCatalogue(models.Model):
    _inherit = 'sab.calculation.item'

    sab_ntg_lookup = fields.Char(string='Artikel, Nummer oder Suchbegriff',
        compute='_compute_ntg_lookup', search='_search_ntg_lookup')

    @api.depends('name')
    def _compute_ntg_lookup(self):
        for item in self:
            item.sab_ntg_lookup = item.name

    def _search_ntg_lookup(self, operator, value):
        if operator not in ('ilike', 'like', '=ilike', '=like') or not isinstance(value, str):
            return NotImplemented
        return Domain.OR(Domain(key, operator, value) for key in (
            'calculation_number', 'name', 'quotation_text', 'standard_odoo_product_id.default_code',
            'product_line_ids.odoo_product_id.default_code', 'product_line_ids.product_id.odoo_product_id.default_code',
            *('search_term_%02d' % n for n in range(1, 21))))

    def _sab_catalogue_source(self):
        source_id = self.env.context.get('sab_ntg_source_id')
        if type(source_id) is not int or source_id <= 0:
            raise ValidationError(_('Bitte die Kalkulationsdatenbank aus der Nachtragsposition öffnen.'))
        source = self.env['sab.project.bom.line'].browse(source_id).exists()
        if not source:
            raise ValidationError(_('Das Zusatzmaterial existiert nicht mehr.'))
        source._sab_ntg_unpriced_source()
        return source

    def action_sab_ntg_exact_matches(self):
        source = self._sab_catalogue_source()
        action = source.action_sab_find_purchase_ntg_calculation_items()
        if not self.env[action['res_model']].search_count(action['domain'], limit=1):
            raise ValidationError(_('Kein Artikel ist mit diesem Produkt verknüpft. Bitte einen Kalkulationsartikel als Vorlage auswählen.'))
        return action

    def action_sab_ntg_choose_item(self):
        self.ensure_one()
        self.check_access('read')
        source = self._sab_catalogue_source()
        if not self.active:
            raise ValidationError(_('Der Kalkulationsartikel ist archiviert.'))
        # Only the existing exact-material path may reuse a live catalogue item's
        # component links. For all other items prepare an editable time/text copy.
        exact = source.action_sab_find_purchase_ntg_calculation_items()
        candidate = self.env[exact['res_model']].search(
            exact['domain'] + [('calculation_item_id', '=', self.id)], limit=1)
        if candidate and candidate.sab_purchase_ntg_preview_total_vk:
            exact['domain'] = [('id', '=', candidate.id)]
            return exact
        return source._sab_open_ntg_manual(template=self)


class PurchaseNtgManual(models.TransientModel):
    _name = 'sab.purchase.ntg.manual'
    _description = 'Manuelle Einkaufs-Nachtragskalkulation'

    source_id = fields.Many2one('sab.project.bom.line', required=True, readonly=True, ondelete='cascade')
    template_id = fields.Many2one('sab.calculation.item', string='Vorlage', readonly=True, ondelete='set null')
    source_snapshot = fields.Json(readonly=True, copy=False)
    pricing_snapshot = fields.Json(readonly=True, copy=False)
    review_id = fields.Many2one(related='source_id.sab_purchase_ntg_revision_id', readonly=True)
    cabinet_id = fields.Many2one(related='source_id.source_cabinet_bom_id', readonly=True)
    product_id = fields.Many2one('product.product', compute='_compute_product_id', readonly=True)
    quantity = fields.Float(related='source_id.quantity', readonly=True)
    unit = fields.Selection(related='source_id.unit', readonly=True)
    unit_ek = fields.Float(related='source_id.unit_purchase_price', readonly=True)
    description = fields.Char(string='Angebotstext / neuer Kalkulationsartikel', required=True)
    work_minutes = fields.Float(string='Minuten je Einheit', default=0.0)
    confirm_time = fields.Boolean(string='Ohne Arbeitszeit kalkulieren', default=False)
    result_line_id = fields.Many2one('sab.offer.calculation.line', readonly=True, copy=False, ondelete='set null')

    preview_ready = fields.Boolean(compute='_compute_manual_preview', compute_sudo=False)
    preview_status = fields.Char(string='Preisvorschau', compute='_compute_manual_preview', compute_sudo=False)
    preview_total_minutes = fields.Float(string='Minuten gesamt', compute='_compute_manual_preview', compute_sudo=False)
    preview_unit_vk = fields.Char(string='NTG-VK netto je Einheit', compute='_compute_manual_preview', compute_sudo=False)
    preview_total_vk = fields.Char(string='NTG-VK netto gesamt', compute='_compute_manual_preview', compute_sudo=False)

    @api.onchange('work_minutes')
    def _onchange_manual_work_minutes(self):
        if self.work_minutes:
            self.confirm_time = False

    @api.depends('source_id', 'source_snapshot', 'pricing_snapshot', 'description', 'work_minutes',
                 'confirm_time', 'result_line_id', 'source_id.quantity', 'source_id.unit_purchase_price',
                 'source_id.unit', 'source_id.bom_id', 'source_id.source_cabinet_bom_id',
                 'source_id.source_cabinet_line_id', 'source_id.odoo_product_id',
                 'source_id.product_id.odoo_product_id', 'source_id.supplier_product_id',
                 'source_id.optional', 'source_id.sab_material_removed', 'source_id.sab_extra_material_usage',
                 'source_id.note', 'source_id.sab_purchase_ntg_calculation_ids',
                 'source_id.sab_purchase_ntg_revision_id',
                 *('source_id.sab_purchase_ntg_revision_id.' + key for key in (
                     *_PRICING_FIELDS, 'currency_id', 'currency_id.rounding')))
    @api.depends_context('uid', 'company')
    def _compute_manual_preview(self):
        for wizard in self:
            wizard.preview_ready = False
            wizard.preview_status = _('Kein Zusatzmaterial ausgewählt.')
            wizard.preview_total_minutes = False
            wizard.preview_unit_vk = False
            wizard.preview_total_vk = False
            if wizard.result_line_id:
                wizard.preview_status = _('Bereits übernommen')
                continue
            if not wizard.source_id:
                continue
            wizard.preview_status = _('Prüfen')
            try:
                _description, minutes = _manual_values(wizard.description, wizard.work_minutes, wizard.confirm_time)
                source = wizard.source_id
                _origin, review = _manual_source_review(source)
                if source.sab_purchase_ntg_calculation_ids:
                    wizard.preview_status = _('Bereits in einem anderen Dialog übernommen')
                    continue
                if wizard.source_snapshot != _manual_snapshot(source):
                    raise ValidationError(_('Der Materialstand wurde geändert. Bitte den Dialog erneut öffnen.'))
                _manual_check_pricing_snapshot(wizard, review)
                _ek, quantity, unit_vk, total_vk = _manual_preview_values(
                    self.env['sab.offer.calculation.line'], review, source, minutes)
                currency = review.currency_id
                wizard.preview_total_minutes = quantity * minutes
                wizard.preview_unit_vk = '%.*f %s' % (currency.decimal_places, currency.round(unit_vk), currency.name)
                wizard.preview_total_vk = '%.*f %s' % (currency.decimal_places, currency.round(total_vk), currency.name)
                wizard.preview_status = _('Berechnet')
                wizard.preview_ready = True
            except AccessError:
                wizard.preview_status = _('Keine Berechtigung für diese Nachtragskalkulation.')
            except ValidationError as error:
                wizard.preview_status = str(error)

    @api.depends('source_id.odoo_product_id', 'source_id.product_id.odoo_product_id')
    def _compute_product_id(self):
        for wizard in self:
            wizard.product_id = wizard.source_id.odoo_product_id or wizard.source_id.product_id.odoo_product_id

    @api.model_create_multi
    def create(self, vals_list):
        _check_manual_user(self.env)
        protected = {'source_snapshot', 'pricing_snapshot', 'result_line_id'}
        if any(protected.intersection(vals) for vals in vals_list) or any(
                'default_' + key in self.env.context for key in protected):
            raise AccessError(_('Nachtragsquelle und Ergebnis werden ausschließlich serverseitig festgeschrieben.'))
        prepared = []
        for vals in vals_list:
            source = self.env['sab.project.bom.line'].browse(vals.get('source_id')).exists()
            if not source:
                raise ValidationError(_('Kein eindeutiges Zusatzmaterial ausgewählt.'))
            _origin, review = _manual_source_review(source)
            if source.sab_purchase_ntg_calculation_ids:
                raise ValidationError(_('Für dieses Zusatzmaterial ist bereits eine Nachtragsposition vorhanden.'))
            product = source.odoo_product_id or source.product_id.odoo_product_id
            prepared.append(dict(vals, source_snapshot=_manual_snapshot(source),
                                 pricing_snapshot=_manual_pricing_snapshot(review),
                                 description=vals.get('description') or product.display_name))
        return super().create(prepared)

    def write(self, vals):
        if {'source_id', 'template_id', 'source_snapshot', 'pricing_snapshot', 'result_line_id'}.intersection(vals):
            raise AccessError(_('Nachtragsquelle und Ergebnis sind festgeschrieben.'))
        if self.filtered('result_line_id'):
            raise ValidationError(_('Diese Nachtragskalkulation wurde bereits übernommen.'))
        if 'work_minutes' in vals and (vals['work_minutes'] or 'confirm_time' not in vals):
            vals = dict(vals, confirm_time=False)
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
                    return self.env['sab.calculation.item.line']._sab_ntg_open_review(review)
                raise ValidationError(_('Für dieses Zusatzmaterial ist bereits eine Nachtragsposition vorhanden.'))
            if self.result_line_id:
                raise ValidationError(_('Das Ergebnis ist nicht mehr eindeutig zugeordnet.'))
            _manual_check_pricing_snapshot(self, review)
            description, minutes = _manual_values(self.description, self.work_minutes, self.confirm_time)
            preview = _manual_preview_values(self.env['sab.offer.calculation.line'], review, source, minutes)
            # Deliberately create a new ordinary master item only on this explicit
            # action; do not mutate a shared article or bypass its normal ACL.
            values = _manual_item_values(source, description, minutes)
            if self.template_id:
                self.template_id.check_access('read')
                values['notes'] += '\n' + _('Vorlage für Text und Zeit: %s') % self.template_id.calculation_number
            item = self.env['sab.calculation.item'].create(values)
            candidate = item.product_line_ids.ensure_one()
            action = candidate.with_context(sab_ntg_source_id=source.id).action_sab_select_purchase_ntg_candidate()
            line = source.sab_purchase_ntg_selected_line_id
            if (not line or line.order_id != review or line.calculation_item_id != item
                    or line.sab_purchase_ntg_candidate_line_id != candidate
                    or abs(line.unit_total_minutes - minutes) > 1e-8
                    or abs(line.unit_material_purchase - source.unit_purchase_price) > 1e-8):
                raise ValidationError(_('Die neue Nachtragsposition stimmt nicht mit der manuellen Kalkulation überein.'))
            _assert_ntg_transferred_price(line, preview)
            super(PurchaseNtgManual, self).write({'result_line_id': line.id})
            return action
