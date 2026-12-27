"""Controlled transfer of purchased extra material into a guarded quotation draft."""
from contextvars import ContextVar
from math import fsum, isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_native_stock_extra import _check_purchase_ntg_review

_COPY_ORIGIN = ContextVar('sab_ntg_copy_origin', default=False)
_SELECT_SOURCE = ContextVar('sab_ntg_select_source', default=False)
_LINKS = {'sab_purchase_ntg_origin_line_id', 'sab_purchase_ntg_material_line_id',
          'sab_purchase_ntg_candidate_line_id'}


def _same_material_component_quantity(rows, product, unit, quantity_field):
    """Only one actual material identity; sum all proportional occurrences."""
    quantities = []
    for component in rows:
        quantity = getattr(component, quantity_field)
        if (component.position_type != 'normal' or component.optional or component.fixed_quantity
                or (component.odoo_product_id or component.product_id.odoo_product_id) != product
                or component.unit != unit or not isfinite(quantity) or quantity <= 0):
            raise ValidationError(_('Nur proportionale Normalpositionen desselben Artikels und derselben Einheit können direkt übernommen werden.'))
        quantities.append(quantity)
    if not quantities:
        raise ValidationError(_('Keine eindeutige Materialzusammensetzung vorhanden.'))
    try:
        total = fsum(quantities)
    except OverflowError as error:
        raise ValidationError(_('Ungültige Gesamtmaterialmenge.')) from error
    if not isfinite(total) or total <= 0:
        raise ValidationError(_('Ungültige Gesamtmaterialmenge.'))
    return total


def _exact_ntg_quantity(material_qty, component_qty):
    if not all(isfinite(q) and q > 0 for q in (material_qty, component_qty)):
        raise ValidationError(_('Ungültige Material- oder Kalkulationsmenge.'))
    qty = round(material_qty / component_qty, 3)
    if not isfinite(qty) or qty <= 0 or abs(qty * component_qty - material_qty) > 1e-8:
        raise ValidationError(_('Die Materialmenge ist mit drei Nachkommastellen nicht exakt kalkulierbar.'))
    return qty



def _ntg_preview_values(Line, revision, item, source_price, component_quantity, quantity):
    """Use the real unbound offer-line price compute on an unsaved record."""
    if not all(isfinite(n) and n > 0 for n in (source_price, component_quantity, quantity)):
        raise ValidationError(_('Ungültige Nachtragskosten oder Kalkulationsmenge.'))
    material_ek = source_price * component_quantity
    if not isfinite(material_ek) or material_ek <= 0:
        raise ValidationError(_('Ungültige Nachtragskosten oder Kalkulationsmenge.'))
    values = dict(Line._snapshot_values(item), order_id=revision.id,
                  line_type='item', calculation_item_id=item.id, quantity=quantity,
                  sab_position_choice='new_ntg', is_ntg=True, sab_ntg_factor_v1=True,
                  unit_material_purchase=material_ek, lv_position=False)
    if (values['unit_auxiliary_purchase'] or not isfinite(values['unit_total_minutes'])
            or values['unit_total_minutes'] < 0):
        raise ValidationError(_('Die Nachtragskalkulation benötigt eine separate Prüfung.'))
    line = Line.new(values)
    unit_vk, total_vk = line.unit_recommended_net_price, line.recommended_net_price
    if not all(isfinite(amount) and amount > 0 for amount in (unit_vk, total_vk)):
        raise ValidationError(_('Ungültiger Nachtragsverkaufspreis.'))
    if any(revision.currency_id.compare_amounts(amount, 0) <= 0 for amount in (unit_vk, total_vk)):
        raise ValidationError(_('Der Nachtragsverkaufspreis ist nach Währungsrundung nicht positiv.'))
    return material_ek, quantity, unit_vk, total_vk


def _assert_ntg_transferred_price(line, preview):
    """A new selected line must reproduce the current, independently computed preview."""
    expected_ek, expected_qty, expected_unit, expected_total = preview
    actual = (line.unit_material_purchase, line.quantity,
              line.unit_recommended_net_price, line.recommended_net_price)
    if not all(isfinite(n) and n > 0 for n in (*preview, *actual)):
        raise ValidationError(_('Ungültige Nachtragskosten, Kalkulationsmenge oder Verkaufspreise.'))
    currency = line.currency_id
    if (abs(line.quantity - expected_qty) > 1e-8
            or line.unit_auxiliary_purchase
            or any(currency.compare_amounts(a, b) != 0 for a, b in (
                (actual[0], expected_ek), (actual[2], expected_unit), (actual[3], expected_total)))
            or any(currency.compare_amounts(a, 0) <= 0 for a in actual[2:])):
        raise ValidationError(_('Die erzeugte Nachtragsposition weicht von der aktuellen Kalkulation ab. Bitte den Kalkulationstreffer prüfen.'))


def _ntg_requirement_source_matches(requirement, source, product):
    # Engineering can now record the supplement before procurement handover.
    # A missing demand is valid only on a released, still unhanded package.
    if not requirement:
        package = source.bom_id
        return bool(getattr(package, 'purchase_release_state', None) == 'not_released'
                    and package.state == 'released' and package.bom_scope == 'procurement'
                    and not package.purchase_requirement_ids
                    and source.source_cabinet_bom_id.sab_handover_package_id == package)
    return bool(len(requirement) == 1 and not requirement.optional
                and requirement.bom_id == source.bom_id
                and requirement.quantity == source.quantity
                and requirement.unit == source.unit
                and requirement.odoo_product_id == product
                and requirement.unit_purchase_price == source.unit_purchase_price)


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

    sab_purchase_ntg_candidate_material_quantity = fields.Float(
        string='Gesamtmaterial je Kalkulationseinheit', digits=(16, 3),
        compute='_compute_purchase_ntg_candidate_scope')
    sab_purchase_ntg_candidate_direct = fields.Boolean(
        string='Eindeutiger Materialtreffer', compute='_compute_purchase_ntg_candidate_scope')

    @api.depends('odoo_product_id', 'product_id.odoo_product_id', 'unit',
                 'calculation_item_id.active', 'calculation_item_id.product_line_ids',
                 'calculation_item_id.product_line_ids.position_type',
                 'calculation_item_id.product_line_ids.odoo_product_id',
                 'calculation_item_id.product_line_ids.product_id.odoo_product_id',
                 'calculation_item_id.product_line_ids.quantity',
                 'calculation_item_id.product_line_ids.unit',
                 'calculation_item_id.product_line_ids.optional',
                 'calculation_item_id.product_line_ids.fixed_quantity')
    def _compute_purchase_ntg_candidate_scope(self):
        for candidate in self:
            item = candidate.calculation_item_id
            product = candidate.odoo_product_id or candidate.product_id.odoo_product_id
            quantity = 0.0
            direct = False
            if (product and item.active and candidate.position_type == 'normal'
                    and not item.product_line_ids.filtered(lambda row: row.position_type == 'auxiliary_material')):
                normal = item.product_line_ids.filtered(lambda row: row.position_type == 'normal')
                try:
                    quantity = _same_material_component_quantity(normal, product, candidate.unit, 'quantity')
                    direct = True
                except ValidationError:
                    pass
            candidate.sab_purchase_ntg_candidate_material_quantity = quantity
            candidate.sab_purchase_ntg_candidate_direct = direct


    sab_purchase_ntg_project_references = fields.Text(
        string='Projektpositionen / LV (Referenz)', compute='_compute_purchase_ntg_references',
        compute_sudo=False, groups='sales_team.group_sale_salesman,base.group_system',
        help='Freigegebene Angebote und Aufträge mit diesem Kalkulationsartikel und '
             'demselben Material im gespeicherten Stand. Kein LV-Preis wird übernommen.')

    @api.depends_context('sab_ntg_source_id', 'uid', 'company')
    @api.depends('calculation_item_id', 'odoo_product_id', 'product_id.odoo_product_id',
                 'position_type', 'unit')
    def _compute_purchase_ntg_references(self):
        for candidate in self:
            candidate.sab_purchase_ntg_project_references = False
        source_id = self.env.context.get('sab_ntg_source_id')
        if (not self or type(source_id) is not int or source_id <= 0
                or not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                        or self.env.user.has_group('sales_team.group_sale_salesman'))):
            return
        try:
            source = self.env['sab.project.bom.line'].browse(source_id).exists()
            if not source:
                return
            source.check_access('read')
            revision = source.sab_purchase_ntg_revision_id
            if not revision:
                return
            revision.check_access('read')
            origin = revision.sab_revision_of_id
            if not origin or not revision.sab_purchase_ntg_review:
                return
            origin.check_access('read')
            _check_purchase_ntg_review(origin, revision)
            product = self._sab_ntg_checked_source_product(source, origin, revision)
            eligible = self.filtered(lambda candidate: candidate.position_type == 'normal'
                and candidate.unit == source.unit
                and (candidate.odoo_product_id or candidate.product_id.odoo_product_id) == product)
            if not eligible:
                return
            references = eligible._sab_ntg_reference_labels(origin, product, source.unit)
        except (AccessError, ValidationError):
            # The selection still works when prior quotations are inaccessible.
            return
        for candidate in eligible:
            labels = references.get(candidate.calculation_item_id.id, ())
            candidate.sab_purchase_ntg_project_references = '\n'.join(labels) or False

    def _sab_ntg_reference_labels(self, origin, product, unit):
        """Read visible released positions in one batch. Never reuse their prices."""
        origin.sab_project_id.check_access('read')
        orders = self.env['sale.order'].search([
            ('sab_project_id', '=', origin.sab_project_id.id),
            ('company_id', '=', origin.company_id.id),
            ('partner_id.commercial_partner_id', '=', origin.partner_id.commercial_partner_id.id),
            ('currency_id', '=', origin.currency_id.id), ('state', '!=', 'cancel'),
            ('sab_offer_release_state', '=', 'released'), ('sab_purchase_ntg_review', '=', False),
        ])
        if not orders:
            return {}
        # Separate order search above applies sale-order ACLs and record rules
        # even where the calculation-line model has a broader read permission.
        Line = self.env['sab.offer.calculation.line']
        lines = Line.search([
            ('order_id', 'in', orders.ids), ('line_type', '=', 'item'),
            ('calculation_item_id', 'in', self.calculation_item_id.ids),
        ], order='order_id, sequence, id')
        if not lines:
            return {}
        matches = self.env['sab.offer.calculation.component'].search([
            ('offer_calculation_line_id', 'in', lines.ids), ('position_type', '=', 'normal'),
            ('unit', '=', unit), ('quantity_per_unit', '>', 0), ('optional', '=', False),
            '|', ('odoo_product_id', '=', product.id),
            '&', ('odoo_product_id', '=', False), ('product_id.odoo_product_id', '=', product.id),
        ])
        line_ids = set(matches.offer_calculation_line_id.ids)
        by_item = {}
        for line in lines:
            if line.id not in line_ids:
                continue
            order = line.order_id
            cabinet = line.parent_cabinet_id
            if cabinet and (cabinet.order_id != order or cabinet.line_type != 'cabinet'):
                continue
            position = (line.lv_position or '').strip()
            parts = [order.sab_offer_reference or order.name,
                     cabinet.description if cabinet else False,
                     position or _('Pos. %s', line.sequence)]
            label = ' · '.join(part for part in parts if part)
            labels = by_item.setdefault(line.calculation_item_id.id, [])
            if label and label not in labels:
                labels.append(label)
        return by_item

    sab_purchase_ntg_preview_status = fields.Char(
        string='Preisvorschau', compute='_compute_purchase_ntg_preview')
    sab_purchase_ntg_preview_ek = fields.Char(
        string='Projekt-EK je Kalkulationseinheit', compute='_compute_purchase_ntg_preview')
    sab_purchase_ntg_preview_quantity = fields.Char(
        string='NTG-Kalkulationsmenge', compute='_compute_purchase_ntg_preview')
    sab_purchase_ntg_preview_unit_vk = fields.Char(
        string='NTG-VK je Einheit (Vorschau)', compute='_compute_purchase_ntg_preview')
    sab_purchase_ntg_preview_total_vk = fields.Char(
        string='NTG-VK gesamt (Vorschau)', compute='_compute_purchase_ntg_preview')

    def _sab_ntg_checked_source_product(self, source, origin, revision):
        """The selection and its preview use exactly the same material checks."""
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
        if not _ntg_requirement_source_matches(requirement, source, product):
            raise ValidationError(_('Materialbedarf und Einkaufspreis sind nicht mehr eindeutig abgestimmt.'))
        return product

    def _sab_ntg_candidate_plan(self, source, product):
        """Validate exact proportional material and the real snapshot commands."""
        item = self.calculation_item_id
        normal = item.product_line_ids.filtered(lambda row: row.position_type == 'normal')
        if (not item.active or self not in normal
                or item.product_line_ids.filtered(lambda row: row.position_type == 'auxiliary_material')):
            raise ValidationError(_('Komplexe Nachträge mit zusätzlichem Hilfsmaterial bitte separat prüfen.'))
        component_quantity = _same_material_component_quantity(normal, product, source.unit, 'quantity')
        quantity = _exact_ntg_quantity(source.quantity, component_quantity)
        Line = self.env['sab.offer.calculation.line']
        components = Line._component_commands(item)
        if (len(components) != len(normal)
                or {command[2].get('source_calculation_line_id') for command in components} != set(normal.ids)):
            raise ValidationError(_('Die Materialzusammensetzung muss vor der Übernahme separat geprüft werden.'))
        return item, normal, component_quantity, quantity, components

    @api.depends_context('sab_ntg_source_id', 'uid', 'company')
    @api.depends('sab_purchase_ntg_candidate_direct', 'sab_purchase_ntg_candidate_material_quantity',
                 'calculation_item_id.total_time_minutes', 'calculation_item_id.auxiliary_purchase_total')
    def _compute_purchase_ntg_preview(self):
        source_id = self.env.context.get('sab_ntg_source_id')
        allowed = (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                   or self.env.user.has_group('sales_team.group_sale_salesman'))
        for candidate in self:
            candidate.sab_purchase_ntg_preview_status = _('Prüfen') if source_id else False
            candidate.sab_purchase_ntg_preview_ek = False
            candidate.sab_purchase_ntg_preview_quantity = False
            candidate.sab_purchase_ntg_preview_unit_vk = False
            candidate.sab_purchase_ntg_preview_total_vk = False
            if (not allowed or type(source_id) is not int or source_id <= 0
                    or not candidate.sab_purchase_ntg_candidate_direct):
                continue
            try:
                source = self.env['sab.project.bom.line'].browse(source_id).exists()
                if not source:
                    continue
                source.check_access('read')
                revision = source.sab_purchase_ntg_revision_id
                if not revision or not revision.sab_purchase_ntg_review:
                    continue
                revision.check_access('read')
                origin = revision.sab_revision_of_id
                origin.check_access('read')
                _check_purchase_ntg_review(origin, revision)
                product = candidate._sab_ntg_checked_source_product(source, origin, revision)
                item, _normal, component_quantity, quantity, _components = candidate._sab_ntg_candidate_plan(source, product)
                # The actual selected line remains authoritative after transfer.
                if source.sab_purchase_ntg_calculation_ids:
                    continue
                material_ek, quantity, unit_vk, total_vk = _ntg_preview_values(
                    self.env['sab.offer.calculation.line'], revision, item,
                    source.unit_purchase_price, component_quantity, quantity)
                currency = revision.currency_id
                def money(amount):
                    return '%.*f %s' % (currency.decimal_places, currency.round(amount), currency.name)
                candidate.sab_purchase_ntg_preview_ek = money(material_ek)
                candidate.sab_purchase_ntg_preview_quantity = '%g' % quantity
                candidate.sab_purchase_ntg_preview_unit_vk = money(unit_vk)
                candidate.sab_purchase_ntg_preview_total_vk = money(total_vk)
                candidate.sab_purchase_ntg_preview_status = _('Berechnet')
            except (AccessError, ValidationError):
                # No invented zero price or disclosure of inaccessible source data.
                continue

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
            product = self._sab_ntg_checked_source_product(source, origin, revision)
            cabinet = source.source_cabinet_bom_id
            Line = self.env['sab.offer.calculation.line']
            selected = Line.search([('sab_purchase_ntg_material_line_id', '=', source.id)])
            if selected:
                if (selected.order_id != revision or selected.calculation_item_id != self.calculation_item_id
                        or self not in selected.component_snapshot_ids.source_calculation_line_id):
                    raise ValidationError(_('Für das Zusatzmaterial ist bereits eine andere Kalkulationsposition gespeichert.'))
                return self._sab_ntg_open_review(revision)
            item, normal, component_quantity, quantity, components = self._sab_ntg_candidate_plan(source, product)
            preview = _ntg_preview_values(Line, revision, item, source.unit_purchase_price,
                                          component_quantity, quantity)
            headers = revision.sab_calculation_line_ids.filtered(lambda row: row.line_type == 'cabinet'
                and row.sab_purchase_ntg_origin_line_id == cabinet.cabinet_line_id)
            if len(headers) != 1:
                raise ValidationError(_('Der ursprüngliche Verteiler ist nicht eindeutig in der Revision verknüpft.'))
            rows = revision.sab_calculation_line_ids.sorted(key=lambda row: (row.sequence, row.id))
            sequence = _ntg_insert_sequence([(row.id, row.line_type, row.sequence) for row in rows], headers.id)
            priced_components = [Command.create(dict(command[2], unit_purchase_price=source.unit_purchase_price,
                                 supplier_product_id=source.supplier_product_id.id or False))
                                 for command in components]
            token = _SELECT_SOURCE.set(source.id)
            try:
                line = Line.create({'order_id': revision.id, 'line_type': 'item', 'sequence': sequence,
                    'parent_cabinet_id': headers.id, 'calculation_item_id': item.id,
                    'quantity': quantity, 'sab_position_choice': 'new_ntg', 'is_ntg': True,
                    'unit_material_purchase': source.unit_purchase_price * component_quantity,
                    'component_snapshot_ids': priced_components,
                    'sab_purchase_ntg_material_line_id': source.id, 'sab_purchase_ntg_candidate_line_id': self.id})
                if (line.parent_cabinet_id != headers or line.parent_section_id or not line.is_ntg
                        or not (line.lv_position or '').startswith('NTG ') or not line.sab_ntg_factor_v1):
                    raise ValidationError(_('Die Nachtragsposition wurde nicht eindeutig im Verteiler kalkuliert.'))
                _assert_ntg_transferred_price(line, preview)
            finally:
                _SELECT_SOURCE.reset(token)
        return self._sab_ntg_open_review(revision)

    @staticmethod
    def _sab_ntg_open_review(revision):
        return {'type': 'ir.actions.act_window', 'name': _('Technischer Nachtragsentwurf'),
                'res_model': 'sale.order', 'res_id': revision.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current'}
