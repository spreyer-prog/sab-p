"""Controlled transfer of purchased extra material into a guarded quotation draft."""
from contextvars import ContextVar
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_native_stock_extra import _check_purchase_ntg_review

_COPY_ORIGIN = ContextVar('sab_ntg_copy_origin', default=False)
_SELECT_SOURCE = ContextVar('sab_ntg_select_source', default=False)
_LINKS = {'sab_purchase_ntg_origin_line_id', 'sab_purchase_ntg_material_line_id',
          'sab_purchase_ntg_candidate_line_id'}


def _exact_ntg_quantity(material_qty, component_qty):
    if not all(isfinite(q) and q > 0 for q in (material_qty, component_qty)):
        raise ValidationError(_('Ungültige Material- oder Kalkulationsmenge.'))
    qty = round(material_qty / component_qty, 3)
    if not isfinite(qty) or qty <= 0 or abs(qty * component_qty - material_qty) > 1e-8:
        raise ValidationError(_('Die Materialmenge ist mit drei Nachkommastellen nicht exakt kalkulierbar.'))
    return qty


def _ntg_insert_sequence(rows, target):
    """Rows are sorted by (sequence, id). Never insert inside a component."""
    previous = None
    section = False
    for row_id, kind, sequence in rows:
        if previous is None:
            if row_id == target and kind == 'cabinet':
                previous = sequence
            continue
        if kind == 'cabinet':
            break
        if kind == 'cabinet_end':
            if not section and previous < sequence:
                return sequence - 1
            break
        if kind == 'section':
            section = True
        elif kind == 'section_end':
            section = False
        previous = sequence
    raise ValidationError(_('Der zugeordnete Verteiler benötigt eine eindeutige freie Position vor seinem Ende.'))


class NativeExtraNtgCopy(models.TransientModel):
    _inherit = 'sab.native.stock.extra'

    def _sab_purchase_ntg_review_for_extra(self, package, cabinet, order):
        token = _COPY_ORIGIN.set(package._sab_purchase_workflow_order().id)
        try:
            return super()._sab_purchase_ntg_review_for_extra(package, cabinet, order)
        finally:
            _COPY_ORIGIN.reset(token)


class PurchaseNtgCalculationLine(models.Model):
    _inherit = 'sab.offer.calculation.line'

    sab_purchase_ntg_origin_line_id = fields.Many2one('sab.offer.calculation.line',
        string='Kopierte beauftragte Position', copy=False, readonly=True, index=True, ondelete='restrict')
    sab_purchase_ntg_material_line_id = fields.Many2one('sab.project.bom.line',
        string='Zusätzliches Einkaufs-Material', copy=False, readonly=True, index=True, ondelete='restrict')
    sab_purchase_ntg_candidate_line_id = fields.Many2one('sab.calculation.item.line',
        string='Ausgewählter Kalkulationstreffer', copy=False, readonly=True, ondelete='set null')
    _purchase_ntg_origin_unique = models.Constraint('UNIQUE(order_id, sab_purchase_ntg_origin_line_id)',
        'Die beauftragte Position wurde bereits in diese Revision übernommen.')
    _purchase_ntg_material_unique = models.Constraint('UNIQUE(sab_purchase_ntg_material_line_id)',
        'Das zusätzliche Material besitzt bereits eine Nachtragsposition.')

    def copy_data(self, default=None):
        values_list = super().copy_data(default)
        if _COPY_ORIGIN.get():
            for row, values in zip(self, values_list, strict=True):
                if values is not None and row.order_id.id == _COPY_ORIGIN.get():
                    values['sab_purchase_ntg_origin_line_id'] = row.id
        return values_list

    @api.model_create_multi
    def create(self, vals_list):
        if any('default_' + key in self.env.context for key in _LINKS):
            raise AccessError(_('Nachtragsverweise dürfen nicht über Kontext gesetzt werden.'))
        for vals in vals_list:
            order = self.env['sale.order'].browse(vals.get('order_id')).exists()
            if 'sab_purchase_ntg_origin_line_id' in vals:
                source = self.browse(vals['sab_purchase_ntg_origin_line_id']).exists()
                if (not _COPY_ORIGIN.get() or not source or source.order_id.id != _COPY_ORIGIN.get()
                        or order.sab_revision_of_id != source.order_id):
                    raise AccessError(_('Der Kopierursprung darf nur bei der technischen Revision gesetzt werden.'))
            if {'sab_purchase_ntg_material_line_id', 'sab_purchase_ntg_candidate_line_id'}.intersection(vals):
                if (not _SELECT_SOURCE.get() or vals.get('sab_purchase_ntg_material_line_id') != _SELECT_SOURCE.get()
                        or not order.sab_purchase_ntg_review or not vals.get('sab_purchase_ntg_candidate_line_id')):
                    raise AccessError(_('Nachtragsmaterial wird nur über die kontrollierte Kalkulationsauswahl übernommen.'))
        return super().create(vals_list)

    def write(self, vals):
        if _LINKS.intersection(vals):
            raise AccessError(_('Nachtragsverweise sind festgeschrieben.'))
        if not _SELECT_SOURCE.get():
            protected = {'order_id', 'line_type', 'quantity', 'calculation_item_id', 'odoo_product_id',
                         'parent_cabinet_id', 'parent_section_id', 'lv_position', 'is_ntg',
                         'sab_position_choice', 'component_snapshot_ids', 'unit_material_purchase',
                         'unit_auxiliary_purchase', 'unit_total_minutes', 'unit_mechanical_minutes',
                         'unit_wiring_minutes', 'unit_testing_minutes', 'sequence'}
            if protected.intersection(vals) and self.filtered('sab_purchase_ntg_material_line_id'):
                raise ValidationError(_('Die zugeordnete Nachtragsposition muss über einen abgestimmten Korrekturvorgang geändert werden.'))
            for line in self.filtered(lambda row: row.sab_purchase_ntg_origin_line_id and row.line_type == 'cabinet'):
                if {'order_id', 'line_type', 'description'}.intersection(vals):
                    raise ValidationError(_('Der kopierte Verteiler ist als Nachtragsursprung festgeschrieben.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda row: row.sab_purchase_ntg_origin_line_id or row.sab_purchase_ntg_material_line_id):
            raise ValidationError(_('Verknüpfte Nachtragspositionen bleiben nachvollziehbar.'))
        return super().unlink()


class PurchaseNtgMaterialSelection(models.Model):
    _inherit = 'sab.project.bom.line'

    sab_purchase_ntg_calculation_ids = fields.One2many('sab.offer.calculation.line',
        'sab_purchase_ntg_material_line_id', readonly=True, copy=False)
    sab_purchase_ntg_selected_line_id = fields.Many2one('sab.offer.calculation.line',
        string='Nachtragsposition', compute='_compute_purchase_ntg_selection')
    sab_purchase_ntg_selected_total = fields.Float(string='NTG-VK netto gesamt',
        compute='_compute_purchase_ntg_selection', digits='Product Price')

    @api.depends('sab_purchase_ntg_calculation_ids', 'sab_purchase_ntg_calculation_ids.recommended_net_price')
    def _compute_purchase_ntg_selection(self):
        for row in self:
            selected = row.sab_purchase_ntg_calculation_ids[:1]
            row.sab_purchase_ntg_selected_line_id = selected
            row.sab_purchase_ntg_selected_total = selected.recommended_net_price if selected else 0.0

    def action_sab_find_purchase_ntg_calculation_items(self):
        action = super().action_sab_find_purchase_ntg_calculation_items()
        action['context']['sab_ntg_source_id'] = self.id
        return action


class PurchaseNtgCandidateSelection(models.Model):
    _inherit = 'sab.calculation.item.line'

    def action_sab_select_purchase_ntg_candidate(self):
        self.ensure_one()
        self.check_access('read')
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sales_team.group_sale_salesman')):
            raise AccessError(_('Die Nachtragskalkulation benötigt Vertriebsrechte.'))
        source_id = self.env.context.get('sab_ntg_source_id')
        if type(source_id) is not int or source_id <= 0:
            raise ValidationError(_('Kein eindeutiges Zusatzmaterial ausgewählt.'))
        source = self.env['sab.project.bom.line'].browse(source_id).exists()
        if not source:
            raise ValidationError(_('Das Zusatzmaterial existiert nicht mehr.'))
        source.check_access('read')
        revision = source.sab_purchase_ntg_revision_id
        if not revision or not revision.sab_purchase_ntg_review:
            raise ValidationError(_('Kein technischer Nachtragsentwurf zugeordnet.'))
        revision.check_access('write')
        origin = revision.sab_revision_of_id
        origin.check_access('read')
        with self.env.cr.savepoint():
            (origin | revision)._sab_lock_bom_order()
            self.env.cr.execute('SELECT id FROM sab_project_bom_line WHERE id = %s FOR UPDATE', [source.id])
            source.invalidate_recordset()
            (origin | revision).invalidate_recordset()
            _check_purchase_ntg_review(origin, revision)
            cabinet = source.source_cabinet_bom_id
            physical = source.source_cabinet_line_id
            product = source.odoo_product_id or source.product_id.odoo_product_id
            if (source.sab_purchase_ntg_revision_id != revision or source.sab_extra_material_usage != 'ntg'
                    or origin.sab_purchase_ntg_open_review_id != revision or origin.state not in ('sale', 'done')
                    or origin.sab_offer_release_state != 'released' or revision.company_id != self.env.company
                    or revision.currency_id != revision.company_id.currency_id
                    or source.bom_id.bom_scope != 'procurement' or source.bom_id.order_id != origin
                    or cabinet.order_id != origin or cabinet not in source.bom_id.source_cabinet_bom_ids
                    or not physical or physical.bom_id != cabinet or physical.sab_extra_material_usage != 'ntg'
                    or physical.sab_material_removed or physical.optional
                    or (physical.odoo_product_id or physical.product_id.odoo_product_id) != product
                    or physical.unit != source.unit or physical.quantity != source.quantity
                    or physical.unit_purchase_price != source.unit_purchase_price
                    or source.sab_material_removed or source.optional or not product
                    or not isfinite(source.unit_purchase_price) or source.unit_purchase_price <= 0):
                raise ValidationError(_('Zusatzmaterial, Angebot, Währung oder Verteiler sind nicht eindeutig kalkulierbar.'))
            requirement = self.env['sab.purchase.requirement'].search([('bom_line_id', '=', source.id), ('state', '!=', 'cancel')])
            if (len(requirement) != 1 or requirement.quantity != source.quantity
                    or requirement.unit != source.unit or requirement.odoo_product_id != product
                    or requirement.unit_purchase_price != source.unit_purchase_price):
                raise ValidationError(_('Materialbedarf und Einkaufspreis sind nicht mehr eindeutig abgestimmt.'))
            Line = self.env['sab.offer.calculation.line']
            selected = Line.search([('sab_purchase_ntg_material_line_id', '=', source.id)])
            if selected:
                if selected.order_id != revision or selected.sab_purchase_ntg_candidate_line_id != self:
                    raise ValidationError(_('Für das Zusatzmaterial ist bereits eine andere Kalkulationsposition gespeichert.'))
                return self._sab_ntg_open_review(revision)
            item = self.calculation_item_id
            normal = item.product_line_ids.filtered(lambda row: row.position_type == 'normal')
            if (not item.active or normal != self or self.optional or self.fixed_quantity
                    or (self.odoo_product_id or self.product_id.odoo_product_id) != product or self.unit != source.unit):
                raise ValidationError(_('Nur ein eindeutiger Materialtreffer ohne weitere Normalpositionen, Festmenge oder Einheitenwechsel kann direkt übernommen werden. Bitte komplexen Nachtrag separat prüfen.'))
            quantity = _exact_ntg_quantity(source.quantity, self.quantity)
            headers = revision.sab_calculation_line_ids.filtered(lambda row: row.line_type == 'cabinet'
                and row.sab_purchase_ntg_origin_line_id == cabinet.cabinet_line_id)
            if len(headers) != 1:
                raise ValidationError(_('Der ursprüngliche Verteiler ist nicht eindeutig in der Revision verknüpft.'))
            rows = revision.sab_calculation_line_ids.sorted(key=lambda row: (row.sequence, row.id))
            sequence = _ntg_insert_sequence([(row.id, row.line_type, row.sequence) for row in rows], headers.id)
            components = Line._component_commands(item)
            if len(components) != 1 or components[0][2].get('source_calculation_line_id') != self.id:
                raise ValidationError(_('Die Materialzusammensetzung muss vor der Übernahme separat geprüft werden.'))
            component = dict(components[0][2], unit_purchase_price=source.unit_purchase_price,
                             supplier_product_id=source.supplier_product_id.id or False)
            token = _SELECT_SOURCE.set(source.id)
            try:
                line = Line.create({'order_id': revision.id, 'line_type': 'item', 'sequence': sequence,
                    'parent_cabinet_id': headers.id, 'calculation_item_id': item.id,
                    'quantity': quantity, 'sab_position_choice': 'new_ntg', 'is_ntg': True,
                    'unit_material_purchase': source.unit_purchase_price * self.quantity,
                    'component_snapshot_ids': [Command.create(component)],
                    'sab_purchase_ntg_material_line_id': source.id, 'sab_purchase_ntg_candidate_line_id': self.id})
                if (line.parent_cabinet_id != headers or line.parent_section_id or not line.is_ntg
                        or not (line.lv_position or '').startswith('NTG ') or not line.sab_ntg_factor_v1):
                    raise ValidationError(_('Die Nachtragsposition wurde nicht eindeutig im Verteiler kalkuliert.'))
            finally:
                _SELECT_SOURCE.reset(token)
        return self._sab_ntg_open_review(revision)

    @staticmethod
    def _sab_ntg_open_review(revision):
        return {'type': 'ir.actions.act_window', 'name': _('Technischer Nachtragsentwurf'),
                'res_model': 'sale.order', 'res_id': revision.id, 'view_mode': 'form', 'target': 'current'}
