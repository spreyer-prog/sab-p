"""Document additional manufacturing costs of direct deliveries without stock valuation."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable

from .sab_cabinet_delivery import _cabinet_history_totals, _direct_dispatch_product_valid
from .sab_production_dispatch import dispatch_scope, dispatch_state, lock_dispatch_rows


def _documented_extra_costs(auxiliary, other, currency):
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (auxiliary, other)):
        raise ValidationError(_('Zusatzkosten müssen endlich und nicht negativ sein.'))
    values = tuple(currency.round(value) for value in (auxiliary, other))
    if not all(isfinite(value) and value >= 0 for value in values) or not isfinite(sum(values)):
        raise ValidationError(_('Ungültige Summe der Zusatzkosten.'))
    return values


class DirectCostEvidence(models.Model):
    _name = 'sab.direct.cost.evidence'
    _description = 'Unveränderlicher Zusatzkostennachweis für Direktlieferung'
    _order = 'revision desc, id desc'

    production_id = fields.Many2one('sab.production.order', required=True, index=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True, ondelete='restrict')
    currency_id = fields.Many2one('res.currency', required=True, ondelete='restrict')
    delivery_move_id = fields.Many2one('stock.move', required=True, ondelete='restrict')
    scope = fields.Json(required=True)
    revision = fields.Integer(required=True)
    previous_id = fields.Many2one('sab.direct.cost.evidence', ondelete='restrict')
    auxiliary = fields.Monetary(required=True, currency_field='currency_id')
    other = fields.Monetary(required=True, currency_field='currency_id')
    reason = fields.Text(required=True)
    reviewed_by_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    reviewed_at = fields.Datetime(required=True)

    _revision_unique = models.Constraint('UNIQUE(production_id, revision)', 'Dieser Zusatzkostenstand wurde bereits dokumentiert.')

    def write(self, vals):
        raise AccessError(_('Zusatzkostennachweise nicht überschreiben. Neuen Prüfstand erfassen.'))

    def unlink(self):
        raise AccessError(_('Zusatzkostennachweise dürfen nicht gelöscht werden.'))


class ProductionDirectCosts(models.Model):
    _inherit = 'sab.production.order'

    sab_direct_cost_status = fields.Text(compute='_compute_sab_direct_cost_status', groups='project.group_project_manager')
    sab_can_record_direct_costs = fields.Boolean(compute='_compute_sab_direct_cost_status', groups='project.group_project_manager')

    def _sab_direct_cost_scope(self):
        self.ensure_one()
        order = self._sab_check_dispatch_navigation()
        if dispatch_state(self) != 'released' or self._sab_finished_output_move():
            raise ValidationError(_('Nur freigegebene Verteiler mit Direktlieferung ohne Einlagerung sind zulässig.'))
        moves = self.env['stock.move'].sudo().search([
            ('sab_dispatch_production_id', '=', self.id)]).with_env(self.env)
        moves.check_access('read')
        moves.picking_id.check_access('read')
        active = moves.filtered(lambda move: move.state != 'cancel')
        _reserved, _delivered_qty, _available, review = _cabinet_history_totals(self, moves, self.sab_dispatch_approved_quantity)
        if review or any(not move.picking_id.sab_direct_dispatch
                         or not _direct_dispatch_product_valid(order.company_id, move.product_id)
                         for move in active):
            raise ValidationError(_('Direktlieferungsnachweis nicht eindeutig.'))
        delivered = active.filtered(lambda move: move.state == 'done' and not move.origin_returned_move_id)
        if not delivered:
            raise ValidationError(_('Zusatzkosten hier erst nach gebuchter Direktlieferung des Verteilers belegen.'))
        return order, delivered

    def _sab_direct_cost_records(self):
        order, delivered = self._sab_direct_cost_scope()
        records = self.env['sab.direct.cost.evidence'].sudo().search([
            ('production_id', '=', self.id)], order='revision asc, id asc')
        currency = order.company_id.currency_id
        previous = records.browse()
        scope = dispatch_scope(self)
        for revision, evidence in enumerate(records, 1):
            amounts = _documented_extra_costs(evidence.auxiliary, evidence.other, currency)
            if (evidence.company_id.id != order.company_id.id or evidence.currency_id.id != currency.id
                    or evidence.delivery_move_id.id not in delivered.ids or evidence.scope != scope
                    or evidence.revision != revision or evidence.previous_id != previous
                    or amounts != (evidence.auxiliary, evidence.other)
                    or not evidence.reviewed_by_id or not evidence.reviewed_at or not (evidence.reason or '').strip()):
                raise ValidationError(_('Zusatzkostennachweis gehört nicht eindeutig zum aktuellen Verteiler.'))
            previous = evidence
        return records

    def _sab_direct_cost_latest(self):
        return self._sab_direct_cost_records()[-1:]

    @api.depends_context('uid', 'company')
    @api.depends('state', 'sab_dispatch_state', 'sab_dispatch_draft_generation')
    def _compute_sab_direct_cost_status(self):
        for production in self:
            production.sab_direct_cost_status = False
            production.sab_can_record_direct_costs = False
            if not production.id or production.state != 'done' or not production.sab_can_open_dispatch:
                continue
            try:
                records = production._sab_direct_cost_records()
                production.sab_can_record_direct_costs = True
                production.sab_direct_cost_status = _('Direktlieferung: Zusatzkosten noch nicht nachgewiesen.')
                if records:
                    production.sab_direct_cost_status = '\n'.join(_(
                        'Zusatzkosten (Stand %(revision)s): Hilfsmaterial %(aux)s / weitere %(other)s · %(user)s · %(date)s · %(reason)s') % {
                        'revision': evidence.revision, 'aux': evidence.currency_id.format(evidence.auxiliary),
                        'other': evidence.currency_id.format(evidence.other), 'user': evidence.reviewed_by_id.display_name,
                        'date': fields.Datetime.to_string(evidence.reviewed_at), 'reason': evidence.reason}
                        for evidence in reversed(records))
            except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                continue

    def action_sab_open_direct_costs(self):
        self.ensure_one()
        self.check_access('write')
        evidence = self._sab_direct_cost_latest()
        return {'type': 'ir.actions.act_window', 'name': _('Zusatzkosten der Direktlieferung belegen'),
                'res_model': 'sab.direct.cost.evidence.wizard', 'view_mode': 'form', 'target': 'new',
                'context': {'default_production_id': self.id, 'default_expected_revision': evidence.revision if evidence else 0,
                            'default_auxiliary': evidence.auxiliary if evidence else 0.0,
                            'default_other': evidence.other if evidence else 0.0}}

    def _sab_record_direct_costs(self, auxiliary, other, reason, expected_revision):
        self.ensure_one()
        self.check_access('write')
        self._sab_direct_cost_scope()
        if not (reason or '').strip():
            raise ValidationError(_('Belegreferenz und Begründung der Zusatzkosten angeben, auch bei null.'))
        self.env.flush_all()
        try:
            with self.env.cr.savepoint():
                lock_dispatch_rows(self.env.cr, 'sab_production_order', self.ids)
                self.env.invalidate_all(flush=False)
                order, delivered = self._sab_direct_cost_scope()
                previous = self._sab_direct_cost_latest()
                revision = previous.revision if previous else 0
                if expected_revision != revision:
                    raise ValidationError(_('Zusatzkostenstand wurde geändert. Dialog neu öffnen.'))
                currency = order.company_id.currency_id
                auxiliary, other = _documented_extra_costs(auxiliary, other, currency)
                self.env['sab.direct.cost.evidence'].sudo().with_context({}).create({
                    'production_id': self.id, 'company_id': order.company_id.id, 'currency_id': currency.id,
                    'delivery_move_id': delivered.sorted('id')[0].id, 'scope': dispatch_scope(self),
                    'revision': revision + 1, 'previous_id': previous.id or False,
                    'auxiliary': auxiliary, 'other': other, 'reason': reason.strip(),
                    'reviewed_by_id': self.env.uid, 'reviewed_at': fields.Datetime.now(),
                })
                self.invalidate_recordset(['sab_direct_cost_status', 'sab_can_record_direct_costs', 'sab_production_cost_overview'])
                order.invalidate_recordset(['sab_cabinet_evaluation_html'])
        except LockNotAvailable as exc:
            raise ValidationError(_('Fertigung wird gleichzeitig bearbeitet. Bitte neu öffnen.')) from exc


class DirectCostEvidenceWizard(models.TransientModel):
    _name = 'sab.direct.cost.evidence.wizard'
    _description = 'Zusatzkosten der Direktlieferung belegen'

    production_id = fields.Many2one('sab.production.order', required=True, readonly=True, ondelete='cascade')
    currency_id = fields.Many2one(related='production_id.order_id.company_id.currency_id', readonly=True)
    expected_revision = fields.Integer(readonly=True)
    auxiliary = fields.Monetary(string='Belegtes zusätzliches Hilfsmaterial (Netto)', currency_field='currency_id')
    other = fields.Monetary(string='Weitere belegte Herstellkosten', currency_field='currency_id')
    reason = fields.Text(string='Belegreferenz und Begründung', required=True)
    confirmed = fields.Boolean(string='Gesamter aktueller Zusatzkostenstand für diesen Verteiler geprüft; keine bereits in Materialentnahmen oder Lohn enthaltenen Kosten')

    def action_book(self):
        self.ensure_one()
        self.check_access('write')
        if not self.confirmed:
            raise ValidationError(_('Zusatzkosten und Ausschluss doppelter Kosten ausdrücklich bestätigen.'))
        self.production_id._sab_record_direct_costs(self.auxiliary, self.other, self.reason, self.expected_revision)
        return {'type': 'ir.actions.client', 'tag': 'reload'}
