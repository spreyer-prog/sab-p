from contextlib import contextmanager
from contextvars import ContextVar

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from ..models.sab_material_logic import cost_delta, fingerprint, material_reference, number, totals


_CHOICE_BUILD = ContextVar('sab_supplier_choice_build', default=False)
_SNAPSHOT_FIELDS = {'expected_fingerprint', 'original_values'}
_REFERENCE_FIELDS = {'wizard_id', 'requirement_id', 'odoo_product_id'}


def _check_purchaser(env):
    # This wizard loads before final material extensions. Importing their model
    # module here would change Odoo's inheritance order.
    if not (env.is_superuser() or env.user.has_group('base.group_system')
            or env.user.has_group('sab_project.group_sab_purchasing')):
        raise AccessError(env._('Die Lieferantenauswahl ist dem Einkauf vorbehalten.'))


def _check_protected_defaults(env):
    if any('default_' + field in env.context for field in _SNAPSHOT_FIELDS | _REFERENCE_FIELDS | {'review_only', 'cost_review_scope'}):
        raise ValidationError(env._('Ursprungsdaten der Lieferantenauswahl dürfen nicht über Kontextvorgaben ersetzt werden.'))


@contextmanager
def _choice_build():
    token = _CHOICE_BUILD.set(True)
    try:
        yield
    finally:
        _CHOICE_BUILD.reset(token)


class SabSupplierChoiceWizard(models.TransientModel):
    _name = 'sab.supplier.choice.wizard'
    _description = 'SAB-P Lieferantenauswahl vor Bestellvorschlag'

    line_ids = fields.One2many('sab.supplier.choice.wizard.line', 'wizard_id', string='Lieferantenauswahl')

    review_only = fields.Boolean(string='Nur EK-Prüfung', readonly=True, copy=False, default=False)
    cost_review_scope = fields.Json(readonly=True, copy=False)

    def _choice_action(self, title, context):
        # The matrix calls the ORM directly, without call_button's action cleanup.
        self.ensure_one()
        view = self.env.ref('sab_project.view_sab_supplier_choice_wizard_form')
        return {
            'type': 'ir.actions.act_window', 'name': title,
            'res_model': self._name, 'res_id': self.id,
            'view_mode': 'form', 'views': [(view.id, 'form')],
            'target': 'new', 'context': context,
        }

    def _resume_cost_review(self, ids):
        self.ensure_one()
        return super().write({'cost_review_scope': ids})

    can_apply_without_order = fields.Boolean(compute='_compute_can_apply_without_order')

    @api.depends('line_ids.requirement_id.bom_id.sab_cabinet_first', 'line_ids.requirement_id.bom_id.bom_scope')
    def _compute_can_apply_without_order(self):
        for wizard in self:
            requirements = wizard.line_ids.mapped('requirement_id')
            wizard.can_apply_without_order = bool(requirements) and all(
                r.bom_id.sab_cabinet_first and r.bom_id.bom_scope == 'procurement' for r in requirements)

    @api.model
    def default_get(self, fields_list):
        _check_purchaser(self.env)
        _check_protected_defaults(self.env)
        values = super().default_get(fields_list)
        requirement_ids = self.env.context.get('active_ids') or self.env.context.get('sab_requirement_ids') or []
        requirements = self.env['sab.purchase.requirement'].browse(requirement_ids).exists()
        requirements.check_access('read')
        rows = []
        Assignment = self.env['sab.supplier.assignment.wizard']
        for requirement in requirements:
            company = requirement.bom_id._sab_purchase_workflow_order().company_id
            product = requirement.odoo_product_id
            candidates = Assignment._candidates(product, company, requirement._sab_expected_odoo_uom())
            selected = requirement.supplier_product_id
            if selected not in candidates:
                selected = candidates.filtered('preferred')[:1] or candidates[:1]
            managed = requirement.bom_id.sab_cabinet_first and requirement.bom_id.bom_scope == 'procurement'
            price = (requirement.unit_purchase_price
                if managed and selected == requirement.supplier_product_id
                else selected.net_purchase_price if selected else 0.0)
            rows.append((0, 0, {'requirement_id': requirement.id, 'odoo_product_id': product.id,
                'supplier_product_id': selected.id or False, 'selected_unit_purchase_price': price}))
        if 'line_ids' in fields_list:
            values['line_ids'] = rows
        return values

    @api.model_create_multi
    def create(self, vals_list):
        _check_purchaser(self.env)
        _check_protected_defaults(self.env)
        prepared = []
        requirement_ids = []
        for incoming in vals_list:
            if set(incoming) - {'line_ids', 'review_only'}:
                raise ValidationError(_('Unzulässige Daten in der Lieferantenauswahl.'))
            values = dict(incoming)
            values['review_only'] = bool(values.get('review_only', False))
            if 'line_ids' not in values:
                values['line_ids'] = self.default_get(['line_ids']).get('line_ids', [])
            if not values['line_ids']:
                raise ValidationError(_('Bitte mindestens eine Materialposition auswählen.'))
            current_ids = []
            for command in values['line_ids']:
                if (command[0] != 0 or not isinstance(command[2], dict)
                        or not command[2].get('requirement_id')
                        or (set(command[2]) & (_SNAPSHOT_FIELDS | {'wizard_id'}))):
                    raise ValidationError(_('Die ursprünglichen Auswahlpositionen müssen neu aus den Materialanforderungen geladen werden.'))
                current_ids.append(command[2]['requirement_id'])
            if len(current_ids) != len(set(current_ids)):
                raise ValidationError(_('Eine Materialposition darf nur einmal in der Lieferantenauswahl stehen.'))
            requirement_ids.extend(current_ids)
            prepared.append(values)
        requirements = self.env['sab.purchase.requirement'].browse(sorted(set(requirement_ids))).exists()
        if set(requirements.ids) != set(requirement_ids):
            raise ValidationError(_('Eine gewählte Materialanforderung existiert nicht mehr.'))
        requirements._sab_lock_material_ordering()
        with _choice_build():
            return super().create(prepared)

    def write(self, vals):
        self.check_access('write')
        if set(vals) - {'line_ids'}:
            raise ValidationError(_('Die ursprüngliche Lieferantenauswahl darf nicht ersetzt werden.'))
        for command in vals.get('line_ids', []):
            if command[0] != 1 or command[1] not in self.line_ids.ids:
                raise ValidationError(_('Auswahlpositionen dürfen weder ergänzt noch entfernt oder ausgetauscht werden.'))
        return super().write(vals)

    def action_continue(self):
        return self._sab_apply_reviewed_suppliers(create_order=True)

    def action_apply_without_order(self):
        return self._sab_apply_reviewed_suppliers(create_order=False)

    def _sab_apply_reviewed_suppliers(self, *, create_order):
        self.ensure_one()
        _check_purchaser(self.env)
        self.check_access('write')
        if create_order and self.review_only:
            raise ValidationError(_('Diese Lieferantenauswahl dient nur der EK-Prüfung. Bitte Bestellvorschläge separat erzeugen.'))
        if not self.line_ids:
            raise ValidationError(_('Bitte mindestens eine Materialposition auswählen.'))
        requirements = self.line_ids.mapped('requirement_id')
        if len(requirements) != len(self.line_ids):
            raise ValidationError(_('Doppelte Materialposition in der Lieferantenauswahl.'))
        with self.env.cr.savepoint():
            requirements._sab_lock_material_ordering()
            if not create_order and requirements.filtered(lambda r: not r.bom_id.sab_cabinet_first
                    or r.bom_id.bom_scope != 'procurement'):
                raise ValidationError(_('Lieferanten ohne Bestellung können nur für freigegebene Gesamtstücklisten übernommen werden.'))
            selections = {}
            for line in self.line_ids:
                requirement = line.requirement_id
                current = requirement._sab_supplier_selection_state()
                if (line.expected_fingerprint != fingerprint([current])
                        or line.odoo_product_id != requirement.odoo_product_id):
                    raise ValidationError(_('Material oder Bestellbedarf wurde inzwischen geändert. Bitte die Lieferantenauswahl neu öffnen.'))
                requirement._sab_validate_material_supplier(line.supplier_product_id)
                selections[requirement.id] = {
                    'supplier_product_id': line.supplier_product_id.id,
                    'unit_purchase_price': line.selected_unit_purchase_price,
                }
            requirements._sab_apply_supplier_costs(selections)
            if create_order:
                return requirements.action_create_standard_purchase_orders()
            if self.review_only and self.cost_review_scope:
                # Restore the complete selection, including rows that already
                # had a supplier. Recheck access and open quantities server-side.
                selected = self.env['sab.purchase.requirement'].browse(self.cost_review_scope)
                return self.env['sab.purchase.cost.review']._open(selected)
            return {'type': 'ir.actions.act_window_close'}


class SabSupplierChoiceWizardLine(models.TransientModel):
    _name = 'sab.supplier.choice.wizard.line'
    _description = 'SAB-P Lieferantenauswahl Position'

    wizard_id = fields.Many2one('sab.supplier.choice.wizard', required=True, ondelete='cascade')
    requirement_id = fields.Many2one('sab.purchase.requirement', string='Bedarfsposition', required=True, readonly=True)
    order_id = fields.Many2one(related='requirement_id.order_id', string='Kundenauftrag', readonly=True, compute_sudo=False)
    source_cabinet_bom_id = fields.Many2one(related='requirement_id.source_cabinet_bom_id', string='Verteiler', readonly=True, compute_sudo=False)
    odoo_product_id = fields.Many2one('product.product', string='Produkt', required=True, readonly=True)
    supplier_product_id = fields.Many2one('sab.supplier.product', string='Lieferant / Lieferantenartikel',
        domain="[('active','=',True),('odoo_product_id','=',odoo_product_id),('supplier_id.partner_id','!=',False)]", required=True)
    supplier_id = fields.Many2one(related='supplier_product_id.supplier_id', string='Lieferant', readonly=True)
    supplier_article_number = fields.Char(related='supplier_product_id.supplier_article_number', string='Lieferanten-Art.-Nr.', readonly=True)
    net_purchase_price = fields.Float(related='supplier_product_id.net_purchase_price', string='Lieferanten-Netto-EK', readonly=True)
    delivery_time_days = fields.Integer(related='supplier_product_id.delivery_time_days', string='Lieferzeit Tage', readonly=True)
    preferred = fields.Boolean(related='supplier_product_id.preferred', string='Bevorzugt', readonly=True)
    expected_fingerprint = fields.Char(readonly=True)
    original_values = fields.Json(readonly=True)
    currency_id = fields.Many2one(related='requirement_id.bom_id.sab_material_currency_id', readonly=True)
    selected_unit_purchase_price = fields.Float(string='Gewählter EK je Einheit', required=True, digits=(16, 4),
        help='Für diesen Bedarf gewählter oder verhandelter Einkaufspreis. Ein Preis von 0 bleibt ausdrücklich 0.')
    original_quantity = fields.Float(string='Materialbedarf gesamt', compute='_compute_cost_comparison', digits=(16, 3))
    original_total_ek = fields.Monetary(string='Material-EK bisher', currency_field='currency_id', compute='_compute_cost_comparison')
    selected_total_ek = fields.Monetary(string='Material-EK gewählt', currency_field='currency_id', compute='_compute_cost_comparison')
    edit_delta_ek = fields.Monetary(string='Änderung dieser Auswahl', currency_field='currency_id', compute='_compute_cost_comparison')
    offer_line_known = fields.Boolean(compute='_compute_cost_comparison')
    offer_line_ek = fields.Monetary(string='Angebots-EK', currency_field='currency_id', compute='_compute_cost_comparison')
    offer_line_delta_ek = fields.Monetary(string='Abweichung Angebot', currency_field='currency_id', compute='_compute_cost_comparison')
    technical_line_known = fields.Boolean(compute='_compute_cost_comparison')
    technical_line_ek = fields.Monetary(string='Technik-EK', currency_field='currency_id', compute='_compute_cost_comparison')
    technical_line_delta_ek = fields.Monetary(string='Abweichung Technik', currency_field='currency_id', compute='_compute_cost_comparison')
    selected_order_quantity = fields.Float(string='Jetzt zu bestellen', compute='_compute_cost_comparison', digits=(16, 3))
    selected_order_total_ek = fields.Monetary(string='Bestellwert dieser Auswahl', currency_field='currency_id', compute='_compute_cost_comparison')
    preview_valid = fields.Boolean(compute='_compute_cost_comparison')
    preview_error = fields.Char(compute='_compute_cost_comparison')

    def _default_selected_price(self, supplier):
        self.ensure_one()
        original = self.original_values or {}
        bom = self.requirement_id.bom_id
        if (bom.sab_cabinet_first and bom.bom_scope == 'procurement'
                and supplier.id == original.get('supplier_product_id')):
            return original.get('unit_purchase_price', 0.0)
        return supplier.net_purchase_price if supplier else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        _check_purchaser(self.env)
        _check_protected_defaults(self.env)
        if not _CHOICE_BUILD.get():
            raise AccessError(_('Auswahlpositionen werden ausschließlich vom Lieferantendialog erzeugt.'))
        prepared = []
        for incoming in vals_list:
            if set(incoming) - (_REFERENCE_FIELDS | {'supplier_product_id', 'selected_unit_purchase_price'}):
                raise ValidationError(_('Die ursprüngliche Lieferanten- und Kostenbasis wird ausschließlich vom Server erfasst.'))
            requirement = self.env['sab.purchase.requirement'].browse(incoming.get('requirement_id')).exists()
            if not requirement or len(requirement) != 1:
                raise ValidationError(_('Bitte eine gültige Materialanforderung auswählen.'))
            self.env['sab.supplier.choice.wizard'].browse(incoming.get('wizard_id')).check_access('write')
            original = requirement._sab_supplier_selection_state()
            if incoming.get('odoo_product_id') and incoming['odoo_product_id'] != requirement.odoo_product_id.id:
                raise ValidationError(_('Das ursprünglich angezeigte Materialprodukt ist nicht mehr aktuell.'))
            supplier = self.env['sab.supplier.product'].browse(incoming.get('supplier_product_id'))
            requirement._sab_validate_material_supplier(supplier)
            values = dict(incoming)
            values.update(odoo_product_id=requirement.odoo_product_id.id,
                original_values=original, expected_fingerprint=fingerprint([original]))
            if 'selected_unit_purchase_price' not in values:
                managed = requirement.bom_id.sab_cabinet_first and requirement.bom_id.bom_scope == 'procurement'
                values['selected_unit_purchase_price'] = (requirement.unit_purchase_price
                    if managed and supplier == requirement.supplier_product_id else supplier.net_purchase_price)
            try:
                if number(values['selected_unit_purchase_price']) < 0:
                    raise ValueError('Der gewählte Einkaufspreis darf nicht negativ sein.')
            except ValueError as error:
                raise ValidationError(str(error)) from error
            prepared.append(values)
        return super().create(prepared)

    def write(self, vals):
        self.check_access('write')
        if set(vals) - {'supplier_product_id', 'selected_unit_purchase_price'}:
            raise ValidationError(_('Die ursprüngliche Material- und Kostenbasis darf nicht überschrieben werden.'))
        if 'supplier_product_id' in vals and 'selected_unit_purchase_price' not in vals:
            for line in self:
                supplier = self.env['sab.supplier.product'].browse(vals['supplier_product_id'])
                super(SabSupplierChoiceWizardLine, line).write({**vals,
                    'selected_unit_purchase_price': line._default_selected_price(supplier)})
            return True
        return super().write(vals)

    @api.onchange('supplier_product_id')
    def _onchange_supplier_product(self):
        for line in self:
            line.selected_unit_purchase_price = line._default_selected_price(line.supplier_product_id)

    @api.depends('original_values', 'selected_unit_purchase_price',
        'requirement_id.bom_id.sab_cabinet_first', 'requirement_id.bom_id.bom_scope',
        'requirement_id.bom_id.sab_material_baseline',
        'requirement_id.bom_id.sab_material_baseline_known',
        'requirement_id.bom_id.sab_material_release_rows',
        'requirement_id.bom_id.sab_material_release_rows_known',
        'requirement_id.bom_id.source_cabinet_bom_ids.sab_material_baseline',
        'requirement_id.bom_id.source_cabinet_bom_ids.sab_material_baseline_known',
        'requirement_id.bom_id.source_cabinet_bom_ids.sab_material_release_rows',
        'requirement_id.bom_id.source_cabinet_bom_ids.sab_material_release_rows_known')
    def _compute_cost_comparison(self):
        for line in self:
            original = line.original_values or {}
            quantity = original.get('quantity', 0.0)
            old_row = {'quantity': quantity, 'unit_purchase_price': original.get('unit_purchase_price', 0.0),
                       'optional': original.get('optional', False)}
            line.original_quantity = quantity
            line.original_total_ek = totals([old_row])['normal']
            line.selected_order_quantity = original.get('quantity_to_order', 0.0)
            try:
                line.selected_total_ek = totals([{**old_row, 'unit_purchase_price': line.selected_unit_purchase_price}])['normal']
                line.selected_order_total_ek = totals([{'quantity': line.selected_order_quantity,
                    'unit_purchase_price': line.selected_unit_purchase_price}])['normal']
                line.preview_valid = True
                line.preview_error = False
            except ValueError as error:
                line.selected_total_ek = line.selected_order_total_ek = 0.0
                line.preview_valid = False
                line.preview_error = str(error)
            line.edit_delta_ek = cost_delta(line.selected_total_ek, line.original_total_ek,
                                          line.preview_valid)['delta'] or 0.0
            bom = line.requirement_id.bom_id
            original_row = original.get('line', {})
            if bom and bom.sab_cabinet_first and bom.bom_scope == 'procurement':
                # A missing historical snapshot in another cabinet makes the
                # package total unknown, not this allocation's own reference.
                # Keep the cabinet identity captured when the dialog opened.
                bom = bom.source_cabinet_bom_ids.filtered(
                    lambda cabinet: cabinet.id == original_row.get('cabinet_id'))
            for prefix, (known, baseline) in (
                ('offer', bom._sab_material_baseline_rows() if bom else (False, [])),
                ('technical', bom._sab_material_technical_rows() if bom else (False, [])),
            ):
                reference = material_reference(original_row, baseline, known)
                line[prefix + '_line_known'] = reference['known']
                line[prefix + '_line_ek'] = reference['amount'] or 0.0
                line[prefix + '_line_delta_ek'] = cost_delta(line.selected_total_ek,
                    reference['amount'], reference['known'] and line.preview_valid)['delta'] or 0.0
