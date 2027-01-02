"""Explicit cost approval and allocated purchasing revision dialogs."""
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from .sab_bom_material_control import _SERVICE, _service, _purchaser, _engineer
from .sab_material_cost_visibility import has_unpriced_rows, review_cost_visibility
from .sab_material_logic import (
    cost_delta, fingerprint, material_preview, material_reference, technical_change, totals, validate_change,
)


class MaterialCostReview(models.TransientModel):
    _name = 'sab.bom.material.review'
    _description = 'Materialkostenvergleich vor technischer Freigabe'
    bom_id = fields.Many2one('sab.project.bom', required=True, readonly=True)
    currency_id = fields.Many2one(related='bom_id.sab_material_currency_id')
    calculated_ek = fields.Monetary(related='bom_id.sab_material_calculated_ek', currency_field='currency_id')
    current_ek = fields.Monetary(related='bom_id.sab_material_current_ek', currency_field='currency_id')
    delta = fields.Monetary(related='bom_id.sab_material_delta', currency_field='currency_id')
    delta_percent = fields.Float(related='bom_id.sab_material_delta_percent')
    comparison_known = fields.Boolean(related='bom_id.sab_material_comparison_known')
    percent_known = fields.Boolean(related='bom_id.sab_material_percent_known')
    zero_price_count = fields.Integer(related='bom_id.sab_material_zero_price_count')
    acknowledge_unknown = fields.Boolean(string='Fehlende/Nullpreise bzw. fehlende Altbasis bewusst geprüft')
    expected_fingerprint = fields.Char(readonly=True)
    release_kind = fields.Selection([('technical', 'Technische Freigabe'), ('purchase', 'Einkaufsfreigabe')], default='technical', required=True, readonly=True)

    offer_price_complete = fields.Boolean(compute='_compute_review_price_visibility', compute_sudo=False)
    current_price_complete = fields.Boolean(compute='_compute_review_price_visibility', compute_sudo=False)
    delta_price_complete = fields.Boolean(compute='_compute_review_price_visibility', compute_sudo=False)
    source_changed = fields.Boolean(compute='_compute_review_price_visibility', compute_sudo=False)

    @api.depends('bom_id', 'expected_fingerprint', 'bom_id.bom_scope', 'bom_id.sab_cabinet_first',
                 'bom_id.line_ids', 'bom_id.line_ids.quantity',
                 'bom_id.line_ids.unit_purchase_price', 'bom_id.line_ids.optional',
                 'bom_id.line_ids.sab_material_removed', 'bom_id.sab_material_baseline',
                 'bom_id.sab_material_baseline_known', 'bom_id.source_cabinet_bom_ids',
                 'bom_id.source_cabinet_bom_ids.sab_material_baseline',
                 'bom_id.source_cabinet_bom_ids.sab_material_baseline_known')
    def _compute_review_price_visibility(self):
        for review in self:
            offer_known = current_known = False
            changed = True
            if review.bom_id:
                baseline_known, baseline = review.bom_id._sab_material_baseline_rows()
                rows = review.bom_id._sab_material_rows()
                offer_known, current_known = review_cost_visibility(baseline, rows, baseline_known)
                changed = fingerprint(rows) != review.expected_fingerprint
            review.offer_price_complete = offer_known
            review.current_price_complete = current_known
            review.delta_price_complete = offer_known and current_known
            review.source_changed = changed

    def web_read(self, specification):
        # Odoo deliberately stops dependency triggers from persistent models
        # to TransientModel. Re-reading this form must refresh its display,
        # without replacing the original approval fingerprint or acknowledgement.
        display_fields = ['calculated_ek', 'current_ek', 'delta', 'delta_percent',
                          'comparison_known', 'percent_known', 'zero_price_count',
                          'offer_price_complete', 'current_price_complete',
                          'delta_price_complete', 'source_changed']
        if set(display_fields).intersection(specification):
            self.invalidate_recordset(display_fields)
        return super().web_read(specification)

    def _check_reviewer(self, kind):
        if kind == 'purchase':
            if not (self.env.is_superuser() or self.env.user.has_group('base.group_system') or self.env.user.has_group('sab_project.group_sab_purchase_approver')):
                raise AccessError(_('Die Einkaufsfreigabe benötigt Bestellfreigaberechte.'))
        else:
            _engineer(self.env)

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for incoming in vals_list:
            bom = self.env['sab.project.bom'].browse(incoming.get('bom_id')).exists()
            if not bom or len(bom) != 1:
                raise ValidationError(_('Bitte eine Stückliste auswählen.'))
            kind = incoming.get('release_kind', 'technical')
            if kind not in ('technical', 'purchase'):
                raise ValidationError(_('Unbekannte Freigabeart.'))
            self._check_reviewer(kind)
            bom.check_access('write')
            prepared.append({'bom_id': bom.id, 'release_kind': kind, 'expected_fingerprint': fingerprint(bom._sab_material_rows())})
        return super().create(prepared)

    def write(self, vals):
        if set(vals) - {'acknowledge_unknown'}:
            raise ValidationError(_('Der Freigabevergleich darf nicht umgeschrieben werden.'))
        return super().write(vals)

    def action_confirm(self):
        self.ensure_one()
        self._check_reviewer(self.release_kind)
        self.bom_id._sab_lock_technical_boms()
        rows = self.bom_id._sab_material_rows()
        if fingerprint(rows) != self.expected_fingerprint:
            raise ValidationError(_('Die Stückliste wurde inzwischen geändert. Bitte den Kostenvergleich neu öffnen.'))
        baseline_known, _baseline = self.bom_id._sab_material_baseline_rows()
        if (totals(rows)['zero_prices'] or not baseline_known) and not self.acknowledge_unknown:
            raise ValidationError(_('Bitte die Hinweise zur fehlenden Preisbasis ausdrücklich bestätigen.'))
        if self.release_kind == 'purchase':
            self.bom_id.invalidate_recordset(['purchase_release_state'])
            if self.bom_id.purchase_release_state == 'released':
                raise ValidationError(_('Diese Gesamtstückliste wurde bereits an den Einkauf übergeben.'))
            action = self.bom_id.action_release_for_purchase()
            if self.env.context.get('sab_matrix_handover') and self.bom_id.sab_cabinet_first:
                return {'type': 'ir.actions.act_window_close'}
            return action
        with self.env.cr.savepoint():
            cabinet = self.bom_id
            newly_approved = cabinet.sab_cabinet_first and cabinet.bom_scope == 'cabinet' and cabinet.state == 'draft'
            cabinet.action_release()
            if newly_approved:
                self.env['sab.production.order']._sab_plan_cabinet_jobs(cabinet)
        return {'type': 'ir.actions.act_window_close'}


class MaterialEdit(models.TransientModel):
    _name = 'sab.bom.material.edit'
    _description = 'Materialänderung und Angebotskostenvergleich im Einkauf'
    group_id = fields.Many2one('sab.bom.material.group', readonly=True, required=True, ondelete='restrict')
    bom_id = fields.Many2one(related='group_id.bom_id', readonly=True)
    scope_cabinet_id = fields.Many2one('sab.project.bom', string='Bearbeitung nur für Verteiler',
                                      readonly=True, ondelete='cascade')
    available_cabinet_ids = fields.Many2many('sab.project.bom', compute='_compute_available_cabinets', readonly=True)
    currency_id = fields.Many2one(related='bom_id.sab_material_currency_id', readonly=True)
    reason = fields.Text(string='Änderungsgrund')
    confirm_allocation = fields.Boolean(string='Teilmengen, Schrankzuordnungen und Auswirkungen geprüft')
    line_ids = fields.One2many('sab.bom.material.edit.line', 'wizard_id', string='Verbindliche Aufteilung je Schrank / LV')
    original_values = fields.Json(readonly=True)
    original_package_values = fields.Json(readonly=True)
    expected_fingerprint = fields.Char(readonly=True)
    old_quantity = fields.Float(string='Menge vorher', readonly=True, digits=(16, 3))
    new_quantity = fields.Float(string='Menge nachher (aus Teilmengen)', compute='_compute_preview', digits=(16, 3))
    old_ek = fields.Monetary(string='Material-EK der Auswahl vorher', currency_field='currency_id', readonly=True)
    new_ek = fields.Monetary(string='Material-EK der Auswahl nachher', currency_field='currency_id', compute='_compute_preview')
    base_ek = fields.Monetary(string='Ursprünglich kalkulierter Material-EK gesamt', currency_field='currency_id', related='bom_id.sab_material_calculated_ek')
    current_total_ek = fields.Monetary(string='Material-EK Gesamtstückliste vorher', currency_field='currency_id', readonly=True)
    preview_total_ek = fields.Monetary(string='Material-EK Gesamtstückliste nachher', currency_field='currency_id', compute='_compute_preview')
    comparison_known = fields.Boolean(related='bom_id.sab_material_comparison_known', readonly=True)
    offer_delta_ek = fields.Monetary(string='Abweichung zum Angebot (EK)', currency_field='currency_id', compute='_compute_preview')
    offer_delta_percent = fields.Float(string='Abweichung zum Angebot (%)', compute='_compute_preview', digits=(16, 2))
    offer_delta_percent_known = fields.Boolean(compute='_compute_preview')
    edit_delta_ek = fields.Monetary(string='Änderung dieser Bearbeitung (EK)', currency_field='currency_id', compute='_compute_preview')
    edit_delta_percent = fields.Float(string='Änderung dieser Bearbeitung (%)', compute='_compute_preview', digits=(16, 2))
    edit_delta_percent_known = fields.Boolean(compute='_compute_preview')
    technical_ek = fields.Monetary(string='Material-EK bei Technikfreigabe', currency_field='currency_id', related='bom_id.sab_material_technical_ek')
    technical_known = fields.Boolean(related='bom_id.sab_material_technical_known')
    technical_delta_ek = fields.Monetary(string='Abweichung zum Technikstand (EK)', currency_field='currency_id', compute='_compute_preview')
    technical_delta_percent = fields.Float(string='Abweichung zum Technikstand (%)', compute='_compute_preview', digits=(16, 2))
    technical_delta_percent_known = fields.Boolean(compute='_compute_preview')
    preview_optional_ek = fields.Monetary(string='Optionaler Material-EK nachher', currency_field='currency_id', compute='_compute_preview')
    preview_zero_price_count = fields.Integer(string='Positionen ohne Materialpreis', compute='_compute_preview')
    preview_valid = fields.Boolean(compute='_compute_preview')
    preview_prices_complete = fields.Boolean(compute='_compute_preview_prices_complete')
    preview_error = fields.Char(compute='_compute_preview')
    cost_comparison_html = fields.Html(string='Kostenvergleich je Schrank und Position', compute='_compute_preview', sanitize=True)

    @api.depends('bom_id.source_cabinet_bom_ids', 'scope_cabinet_id')
    def _compute_available_cabinets(self):
        for wizard in self:
            cabinets = wizard.bom_id.source_cabinet_bom_ids
            wizard.available_cabinet_ids = cabinets & wizard.scope_cabinet_id if wizard.scope_cabinet_id else cabinets

    def _preview_rows(self):
        self.ensure_one()
        edits = [line._preview_row() for line in self.line_ids]
        return material_preview(self.original_package_values or [], edits)

    @api.depends('line_ids.quantity', 'line_ids.unit_purchase_price', 'line_ids.optional',
                 'line_ids.remove', 'line_ids.odoo_product_id', 'line_ids.cabinet_bom_id',
                 'line_ids.lv_position', 'line_ids.unit', 'original_values', 'original_package_values',
                 'old_ek', 'current_total_ek', 'bom_id.sab_material_calculated_ek',
                 'bom_id.sab_material_comparison_known', 'bom_id.sab_material_technical_ek',
                 'bom_id.sab_material_technical_known')
    def _compute_preview(self):
        for wizard in self:
            if not wizard.bom_id:
                wizard.new_quantity = wizard.new_ek = wizard.preview_total_ek = 0.0
                wizard.preview_optional_ek = 0.0
                wizard.preview_zero_price_count = 0
                wizard.preview_valid = False
                wizard.preview_error = _('Bitte zuerst eine Materialauswahl öffnen.')
                wizard.cost_comparison_html = False
                for prefix in ('edit', 'offer', 'technical'):
                    wizard[prefix + '_delta_ek'] = wizard[prefix + '_delta_percent'] = 0.0
                    wizard[prefix + '_delta_percent_known'] = False
                continue
            rows = [line._values_for_validation() for line in wizard.line_ids]
            try:
                validate_change(rows, set(wizard.available_cabinet_ids.ids),
                                {r['id'] for r in wizard.original_values or []})
                new = totals(rows)['normal']
                qty = sum(row['quantity'] for row in rows if not row['removed'])
                preview = wizard._preview_rows()
                preview_totals = totals(preview)
                wizard.preview_valid = True
                wizard.preview_error = False
            except ValueError as error:
                # Never present an invalid negative/empty quantity as a saving.
                new = qty = 0.0
                preview = []
                preview_totals = {'normal': 0.0, 'optional': 0.0, 'zero_prices': 0}
                wizard.preview_valid = False
                wizard.preview_error = str(error)
            wizard.new_quantity = qty
            wizard.new_ek = new
            wizard.preview_total_ek = preview_totals['normal']
            wizard.preview_optional_ek = preview_totals['optional']
            wizard.preview_zero_price_count = preview_totals['zero_prices']
            for prefix, base, known in (
                ('edit', wizard.current_total_ek, True),
                ('offer', wizard.base_ek, wizard.comparison_known),
                ('technical', wizard.technical_ek, wizard.technical_known),
            ):
                delta = cost_delta(wizard.preview_total_ek, base, known and wizard.preview_valid)
                wizard[prefix + '_delta_ek'] = delta['delta'] or 0.0
                wizard[prefix + '_delta_percent'] = delta['percent'] or 0.0
                wizard[prefix + '_delta_percent_known'] = delta['percent'] is not None
            wizard.cost_comparison_html = (
                wizard.bom_id._sab_render_material_comparison(preview)
                if wizard.preview_valid else False)

    @api.depends('preview_valid', 'original_package_values', 'line_ids',
                 'line_ids.quantity', 'line_ids.unit_purchase_price', 'line_ids.optional',
                 'line_ids.remove', 'bom_id.sab_material_baseline', 'bom_id.sab_material_release_rows',
                 'bom_id.source_cabinet_bom_ids.sab_material_baseline',
                 'bom_id.source_cabinet_bom_ids.sab_material_release_rows')
    def _compute_preview_prices_complete(self):
        """Do not show compact numeric deltas as savings for incomplete prices.

        The detailed HTML still distinguishes known cabinet/position amounts.
        A missing price is not a new edit/approval gate.
        """
        for wizard in self:
            wizard.preview_prices_complete = False
            if not wizard.bom_id or not wizard.preview_valid:
                continue
            try:
                _, offer = wizard.bom_id._sab_material_baseline_rows()
                _, technical = wizard.bom_id._sab_material_technical_rows()
                wizard.preview_prices_complete = not any(has_unpriced_rows(rows) for rows in (
                    wizard.original_package_values or [], wizard._preview_rows(), offer, technical))
            except ValueError:
                # The incomplete/invalid preview must never assert a known price.
                continue

    def _current_fingerprint(self):
        self.ensure_one()
        rows = self.bom_id._sab_material_rows()
        source_rows = [r._sab_material_row() for r in self.group_id.line_ids.mapped('source_cabinet_line_id').sorted('id')]
        return fingerprint([{'id': 1, 'package': rows, 'sources': source_rows,
            'group_ids': sorted(self.group_id.line_ids.ids),
            'revision': self.bom_id.sab_material_revision}])

    @api.model_create_multi
    def create(self, vals_list):
        _purchaser(self.env)
        prepared = []
        for incoming in vals_list:
            group = self.env['sab.bom.material.group'].browse(incoming.get('group_id')).exists()
            if not group or len(group) != 1:
                raise ValidationError(_('Bitte einen zusammengefassten Materialartikel auswählen.'))
            group.check_access('read'); group.bom_id.check_access('write')
            scope_id = incoming.get('scope_cabinet_id') or False
            selected = group.line_ids
            if scope_id:
                if type(scope_id) is not int or scope_id not in group.bom_id.source_cabinet_bom_ids.ids:
                    raise ValidationError(_('Dieser Verteiler gehört nicht zur Einkaufs-Gesamtstückliste.'))
                selected = selected.filtered(lambda l: l.source_cabinet_bom_id.id == scope_id)
                if not selected or not group.active:
                    raise ValidationError(_('Keine aktuelle Materialzuordnung für diesen Verteiler.'))
            group.bom_id._sab_check_changeable_material(selected)
            if not selected or selected.filtered(lambda l: not l.source_cabinet_line_id):
                raise ValidationError(_('Die Ursprungszuordnung ist unvollständig; keine automatische Zuordnung aus Artikeltexten.'))
            rows = [l._sab_material_row() for l in selected.sorted('id')]
            commands = []
            for line in selected.sorted('id'):
                commands.append(Command.create({'package_line_id': line.id,
                    'cabinet_bom_id': line.source_cabinet_bom_id.id,
                    'lv_position': line.sab_lv_position or False,
                    'odoo_product_id': (line.odoo_product_id or line.product_id.odoo_product_id).id or False,
                    'legacy_product_id': line.product_id.id or False,
                    'quantity': line.quantity, 'unit': line.unit, 'optional': line.optional,
                    'unit_purchase_price': line.unit_purchase_price,
                    'supplier_product_id': line.supplier_product_id.id or False, 'note': line.note}))
            prepared.append({'group_id': group.id, 'scope_cabinet_id': scope_id, 'reason': incoming.get('reason', ''),
                'original_values': rows, 'old_quantity': sum(r['quantity'] for r in rows),
                'original_package_values': group.bom_id._sab_material_rows(),
                'current_total_ek': group.bom_id.sab_material_current_ek,
                'old_ek': totals(rows)['normal'], 'line_ids': commands})
        with _service():
            records = super().create(prepared)
            for record in records:
                super(MaterialEdit, record).write({'expected_fingerprint': record._current_fingerprint()})
        return records

    def write(self, vals):
        if set(vals) - {'reason', 'confirm_allocation', 'line_ids'}:
            raise ValidationError(_('Der ursprüngliche Änderungsstand darf nicht manipuliert werden.'))
        return super().write(vals)

    def action_apply(self):
        self.ensure_one()
        _purchaser(self.env)
        self.bom_id.check_access('write')
        if not (self.reason or '').strip() or not self.confirm_allocation:
            raise ValidationError(_('Änderungsgrund und ausdrückliche Prüfung der Schrankaufteilung sind erforderlich.'))
        package = self.bom_id
        sources = self.group_id.line_ids.mapped('source_cabinet_line_id')
        package._sab_lock_material_edit()
        cabinets = package.source_cabinet_bom_ids
        locked = self.group_id.line_ids | sources
        if locked:
            self.env.cr.execute('SELECT id FROM sab_project_bom_line WHERE id IN %s ORDER BY id FOR UPDATE',
                                [tuple(sorted(locked.ids))])
            locked.invalidate_recordset()
        package.invalidate_recordset(['line_ids', 'sab_material_revision', 'source_cabinet_bom_ids'])
        self.group_id.invalidate_recordset(['line_ids'])
        if self.expected_fingerprint != self._current_fingerprint():
            raise ValidationError(_('Material oder Schrankzuordnung wurde zwischenzeitlich geändert. Bitte den Dialog erneut öffnen.'))
        original_ids = {r['id'] for r in self.original_values}
        rows = [line._values_for_validation() for line in self.line_ids]
        cabinets = package.source_cabinet_bom_ids
        allowed = cabinets & self.scope_cabinet_id if self.scope_cabinet_id else cabinets
        try:
            validate_change(rows, set(allowed.ids), original_ids)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        original = {r['id']: {**r, 'note': r.get('note') or False} for r in self.original_values}
        changed = []
        for edit in self.line_ids:
            old = original.get(edit.package_line_id.id)
            if old and (edit.cabinet_bom_id.id != old['cabinet_id']
                        or (edit.lv_position or '') != old['lv']):
                raise ValidationError(_('Vorhandene Schrank-/LV-Zuordnung bleibt erhalten. Für eine Umverteilung Mengen anpassen und eine neue Zuordnung ergänzen.'))
            values = edit._line_values()
            if not old or any(values.get(key) != old.get(key) for key in (
                'odoo_product_id', 'product_id', 'quantity', 'unit', 'optional',
                'unit_purchase_price', 'supplier_product_id', 'note')) or edit.remove:
                changed.append((edit, values))
        if not changed:
            return {'type': 'ir.actions.act_window_close'}
        affected_old = self.line_ids.filtered(lambda l: l.package_line_id).mapped('package_line_id')
        reqs = package._sab_check_changeable_material(affected_old)
        if reqs:
            self.env.cr.execute('SELECT id FROM sab_purchase_requirement WHERE id IN %s ORDER BY id FOR UPDATE',
                                [tuple(sorted(reqs.ids))])
            reqs.invalidate_recordset()
            package._sab_check_changeable_material(affected_old)
        for edit, values in changed:
            package._sab_check_material_production(edit.cabinet_bom_id)
            old_line = edit.package_line_id
            if old_line:
                source = old_line.source_cabinet_line_id
                if (not source or source.bom_id != edit.cabinet_bom_id
                        or source.bom_id not in cabinets or source.bom_id.state != 'released'):
                    raise ValidationError(_('Die verbindliche Einzelstücklistenzuordnung ist ungültig.'))
                for key in ('quantity', 'unit', 'optional', 'unit_purchase_price', 'sab_lv_position'):
                    source_value, package_value = source[key], old_line[key]
                    if key == 'sab_lv_position':
                        # The optional Char can be '' in a generated cabinet row
                        # and False/NULL in its package copy. Both mean no LV.
                        # Normalize for comparison only: never rewrite history,
                        # invent an LV, or relax quantity/price consistency.
                        source_value = source_value or ''
                        package_value = package_value or ''
                    if source_value != package_value:
                        raise ValidationError(_(
                            'Einzel- und Gesamtstückliste weichen bereits voneinander ab. '
                            'Abweichendes Feld: %s. Bitte vor der Änderung klären.'
                        ) % source._fields[key].string)
                source_product = source.odoo_product_id or source.product_id.odoo_product_id
                package_product = old_line.odoo_product_id or old_line.product_id.odoo_product_id
                if (source_product != package_product
                        or source.sab_material_removed != old_line.sab_material_removed):
                    raise ValidationError(_('Einzel- und Gesamtstückliste haben unterschiedliche Materialidentitäten. Bitte die Ursprungszuordnung zuerst klären.'))
        before_rows = package._sab_material_rows()
        old_total = package.sab_material_current_ek
        affected = self.env['sab.project.bom']
        Line = self.env['sab.project.bom.line'].sudo()
        changed_package_lines = self.env['sab.project.bom.line']
        reset_quantity_lines = self.env['sab.project.bom.line']
        with self.env.cr.savepoint(), _service():
            for edit, values in changed:
                cabinet = edit.cabinet_bom_id
                affected |= cabinet
                old_line = edit.package_line_id
                req = reqs.filtered(lambda r: r.bom_line_id == old_line) if old_line else reqs.browse()
                demand_changed = not old_line or technical_change(values, original[old_line.id])
                if req and demand_changed:
                    req._release_project_reservation()
                if old_line:
                    source = old_line.source_cabinet_line_id
                    source.sudo()._sab_apply_controlled_values(values)
                    old_line.sudo()._sab_apply_controlled_values(values)
                    changed_package_lines |= old_line
                    if demand_changed:
                        reset_quantity_lines |= old_line
                else:
                    source = Line._sab_create_controlled_values({**values,
                        'bom_id': cabinet.id, 'sequence': max(cabinet.line_ids.mapped('sequence') or [0]) + 10,
                        'sab_lv_position': edit.lv_position or False})
                    new_line = Line._sab_create_controlled_values({**values,
                        'bom_id': package.id, 'sequence': max(package.line_ids.mapped('sequence') or [0]) + 10,
                        'source_cabinet_bom_id': cabinet.id, 'source_cabinet_line_id': source.id,
                        'sab_lv_position': edit.lv_position or False})
                    changed_package_lines |= new_line
                    reset_quantity_lines |= new_line
                if req:
                    req.write({'quantity': values['quantity'], 'unit_purchase_price': values['unit_purchase_price'],
                        'supplier_product_id': values['supplier_product_id'], 'note': values['note'],
                        'state': 'cancel' if values['sab_material_removed'] or values['optional'] else 'open'})
            affected._sab_check_technical_content()
            for cabinet in affected:
                cabinet._sab_material_metadata({'sab_material_revision': cabinet.sab_material_revision + 1})
            package._sab_material_metadata({'sab_material_revision': package.sab_material_revision + 1})
            after_rows = package._sab_material_rows()
            self.env['sab.bom.material.change'].sudo().create({
                'bom_id': package.id, 'reason': self.reason.strip(),
                'before_values': before_rows, 'after_values': after_rows,
                'changed_by_id': self.env.user.id, 'cabinet_ids': [Command.set(affected.ids)],
                'before_ek': old_total, 'after_ek': package.sab_material_current_ek})
            body = Markup('<p>%s</p><p>%s</p><p>%s</p>') % (
                _('Einkaufsänderung in Einzel- und Gesamtstückliste übernommen.'), self.reason.strip(),
                _('Technikstand bleibt als Kostenreferenz erhalten. Reservierungen und Bestellbedarf werden aktualisiert.'))
            for bom in package | affected:
                bom.message_post(body=body)
            package._sab_sync_material_groups()
            package._sab_sync_changed_material_requirements(
                changed_package_lines, reset_quantity_lines=reset_quantity_lines)
        return {'type': 'ir.actions.client', 'tag': 'reload'}


class MaterialEditLine(models.TransientModel):
    _name = 'sab.bom.material.edit.line'
    _description = 'Verbindliche Schrankteilmenge im Einkaufsdialog'
    _order = 'id'
    wizard_id = fields.Many2one('sab.bom.material.edit', required=True, ondelete='cascade')
    package_line_id = fields.Many2one('sab.project.bom.line', readonly=True, ondelete='restrict')
    cabinet_bom_id = fields.Many2one('sab.project.bom', string='Verteiler / Schrank', required=True)
    lv_position = fields.Char(string='LV / NTG (optional)')
    bmk = fields.Char(string='Betriebsmittelkennzeichen (BMK)', compute='_compute_bmk', readonly=True)
    odoo_product_id = fields.Many2one('product.product', string='Produkt')
    legacy_product_id = fields.Many2one('sab.product', readonly=True)
    quantity = fields.Float(string='Teilmenge', required=True, digits=(16, 3), default=1)
    unit = fields.Selection([('pcs', 'Stück'), ('m', 'Meter'), ('kg', 'kg'), ('min', 'Minute'),
        ('h', 'Stunde'), ('flat', 'Pauschal')], required=True, default='pcs', string='Einheit')
    optional = fields.Boolean(string='Optional')
    unit_purchase_price = fields.Float(string='Material-EK je Einheit', digits=(16, 4), required=True)
    supplier_product_id = fields.Many2one('sab.supplier.product', string='Lieferantenartikel')
    note = fields.Char(string='Bemerkung')
    remove = fields.Boolean(string='Entfernen')
    currency_id = fields.Many2one(related='wizard_id.currency_id', readonly=True)
    before_line_ek = fields.Monetary(string='Bisheriger EK', currency_field='currency_id', compute='_compute_line_cost_delta')
    after_line_ek = fields.Monetary(string='Neuer EK', currency_field='currency_id', compute='_compute_line_cost_delta')
    line_delta_ek = fields.Monetary(string='Mehr-/Minderkosten', currency_field='currency_id', compute='_compute_line_cost_delta')
    offer_line_known = fields.Boolean(compute='_compute_line_cost_delta')
    offer_line_ek = fields.Monetary(string='Angebots-EK', currency_field='currency_id', compute='_compute_line_cost_delta')
    offer_line_delta_ek = fields.Monetary(string='Abweichung Angebot', currency_field='currency_id', compute='_compute_line_cost_delta')
    offer_product = fields.Char(string='Artikel im Angebot', compute='_compute_line_cost_delta')
    technical_line_known = fields.Boolean(compute='_compute_line_cost_delta')
    technical_line_ek = fields.Monetary(string='Technik-EK', currency_field='currency_id', compute='_compute_line_cost_delta')
    technical_line_delta_ek = fields.Monetary(string='Abweichung Technik', currency_field='currency_id', compute='_compute_line_cost_delta')
    technical_product = fields.Char(string='Artikel bei Technikfreigabe', compute='_compute_line_cost_delta')
    purchase_signal = fields.Selection(related='odoo_product_id.product_tmpl_id.sab_purchase_signal', string='Einkaufsampel')
    purchase_max_quantity = fields.Float(related='odoo_product_id.product_tmpl_id.sab_purchase_max_quantity', string='Gelbe Höchstmenge')
    stock_on_hand = fields.Float(string='Odoo-Lagerbestand', compute='_compute_product_context', digits=(16, 3))
    stock_uom_name = fields.Char(string='Lagereinheit', compute='_compute_product_context')
    stock_unit_cost = fields.Monetary(string='Interner Bewertungs-EK je Lagereinheit', currency_field='currency_id', compute='_compute_product_context')
    supplier_unit_cost = fields.Float(related='supplier_product_id.net_purchase_price', string='Lieferanten-EK je Einheit', digits=(16, 4))

    def _original_row(self):
        self.ensure_one()
        return next((row for row in self.wizard_id.original_values or []
                     if row['id'] == self.package_line_id.id), {})

    @api.depends('wizard_id.original_values', 'package_line_id')
    def _compute_bmk(self):
        for line in self:
            line.bmk = line._original_row().get('bmk') or False

    def _preview_row(self):
        self.ensure_one()
        old = self._original_row()
        legacy = self.legacy_product_id
        if self.odoo_product_id and self.odoo_product_id != legacy.odoo_product_id:
            legacy = self.env['sab.product']
        return {**old, 'id': self.package_line_id.id or False,
            'source_id': old.get('source_id') or False,
            'cabinet_id': self.cabinet_bom_id.id or False,
            'cabinet': old.get('cabinet') or self.cabinet_bom_id.name or '',
            'lv': self.lv_position or '', 'product_id': legacy.id or False,
            'odoo_product_id': self.odoo_product_id.id or False,
            'product': (self.odoo_product_id or legacy).display_name or '',
            'quantity': self.quantity, 'unit': self.unit, 'optional': self.optional,
            'unit_purchase_price': self.unit_purchase_price, 'removed': self.remove}

    @api.depends('wizard_id.original_values', 'quantity', 'unit_purchase_price', 'optional', 'remove',
                 'odoo_product_id', 'cabinet_bom_id', 'wizard_id.bom_id.sab_material_baseline',
                 'wizard_id.bom_id.source_cabinet_bom_ids.sab_material_baseline',
                 'wizard_id.bom_id.source_cabinet_bom_ids.sab_material_release_rows')
    def _compute_line_cost_delta(self):
        for line in self:
            original = line._original_row()
            line.before_line_ek = totals([original])['normal'] if original else 0.0
            preview = line._preview_row()
            try:
                line.after_line_ek = totals([preview])['normal']
            except ValueError:
                line.after_line_ek = 0.0  # Parent suppresses invalid preview totals.
            line.line_delta_ek = line.after_line_ek - line.before_line_ek
            bom = line.cabinet_bom_id
            if bom not in line.wizard_id.available_cabinet_ids:
                bom = self.env['sab.project.bom']
            for prefix, (known, baseline) in (
                ('offer', bom._sab_material_baseline_rows() if bom else (False, [])),
                ('technical', bom._sab_material_technical_rows() if bom else (False, [])),
            ):
                reference = material_reference(preview, baseline, known)
                line[prefix + '_line_known'] = reference['known']
                line[prefix + '_line_ek'] = reference['amount'] or 0.0
                line[prefix + '_line_delta_ek'] = (
                    cost_delta(line.after_line_ek, reference['amount'], known)['delta'] or 0.0)
                line[prefix + '_product'] = reference['product'] or (
                    _('Zusätzliche Position') if known else _('Basis nicht erfasst'))

    @api.depends('odoo_product_id', 'wizard_id.bom_id')
    def _compute_product_context(self):
        for line in self:
            product = line.odoo_product_id
            bom = line.wizard_id.bom_id
            company = bom._sab_purchase_workflow_order().company_id if bom else False
            if not company:
                product = self.env['product.product']
            if product and company:
                product = product.with_company(company).with_context(allowed_company_ids=[company.id])
            line.stock_on_hand = product.qty_available if product else 0.0
            line.stock_uom_name = product.uom_id.display_name if product else False
            line.stock_unit_cost = product.standard_price if product else 0.0

    @api.onchange('odoo_product_id')
    def _onchange_product(self):
        for line in self:
            if not line.odoo_product_id:
                continue
            old = line._original_row()
            if line.odoo_product_id.id == old.get('odoo_product_id'):
                line.unit_purchase_price = old['unit_purchase_price']
                line.supplier_product_id = old.get('supplier_product_id') or False
            else:
                bom = line.wizard_id.bom_id
                if not bom:
                    continue
                company = bom._sab_purchase_workflow_order().company_id
                line.unit_purchase_price = line.odoo_product_id.with_company(company).standard_price
                line.supplier_product_id = False

    @api.onchange('supplier_product_id')
    def _onchange_supplier(self):
        for line in self:
            if line.supplier_product_id:
                line.unit_purchase_price = line.supplier_product_id.net_purchase_price

    @api.model_create_multi
    def create(self, vals_list):
        if _SERVICE.get():
            return super().create(vals_list)
        _purchaser(self.env)
        defaults = self.default_get(['wizard_id', 'package_line_id', 'legacy_product_id'])
        prepared = []
        for incoming in vals_list:
            values = {**defaults, **incoming}
            if values.get('package_line_id') or values.get('legacy_product_id'):
                raise ValidationError(_('Ursprungspositionen werden ausschließlich durch den Änderungsdialog geladen.'))
            parent = self.env['sab.bom.material.edit'].browse(values.get('wizard_id')).exists()
            if not parent or len(parent) != 1:
                raise ValidationError(_('Die Materialposition benötigt einen eigenen geöffneten Änderungsdialog.'))
            parent.check_access('write')
            prepared.append({**values, 'wizard_id': parent.id,
                             'package_line_id': False, 'legacy_product_id': False})
        return super().create(prepared)

    def write(self, vals):
        if {'package_line_id', 'legacy_product_id', 'wizard_id'}.intersection(vals):
            raise ValidationError(_('Eine vorhandene Zuordnung darf nicht auf eine andere Ursprungszeile umgebogen werden.'))
        return super().write(vals)

    def _values_for_validation(self):
        self.ensure_one()
        return {'source_id': self.package_line_id.id or False, 'cabinet_id': self.cabinet_bom_id.id,
            'odoo_product_id': self.odoo_product_id.id or False, 'product_id': self.legacy_product_id.id or False,
            'quantity': self.quantity, 'unit': self.unit, 'optional': self.optional,
            'unit_purchase_price': self.unit_purchase_price, 'removed': self.remove}

    def _line_values(self):
        self.ensure_one()
        product = self.odoo_product_id
        legacy = self.legacy_product_id
        if product and product != legacy.odoo_product_id:
            legacy = self.env['sab.product']
        if (not product and not legacy) or (product and (product.sab_is_montage_time or product.type == 'service')):
            raise ValidationError(_('Bitte ein Materialprodukt auswählen; Montagezeit ist kein Material.'))
        if product.company_id and product.company_id != self.wizard_id.bom_id._sab_purchase_workflow_order().company_id:
            raise ValidationError(_('Das Produkt gehört zu einem anderen Unternehmen.'))
        supplier = self.supplier_product_id
        if supplier and ((supplier.odoo_product_id or supplier.product_id.odoo_product_id) != product
                         and (not legacy or supplier.product_id != legacy)):
            raise ValidationError(_('Der Lieferantenartikel gehört nicht zum ausgewählten Materialprodukt.'))
        return {'product_id': legacy.id or False, 'odoo_product_id': product.id or False,
            'quantity': 0.0 if self.remove else self.quantity, 'unit': self.unit, 'optional': self.optional,
            'unit_purchase_price': self.unit_purchase_price, 'supplier_product_id': supplier.id or False,
            'note': self.note or False, 'sab_material_removed': self.remove}
