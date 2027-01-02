"""Append-only cost evidence for already booked cabinet time with zero costs."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import float_round
from psycopg2.errors import LockNotAvailable

from .sab_production_dispatch import lock_dispatch_rows


def _documented_cost(hours, rate, currency):
    if any(type(value) not in (int, float) or not isfinite(value) or value <= 0
           for value in (hours, rate)):
        raise ValidationError(_('Positive gültige Stunden und belegten Kostensatz angeben.'))
    rate = float_round(rate, precision_digits=2)
    amount = hours * rate
    if not isfinite(amount) or rate <= 0:
        raise ValidationError(_('Ungültiger Lohnkostennachweis.'))
    amount = currency.round(amount)
    if not isfinite(amount) or amount <= 0:
        raise ValidationError(_('Ein positiver Lohnkostenbetrag ist erforderlich.'))
    return rate, amount


class LaborEvidence(models.Model):
    _name = 'sab.labor.cost.evidence'
    _description = 'Unveränderlicher ergänzender Lohnkostennachweis'

    entry_id = fields.Many2one('sab.time.entry', required=True, ondelete='restrict', index=True)
    production_id = fields.Many2one('sab.production.order', required=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True, ondelete='restrict')
    currency_id = fields.Many2one('res.currency', required=True, ondelete='restrict')
    hours = fields.Float(required=True, digits=(16, 2))
    rate = fields.Float(required=True, digits=(16, 2))
    amount = fields.Monetary(required=True, currency_field='currency_id')
    reason = fields.Text(required=True)
    reviewed_by_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    reviewed_at = fields.Datetime(required=True)
    _one_per_entry = models.Constraint('UNIQUE(entry_id)', 'Für diese Zeit existiert bereits ein Lohnkostennachweis.')

    def write(self, vals):
        raise AccessError(_('Lohnkostennachweise dürfen nicht überschrieben werden.'))

    def unlink(self):
        raise AccessError(_('Lohnkostennachweise dürfen nicht gelöscht werden.'))


class LaborEvidenceTime(models.Model):
    _inherit = 'sab.time.entry'

    sab_labor_evidence_status = fields.Char(string='Ergänzender Lohnkostennachweis', compute='_compute_sab_labor_evidence', groups='project.group_project_manager')
    sab_can_record_labor_evidence = fields.Boolean(compute='_compute_sab_labor_evidence', groups='project.group_project_manager')

    def _sab_labor_scope(self):
        self.ensure_one()
        if not self.env.user.has_group('project.group_project_manager'):
            raise AccessError(_('Nur die Projektleitung darf Lohnkostennachweise prüfen.'))
        self.check_access('read')
        production = self.production_order_id
        if not production or self.state != 'confirmed':
            raise ValidationError(_('Eine gebuchte, eindeutig zugeordnete Fertigungszeit ist erforderlich.'))
        order = production._sab_check_dispatch_navigation()
        if (order.company_id != self.env.company or self.project_id != production.project_id
                or self.production_step_id not in production.step_ids):
            raise ValidationError(_('Zeitbuchung gehört nicht eindeutig zur aktuellen Firma und Fertigung.'))
        return production, order.company_id

    def _sab_zero_labor_source(self):
        self.ensure_one()
        return (self.state == 'confirmed' and isfinite(self.hours) and self.hours > 0
                and self.hourly_cost == 0 and self.cost_total == 0)

    def _sab_labor_evidence(self):
        self.ensure_one()
        production, company = self._sab_labor_scope()
        if not self._sab_zero_labor_source():
            return self.env['sab.labor.cost.evidence'].sudo().browse()
        evidence = self.env['sab.labor.cost.evidence'].sudo().search([('entry_id', '=', self.id)])
        if evidence:
            rate, amount = _documented_cost(self.hours, evidence.rate, company.currency_id)
            if (evidence.production_id.id != production.id or evidence.company_id.id != company.id
                    or evidence.currency_id.id != company.currency_id.id or evidence.hours != self.hours
                    or rate != evidence.rate or company.currency_id.compare_amounts(amount, evidence.amount)
                    or not evidence.reviewed_by_id or not evidence.reviewed_at or not (evidence.reason or '').strip()):
                raise ValidationError(_('Ergänzender Lohnkostennachweis ist nicht eindeutig.'))
        return evidence

    def _sab_labor_cost_values(self):
        self.ensure_one()
        if self._sab_zero_labor_source():
            evidence = self._sab_labor_evidence()
            if evidence:
                return self.hours, evidence.rate, evidence.amount
        return self.hours, self.hourly_cost, self.cost_total

    @api.depends('state', 'hours', 'hourly_cost', 'cost_total', 'production_order_id')
    @api.depends_context('uid', 'company')
    def _compute_sab_labor_evidence(self):
        for entry in self:
            entry.sab_can_record_labor_evidence = False
            entry.sab_labor_evidence_status = False
            if not entry.production_order_id or not entry._sab_zero_labor_source():
                continue
            try:
                evidence = entry._sab_labor_evidence()
                if evidence:
                    entry.sab_labor_evidence_status = _('Ergänzend belegt: %(amount)s · %(reviewer)s · %(date)s · %(reason)s') % {
                        'amount': evidence.currency_id.format(evidence.amount),
                        'reviewer': evidence.reviewed_by_id.display_name,
                        'date': fields.Datetime.to_string(evidence.reviewed_at), 'reason': evidence.reason}
                else:
                    entry.sab_can_record_labor_evidence = True
                    entry.sab_labor_evidence_status = _('Lohnkostennachweis fehlt')
            except (AccessError, ValidationError):
                entry.sab_labor_evidence_status = _('Lohnkostennachweis nicht prüfbar')

    def action_sab_open_labor_evidence(self):
        self._sab_labor_scope()
        if not self._sab_zero_labor_source() or self._sab_labor_evidence():
            raise ValidationError(_('Nur fehlende Nullkostennachweise können einmalig ergänzt werden.'))
        return {'type': 'ir.actions.act_window', 'name': _('Lohnkosten belegen'),
                'res_model': 'sab.labor.cost.evidence.wizard', 'view_mode': 'form', 'target': 'new',
                'context': {'default_entry_id': self.id}}

    def _sab_record_labor_evidence(self, rate, reason):
        production, company = self._sab_labor_scope()
        self.check_access('write')
        if not (reason or '').strip():
            raise ValidationError(_('Beleg und Herkunft des tatsächlichen Kostensatzes angeben.'))
        self.env.flush_all()
        try:
            with self.env.cr.savepoint():
                lock_dispatch_rows(self.env.cr, 'sab_production_order', production.ids)
                self.env.cr.execute('SELECT id FROM sab_time_entry WHERE id = %s FOR UPDATE NOWAIT', [self.id])
                self.env.invalidate_all(flush=False)
                if self._sab_labor_scope() != (production, company):
                    raise ValidationError(_('Zeitbuchungszuordnung wurde geändert.'))
                if not self._sab_zero_labor_source() or self._sab_labor_evidence():
                    raise ValidationError(_('Nur fehlende Nullkostennachweise können einmalig ergänzt werden.'))
                rate, amount = _documented_cost(self.hours, rate, company.currency_id)
                self.env['sab.labor.cost.evidence'].sudo().with_context({}).create({
                    'entry_id': self.id, 'production_id': production.id, 'company_id': company.id,
                    'currency_id': company.currency_id.id, 'hours': self.hours, 'rate': rate,
                    'amount': amount, 'reason': reason.strip(), 'reviewed_by_id': self.env.uid,
                    'reviewed_at': fields.Datetime.now(),
                })
                self.invalidate_recordset(['sab_labor_evidence_status', 'sab_can_record_labor_evidence'])
                production.invalidate_recordset(['sab_production_cost_overview'])
        except LockNotAvailable as exc:
            raise ValidationError(_('Fertigung oder Zeit wird gleichzeitig bearbeitet. Bitte neu öffnen.')) from exc


class LaborEvidenceWizard(models.TransientModel):
    _name = 'sab.labor.cost.evidence.wizard'
    _description = 'Fehlenden Lohnkostennachweis ergänzen'

    entry_id = fields.Many2one('sab.time.entry', required=True, readonly=True, ondelete='cascade')
    hours = fields.Float(related='entry_id.hours', readonly=True)
    rate = fields.Float(string='Belegter Kostensatz / h', digits=(16, 2), required=True)
    reason = fields.Text(string='Belegreferenz und Begründung', required=True)
    confirmed = fields.Boolean(string='Kostensatz ist tatsächlich belegt; keine Schätzung oder erneute Zeitbuchung')

    def action_book(self):
        self.ensure_one()
        self.check_access('write')
        if not self.confirmed:
            raise ValidationError(_('Bitte den tatsächlichen Kostennachweis bestätigen.'))
        self.entry_id._sab_record_labor_evidence(self.rate, self.reason)
        return {'type': 'ir.actions.client', 'tag': 'reload'}
