"""Document additional manufacturing costs of direct deliveries without stock valuation."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable

from .sab_cabinet_delivery import _cabinet_history_totals, _direct_dispatch_product_valid
from .sab_production_dispatch import dispatch_scope, dispatch_state, lock_dispatch_rows
from .sab_finished_output import _read_reviewed_output_costs


def _documented_extra_costs(auxiliary, other, currency):
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (auxiliary, other)):
        raise ValidationError(_('Zusatzkosten müssen endlich und nicht negativ sein.'))
    values = tuple(currency.round(value) for value in (auxiliary, other))
    if not all(isfinite(value) and value >= 0 for value in values) or not isfinite(sum(values)):
        raise ValidationError(_('Ungültige Summe der Zusatzkosten.'))
    return values


def _stored_cost_delta(booked, current, currency):
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (booked, current)):
        return None
    delta = currency.round(current) - currency.round(booked)
    return currency.round(delta) if isfinite(delta) else None


def _stored_cost_distribution(booked, current, quantity, remaining, currency):
    """Split the documented difference, not a financial posting instruction."""
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (booked, current, quantity, remaining)):
        return None
    if not quantity or quantity != int(quantity) or remaining != int(remaining) or remaining > quantity:
        return None
    delta = _stored_cost_delta(booked, current, currency)
    stock = _stored_cost_delta(currency.round(booked * (remaining / quantity)),
                              currency.round(current * (remaining / quantity)), currency)
    if delta is None or stock is None:
        return None
    return {'stock_qty': int(remaining), 'delivered_qty': int(quantity - remaining),
            'stock_delta': stock, 'delivered_delta': currency.round(delta - stock)}


class DirectCostEvidence(models.Model):
    _name = 'sab.direct.cost.evidence'
    _description = 'Unveränderlicher Zusatzkostennachweis für Fertigprodukte'
    _order = 'revision desc, id desc'

    production_id = fields.Many2one('sab.production.order', required=True, index=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True, ondelete='restrict')
    currency_id = fields.Many2one('res.currency', required=True, ondelete='restrict')
    delivery_move_id = fields.Many2one('stock.move', ondelete='restrict')
    output_move_id = fields.Many2one('stock.move', ondelete='restrict')
    scope = fields.Json(required=True)
    revision = fields.Integer(required=True)
    previous_id = fields.Many2one('sab.direct.cost.evidence', ondelete='restrict')
    auxiliary = fields.Monetary(required=True, currency_field='currency_id')
    other = fields.Monetary(required=True, currency_field='currency_id')
    reason = fields.Text(required=True)
    reviewed_by_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    reviewed_at = fields.Datetime(required=True)

    _anchor_check = models.Constraint('CHECK ((delivery_move_id IS NULL) <> (output_move_id IS NULL))',
        'Genau ein Liefer- oder Einlagerungsbeleg ist erforderlich.')
    _revision_unique = models.Constraint('UNIQUE(production_id, revision)', 'Dieser Zusatzkostenstand wurde bereits dokumentiert.')

    def write(self, vals):
        raise AccessError(_('Zusatzkostennachweise nicht überschreiben. Neuen Prüfstand erfassen.'))

    def unlink(self):
        raise AccessError(_('Zusatzkostennachweise dürfen nicht gelöscht werden.'))


class ProductionDirectCosts(models.Model):
    _inherit = 'sab.production.order'

    sab_direct_cost_status = fields.Text(compute='_compute_sab_direct_cost_status', groups='project.group_project_manager')
    sab_can_record_direct_costs = fields.Boolean(compute='_compute_sab_direct_cost_status', groups='project.group_project_manager')

    sab_stored_cost_status = fields.Text(compute='_compute_sab_stored_cost_status', groups='project.group_project_manager')
    sab_can_record_stored_costs = fields.Boolean(compute='_compute_sab_stored_cost_status', groups='project.group_project_manager')
    sab_can_revalue_finished_stock = fields.Boolean(compute='_compute_sab_stored_cost_status', groups='project.group_project_manager')

    def _sab_stored_cost_scope(self):
        self.ensure_one()
        order = self._sab_check_dispatch_navigation()
        move = self._sab_finished_output_move()
        currency = order.company_id.currency_id
        if (dispatch_state(self) not in ('ready', 'released') or len(move) != 1
                or move.state != 'done' or move.company_id != order.company_id
                or not move.is_in or not move.product_id.sab_is_finished_switchboard
                or move.quantity != dispatch_scope(self)['quantity']
                or not move.sab_finished_booked_by_id or not isfinite(move.value)
                or not isfinite(move.sab_finished_value) or move.sab_finished_value <= 0
                or self._sab_finished_native_value(move) is None):
            raise ValidationError(_('Eindeutiger gebuchter Einlagerungsnachweis erforderlich.'))
        snapshot = _read_reviewed_output_costs(move.sab_finished_cost_breakdown,
                                              move.sab_finished_value, currency)
        if snapshot is None:
            raise ValidationError(_('Historische Herstellkostenaufteilung nicht nachgewiesen.'))
        return order, move, snapshot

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

    def _sab_direct_cost_records(self, *, stored=False):
        if stored:
            order, anchor, _snapshot = self._sab_stored_cost_scope()
        else:
            order, anchor = self._sab_direct_cost_scope()
        records = self.env['sab.direct.cost.evidence'].sudo().search([
            ('production_id', '=', self.id)], order='revision asc, id asc')
        currency = order.company_id.currency_id
        previous = records.browse()
        scope = dispatch_scope(self)
        for revision, evidence in enumerate(records, 1):
            amounts = _documented_extra_costs(evidence.auxiliary, evidence.other, currency)
            if (evidence.company_id.id != order.company_id.id or evidence.currency_id.id != currency.id
                    or (stored and (evidence.output_move_id != anchor or evidence.delivery_move_id))
                    or (not stored and (evidence.output_move_id or evidence.delivery_move_id.id not in anchor.ids))
                    or evidence.scope != scope
                    or evidence.revision != revision or evidence.previous_id != previous
                    or amounts != (evidence.auxiliary, evidence.other)
                    or not evidence.reviewed_by_id or not evidence.reviewed_at or not (evidence.reason or '').strip()):
                raise ValidationError(_('Zusatzkostennachweis gehört nicht eindeutig zum aktuellen Verteiler.'))
            previous = evidence
        return records

    def _sab_direct_cost_latest(self, *, stored=False):
        return self._sab_direct_cost_records(stored=stored)[-1:]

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

    @api.depends_context('uid', 'company')
    @api.depends('state', 'sab_dispatch_state', 'sab_dispatch_draft_generation')
    def _compute_sab_stored_cost_status(self):
        for production in self:
            production.sab_stored_cost_status = False
            production.sab_can_record_stored_costs = False
            production.sab_can_revalue_finished_stock = False
            if (not production.id or production.state != 'done'
                    or not self.env.user.has_group('project.group_project_manager')
                    or not self.env.user.has_group('stock.group_stock_manager')):
                continue
            try:
                _order, move, snapshot = production._sab_stored_cost_scope()
                records = production._sab_direct_cost_records(stored=True)
                production.sab_can_record_stored_costs = True
                currency = move.company_id.currency_id
                lines = [_('Ursprünglicher Einlagerungsbeleg: Hilfsmaterial %(aux)s / weitere %(other)s / Herstellwert %(total)s') % {
                    'aux': currency.format(snapshot['auxiliary']), 'other': currency.format(snapshot['other']),
                    'total': currency.format(snapshot['total'])}]
                lines.append(_('Aktueller nativer Einlagerungswert: %s') % currency.format(production._sab_finished_native_value(move)))
                for adjustment in production._sab_finished_native_reviews(move):
                    lines.append(_('Native Wertkorrektur: %(old)s → %(new)s · %(user)s · %(date)s · %(reason)s') % {
                        'old': currency.format(adjustment.sab_finished_review['previous']), 'new': currency.format(adjustment.value),
                        'user': adjustment.user_id.display_name, 'date': fields.Datetime.to_string(adjustment.date), 'reason': adjustment.description})
                for evidence in records:
                    lines.append(_('Zusatzkosten (Stand %(revision)s): Hilfsmaterial %(aux)s / weitere %(other)s · %(user)s · %(date)s · %(reason)s') % {
                        'revision': evidence.revision, 'aux': currency.format(evidence.auxiliary),
                        'other': currency.format(evidence.other), 'user': evidence.reviewed_by_id.display_name,
                        'date': fields.Datetime.to_string(evidence.reviewed_at), 'reason': evidence.reason})
                try:
                    distribution = production._sab_stored_value_distribution()
                except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                    distribution = None
                if distribution is None:
                    lines.append(_('Aufteilung Bestand / ausgeliefert ungeklärt; native Bestands- und Werthistorie prüfen.'))
                else:
                    lines.append(_('Rechnerische Wertabweichung: Lager %(stock_qty)s Stück: %(stock)s / ausgeliefert %(delivered_qty)s Stück: %(delivered)s') % {
                        'stock_qty': distribution['stock_qty'], 'stock': currency.format(distribution['stock_delta']),
                        'delivered_qty': distribution['delivered_qty'], 'delivered': currency.format(distribution['delivered_delta'])})
                lines.append(_('Zusatzkostennachweise allein sind keine Buchung. Native Wertkorrekturen und die Finanzbuchhaltung getrennt prüfen.'))
                try:
                    production._sab_finished_revaluation_plan()
                    production.sab_can_revalue_finished_stock = True
                except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                    pass
                production.sab_stored_cost_status = '\n'.join(lines)
            except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                continue

    def _sab_finished_value_history(self):
        self.ensure_one()
        order = self._sab_check_dispatch_navigation()
        output = self._sab_finished_output_move()
        if (len(output) != 1 or output.state != 'done' or output.company_id != order.company_id
                or not output.product_id.sab_is_finished_switchboard
                or output.product_id.company_id != order.company_id):
            raise ValidationError(_('Eindeutiger Fertigproduktbeleg erforderlich.'))
        Move = self.env['stock.move'].with_context({}, allowed_company_ids=[order.company_id.id]).with_company(order.company_id)
        moves = Move.sudo().search([('product_id', '=', output.product_id.id)], order='date, id').with_env(Move.env)
        moves.check_access('read')
        if output not in moves or any(move.company_id != order.company_id for move in moves):
            raise ValidationError(_('Fertigproduktbewegungen nicht eindeutig der aktiven Firma zugeordnet.'))
        return output.with_env(Move.env), moves

    def _sab_stored_value_distribution(self):
        self.ensure_one()
        order, output, snapshot = self._sab_stored_cost_scope()
        native, moves = self._sab_finished_value_history()
        if native != output:
            return None
        history = moves - native
        active = history.filtered(lambda move: move.state != 'cancel')
        quantity = dispatch_scope(self)['quantity']
        if (any(move.sab_dispatch_production_id != self or move.origin_returned_move_id for move in active)
                or (active and dispatch_state(self) != 'released')):
            return None
        _reserved, delivered, _available, review = _cabinet_history_totals(self, history, quantity)
        if review:
            return None
        native.invalidate_recordset(['remaining_qty', 'remaining_value'], flush=False)
        remaining = native.remaining_qty
        physical = native.product_id.qty_available
        currency = order.company_id.currency_id
        booked = self._sab_finished_native_value(native)
        if booked is None:
            return None
        if (not isfinite(remaining) or not isfinite(physical) or remaining != physical
                or remaining != quantity - delivered or not 0 <= remaining <= quantity):
            return None
        outgoing = active.filtered(lambda move: move.state == 'done')
        if any(not move.is_out or not isfinite(move.value) or move.value < 0 for move in outgoing):
            return None
        stock_value = native.remaining_value
        sent_value = sum(outgoing.mapped('value'))
        if (not isfinite(stock_value) or stock_value < 0 or not isfinite(sent_value)
                or currency.compare_amounts(stock_value, currency.round(booked * (remaining / quantity)))):
            return None
        from .sab_finished_revaluation import (_actual_value_distribution, _dispatch_value_snapshot,
                                               _verified_dispatch_value)
        if native.product_id.cost_method == 'fifo':
            reviews = self._sab_finished_native_reviews(native).mapped('sab_finished_review')
            sent_value = _verified_dispatch_value(quantity, booked, _dispatch_value_snapshot(outgoing),
                                                   reviews, currency)
            if sent_value is None:
                return None
        elif currency.compare_amounts(stock_value + sent_value, booked):
            return None
        _source, direct = self._sab_finished_output_material_source()
        evidence = self._sab_direct_cost_latest(stored=True)
        auxiliary = evidence.auxiliary if evidence else snapshot['auxiliary']
        other = evidence.other if evidence else snapshot['other']
        current = direct + auxiliary + other
        if not isfinite(current):
            return None
        return _actual_value_distribution(currency.round(current), quantity, remaining, stock_value, sent_value, currency)

    def action_sab_view_finished_value_history(self):
        self.ensure_one()
        self._sab_check_finished_output_role()
        _output, moves = self._sab_finished_value_history()
        return {'type': 'ir.actions.act_window', 'name': _('Fertigprodukt: Bestands- und Werthistorie'),
                'res_model': 'stock.move', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.view_sab_finished_value_history_list').id, 'list')],
                'domain': [('id', 'in', moves.ids)],
                'context': {'create': False, 'edit': False, 'delete': False}}

    def action_sab_open_stored_costs(self):
        self.ensure_one()
        self._sab_check_finished_output_role()
        _order, _move, snapshot = self._sab_stored_cost_scope()
        evidence = self._sab_direct_cost_latest(stored=True)
        return {'type': 'ir.actions.act_window', 'name': _('Zusatzkosten nach Einlagerung korrigieren'),
                'res_model': 'sab.direct.cost.evidence.wizard', 'view_mode': 'form', 'target': 'new',
                'context': {'default_production_id': self.id, 'default_stored': True,
                            'default_expected_revision': evidence.revision if evidence else 0,
                            'default_auxiliary': evidence.auxiliary if evidence else snapshot['auxiliary'],
                            'default_other': evidence.other if evidence else snapshot['other']}}

    def action_sab_open_direct_costs(self):
        self.ensure_one()
        self.check_access('write')
        evidence = self._sab_direct_cost_latest()
        return {'type': 'ir.actions.act_window', 'name': _('Zusatzkosten der Direktlieferung belegen'),
                'res_model': 'sab.direct.cost.evidence.wizard', 'view_mode': 'form', 'target': 'new',
                'context': {'default_production_id': self.id, 'default_stored': False, 'default_expected_revision': evidence.revision if evidence else 0,
                            'default_auxiliary': evidence.auxiliary if evidence else 0.0,
                            'default_other': evidence.other if evidence else 0.0}}

    def _sab_record_direct_costs(self, auxiliary, other, reason, expected_revision, *, stored=False):
        self.ensure_one()
        self.check_access('write')
        if stored:
            self._sab_check_finished_output_role()
            self._sab_stored_cost_scope()
        else:
            self._sab_direct_cost_scope()
        if not (reason or '').strip():
            raise ValidationError(_('Belegreferenz und Begründung der Zusatzkosten angeben, auch bei null.'))
        self.env.flush_all()
        try:
            with self.env.cr.savepoint():
                lock_dispatch_rows(self.env.cr, 'sab_production_order', self.ids)
                self.env.invalidate_all(flush=False)
                if stored:
                    self._sab_check_finished_output_role()
                    order, anchor, _snapshot = self._sab_stored_cost_scope()
                else:
                    order, anchor = self._sab_direct_cost_scope()
                previous = self._sab_direct_cost_latest(stored=stored)
                revision = previous.revision if previous else 0
                if expected_revision != revision:
                    raise ValidationError(_('Zusatzkostenstand wurde geändert. Dialog neu öffnen.'))
                currency = order.company_id.currency_id
                auxiliary, other = _documented_extra_costs(auxiliary, other, currency)
                self.env['sab.direct.cost.evidence'].sudo().with_context({}).create({
                    'production_id': self.id, 'company_id': order.company_id.id, 'currency_id': currency.id,
                    'delivery_move_id': False if stored else anchor.sorted('id')[0].id,
                    'output_move_id': anchor.id if stored else False, 'scope': dispatch_scope(self),
                    'revision': revision + 1, 'previous_id': previous.id or False,
                    'auxiliary': auxiliary, 'other': other, 'reason': reason.strip(),
                    'reviewed_by_id': self.env.uid, 'reviewed_at': fields.Datetime.now(),
                })
                self.invalidate_recordset(['sab_direct_cost_status', 'sab_can_record_direct_costs',
                                           'sab_stored_cost_status', 'sab_can_record_stored_costs', 'sab_can_revalue_finished_stock', 'sab_production_cost_overview'])
                order.invalidate_recordset(['sab_cabinet_evaluation_html'])
        except LockNotAvailable as exc:
            raise ValidationError(_('Fertigung wird gleichzeitig bearbeitet. Bitte neu öffnen.')) from exc


class DirectCostEvidenceWizard(models.TransientModel):
    _name = 'sab.direct.cost.evidence.wizard'
    _description = 'Zusatzkosten des Fertigprodukts belegen'

    production_id = fields.Many2one('sab.production.order', required=True, readonly=True, ondelete='cascade')
    currency_id = fields.Many2one(related='production_id.order_id.company_id.currency_id', readonly=True)
    stored = fields.Boolean(string='Einlagerungsbeleg', readonly=True)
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
        self.production_id._sab_record_direct_costs(self.auxiliary, self.other, self.reason, self.expected_revision, stored=self.stored)
        return {'type': 'ir.actions.client', 'tag': 'reload'}
