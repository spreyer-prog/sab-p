"""Book actual work on a finished cabinet without reopening production."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import format_date, formatLang

from .sab_material_logic import fingerprint


_INPUTS = {'draft_id', 'step_id', 'user_id', 'work_date', 'hours', 'note', 'confirmed'}


def _entries(production):
    return production.env['sab.time.entry'].search([
        ('production_order_id', '=', production.id), ('project_id', '=', production.project_id.id)])


def _snapshot(entries):
    # write_date alone cannot distinguish two edits within a second.
    return fingerprint(entries.read([
        'production_step_id', 'user_id', 'work_date', 'activity_type', 'name',
        'hours', 'hourly_cost', 'note', 'state'], load=None))


class ProductionDispatchTime(models.Model):
    _inherit = 'sab.production.order'

    def action_sab_dispatch_time(self):
        self.ensure_one()
        self._sab_check_dispatch_booking()
        wizard = self.env['sab.dispatch.time.wizard'].create({'production_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Zeit nachtragen'),
                'res_model': wizard._name, 'res_id': wizard.id, 'target': 'new',
                'view_mode': 'form', 'views': [(self.env.ref(
                    'sab_project.view_sab_dispatch_time_wizard_form').id, 'form')],
                'context': {'default_production_id': self.id, 'form_view_initial_mode': 'edit'}}


class DispatchTimeWizard(models.TransientModel):
    _name = 'sab.dispatch.time.wizard'
    _description = 'Fertigungszeit nachtragen'

    production_id = fields.Many2one('sab.production.order', string='Fertigungsauftrag',
                                    required=True, readonly=True, ondelete='cascade')
    project_id = fields.Many2one(related='production_id.project_id', string='Projekt')
    company_id = fields.Many2one('res.company', readonly=True, required=True)
    entry_ids = fields.Many2many('sab.time.entry', compute='_compute_entries', string='Bisherige Zeiten')
    unbooked_steps = fields.Text(compute='_compute_entries', string='Erledigt ohne gebuchte Zeit')
    snapshot = fields.Char(readonly=True, required=True)
    draft_id = fields.Many2one('sab.time.entry', string='Offenen Entwurf buchen', ondelete='cascade')
    draft_details = fields.Text(compute='_compute_draft_details', string='Zu buchender Entwurf')
    step_id = fields.Many2one('sab.production.step', string='Erledigter Schritt', ondelete='cascade')
    user_id = fields.Many2one('res.users', string='Ausführender Mitarbeiter')
    work_date = fields.Date(string='Arbeitstag')
    hours = fields.Float(string='Ist-Stunden', digits=(16, 2))
    note = fields.Text(string='Bemerkung')
    confirmed = fields.Boolean(string='Die Zeit wurde tatsächlich geleistet und ist noch nicht gebucht.')
    result_entry_id = fields.Many2one('sab.time.entry', readonly=True, ondelete='cascade')

    @api.depends('production_id')
    def _compute_entries(self):
        for wizard in self:
            done = wizard.production_id.step_ids.filtered(lambda s: s.state == 'done' and s.finished_at)
            entries = _entries(wizard.production_id) if wizard.production_id else self.env['sab.time.entry']
            wizard.entry_ids = entries
            missing = done - entries.filtered(lambda e: e.state == 'confirmed').production_step_id
            wizard.unbooked_steps = ' · '.join(missing.mapped('name'))

    @api.depends('draft_id')
    def _compute_draft_details(self):
        for wizard in self:
            entry = wizard.draft_id & wizard.entry_ids
            wizard.draft_details = _(
                '%(date)s · %(user)s · %(step)s · %(hours)s h · Kostensatz %(rate)s/h\n%(name)s\n%(note)s',
                date=format_date(self.env, entry.work_date), user=entry.user_id.display_name,
                step=entry.production_step_id.display_name, hours=formatLang(self.env, entry.hours, digits=2),
                rate=formatLang(self.env, entry.hourly_cost, digits=2),
                name=entry.name, note=entry.note or '') if entry else False

    @api.onchange('draft_id', 'step_id', 'user_id', 'work_date', 'hours', 'note')
    def _onchange_time(self):
        self.confirmed = False
        if self.draft_id:
            self.update(dict(step_id=False, user_id=False, work_date=False, hours=0, note=False))

    def _clean(self):
        return self.with_context({'allowed_company_ids': [self.env.company.id],
                                  'lang': self.env.lang, 'tz': self.env.user.tz})

    @api.model_create_multi
    def create(self, vals_list):
        clean = self._clean()
        prepared = []
        for vals in vals_list:
            if set(vals) - _INPUTS - {'production_id'}:
                raise AccessError(_('Der Buchungsstand wird aus dem Fertigungsauftrag übernommen.'))
            production_id = vals.get('production_id', self.env.context.get('default_production_id'))
            if type(production_id) is not int or production_id <= 0:
                raise ValidationError(_('Bitte einen gültigen Fertigungsauftrag auswählen.'))
            production = clean.env['sab.production.order'].browse(production_id).exists()
            if not production:
                raise ValidationError(_('Bitte einen gültigen Fertigungsauftrag auswählen.'))
            production._sab_check_dispatch_booking()
            prepared.append(dict(vals, production_id=production.id, company_id=clean.env.company.id,
                                 snapshot=_snapshot(_entries(production))))
        return super(DispatchTimeWizard, clean).create(prepared)

    def write(self, vals):
        if set(vals) - _INPUTS or self.filtered('result_entry_id'):
            raise AccessError(_('Die Zuordnung und bereits gebuchte Zeiten sind gesperrt.'))
        if set(vals) - {'confirmed'} and 'confirmed' not in vals:
            vals = dict(vals, confirmed=False)
        return super().write(vals)

    def _time_to_book(self, production):
        entries = _entries(production)
        draft = self.draft_id
        if draft:
            if self.step_id or self.user_id or self.work_date or self.hours or self.note:
                raise ValidationError(_('Zum Buchen eines Entwurfs bitte die Eingaben für neue Zeiten leeren.'))
            if draft not in entries:
                raise ValidationError(_('Der Zeitentwurf gehört nicht zu diesem Fertigungsauftrag.'))
            draft.check_access('write')
            self.env.cr.execute('SELECT id FROM sab_time_entry WHERE id = %s FOR UPDATE', [draft.id])
            draft.invalidate_recordset()
            if draft.state != 'draft':
                raise ValidationError(_('Dieser Zeitentwurf ist bereits gebucht.'))
        if _snapshot(entries) != self.snapshot:
            raise ValidationError(_('Die Zeitbuchungen haben sich geändert. Bitte den Dialog erneut öffnen.'))
        step = draft.production_step_id if draft else self.step_id
        user = draft.user_id if draft else self.user_id
        hours = draft.hours if draft else self.hours
        day = draft.work_date if draft else self.work_date
        if (not step or step.production_order_id != production or step.project_id != production.project_id
                or step.state != 'done' or not step.finished_at):
            raise ValidationError(_('Bitte einen erledigten Schritt dieses Fertigungsauftrags wählen.'))
        if not user or not user.active or user.share or self.env.company not in user.company_ids:
            raise ValidationError(_('Bitte einen aktiven internen Mitarbeiter dieser Firma wählen.'))
        if not day or day > fields.Date.context_today(self) or not isfinite(hours) or hours <= 0:
            raise ValidationError(_('Bitte den tatsächlichen Arbeitstag und positive Ist-Stunden angeben.'))
        if draft:
            return draft
        if any(row.state == 'draft' and row.production_step_id == step and row.user_id == user
               and row.work_date == day and row.hours == hours for row in entries):
            raise ValidationError(_('Dafür gibt es bereits einen offenen Zeitentwurf. Bitte diesen auswählen.'))
        return self.env['sab.time.entry'].create({
            'production_step_id': step.id, 'project_id': production.project_id.id,
            'name': step.name, 'activity_type': step._sab_employee_activity_type(),
            'user_id': user.id, 'work_date': day, 'hours': hours, 'note': self.note, 'state': 'draft'})

    def action_book(self):
        self.ensure_one()
        self = self._clean()
        self.check_access('write')
        with self.env.cr.savepoint():
            self.env.cr.execute('SELECT id FROM sab_dispatch_time_wizard WHERE id = %s FOR UPDATE', [self.id])
            self.invalidate_recordset()
            if self.company_id != self.env.company or not self.env.user.has_group('project.group_project_manager'):
                raise AccessError(_('Nur die Projektleitung der aktuellen Firma darf hier Zeiten buchen.'))
            if not self.result_entry_id:
                if not self.confirmed:
                    raise ValidationError(_('Bitte die tatsächlich geleistete Zeit bestätigen.'))
                production = self.production_id
                production._sab_lock_dispatch_booking()
                entry = self._time_to_book(production)
                entry.action_confirm()
                super(DispatchTimeWizard, self).write({'result_entry_id': entry.id})
        return {'type': 'ir.actions.client', 'tag': 'reload'}
