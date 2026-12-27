"""Material-only baseline, grouped purchasing UI and controlled source revisions.

Released BOMs remain locked through their public CRUD methods. The explicit
purchasing wizard alone may apply validated allocation changes atomically.
No sales, LV price binding, or calculation-master record is written here.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import math

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_project_bom import SabProjectBomLine
from .sab_material_logic import aggregate, comparison, fingerprint, totals, validate_change

_SERVICE = ContextVar('sab_material_control_service', default=False)
_REVIEWED_NTG = ContextVar('sab_material_reviewed_ntg', default=None)
_PROTECTED = {'sab_material_baseline', 'sab_material_baseline_known', 'sab_technical_draft_usage',
              'sab_material_recheck', 'sab_material_release_ek', 'sab_material_release_known',
              'sab_material_release_rows', 'sab_material_release_rows_known',
              'sab_material_revision', 'sab_technical_package_revision',
              'sab_material_reviewed_by_id', 'sab_material_reviewed_at',
              'sab_material_handover_ek', 'sab_material_handover_known', 'sab_material_handover_at'}


@contextmanager
def _service():
    token = _SERVICE.set(True)
    try:
        yield
    finally:
        _SERVICE.reset(token)


def _purchaser(env):
    if not (env.is_superuser() or env.user.has_group('base.group_system')
            or env.user.has_group('sab_project.group_sab_purchasing')):
        raise AccessError(env._('Materialänderungen im Einkauf sind Einkauf oder Administration vorbehalten.'))


def _engineer(env):
    if not (env.is_superuser() or env.user.has_group('base.group_system')
            or env.user.has_group('project.group_project_manager')):
        raise AccessError(env._('Die technische Freigabe benötigt Projektleitungsrechte.'))


def _window(model, record, title, view_xmlid=None):
    # Direct orm.call does not pass through web button-action normalization.
    view_id = record.env.ref(view_xmlid).id if view_xmlid else False
    return {'type': 'ir.actions.act_window', 'res_model': model, 'res_id': record.id,
            'view_mode': 'form', 'views': [(view_id, 'form')], 'target': 'new', 'name': title}


class MaterialBomGeneration(models.Model):
    _inherit = 'sale.order'

    def _sab_bom_values_for_lines(self, calculation_lines):
        self.ensure_one()
        if not self.sab_bom_cabinet_first:
            return super()._sab_bom_values_for_lines(calculation_lines)
        # Delegate material inclusion, fixed quantities and snapshot valuation
        # to the existing generator, but do not merge different LV origins away.
        commands = []
        for calc in calculation_lines.filtered(lambda r: r.line_type == 'item'):
            for operation, record_id, original in super()._sab_bom_values_for_lines(calc):
                if operation != 0:
                    raise ValidationError(_('Unerwartete Stücklistenoperation beim Materialaufbau.'))
                values = dict(original)
                values.update(sequence=(len(commands) + 1) * 10,
                    sab_lv_position=(calc.parent_section_id.lv_position or calc.lv_position or '').strip(),
                    sab_source_calculation_line_id=calc.id)
                commands.append(Command.create(values))
        return commands


class MaterialBom(models.Model):
    _inherit = 'sab.project.bom'

    sab_material_baseline = fields.Json(string='Ursprüngliche Materialkalkulation', readonly=True, copy=False)
    sab_material_baseline_known = fields.Boolean(readonly=True, copy=False)
    sab_technical_draft_usage = fields.Json(string='Materialverwendung im Technikentwurf', readonly=True, copy=False)
    sab_material_currency_id = fields.Many2one(related='order_id.company_id.currency_id', readonly=True)
    sab_material_calculated_ek = fields.Monetary(string='Kalkulierter Material-EK',
        currency_field='sab_material_currency_id', compute='_compute_material_ek')
    sab_material_current_ek = fields.Monetary(string='Aktueller Material-EK',
        currency_field='sab_material_currency_id', compute='_compute_material_ek')
    sab_material_optional_ek = fields.Monetary(string='Optionaler Material-EK (separat)',
        currency_field='sab_material_currency_id', compute='_compute_material_ek')
    sab_material_delta = fields.Monetary(string='Abweichung Material-EK',
        currency_field='sab_material_currency_id', compute='_compute_material_ek')
    sab_material_delta_percent = fields.Float(string='Abweichung (%)', compute='_compute_material_ek', digits=(16, 2))
    sab_material_percent_known = fields.Boolean(compute='_compute_material_ek')
    sab_material_comparison_known = fields.Boolean(compute='_compute_material_ek')
    sab_material_zero_price_count = fields.Integer(string='Positionen mit EK 0,00', compute='_compute_material_ek')
    sab_material_release_ek = fields.Monetary(string='Material-EK bei technischer Freigabe',
        currency_field='sab_material_currency_id', readonly=True, copy=False)
    sab_material_release_known = fields.Boolean(readonly=True, copy=False)
    sab_material_release_rows = fields.Json(string='Materialstand bei technischer Freigabe',
        readonly=True, copy=False)
    sab_material_release_rows_known = fields.Boolean(readonly=True, copy=False)
    sab_material_technical_ek = fields.Monetary(string='Material-EK Technikstand',
        currency_field='sab_material_currency_id', compute='_compute_material_ek')
    sab_material_technical_known = fields.Boolean(compute='_compute_material_ek')
    sab_material_technical_delta = fields.Monetary(string='Abweichung zum Technikstand',
        currency_field='sab_material_currency_id', compute='_compute_material_ek')
    sab_material_technical_percent = fields.Float(string='Abweichung zum Technikstand (%)',
        digits=(16, 2), compute='_compute_material_ek')
    sab_material_technical_percent_known = fields.Boolean(compute='_compute_material_ek')
    sab_material_handover_ek = fields.Monetary(string='Material-EK bei erster Einkaufsfreigabe',
        currency_field='sab_material_currency_id', readonly=True, copy=False)
    sab_material_handover_known = fields.Boolean(readonly=True, copy=False)
    sab_material_handover_at = fields.Datetime(string='Erste Einkaufsfreigabe', readonly=True, copy=False)
    sab_material_revision = fields.Integer(string='Materialrevision', readonly=True, copy=False)
    # An acknowledgement is only a visit. Buying edits advance the material
    # revision, but never this marker. Older edited packages fail closed.
    sab_technical_package_revision = fields.Integer(
        string='Letzte technische Revision der Gesamtstückliste', readonly=True, copy=False)
    sab_material_reviewed_by_id = fields.Many2one('res.users', string='Materialprüfung durch', readonly=True, copy=False)
    sab_material_reviewed_at = fields.Datetime(string='Materialprüfung am', readonly=True, copy=False)
    sab_material_recheck = fields.Boolean(string='Historischer technischer Prüfvermerk', readonly=True, copy=False)
    sab_material_recheck_required = fields.Boolean(compute='_compute_material_ek', string='Historische Prüfsperre')
    sab_material_group_ids = fields.One2many('sab.bom.material.group', 'bom_id', string='Gesamtmaterial nach Artikel', readonly=True)
    sab_material_change_ids = fields.One2many('sab.bom.material.change', 'bom_id', string='Materialänderungsprotokoll', readonly=True)
    sab_engineering_status = fields.Selection(selection_add=[('recheck', 'Einkaufsänderung – technische Prüfung offen')])

    def _sab_material_rows(self):
        self.ensure_one()
        return [line._sab_material_row() for line in self.line_ids.sorted(
            key=lambda line: (line.sequence, line._origin.id or line.id or 0))]

    def _sab_material_baseline_rows(self):
        self.ensure_one()
        if self.bom_scope == 'procurement' and self.sab_cabinet_first:
            cabinets = self.source_cabinet_bom_ids
            return (all(c.sab_material_baseline_known for c in cabinets) and bool(cabinets),
                    [r for c in cabinets for r in (c.sab_material_baseline or [])])
        return self.sab_material_baseline_known, self.sab_material_baseline or []

    def _sab_material_technical_rows(self):
        """Return the immutable first technical release, never current rows.

        Older records can retain a known aggregate without detailed snapshots.
        Those details deliberately remain unknown instead of being backfilled
        from a purchasing revision that happened after technical approval.
        """
        self.ensure_one()
        cabinets = self.source_cabinet_bom_ids if (
            self.bom_scope == 'procurement' and self.sab_cabinet_first) else self
        return (bool(cabinets) and all(c.sab_material_release_rows_known for c in cabinets),
                [row for cabinet in cabinets for row in (cabinet.sab_material_release_rows or [])])

    def _sab_material_technical_cost(self):
        self.ensure_one()
        cabinets = self.source_cabinet_bom_ids if (
            self.bom_scope == 'procurement' and self.sab_cabinet_first) else self
        known = bool(cabinets) and all(c.sab_material_release_known for c in cabinets)
        return known, sum(cabinets.mapped('sab_material_release_ek')) if known else 0.0

    @api.depends('line_ids.quantity', 'line_ids.unit_purchase_price', 'line_ids.optional',
        'line_ids.sab_material_removed', 'sab_material_baseline', 'sab_material_baseline_known',
        'source_cabinet_bom_ids.sab_material_baseline', 'source_cabinet_bom_ids.sab_material_baseline_known',
        'sab_material_release_ek', 'sab_material_release_known',
        'source_cabinet_bom_ids.sab_material_release_ek', 'source_cabinet_bom_ids.sab_material_release_known',
        'sab_material_recheck', 'source_cabinet_bom_ids.sab_material_recheck')
    def _compute_material_ek(self):
        for bom in self:
            known, baseline = bom._sab_material_baseline_rows()
            data = comparison(baseline, bom._sab_material_rows(), known)
            bom.sab_material_calculated_ek = data['base'] or 0.0
            bom.sab_material_current_ek = data['current']
            bom.sab_material_optional_ek = data['optional']
            bom.sab_material_delta = data['delta'] or 0.0
            bom.sab_material_delta_percent = data['percent'] or 0.0
            bom.sab_material_percent_known = data['percent'] is not None
            bom.sab_material_comparison_known = known
            bom.sab_material_zero_price_count = data['zero_prices']
            technical_known, technical_cost = bom._sab_material_technical_cost()
            bom.sab_material_technical_ek = technical_cost
            bom.sab_material_technical_known = technical_known
            bom.sab_material_technical_delta = data['current'] - technical_cost if technical_known else 0.0
            bom.sab_material_technical_percent_known = bool(technical_known and technical_cost)
            bom.sab_material_technical_percent = (
                bom.sab_material_technical_delta / technical_cost * 100.0
                if bom.sab_material_technical_percent_known else 0.0)
            # Retain saved flags as historical metadata, not a second approval
            # gate. Purchasing may revise the released material independently.
            bom.sab_material_recheck_required = False

    @api.depends('bom_scope', 'state', 'order_id.sab_bom_cabinet_first', 'sab_cabinet_first',
        'purchase_release_state', 'sab_handover_package_id', 'sab_handover_package_id.purchase_release_state',
        'sab_material_recheck', 'source_cabinet_bom_ids.sab_material_recheck')
    def _compute_engineering_status(self):
        super()._compute_engineering_status()

    def _sab_material_metadata(self, values):
        if set(values) - _PROTECTED:
            raise ValidationError(_('Unzulässiges internes Materialfeld.'))
        with _service():
            return self.write(values)

    def _sab_released_bom_allowed_fields(self):
        return super()._sab_released_bom_allowed_fields() | _PROTECTED

    @api.model_create_multi
    def create(self, vals_list):
        if not _SERVICE.get() and ('default_sab_technical_draft_usage' in self.env.context
                                   or any(_PROTECTED.intersection(v) for v in vals_list)):
            raise ValidationError(_('Die Materialbasis und Prüfdaten werden ausschließlich vom Ablauf gespeichert.'))
        records = super().create(vals_list)
        for bom, vals in zip(records, vals_list):
            if bom.bom_scope == 'cabinet' and vals.get('sab_cabinet_first') and 'line_ids' in vals:
                # Capture after all generation hooks, once only, before engineering edits.
                bom._sab_material_metadata({'sab_material_baseline': bom._sab_material_rows(),
                                            'sab_material_baseline_known': True})
        return records

    def write(self, vals):
        if _PROTECTED.intersection(vals) and not _SERVICE.get():
            raise ValidationError(_('Kalkulationsbasis und Materialfreigaben sind nicht manuell überschreibbar.'))
        return super().write(vals)

    def _sab_check_technical_content(self):
        managed = self.filtered('sab_cabinet_first')
        for bom in managed:
            lines = bom.line_ids.filtered(lambda l: not l.sab_material_removed)
            if not lines:
                raise ValidationError(_('Eine leere technische Stückliste kann nicht freigegeben werden.'))
            for line in lines:
                line._sab_validate_material_values()
        if self - managed:
            return super(MaterialBom, self - managed)._sab_check_technical_content()
        return True

    def _sab_assert_material_ready(self):
        for bom in self.filtered('sab_cabinet_first'):
            if bom.state != 'released':
                raise ValidationError(_('Die Stückliste muss zuerst technisch freigegeben werden.'))
            if bom.bom_scope == 'procurement' and (
                    not bom.source_cabinet_bom_ids
                    or bom.source_cabinet_bom_ids.filtered(lambda c: c.state != 'released')):
                raise ValidationError(_('Alle enthaltenen Einzelstücklisten müssen zuerst technisch freigegeben werden.'))
        return True

    def _sab_validate_selection(self, order):
        self._sab_assert_material_ready()
        return super()._sab_validate_selection(order)

    def action_review_purchase_costs(self):
        self.ensure_one()
        self.check_access('write')
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sab_project.group_sab_purchase_approver')):
            raise AccessError(_('Die Einkaufsfreigabe benötigt Bestellfreigaberechte.'))
        wizard = self.env['sab.bom.material.review'].create({'bom_id': self.id, 'release_kind': 'purchase'})
        return _window(wizard._name, wizard, _('Material-EK vor Einkaufsfreigabe vergleichen'),
                       'sab_project.sab_material_cost_review_form')

    def action_review_material_costs(self):
        self.ensure_one()
        _engineer(self.env)
        self.check_access('write')
        wizard = self.env['sab.bom.material.review'].create({'bom_id': self.id})
        return _window(wizard._name, wizard, _('Material-EK vor Freigabe vergleichen'),
                       'sab_project.sab_material_cost_review_form')

    def action_release(self):
        self._sab_lock_technical_boms()
        pending = self.filtered(lambda b: b.bom_scope == 'cabinet'
            and b.sab_cabinet_first and b.state != 'released')
        result = super().action_release()
        for bom in pending:
            if not bom.sab_material_release_known:
                bom._sab_material_metadata({'sab_material_release_ek': bom.sab_material_current_ek,
                    'sab_material_release_known': True, 'sab_material_recheck': False,
                    'sab_material_release_rows': bom._sab_material_rows(),
                    'sab_material_release_rows_known': True,
                    'sab_material_reviewed_by_id': self.env.user.id,
                    'sab_material_reviewed_at': fields.Datetime.now()})
        return result

    def action_create_production_order(self):
        self._sab_assert_material_ready()
        return super().action_create_production_order()

    def action_release_for_purchase(self):
        self.ensure_one()
        self.check_access('write')
        if self.bom_scope != 'procurement':
            self._sab_check_project_manager()
        elif not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                  or self.env.user.has_group('sab_project.group_sab_purchase_approver')):
            raise AccessError(_('Die Einkaufsfreigabe benötigt Bestellfreigaberechte.'))
        # Serialize against engineering changes to the linked order without
        # giving procurement users sale.order rights or elevating the release.
        order = self._sab_purchase_workflow_order()
        order._sab_lock_bom_order()
        order.invalidate_recordset(['sab_bom_cabinet_first'])
        self._sab_assert_material_ready()
        result = super().action_release_for_purchase()
        for bom in self.filtered(lambda b: b.sab_cabinet_first and not b.sab_material_handover_known):
            bom._sab_material_metadata({'sab_material_handover_ek': bom.sab_material_current_ek,
                'sab_technical_package_revision': bom.sab_material_revision,
                'sab_material_handover_known': True, 'sab_material_handover_at': fields.Datetime.now()})
        return result

    def _sab_push_to_procurement_workspace(self):
        return super()._sab_push_to_procurement_workspace()

    def action_generate_purchase_requirements(self):
        self.ensure_one()
        if not (self.sab_cabinet_first and self.bom_scope == 'procurement'):
            return super().action_generate_purchase_requirements()
        self._sab_assert_material_ready()
        if self.state != 'released':
            raise ValidationError(_('Die Gesamtstückliste muss technisch freigegeben sein.'))
        # Preserve existing access checks. This method never elevates permissions.
        if not self.env.context.get('sab_procurement_release'):
            self._sab_check_project_manager()
        Requirement = self.env['sab.purchase.requirement']
        existing = self.purchase_requirement_ids.mapped('bom_line_id')
        for line in self.line_ids.filtered(lambda l: not l.optional and not l.sab_material_removed):
            if line not in existing:
                Requirement.create({'bom_line_id': line.id})
        return {'type': 'ir.actions.act_window', 'name': _('Materialanforderung'),
                'res_model': 'sab.purchase.requirement', 'view_mode': 'list,form',
                'domain': [('bom_id', '=', self.id), ('state', '!=', 'cancel')]}

    def _sab_sync_material_groups(self):
        Group = self.env['sab.bom.material.group'].sudo()
        for bom in self.filtered(lambda b: b.bom_scope == 'procurement' and b.sab_cabinet_first):
            known = {g.material_key: g for g in Group.with_context(active_test=False).search([('bom_id', '=', bom.id)])}
            with _service():
                for bucket in aggregate(bom._sab_material_rows()):
                    values = {'bom_id': bom.id, 'material_key': bucket['key'], 'active': True,
                              'line_ids': [Command.set(bucket['line_ids'])]}
                    old = known.pop(bucket['key'], None)
                    if old:
                        old.sudo().write(values)
                    else:
                        Group.create(values)
                for old in known.values():
                    old.sudo().write({'active': False, 'line_ids': [Command.clear()]})
        return True

    def action_open_material_groups(self):
        self.ensure_one()
        self.check_access('read')
        if not (self.sab_cabinet_first and self.bom_scope == 'procurement'):
            raise ValidationError(_('Diese Artikelübersicht benötigt die neue Einkaufs-Gesamtstückliste.'))
        self._sab_sync_material_groups()
        return {'type': 'ir.actions.act_window', 'name': _('Gesamtstückliste – ein Artikel je Zeile'),
                'res_model': 'sab.bom.material.group', 'view_mode': 'list',
                'domain': [('bom_id', '=', self.id)], 'target': 'current'}

    def action_open_procurement_workspace(self):
        # Dashboard navigation changes only the destination, never the existing
        # release, acknowledgement or requirement preparation workflow.
        matrix_requested = self.env.context.get('sab_open_procurement_matrix') is True
        self.ensure_one()
        self.check_access('read')
        if self.purchase_release_state != 'released':
            raise ValidationError(_('Bitte die Gesamtstückliste zuerst ausdrücklich an den Einkauf freigeben.'))
        action = super().action_open_procurement_workspace()
        if self.sab_cabinet_first and self.bom_scope == 'procurement':
            grouped = self.action_open_material_groups()
            if matrix_requested:
                return {
                    'type': 'ir.actions.act_window',
                    'name': _('Einkaufsbearbeitung – Materialmatrix'),
                    'res_model': self._name,
                    'res_id': self.id,
                    'view_mode': 'form',
                    'views': [(self.env.ref('sab_project.view_sab_project_bom_form').id, 'form')],
                    'target': 'current',
                    'context': {'sab_open_procurement_matrix': False},
                }
            return grouped
        return action

    def _sab_lock_material_edit(self):
        """Lock a checked purchasing package and its exact source cabinets.

        Purchasers do not need general sales or production access. The linked
        order accessor only permits the order belonging to a readable BOM in
        an active company; no elevated recordset is returned to the wizard.
        """
        self.ensure_one()
        _purchaser(self.env)
        self.check_access('write')
        if not (self.sab_cabinet_first and self.bom_scope == 'procurement'):
            raise ValidationError(_('Materialänderungen benötigen eine Einkaufs-Gesamtstückliste.'))
        order = self._sab_purchase_workflow_order()
        order._sab_lock_bom_order()
        self.invalidate_recordset(['source_cabinet_bom_ids', 'state', 'purchase_release_state'])
        cabinets = self.source_cabinet_bom_ids
        cabinets.check_access('write')
        if cabinets.filtered(lambda c: c.order_id.id != order.id
                or c.project_id != self.project_id or c.bom_scope != 'cabinet'):
            raise ValidationError(_('Die Schrankzuordnung gehört nicht zum gewählten Beschaffungspaket.'))
        records = self | cabinets
        self.env.cr.execute('SELECT id FROM sab_project_bom WHERE id IN %s ORDER BY id FOR UPDATE',
                            [tuple(sorted(records.ids))])
        records.invalidate_recordset(['state', 'sab_handover_package_id', 'sab_material_revision'])
        self._sab_assert_material_ready()
        return cabinets

    def _sab_check_material_production(self, cabinets):
        self.ensure_one()
        self.check_access('read')
        if cabinets - self.source_cabinet_bom_ids:
            raise ValidationError(_('Fremde Schrankzuordnung.'))
        # A buyer can check the existence of manufacturing history without
        # acquiring permission to read confidential production records.
        if cabinets._sab_production_blocked_bom_ids(lock=True):
            raise ValidationError(_('Für einen betroffenen Schrank besteht bereits ein Fertigungsauftrag. Bitte eine abgestimmte technische Revision durchführen.'))
        return True

    def _sab_sync_changed_material_requirements(self, changed_lines, reset_quantity_lines=None):
        """Rebuild only this revision's demand after the explicit handover.

        The editor has already released reservations under their OLD product
        and unit before modifying any line. Do not refresh unrelated positions
        or keep a manually entered order quantity for a replaced component.
        Price/supplier/note-only changes retain existing reservations and the
        buyer's explicit quantity when a narrower reset set is supplied.
        """
        self.ensure_one()
        if not _SERVICE.get():
            raise AccessError(_('Kein freigegebener Materialänderungsvorgang.'))
        _purchaser(self.env)
        self.check_access('write')
        self._sab_assert_material_ready()
        if changed_lines - self.line_ids:
            raise ValidationError(_('Fremde Materialposition.'))
        reset_lines = changed_lines if reset_quantity_lines is None else reset_quantity_lines
        if reset_lines - changed_lines:
            raise ValidationError(_('Bestellmengen dürfen nur für geänderte Positionen neu berechnet werden.'))
        requirements = self._sab_check_changeable_material(changed_lines)
        if self.purchase_release_state != 'released':
            return requirements
        Requirement = self.env['sab.purchase.requirement'].with_company(
            self._sab_purchase_workflow_order().company_id)
        affected = Requirement.browse()
        recalculate = Requirement.browse()
        for line in changed_lines.sorted('id'):
            requirement = requirements.filtered(lambda r: r.bom_line_id == line)
            cancelled = line.sab_material_removed or line.optional
            if not requirement and not cancelled:
                requirement = Requirement.create({'bom_line_id': line.id})
                reset_lines |= line
            if not requirement:
                continue
            values = {
                'quantity': line.quantity,
                'unit_purchase_price': line.unit_purchase_price,
                'supplier_product_id': line.supplier_product_id.id or False,
                'note': line.note,
                'state': 'cancel' if cancelled else 'open',
            }
            if cancelled or line in reset_lines:
                values.update(quantity_to_order=0.0, quantity_to_order_manual=False)
                recalculate |= requirement
            requirement.with_context(sab_prepare_order_quantity=True).write(values)
            affected |= requirement
        affected.invalidate_recordset()
        active = recalculate.filtered(lambda r: r.state == 'open' and not r.optional)
        active._reserve_available_stock()
        active._sab_prepare_order_quantities(force=True)
        return affected

    def _sab_check_changeable_material(self, lines, *, initial_supplier=False):
        """Do not rewrite supplier orders, stock postings or production history."""
        self.ensure_one()
        self.check_access('write')
        self._sab_purchase_workflow_order()
        if not (self.bom_scope == 'procurement' and self.sab_cabinet_first and self.state == 'released'):
            raise ValidationError(_('Nur eine freigegebene Einkaufs-Gesamtstückliste des neuen Ablaufs kann bearbeitet werden.'))
        if lines - self.line_ids:
            raise ValidationError(_('Fremde Materialposition.'))
        cabinets = lines.mapped('source_cabinet_bom_id')
        # A first supplier for unchanged material is a purchasing decision.
        # All technical edits and supplier replacements keep the production lock.
        if not initial_supplier or lines.supplier_product_id:
            self._sab_check_material_production(cabinets)
        Requirement = self.env['sab.purchase.requirement'].sudo()
        reqs = Requirement.search([('bom_line_id', 'in', lines.ids)])
        if reqs.sab_commission_batch_id and not initial_supplier:
            raise ValidationError(_('Bitte die laufende Kommissionierliste zuerst abschließen oder verwerfen.'))
        if reqs.filtered(lambda r: r.state not in ('open', 'cancel')
                or r.purchase_order_line_id or r.odoo_purchase_line_id):
            raise ValidationError(_('Für diese Position besteht bereits eine Bestellung. Erst Bestelländerung/Storno klären; historische Mengen werden nicht überschrieben.'))
        if reqs.stock_movement_ids.filtered(lambda m: m.movement_type not in ('reserve', 'release')):
            raise ValidationError(_('Material wurde bereits gebucht oder kommissioniert. Eine rückwirkende Stücklistenänderung ist gesperrt.'))
        if reqs and self.env['stock.move'].sudo().search_count([
                ('sab_purchase_requirement_id', 'in', reqs.ids), ('state', '!=', 'cancel')]):
            raise ValidationError(_('Es bestehen Lagerbewegungen für diese Position. Bitte zuerst den Lagerablauf klären.'))
        result = self.env['sab.purchase.requirement'].browse(reqs.ids)
        result.check_access('write')
        return result


class MaterialBomLine(models.Model):
    _inherit = 'sab.project.bom.line'

    sab_lv_position = fields.Char(string='LV / NTG (optional)', copy=True)
    sab_bmk = fields.Char(string='Betriebsmittelkennzeichen (BMK)', copy=False)
    sab_source_calculation_line_id = fields.Many2one('sab.offer.calculation.line',
        string='Ursprüngliche Kalkulationsposition', readonly=True, copy=True, ondelete='restrict')
    sab_material_removed = fields.Boolean(string='Durch Revision entfallen', readonly=True, copy=False)
    sab_extra_material_usage = fields.Selection([('internal', 'Interne Mehrkosten'), ('ntg', 'Kundenabrechenbarer Nachtrag')],
        string='Zusätzliche Materialverwendung', readonly=True, copy=False)
    sab_purchase_ntg_revision_id = fields.Many2one('sale.order', string='Technischer Nachtragsentwurf',
        readonly=True, copy=False, index=True, ondelete='restrict')
    # Set once on the procurement row when an already priced / decided
    # supplement first receives different buying conditions. Existing offers
    # keep their original snapshot shape, including an initially empty vendor.
    sab_ntg_purchase_basis = fields.Json(
        string='Einkaufsbasis der Nachtragskalkulation', readonly=True, copy=False)
    sab_cabinet_label = fields.Char(string='Verteiler / Schrank', compute='_compute_material_cabinet')

    @api.depends('bom_id.cabinet_line_id.description', 'source_cabinet_bom_id.cabinet_line_id.description')
    def _compute_material_cabinet(self):
        for line in self:
            cabinet = line.bom_id if line.bom_id.bom_scope == 'cabinet' else line.source_cabinet_bom_id
            line.sab_cabinet_label = cabinet.cabinet_line_id.description or cabinet.name or ''

    def _sab_material_row(self):
        self.ensure_one()
        native = self.odoo_product_id or self.product_id.odoo_product_id
        cabinet = self.bom_id if self.bom_id.bom_scope == 'cabinet' else self.source_cabinet_bom_id
        source = self.source_cabinet_line_id
        bmk = ((source.sab_bmk if source else self.sab_bmk) or '').strip()
        # Inline form edits use virtual NewId records. Preserve the persisted
        # allocation identity for reference matching; genuinely new rows have
        # no reference until saved and must never leak a NewId into JSON.
        return {'id': self._origin.id or self.id or False, 'product_id': self.product_id.id or False,
            'odoo_product_id': native.id or False, 'product': (native or self.product_id).display_name,
            'quantity': self.quantity, 'unit': self.unit, 'optional': self.optional,
            'unit_purchase_price': self.unit_purchase_price, 'removed': self.sab_material_removed,
            'cabinet_id': cabinet._origin.id or cabinet.id or False, 'cabinet': self.sab_cabinet_label,
            'lv': self.sab_lv_position or '', 'supplier_product_id': self.supplier_product_id.id or False,
            'source_id': source._origin.id or source.id or False,
            'note': self.note or '', 'write_date': str(self.write_date or ''),
            **({'bmk': bmk} if bmk else {})}

    def _sab_validate_material_values(self):
        for line in self:
            product = line.odoo_product_id or line.product_id.odoo_product_id
            if not (product or line.product_id) or (product and (product.sab_is_montage_time or product.type == 'service')):
                raise ValidationError(_('Eine normale Materialposition benötigt ein Materialprodukt, kein Montagezeitprodukt.'))
            if not math.isfinite(line.quantity) or line.quantity <= 0:
                raise ValidationError(_('Materialmengen müssen endlich und größer null sein.'))
            if not math.isfinite(line.unit_purchase_price) or line.unit_purchase_price < 0:
                raise ValidationError(_('Material-Einkaufspreise müssen endlich und nicht negativ sein.'))
        return True

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for incoming in vals_list:
            vals = dict(incoming)
            if any(name in vals or 'default_' + name in self.env.context
                   for name in ('sab_extra_material_usage', 'sab_purchase_ntg_revision_id', 'sab_ntg_purchase_basis')):
                raise AccessError(_('Die zusätzliche Materialverwendung wird ausschließlich im freigegebenen Einkaufsdialog gesetzt.'))
            if vals.get('sab_material_removed') and not _SERVICE.get():
                raise ValidationError(_('Entfallene Positionen werden nur über den Änderungsdialog gekennzeichnet.'))
            if vals.get('source_cabinet_line_id'):
                source = self.browse(vals['source_cabinet_line_id']).exists()
                vals['sab_lv_position'] = source.sab_lv_position or False
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        if {'sab_extra_material_usage', 'sab_purchase_ntg_revision_id', 'sab_ntg_purchase_basis'}.intersection(vals):
            raise AccessError(_('Die zusätzliche Materialverwendung und Nachtragsverknüpfung sind festgeschrieben.'))
        if 'sab_material_removed' in vals and not _SERVICE.get():
            raise ValidationError(_('Bitte Positionen über den Materialänderungsdialog entfernen.'))
        if 'sab_source_calculation_line_id' in vals:
            raise ValidationError(_('Der Kalkulationsursprung darf nicht ausgetauscht werden.'))
        return super().write(vals)

    def _sab_mark_technical_extra(self, usage, revision):
        """Classify a just-approved cabinet addition and its exact package copy once."""
        self.ensure_one()
        _engineer(self.env)
        if not _SERVICE.get():
            raise AccessError(_('Die Entscheidung gehört zur technischen Freigabe.'))
        package, cabinet, source = self.bom_id, self.source_cabinet_bom_id, self.source_cabinet_line_id
        if (usage not in ('ntg', 'internal') or bool(revision) != (usage == 'ntg')
                or package.bom_scope != 'procurement' or package.state != 'released'
                or not source or source.bom_id != cabinet or cabinet.state != 'released'
                or cabinet.sab_handover_package_id != package or cabinet not in package.source_cabinet_bom_ids
                or cabinet.order_id != package.order_id
                or any(row.sab_material_removed or row.optional or row.sab_extra_material_usage
                       or row.sab_purchase_ntg_revision_id for row in source | self)
                or any(self[field] != source[field] for field in (
                    'product_id', 'odoo_product_id', 'quantity', 'unit', 'unit_purchase_price'))
                or (revision and (not revision.sab_purchase_ntg_review or revision.sab_purchase_ntg_no_bill_at
                                  or revision.sab_revision_of_id != package.order_id))):
            raise ValidationError(_('Die neue Materialposition passt nicht zur technischen Freigabe.'))
        # Public CRUD on released rows stays locked. Only the package copy
        # feeds the revision, so material never appears twice in the offer.
        super(SabProjectBomLine, source).write({'sab_extra_material_usage': usage})
        super(SabProjectBomLine, self).write({'sab_extra_material_usage': usage,
                                             'sab_purchase_ntg_revision_id': revision.id if revision else False})

    def _sab_apply_supplier_pair(self, supplier, price):
        """Only for the locked, validated pair in _sab_apply_supplier_costs.

        No client-supplied field list. The procurement row and its cabinet
        receive the same buying terms. Contractual lines are never rewritten.
        """
        self.ensure_one()
        physical = self.source_cabinet_line_id
        if (not _SERVICE.get() or not physical or self.bom_id.bom_scope != 'procurement'
                or physical.bom_id != self.source_cabinet_bom_id
                or self.sab_extra_material_usage != physical.sab_extra_material_usage
                or self.sab_material_removed or physical.sab_material_removed
                or self.optional or physical.optional):
            raise ValidationError(_('Die Materialzuordnung zum Verteiler ist nicht eindeutig.'))
        terms = {'supplier_product_id': supplier.id, 'unit_purchase_price': price}
        revision = self.sab_purchase_ntg_revision_id
        if self.sab_extra_material_usage == 'ntg' or revision:
            if (self.sab_extra_material_usage != 'ntg' or not revision or not revision.sab_purchase_ntg_review
                    or revision.sab_revision_of_id != self.bom_id.order_id
                    or revision.company_id != self.env.company
                    or physical.sab_purchase_ntg_revision_id):
                raise ValidationError(_('Die Nachtragsposition ist nicht eindeutig dem Auftrag zugeordnet.'))
            preserve = self.sab_purchase_ntg_calculation_ids or revision.sab_purchase_ntg_no_bill_at
        else:
            preserve = self.env['sab.offer.calculation.line'].search_count([
                ('sab_increase_material_id', '=', self.id),
                ('order_id.sab_purchase_ntg_review', '=', True),
                ('order_id.sab_revision_of_id', '=', self.bom_id.order_id.id),
            ], limit=1)
            if not preserve:
                physical._sab_apply_controlled_values(terms)
                self._sab_apply_controlled_values(terms)
                return
        package_terms = dict(terms)
        if preserve and not self.sab_ntg_purchase_basis:
            package_terms['sab_ntg_purchase_basis'] = {
                'supplier_product_id': self.supplier_product_id.id or False,
                'unit_purchase_price': self.unit_purchase_price,
            }
        # The same released-line write boundary as _sab_apply_controlled_values,
        # without granting the material editor permission to reprice a contract.
        super(SabProjectBomLine, physical).write(terms)
        super(SabProjectBomLine, self).write(package_terms)

    def _sab_apply_controlled_values(self, values):
        """Only called after role, allocation, history and concurrency validation."""
        if not _SERVICE.get():
            raise AccessError(_('Kein freigegebener Materialänderungsvorgang.'))
        for line in self.filtered(lambda l: l.sab_extra_material_usage == 'ntg'):
            # No client context can authorize this. The locked buyer matrix
            # binds both physical and procurement rows to the reviewed values.
            scope = _REVIEWED_NTG.get()
            immutable = ('product_id', 'odoo_product_id', 'unit', 'optional', 'supplier_product_id', 'note')
            expected = (values.get('quantity'), values.get('unit_purchase_price'), values.get('sab_material_removed'))
            if (not scope or scope[0] is not self.env.cr or scope[1] != self.env.uid
                    or scope[2].get(line.id) != expected
                    or any(values.get(k) != getattr(line[k], 'id', line[k]) for k in immutable)):
                raise ValidationError(_('Nachtragsmaterial muss vor einer Mengen-/Artikeländerung mit dem Nachtragsentwurf abgestimmt werden.'))
        allowed = {'product_id', 'odoo_product_id', 'quantity', 'unit', 'optional',
                   'unit_purchase_price', 'supplier_product_id', 'note', 'sab_material_removed'}
        if set(values) - allowed:
            raise ValidationError(_('Unzulässige Änderung an der Schrankzuordnung.'))
        # Deliberately bypass the original immutable-line CRUD guard only for
        # this explicit, whitelisted revision. ORM ACLs/constraints still run.
        return super(SabProjectBomLine, self).write(values)

    @api.model
    def _sab_create_controlled_values(self, values):
        values = dict(values)
        if values.get('sab_material_removed') is False:
            values.pop('sab_material_removed')
        if not _SERVICE.get():
            raise AccessError(_('Kein Materialänderungsvorgang.'))
        allowed = {'bom_id', 'sequence', 'product_id', 'odoo_product_id', 'quantity', 'unit',
                   'optional', 'unit_purchase_price', 'supplier_product_id', 'note',
                   'source_cabinet_bom_id', 'source_cabinet_line_id', 'sab_lv_position',
                   'sab_extra_material_usage', 'sab_purchase_ntg_revision_id'}
        if set(values) - allowed:
            raise ValidationError(_('Unzulässiges Materialfeld.'))
        return super(SabProjectBomLine, self).create(values)

    def action_sab_find_purchase_ntg_calculation_items(self):
        self.ensure_one()
        self.check_access('read')
        revision = self.sab_purchase_ntg_revision_id
        if not revision or self.sab_extra_material_usage != 'ntg':
            raise ValidationError(_('Die Position gehört zu keinem technischen Nachtragsentwurf.'))
        revision.check_access('read')
        product = self.odoo_product_id or self.product_id.odoo_product_id
        if not product:
            raise ValidationError(_('Die Materialposition besitzt kein eindeutiges Produkt.'))
        # Exact native variant, or legacy relation only when no native
        # component product exists. Do not select or reuse an LV price.
        return {'type': 'ir.actions.act_window', 'name': _('Kalkulationsartikel mit genau diesem Material'),
                'res_model': 'sab.calculation.item.line', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.sab_purchase_ntg_candidate_list').id, 'list')],
                'domain': [('calculation_item_id.active', '=', True), ('position_type', '=', 'normal'),
                           ('quantity', '>', 0), '|', ('odoo_product_id', '=', product.id),
                           '&', ('odoo_product_id', '=', False), ('product_id.odoo_product_id', '=', product.id)],
                'target': 'new', 'context': {'create': False, 'edit': False, 'delete': False}}


class MaterialGroup(models.Model):
    _name = 'sab.bom.material.group'
    _description = 'SAB-P Gesamtmaterial mit Schrankaufteilung'
    _order = 'id'

    bom_id = fields.Many2one('sab.project.bom', required=True, readonly=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='bom_id.order_id.company_id', store=True, readonly=True)
    sab_matrix_order_id = fields.Many2one(related='bom_id.order_id', string='Kundenauftrag',
                                         compute_sudo=False, readonly=True)
    active = fields.Boolean(default=True, readonly=True)
    material_key = fields.Char(required=True, readonly=True, index=True)
    line_ids = fields.Many2many('sab.project.bom.line', 'sab_material_group_line_rel',
        'group_id', 'line_id', readonly=True)
    name = fields.Char(string='Artikel', compute='_compute_values')
    odoo_product_id = fields.Many2one('product.product', string='Produkt', compute='_compute_values')
    quantity = fields.Float(string='Gesamtbedarf', compute='_compute_values', digits=(16, 3))
    unit = fields.Char(string='Einheit', compute='_compute_values')
    optional = fields.Boolean(string='Optional', compute='_compute_values')
    allocation_text = fields.Text(string='Schränke / Teilmengen / LV', compute='_compute_values')
    currency_id = fields.Many2one(related='bom_id.sab_material_currency_id', readonly=True)
    unit_purchase_price = fields.Float(string='EK je Einheit (gewichtet)', digits=(16, 4), compute='_compute_values')
    purchase_total = fields.Monetary(string='EK gesamt', currency_field='currency_id', compute='_compute_values')
    _group_unique = models.Constraint('UNIQUE(bom_id, material_key)', 'Der Artikel ist bereits zusammengefasst.')

    @api.depends('line_ids', 'line_ids.quantity', 'line_ids.unit_purchase_price', 'line_ids.sab_lv_position',
        'line_ids.sab_cabinet_label', 'line_ids.sab_material_removed', 'line_ids.odoo_product_id',
        'line_ids.product_id', 'line_ids.product_id.odoo_product_id', 'line_ids.unit', 'line_ids.optional')
    def _compute_values(self):
        for group in self:
            values = aggregate([line._sab_material_row() for line in group.line_ids])
            value = values[0] if values else {}
            native = group.line_ids[:1].odoo_product_id or group.line_ids[:1].product_id.odoo_product_id
            group.odoo_product_id = native
            group.name = (native or group.line_ids[:1].product_id).display_name or ''
            group.quantity = value.get('quantity', 0)
            group.unit_purchase_price = value.get('unit_price', 0)
            group.purchase_total = value.get('cost', 0)
            group.unit = value.get('unit', '')
            group.optional = value.get('optional', False)
            group.allocation_text = value.get('allocation_text', '')

    @api.model_create_multi
    def create(self, vals_list):
        if not _SERVICE.get():
            raise AccessError(_('Artikelzusammenfassungen werden aus den Schrankzuordnungen aufgebaut.'))
        return super().create(vals_list)

    def write(self, vals):
        if not _SERVICE.get():
            raise AccessError(_('Bitte „Zuordnung / Material bearbeiten“ verwenden.'))
        return super().write(vals)

    def unlink(self):
        if not _SERVICE.get():
            raise AccessError(_('Zusammenfassungen dürfen nicht einzeln gelöscht werden.'))
        return super().unlink()

    def action_open_requirement_details(self):
        self.check_access('read')
        if self.mapped('bom_id').filtered(lambda b: b.purchase_release_state != 'released'):
            raise ValidationError(_('Die Gesamtstückliste wurde noch nicht an den Einkauf freigegeben.'))
        return {'type': 'ir.actions.act_window', 'name': _('Schrankbedarf und Bestellstatus'),
                'res_model': 'sab.purchase.requirement', 'view_mode': 'list,form',
                'domain': [('bom_line_id', 'in', self.mapped('line_ids').ids), ('state', '!=', 'cancel')]}

    def action_prepare_purchase(self):
        _purchaser(self.env)
        self.check_access('read')
        if not self:
            raise ValidationError(_('Bitte Artikel für den Bestellvorschlag markieren.'))
        packages = self.mapped('bom_id')
        for package in packages.sorted(lambda b: (b.order_id.id, b.id)):
            package._sab_purchase_workflow_order()._sab_lock_bom_order()
        packages._sab_assert_material_ready()
        if packages.filtered(lambda b: b.purchase_release_state != 'released'):
            raise ValidationError(_('Die ausgewählten Gesamtstücklisten müssen zuerst an den Einkauf freigegeben werden.'))
        requirements = self.env['sab.purchase.requirement'].search([
            ('bom_line_id', 'in', self.mapped('line_ids').ids), ('state', '=', 'open'), ('optional', '=', False)])
        return requirements.action_create_standard_purchase_orders_from_selection()

    def action_edit_allocations(self):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access('read')
        self.bom_id.check_access('write')
        self.bom_id._sab_check_changeable_material(self.line_ids)
        wizard = self.env['sab.bom.material.edit'].create({'group_id': self.id})
        return _window(wizard._name, wizard, _('Material und Schrankaufteilung bearbeiten'),
                       'sab_project.sab_material_edit_form')

    def action_sab_review_assigned_supplier(self):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access('read')
        assignment_id = self.env.context.get('sab_supplier_review_assignment_id')
        if type(assignment_id) is not int or assignment_id <= 0:
            raise ValidationError(_('Bitte die Material-EK-Prüfung aus der Lieferantenzuordnung öffnen.'))
        assignment = self.env['sab.supplier.assignment.wizard'].browse(assignment_id).exists()
        if not assignment:
            raise ValidationError(_('Die Lieferantenzuordnung ist nicht mehr verfügbar. Bitte neu öffnen.'))
        return assignment._open_completed_group_review(self)

    def action_assign_suppliers(self):
        """Reach supplier master assignment without changing material/history."""
        _purchaser(self.env)
        self.check_access('read')
        if not self:
            raise ValidationError(_('Bitte Artikel für die Lieferantenzuordnung markieren.'))
        return self.env['sab.supplier.assignment.wizard']._open(
            groups=self, ask_confirmation=False,
        )


class MaterialPackageWizard(models.TransientModel):
    _inherit = 'sab.procurement.package.wizard'

    def action_create_procurement_package(self):
        action = super().action_create_procurement_package()
        package = self.env['sab.project.bom'].browse(action.get('res_id')).exists()
        if package.sab_cabinet_first:
            package._sab_sync_material_groups()
        return action


class MaterialRequirementGuard(models.Model):
    _inherit = 'sab.purchase.requirement'

    def _sab_lock_material_ordering(self):
        """Serialize every order entry with material edits, then refresh it.

        The native list/selection entry points can bypass the older action.
        Their supplier and price decisions must see the requirement AFTER a
        concurrent material edit commits, not a previously prefetched value.
        """
        _purchaser(self.env)
        self.check_access('read')
        boms = self.mapped('bom_id')
        for bom in boms.sorted(lambda b: (b.order_id.id, b.id)):
            bom._sab_purchase_workflow_order()._sab_lock_bom_order()
        managed = boms.filtered('sab_cabinet_first')
        locked_boms = managed | managed.mapped('source_cabinet_bom_ids')
        if locked_boms:
            self.env.cr.execute('SELECT id FROM sab_project_bom WHERE id IN %s ORDER BY id FOR UPDATE',
                                [tuple(sorted(locked_boms.ids))])
        if self:
            self.env.cr.execute('SELECT id FROM sab_purchase_requirement WHERE id IN %s ORDER BY id FOR UPDATE',
                                [tuple(sorted(self.ids))])
            self.invalidate_recordset()
            lines = self.mapped('bom_line_id')
            (lines | lines.mapped('source_cabinet_line_id')).invalidate_recordset()
        (boms | locked_boms).invalidate_recordset(['state', 'purchase_release_state'])
        boms._sab_assert_material_ready()
        return True

    def _sab_supplier_selection_state(self):
        """Only server-observed demand/source values form a supplier snapshot."""
        self.ensure_one()
        self.check_access('read')
        self.bom_id._sab_purchase_workflow_order()
        line = self.bom_line_id
        source = line.source_cabinet_line_id
        return {'id': self.id, 'bom_id': self.bom_id.id,
            'product_id': self.odoo_product_id.id or False,
            'quantity': self.quantity, 'unit': self.unit, 'optional': self.optional,
            'unit_purchase_price': self.unit_purchase_price,
            'supplier_product_id': self.supplier_product_id.id or False,
            'quantity_to_order': self.quantity_to_order,
            'quantity_to_order_manual': self.quantity_to_order_manual,
            'state': self.state, 'odoo_purchase_line_id': self.odoo_purchase_line_id.id or False,
            'purchase_order_line_id': self.purchase_order_line_id.id or False,
            'bom_state': self.bom_id.state, 'purchase_release_state': self.bom_id.purchase_release_state,
            'line': line._sab_material_row(), 'source': source._sab_material_row() if source else None}

    def _sab_validate_material_supplier(self, supplier):
        self.ensure_one()
        supplier = supplier.exists()
        if not supplier or len(supplier) != 1:
            raise ValidationError(_('Bitte einen gültigen Lieferantenartikel auswählen.'))
        supplier.check_access('read')
        product = supplier.odoo_product_id or supplier.product_id.odoo_product_id
        if product != self.odoo_product_id:
            raise ValidationError(_('Der Lieferantenartikel gehört nicht zum aktuellen Materialprodukt.'))
        today = fields.Date.context_today(self)
        if (not supplier.active or not supplier.supplier_id.partner_id
                or (supplier.valid_from and supplier.valid_from > today)
                or (supplier.valid_until and supplier.valid_until < today)):
            raise ValidationError(_('Der Lieferantenartikel ist nicht aktiv oder zum heutigen Datum nicht gültig.'))
        company = self.bom_id._sab_purchase_workflow_order().company_id
        if product.company_id and product.company_id != company:
            raise ValidationError(_('Das Materialprodukt gehört zu einem anderen Unternehmen.'))
        if supplier not in self.env['sab.supplier.assignment.wizard']._candidates(
                product, company, self._sab_expected_odoo_uom()):
            raise ValidationError(_('Lieferant, Kontakt, Artikelnummer, Unternehmen oder Mengeneinheit ist nicht mehr gültig. Bitte einen anderen Lieferantenartikel auswählen.'))
        return True

    def _sab_apply_supplier_costs(self, selections):
        """Apply reviewed supplier prices without changing physical demand.

        ``selections`` maps every selected requirement ID to supplier_product_id
        and unit_purchase_price. It cannot change products, quantities or source
        allocations. The caller wraps this and native ordering in one savepoint.
        """
        _purchaser(self.env)
        self.check_access('write')
        if set(selections) != set(self.ids):
            raise ValidationError(_('Die Lieferantenauswahl enthält fehlende oder fremde Materialpositionen.'))
        self._sab_lock_material_ordering()
        prepared = []
        for requirement in self:
            selected = selections[requirement.id]
            if set(selected) != {'supplier_product_id', 'unit_purchase_price'}:
                raise ValidationError(_('Unzulässige Daten in der Lieferantenauswahl.'))
            supplier = self.env['sab.supplier.product'].browse(selected['supplier_product_id'])
            requirement._sab_validate_material_supplier(supplier)
            price = selected['unit_purchase_price']
            if not isinstance(price, (int, float)) or isinstance(price, bool) or not math.isfinite(price) or price < 0:
                raise ValidationError(_('Der gewählte Material-EK muss endlich und nicht negativ sein.'))
            if (requirement.state != 'open' or requirement.optional
                    or requirement.odoo_purchase_line_id or requirement.purchase_order_line_id
                    or requirement.bom_id.purchase_release_state != 'released'):
                raise ValidationError(_('Die Materialposition ist nicht mehr frei zur Lieferantenauswahl. Bitte die Auswahl neu öffnen.'))
            managed = requirement.bom_id.sab_cabinet_first and requirement.bom_id.bom_scope == 'procurement'
            changed = supplier != requirement.supplier_product_id or price != requirement.unit_purchase_price
            if managed and changed:
                package = requirement.bom_id
                line = requirement.bom_line_id
                package._sab_check_changeable_material(
                    line, initial_supplier=not requirement.supplier_product_id)
                source = line.source_cabinet_line_id
                if (not source or source.bom_id not in package.source_cabinet_bom_ids
                        or source.bom_id != line.source_cabinet_bom_id or source.bom_id.state != 'released'):
                    raise ValidationError(_('Die verbindliche Schrankzuordnung der Lieferantenauswahl ist ungültig.'))
                for key in ('product_id', 'odoo_product_id', 'quantity', 'unit', 'optional',
                            'unit_purchase_price', 'supplier_product_id', 'sab_lv_position', 'sab_material_removed'):
                    source_value, line_value = source[key], line[key]
                    if key == 'sab_lv_position':
                        source_value, line_value = source_value or '', line_value or ''
                    if source_value != line_value:
                        raise ValidationError(_('Einzel- und Gesamtstückliste weichen voneinander ab. Bitte vor der Lieferantenauswahl klären.'))
                if (requirement.quantity != line.quantity or requirement.unit != line.unit
                        or requirement.optional != line.optional
                        or requirement.odoo_product_id != (line.odoo_product_id or line.product_id.odoo_product_id)
                        or requirement.unit_purchase_price != line.unit_purchase_price
                        or requirement.supplier_product_id != line.supplier_product_id):
                    raise ValidationError(_('Materialanforderung und Stückliste weichen voneinander ab. Bitte vor der Lieferantenauswahl klären.'))
            prepared.append((requirement, supplier, float(price), managed, changed))
        with self.env.cr.savepoint(), _service():
            # The order lock precedes both approval and pricing. Purchasing
            # needs no sales ACLs to keep this internal purchase basis intact.
            changed = self.browse([r.id for r, _, _, managed, edited in prepared if managed and edited])
            ntg = changed.sudo().bom_line_id.filtered('sab_purchase_ntg_revision_id')
            if ntg:
                from .sab_purchase_ntg_billing import _acquire_billing_gates, _lock_ntg_source_rows
                revisions = ntg.sab_purchase_ntg_revision_id
                revisions._sab_lock_bom_order()
                _acquire_billing_gates(self.env.cr, ntg.bom_id.order_id.ids)
                _lock_ntg_source_rows(ntg | ntg.source_cabinet_line_id)
                revisions.invalidate_recordset()
            packages = self.mapped('bom_id').filtered(lambda b: b.sab_cabinet_first and b.bom_scope == 'procurement')
            for package in packages:
                entries = [entry for entry in prepared if entry[0].bom_id == package and entry[4]]
                if not entries:
                    continue
                before = package._sab_material_rows()
                old_cost = package.sab_material_current_ek
                cabinets = self.env['sab.project.bom']
                for requirement, supplier, price, _managed, _changed in entries:
                    line = requirement.bom_line_id
                    values = {'supplier_product_id': supplier.id, 'unit_purchase_price': price}
                    line.sudo()._sab_apply_supplier_pair(supplier, price)
                    # Never reapply quantities, status or technical fields here.
                    requirement.write(values)
                    cabinets |= line.source_cabinet_bom_id
                for cabinet in cabinets:
                    cabinet._sab_material_metadata({'sab_material_revision': cabinet.sab_material_revision + 1})
                package._sab_material_metadata({'sab_material_revision': package.sab_material_revision + 1})
                self.env['sab.bom.material.change'].sudo().create({
                    'bom_id': package.id, 'reason': _('Lieferantenauswahl'),
                    'before_values': before, 'after_values': package._sab_material_rows(),
                    'changed_by_id': self.env.user.id, 'cabinet_ids': [Command.set(cabinets.ids)],
                    'before_ek': old_cost, 'after_ek': package.sab_material_current_ek,
                })
                package._sab_sync_material_groups()
                for bom in package | cabinets:
                    bom.message_post(body=_('Lieferantenauswahl und geprüfter Material-EK übernommen. Technikstand, Mengen und Reservierungen bleiben erhalten.'))
            for requirement, supplier, price, managed, _changed in prepared:
                if not managed:
                    requirement.write({'supplier_product_id': supplier.id, 'unit_purchase_price': price})
        return True

    def _sab_standard_purchase_requirements(self):
        requirements = super()._sab_standard_purchase_requirements()
        for requirement in requirements.filtered(lambda r: r.bom_id.sab_cabinet_first):
            requirement._sab_validate_material_supplier(requirement.supplier_product_id)
        return requirements

    def action_create_purchase_orders(self):
        self._sab_lock_material_ordering()
        if self.filtered(lambda requirement: requirement.bom_id.sab_cabinet_first
                         and requirement.bom_id.bom_scope == 'procurement'):
            # Every entry to the new material workflow uses native Odoo orders.
            # Keep a mixed selection together: native supplier resolution and
            # validation must complete for all rows before any order is created.
            return self.action_create_standard_purchase_orders_from_selection()
        return super().action_create_purchase_orders()

    def action_create_standard_purchase_orders(self):
        self._sab_lock_material_ordering()
        return super().action_create_standard_purchase_orders()

    def action_create_standard_purchase_orders_from_selection(self):
        self._sab_lock_material_ordering()
        return super().action_create_standard_purchase_orders_from_selection()


class MaterialChange(models.Model):
    _name = 'sab.bom.material.change'
    _description = 'SAB-P unveränderliches Materialänderungsprotokoll'
    _order = 'id desc'
    bom_id = fields.Many2one('sab.project.bom', required=True, ondelete='restrict', readonly=True)
    company_id = fields.Many2one(related='bom_id.order_id.company_id', store=True, readonly=True)
    reason = fields.Text(string='Änderungsgrund', required=True, readonly=True)
    before_values = fields.Json(string='Vorher', readonly=True)
    after_values = fields.Json(string='Nachher', readonly=True)
    changed_by_id = fields.Many2one('res.users', string='Geändert durch', readonly=True, required=True)
    changed_at = fields.Datetime(string='Geändert am', default=fields.Datetime.now, readonly=True)
    cabinet_ids = fields.Many2many('sab.project.bom', string='Betroffene Schränke', readonly=True)
    before_ek = fields.Float(string='Material-EK vorher', readonly=True, digits=(16, 4))
    after_ek = fields.Float(string='Material-EK nachher', readonly=True, digits=(16, 4))

    @api.model_create_multi
    def create(self, vals_list):
        if not _SERVICE.get():
            raise AccessError(_('Änderungsprotokolle werden nur beim Anwenden erzeugt.'))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(_('Ein Materialänderungsprotokoll ist unveränderlich.'))

    def unlink(self):
        raise AccessError(_('Ein Materialänderungsprotokoll darf nicht gelöscht werden.'))
