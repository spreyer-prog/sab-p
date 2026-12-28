"""Audited native valuation adjustments for remaining finished output."""
from contextvars import ContextVar
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable

from .sab_production_dispatch import dispatch_scope, lock_dispatch_rows

_REVALUE = ContextVar('sab_finished_revaluation', default=None)


def _positive_value(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def _verified_native_cost_chain(original, current, scope, move_id, rows, currency):
    """Return the proven current native value, never a guessed corrected value."""
    if not _positive_value(original) or not _positive_value(current):
        return None
    expected = currency.round(original)
    for index, row in enumerate(rows):
        review = row['review']
        if (not isinstance(review, dict) or review.get('scope') != scope
                or review.get('move_id') != move_id or review.get('native_revision') != index
                or row['company'] != scope['company_id'] or not row['user'] or not row['date']
                or not (row['description'] or '').strip()
                or not _positive_value(review.get('previous')) or not _positive_value(review.get('target'))
                or not _positive_value(row['value'])
                or currency.compare_amounts(review['previous'], expected)
                or currency.compare_amounts(review['target'], row['value'])):
            return None
        expected = currency.round(review['target'])
    return expected if not currency.compare_amounts(expected, current) else None


def _verified_dispatch_value(quantity, native_value, outgoing, reviews, currency):
    """Prove historical FIFO outputs across explicit receipt-value corrections."""
    if type(quantity) not in (int, float) or not isfinite(quantity) or quantity <= 0:
        return None
    if quantity != int(quantity) or not isfinite(native_value) or native_value <= 0:
        return None
    actual = {}
    for row in outgoing:
        if (type(row['id']) is not int or row['id'] <= 0 or row['id'] in actual
                or not isfinite(row['quantity']) or row['quantity'] <= 0
                or row['quantity'] != int(row['quantity'])
                or not isfinite(row['value']) or row['value'] < 0):
            return None
        actual[row['id']] = row
    if sum(row['quantity'] for row in actual.values()) > quantity:
        return None
    accounted = set()
    for review in reviews:
        snapshot = review.get('delivered_moves', [])
        if not isinstance(snapshot, list) or not all(isinstance(row, dict) for row in snapshot):
            return None
        ids = set()
        for row in snapshot:
            move_id = row.get('id')
            if type(move_id) is not int or move_id in ids or actual.get(move_id) != row:
                return None
            ids.add(move_id)
            if move_id not in accounted and currency.compare_amounts(
                    row['value'], review['previous'] * row['quantity'] / quantity):
                return None
        if not accounted <= ids:
            return None
        accounted = ids
    for move_id, row in actual.items():
        if move_id not in accounted and currency.compare_amounts(
                row['value'], native_value * row['quantity'] / quantity):
            return None
    return currency.round(sum(row['value'] for row in outgoing))


def _actual_value_distribution(current, quantity, remaining, stock_value, sent_value, currency):
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (current, quantity, remaining, stock_value, sent_value)):
        return None
    if not quantity or quantity != int(quantity) or remaining != int(remaining) or remaining > quantity:
        return None
    target_stock = currency.round(current * remaining / quantity)
    target_sent = currency.round(current - target_stock)
    return {'stock_qty': int(remaining), 'delivered_qty': int(quantity - remaining),
            'stock_delta': currency.round(target_stock - currency.round(stock_value)),
            'delivered_delta': currency.round(target_sent - currency.round(sent_value))}


def _dispatch_value_snapshot(moves):
    return [dict(id=move.id, quantity=move.quantity, value=move.value)
            for move in moves.sorted('id')]


class FinishedProductValue(models.Model):
    _inherit = 'product.value'

    sab_finished_review = fields.Json(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(['move_id', 'sab_finished_review'])
        for vals in vals_list:
            move_id = vals.get('move_id', defaults.get('move_id'))
            review = vals.get('sab_finished_review', defaults.get('sab_finished_review'))
            protected = self.env['stock.move'].sudo().browse(move_id or []).sab_finished_production_id
            if protected or review:
                if (not protected or not review
                        or _REVALUE.get() != (self.env.cr, self.env.uid, move_id)):
                    raise AccessError(_('SAB-P Fertigprodukte nur über den geprüften Herstellwertdialog neu bewerten.'))
        return super().create(vals_list)

    def write(self, vals):
        target = self.env['stock.move'].sudo().browse(vals.get('move_id') or [])
        if ('sab_finished_review' in vals or target.sab_finished_production_id
                or self.sudo().filtered(lambda row: row.sab_finished_review or row.move_id.sab_finished_production_id)):
            raise AccessError(_('Herstellwertkorrekturen nicht überschreiben. Neuen Prüfstand erfassen.'))
        return super().write(vals)

    def unlink(self):
        if self.sudo().filtered(lambda row: row.sab_finished_review or row.move_id.sab_finished_production_id):
            raise AccessError(_('Herstellwertkorrekturen nicht löschen.'))
        return super().unlink()


class ProductionFinishedRevaluation(models.Model):
    _inherit = 'sab.production.order'

    sab_can_open_finished_finance = fields.Boolean(
        compute='_compute_sab_can_open_finished_finance', groups='project.group_project_manager')

    @api.depends_context('uid', 'company')
    @api.depends('sab_can_manage_finished_output', 'sab_finished_output_move_id')
    def _compute_sab_can_open_finished_finance(self):
        for production in self:
            production.sab_can_open_finished_finance = bool(
                production.sab_can_manage_finished_output and production.sab_finished_output_move_id
                and self.env.user.has_group('account.group_account_manager'))

    def _sab_finished_finance_scope(self):
        self.ensure_one()
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(_('Buchhaltungsleitung erforderlich.'))
        order = self._sab_check_finished_output_role()
        company = order.company_id
        if company not in self.env.companies:
            raise AccessError(_('Firma des Fertigprodukts nicht im aktiven Zugriff.'))
        output, moves = self._sab_finished_value_history()
        product = output.product_id.with_company(company)
        linked = moves.filtered(lambda move: move == output or move.sab_dispatch_production_id == self)
        documents = linked.mapped('account_move_id')
        documents.check_access('read')
        if any(document.company_id != company for document in documents):
            raise ValidationError(_('Fremde Firma im Buchungsbeleg des Fertigprodukts.'))
        return order, output, product, documents

    def _sab_finished_finance_action(self, *, accounts=False):
        order, output, product, documents = self._sab_finished_finance_scope()
        company = order.company_id
        lines = self.env['account.move.line'].with_context({}, allowed_company_ids=company.ids).with_company(company)
        lines.check_access('read')
        domain = [('company_id', '=', company.id), ('parent_state', '=', 'posted')]
        if accounts:
            resolved = product.product_tmpl_id.get_product_accounts()
            valuation = resolved['stock_valuation']
            variation = resolved['stock_variation'] or company.expense_account_id
            if not valuation or not variation:
                raise ValidationError(_('Bestandsbewertungs- und Bestandsveränderungskonto nicht vollständig konfiguriert.'))
            relevant = valuation | variation | valuation.account_stock_expense_id | output.location_id.valuation_account_id
            relevant.check_access('read')
            domain.append(('account_id', 'in', relevant.ids))
            title = _('Bestandskonten der Firma – nicht verteilerbezogene Abschlussbuchungen')
        else:
            domain += ['|', ('product_id', '=', product.id), ('move_id', 'in', documents.ids)]
            title = _('Sichtbare gebuchte Finanzbelege des Fertigprodukts')
        return {'type': 'ir.actions.act_window', 'name': title, 'res_model': 'account.move.line',
                'view_mode': 'list', 'views': [(self.env.ref('sab_project.view_sab_finished_finance_line_list').id, 'list')],
                'domain': domain, 'context': {'allowed_company_ids': company.ids, 'create': False,
                                             'edit': False, 'delete': False}}

    def action_sab_view_finished_finance(self):
        return self._sab_finished_finance_action()

    def action_sab_view_finished_accounts(self):
        return self._sab_finished_finance_action(accounts=True)

    def _sab_finished_native_reviews(self, move):
        return self.env['product.value'].sudo().search([('move_id', '=', move.id)], order='date asc, id asc')

    def _sab_finished_native_value(self, move):
        self.ensure_one()
        if len(move) != 1 or move.sab_finished_production_id != self or move.company_id != self.order_id.company_id:
            return None
        rows = [dict(review=row.sab_finished_review, company=row.company_id.id, user=row.user_id.id,
                     date=row.date, description=row.description, value=row.value)
                for row in self._sab_finished_native_reviews(move)]
        return _verified_native_cost_chain(move.sab_finished_value, move.value, dispatch_scope(self),
                                           move.id, rows, move.company_id.currency_id)

    def _sab_finished_revaluation_plan(self):
        self.ensure_one()
        self._sab_check_finished_output_role()
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(_('Zusätzlich ist die Buchhaltungsleitung erforderlich.'))
        order, output, snapshot = self._sab_stored_cost_scope()
        native, moves = self._sab_finished_value_history()
        product = native.product_id.with_company(order.company_id)
        active = (moves - native).filtered(lambda move: move.state != 'cancel')
        linked = self.env['stock.move'].sudo().search([
            ('sab_dispatch_production_id', '=', self.id), ('state', '!=', 'cancel')])
        if (native != output or product.valuation != 'periodic' or product.cost_method not in ('fifo', 'average')
                or product.lot_valuated or output.account_move_id or order.invoice_ids
                or set(linked.ids) != set(active.ids)
                or any(move.state != 'done' or not move.is_out or move.origin_returned_move_id
                       or move.account_move_id for move in active)
                or (active and product.cost_method != 'fifo')):
            raise ValidationError(_('Nur eindeutiger Restbestand mit periodischer Bewertung korrigierbar. Bei Teilversand nur FIFO, ohne offene Lieferungen, Retouren, Rechnung oder Finanzbuchung.'))
        distribution = self._sab_stored_value_distribution()
        scope = dispatch_scope(self)
        if not distribution or distribution['stock_qty'] <= 0:
            raise ValidationError(_('Kein eindeutig bewerteter Fertigprodukt-Restbestand.'))
        previous = self._sab_finished_native_value(native)
        evidence = self._sab_direct_cost_latest(stored=True)
        _source, direct = self._sab_finished_output_material_source()
        auxiliary = evidence.auxiliary if evidence else snapshot['auxiliary']
        other = evidence.other if evidence else snapshot['other']
        currency = order.company_id.currency_id
        target = currency.round(direct + auxiliary + other)
        if (not _positive_value(previous) or not _positive_value(target)
                or not currency.compare_amounts(previous, target)
                or currency.is_zero(distribution['stock_delta'])):
            raise ValidationError(_('Keine eindeutig nachgewiesene offene Lagerwertabweichung.'))
        return dict(scope=scope, move_id=native.id, previous=previous, target=target,
                    direct=currency.round(direct), auxiliary=auxiliary, other=other,
                    stock_qty=distribution['stock_qty'], stock_delta=distribution['stock_delta'],
                    delivered_delta=distribution['delivered_delta'],
                    delivered_moves=_dispatch_value_snapshot(active),
                    cost_revision=evidence.revision if evidence else 0,
                    native_revision=len(self._sab_finished_native_reviews(native)))

    def action_sab_open_finished_revaluation(self):
        self.ensure_one()
        plan = self._sab_finished_revaluation_plan()
        return {'type': 'ir.actions.act_window', 'name': _('Herstellwert im Lager korrigieren'),
                'res_model': 'sab.finished.revaluation.wizard', 'view_mode': 'form', 'target': 'new',
                'views': [(self.env.ref('sab_project.view_sab_finished_revaluation_wizard').id, 'form')],
                'context': {'default_production_id': self.id, 'default_plan': plan,
                            'default_previous_value': plan['previous'], 'default_target_value': plan['target'],
                            'default_stock_qty': plan['stock_qty'], 'default_stock_delta': plan['stock_delta'],
                            'default_delivered_delta': plan['delivered_delta']}}

    def _sab_apply_finished_revaluation(self, expected, reason):
        self.ensure_one()
        self._sab_check_finished_output_role()
        if not isinstance(reason, str) or not reason.strip():
            raise ValidationError(_('Belegreferenz und Begründung der Wertkorrektur angeben.'))
        self.env.flush_all()
        try:
            with self.env.cr.savepoint():
                lock_dispatch_rows(self.env.cr, 'sab_production_order', self.ids)
                self.env.invalidate_all(flush=False)
                plan = self._sab_finished_revaluation_plan()
                if plan != expected:
                    raise ValidationError(_('Kosten- oder Bestandsstand geändert. Dialog neu öffnen.'))
                company = self.order_id.company_id
                move = self.env['stock.move'].browse(plan['move_id'])
                token = _REVALUE.set((self.env.cr, self.env.uid, move.id))
                try:
                    record = self.env['product.value'].with_context({}, allowed_company_ids=company.ids).with_company(company).create({
                        'move_id': move.id, 'value': plan['target'], 'company_id': company.id,
                        'date': fields.Datetime.now(), 'user_id': self.env.uid,
                        'description': reason.strip(), 'sab_finished_review': plan,
                    })
                finally:
                    _REVALUE.reset(token)
                self.env.invalidate_all()
                currency = company.currency_id
                distribution = self._sab_stored_value_distribution()
                _native, all_moves = self._sab_finished_value_history()
                active = (all_moves - move).filtered(lambda m: m.state != 'cancel')
                if (self._sab_finished_native_value(move) != plan['target'] or not distribution
                        or distribution['stock_qty'] != plan['stock_qty']
                        or _dispatch_value_snapshot(active) != plan['delivered_moves']
                        or currency.compare_amounts(distribution['delivered_delta'], plan['delivered_delta'])
                        or not currency.is_zero(distribution['stock_delta'])):
                    raise ValidationError(_('Native Lagerbewertung stimmt nicht mit dem bestätigten Herstellwert überein. Korrektur abgebrochen.'))
                self.invalidate_recordset(['sab_stored_cost_status', 'sab_can_record_stored_costs',
                                           'sab_can_revalue_finished_stock', 'sab_production_cost_overview'])
                self.order_id.invalidate_recordset(['sab_cabinet_evaluation_html'])
                return record
        except LockNotAvailable as exc:
            raise ValidationError(_('Fertigung wird gleichzeitig bearbeitet. Bitte neu öffnen.')) from exc


class FinishedRevaluationWizard(models.TransientModel):
    _name = 'sab.finished.revaluation.wizard'
    _description = 'Geprüfte native Fertigproduktbewertung'

    production_id = fields.Many2one('sab.production.order', required=True, readonly=True, ondelete='cascade')
    currency_id = fields.Many2one(related='production_id.order_id.company_id.currency_id', readonly=True)
    plan = fields.Json(required=True, readonly=True)
    previous_value = fields.Monetary(string='Aktueller nativer Herstellwert', currency_field='currency_id', readonly=True)
    target_value = fields.Monetary(string='Nachgewiesener neuer Herstellwert', currency_field='currency_id', readonly=True)
    stock_qty = fields.Integer(string='Verbleibender Lagerbestand', readonly=True)
    stock_delta = fields.Monetary(string='Tatsächliche Lagerwertkorrektur', currency_field='currency_id', readonly=True)
    delivered_delta = fields.Monetary(string='Offene Abweichung ausgeliefert (keine Finanzbuchung)', currency_field='currency_id', readonly=True)
    reason = fields.Text(string='Belegreferenz und Begründung', required=True)
    confirmed = fields.Boolean(string='Kosten, Bestand und Belege geprüft; native Wertkorrektur ausdrücklich freigegeben')

    def action_book(self):
        self.ensure_one()
        self.check_access('write')
        if (not self.confirmed or not isinstance(self.plan, dict)
                or self.previous_value != self.plan.get('previous') or self.target_value != self.plan.get('target')
                or self.stock_qty != self.plan.get('stock_qty') or self.stock_delta != self.plan.get('stock_delta')
                or self.delivered_delta != self.plan.get('delivered_delta')):
            raise ValidationError(_('Angezeigten Bewertungsstand und Wertkorrektur ausdrücklich bestätigen.'))
        self.production_id._sab_apply_finished_revaluation(self.plan, self.reason)
        return {'type': 'ir.actions.client', 'tag': 'reload'}
