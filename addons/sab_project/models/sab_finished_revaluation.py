"""Audited native valuation adjustments for remaining finished output."""
from contextvars import ContextVar
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable

from .sab_production_dispatch import dispatch_scope, lock_dispatch_rows
from .sab_receipt_assignment_list import _stock_balance_scope_for_product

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

    def _sab_finished_stock_balance_scope(self):
        order, output, product, _documents = self._sab_finished_finance_scope()
        if output.sab_finished_production_id != self or output.product_id != product:
            raise ValidationError(_('Fertigprodukt nicht eindeutig diesem Fertigungsauftrag zugeordnet.'))
        return _stock_balance_scope_for_product(product, order.company_id)


    def action_sab_finished_stock_balance(self):
        self.ensure_one()
        wizard = self.env['sab.receipt.stock.balance'].create({'production_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Bestandsabgleich – Firma / Bewertungskonto'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new',
                'views': [(self.env.ref('sab_project.view_sab_receipt_stock_balance').id, 'form')]}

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


class FinishedFinanceReview(models.Model):
    _name = 'sab.finished.finance.review'
    _description = 'Dokumentierte kaufmännische Fertigproduktprüfung'
    _order = 'revision desc, id desc'

    production_id = fields.Many2one('sab.production.order', required=True, index=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', required=True, ondelete='restrict')
    revision = fields.Integer(required=True)
    plan = fields.Json(required=True)
    evidence = fields.Json(required=True)
    decision = fields.Selection([
        ('already_booked', 'Kosten bereits berücksichtigt – keine Zusatzbuchung'),
        ('correction_required', 'Korrektur in der Buchhaltung erforderlich'),
        ('corrected', 'Korrektur bereits gebucht und geprüft'),
    ], required=True)
    reason = fields.Text(required=True)
    reviewed_by_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    reviewed_at = fields.Datetime(required=True)

    _revision_unique = models.Constraint('UNIQUE(production_id, revision)', 'Dieser Finanzprüfstand ist bereits erfasst.')

    def write(self, vals):
        raise AccessError(_('Finanzprüfungen nicht überschreiben. Neuen Prüfstand erfassen.'))

    def unlink(self):
        raise AccessError(_('Finanzprüfungen nicht löschen.'))


def _finance_evidence_snapshot(lines, company):
    lines.check_access('read')
    if any(line.company_id != company or line.parent_state != 'posted'
           or line.move_id.reversal_move_ids.filtered(lambda move: move.state == 'posted')
           for line in lines):
        raise ValidationError(_('Nur gebuchte, nicht stornierte Belege derselben Firma auswählen.'))
    return [dict(id=line.id, move_id=line.move_id.id, move_name=line.move_id.name,
                 account_id=line.account_id.id, account_type=line.account_id.account_type,
                 move_type=line.move_id.move_type, balance=line.balance,
                 write_date=fields.Datetime.to_string(line.write_date)) for line in lines.sorted('id')]


def _validate_finance_decision(decision, evidence, reason):
    if decision not in ('already_booked', 'correction_required', 'corrected') or not isinstance(reason, str) or not reason.strip():
        raise ValidationError(_('Prüfentscheidung und nachvollziehbare Begründung erforderlich.'))
    if decision == 'correction_required':
        return
    if not any(row['account_type'] in ('expense', 'expense_direct_cost', 'expense_depreciation')
               and isfinite(row['balance']) and row['balance'] != 0
               and (decision != 'corrected' or row['move_type'] == 'entry') for row in evidence):
        raise ValidationError(_('Mindestens eine gebuchte Aufwandsposition als Beleg auswählen; für eine gebuchte Korrektur aus einer Journalbuchung.'))


class ProductionFinishedFinanceReview(models.Model):
    _inherit = 'sab.production.order'

    sab_finished_finance_review_status = fields.Text(compute='_compute_finished_finance_review', groups='project.group_project_manager')
    sab_can_review_finished_finance = fields.Boolean(compute='_compute_finished_finance_review', groups='project.group_project_manager')

    def _sab_finance_review_records(self):
        self.ensure_one()
        return self.env['sab.finished.finance.review'].sudo().search([('production_id', '=', self.id)])

    def _sab_finance_review_plan(self):
        order, output, product, _documents = self._sab_finished_finance_scope()
        distribution = self._sab_stored_value_distribution()
        currency = order.company_id.currency_id
        if (product.valuation != 'periodic' or not distribution or distribution['delivered_qty'] <= 0
                or not currency.is_zero(distribution['stock_delta'])
                or currency.is_zero(distribution['delivered_delta'])):
            raise ValidationError(_('Nur eindeutige offene Abweichungen ausgelieferter Fertigprodukte mit periodischer Bewertung und abgestimmtem Restbestand prüfen.'))
        _native, moves = self._sab_finished_value_history()
        if any(move.state not in ('done', 'cancel') for move in moves):
            raise ValidationError(_('Offene Lieferbewegungen zuerst abschließen oder stornieren.'))
        latest = self._sab_direct_cost_latest(stored=True)
        return dict(scope=dispatch_scope(self), output_id=output.id, distribution=distribution,
                    native_value=self._sab_finished_native_value(output),
                    cost_revision=latest.revision if latest else 0,
                    native_reviews=self._sab_finished_native_reviews(output).ids,
                    delivered_moves=_dispatch_value_snapshot((moves - output).filtered(lambda move: move.state == 'done')))

    def _sab_finance_review_is_current(self, latest, plan):
        self.ensure_one()
        if not latest or not plan or latest.plan != plan:
            return False
        try:
            lines = self.env['account.move.line'].browse([row['id'] for row in latest.evidence['lines']]).exists()
            return _finance_evidence_snapshot(lines, self.order_id.company_id) == latest.evidence['lines']
        except (AccessError, ValidationError, ValueError, TypeError, KeyError, OverflowError):
            return False

    def _sab_finance_review_summary(self, distribution):
        self.ensure_one()
        currency = self.order_id.company_id.currency_id
        if not distribution:
            return _('Nicht nachgewiesen')
        if not currency.is_zero(distribution['stock_delta']):
            return _('Lagerwert zuerst abstimmen')
        if not distribution['delivered_qty']:
            return _('Noch nicht ausgeliefert')
        if currency.is_zero(distribution['delivered_delta']):
            return _('Keine rechnerische Lieferwertabweichung')
        try:
            plan = self._sab_finance_review_plan()
            latest = self._sab_finance_review_records()[:1]
            if not latest:
                return _('Kaufmännische Prüfung offen')
            if not self._sab_finance_review_is_current(latest, plan):
                return _('Kosten-/Belegstand geändert – erneut prüfen')
            labels = dict(latest._fields['decision']._description_selection(self.env))
            return labels[latest.decision]
        except AccessError:
            return _('Kaufmännische Prüfung nur für berechtigte Leitung')
        except (ValidationError, ValueError, TypeError, KeyError, OverflowError):
            return _('Kaufmännische Prüfung: Klärfall')

    @api.depends_context('uid', 'company')
    @api.depends('sab_can_open_finished_finance', 'sab_stored_cost_status')
    def _compute_finished_finance_review(self):
        for production in self:
            production.sab_finished_finance_review_status = False
            production.sab_can_review_finished_finance = False
            if not production.id or not production.sab_can_open_finished_finance:
                continue
            try:
                production._sab_finished_finance_scope()
                records = production._sab_finance_review_records()
                latest = records[:1]
                try:
                    plan = production._sab_finance_review_plan()
                    production.sab_can_review_finished_finance = True
                except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                    plan = None
                if not latest:
                    if plan:
                        production.sab_finished_finance_review_status = _('Kaufmännische Prüfung der ausgelieferten Wertabweichung offen.')
                    continue
                current = production._sab_finance_review_is_current(latest, plan)
                labels = dict(latest._fields['decision']._description_selection(production.env))
                history = [_('Stand %(revision)s · %(decision)s · %(user)s · %(date)s · %(reason)s') % {
                    'revision': row.revision, 'decision': labels[row.decision], 'user': row.reviewed_by_id.display_name,
                    'date': fields.Datetime.to_string(row.reviewed_at), 'reason': row.reason} for row in records]
                prefix = _('Aktuelle dokumentierte Prüfentscheidung (keine automatische Verrechnung).') if current else _('Kostenstand oder Belegstand geändert/ungeklärt – erneut prüfen.')
                production.sab_finished_finance_review_status = '\n'.join([prefix] + history)
            except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                continue

    def action_sab_open_finished_finance_review(self):
        self.ensure_one()
        plan = self._sab_finance_review_plan()
        latest = self._sab_finance_review_records()[:1]
        return {'type': 'ir.actions.act_window', 'name': _('Ausgelieferte Herstellkosten kaufmännisch prüfen'),
                'res_model': 'sab.finished.finance.review.wizard', 'view_mode': 'form', 'target': 'new',
                'views': [(self.env.ref('sab_project.view_sab_finished_finance_review_wizard').id, 'form')],
                'context': {'default_production_id': self.id, 'default_plan': plan,
                            'default_revision': latest.revision if latest else 0,
                            'default_delivered_delta': plan['distribution']['delivered_delta']}}

    def _sab_record_finished_finance_review(self, plan, revision, decision, lines, reason):
        self.ensure_one()
        self._sab_finished_finance_scope()
        self.env.flush_all()
        try:
            with self.env.cr.savepoint():
                lock_dispatch_rows(self.env.cr, 'sab_production_order', self.ids)
                self.env.invalidate_all(flush=False)
                current = self._sab_finance_review_plan()
                latest = self._sab_finance_review_records()[:1]
                if current != plan or revision != (latest.revision if latest else 0):
                    raise ValidationError(_('Prüfstand geändert. Dialog neu öffnen.'))
                if lines.exists() != lines:
                    raise ValidationError(_('Ausgewählte Finanzbelege nicht mehr vorhanden.'))
                evidence = _finance_evidence_snapshot(lines, self.order_id.company_id)
                _validate_finance_decision(decision, evidence, reason)
                if latest and (latest.plan, latest.decision, latest.evidence, latest.reason) == (current, decision, {'lines': evidence}, reason.strip()):
                    raise ValidationError(_('Identische Prüfentscheidung bereits dokumentiert.'))
                record = self.env['sab.finished.finance.review'].sudo().with_context({}).create({
                    'production_id': self.id, 'company_id': self.order_id.company_id.id,
                    'revision': revision + 1, 'plan': current, 'evidence': {'lines': evidence}, 'decision': decision,
                    'reason': reason.strip(), 'reviewed_by_id': self.env.uid, 'reviewed_at': fields.Datetime.now(),
                })
                self.invalidate_recordset(['sab_finished_finance_review_status', 'sab_can_review_finished_finance'])
                self.order_id.invalidate_recordset(['sab_cabinet_evaluation_html'])
                return record
        except LockNotAvailable as exc:
            raise ValidationError(_('Fertigung wird gleichzeitig bearbeitet. Bitte neu öffnen.')) from exc


class FinishedFinanceReviewWizard(models.TransientModel):
    _name = 'sab.finished.finance.review.wizard'
    _description = 'Kaufmännische Prüfung ausgelieferter Herstellkosten'

    production_id = fields.Many2one('sab.production.order', required=True, readonly=True, ondelete='cascade')
    company_id = fields.Many2one(related='production_id.order_id.company_id')
    currency_id = fields.Many2one(related='company_id.currency_id')
    plan = fields.Json(required=True, readonly=True)
    revision = fields.Integer(readonly=True)
    delivered_delta = fields.Monetary(string='Rechnerische Herstellwertabweichung (keine Buchungsanweisung)', readonly=True)
    decision = fields.Selection([
        ('already_booked', 'Kosten bereits berücksichtigt – keine Zusatzbuchung'),
        ('correction_required', 'Korrektur in der Buchhaltung erforderlich'),
        ('corrected', 'Korrektur bereits gebucht und geprüft'),
    ], required=True, string='Kaufmännische Entscheidung')
    line_ids = fields.Many2many('account.move.line', string='Gebuchte Finanzbelege')
    reason = fields.Text(required=True, string='Belegreferenz und Begründung')
    confirmed = fields.Boolean(string='Kosten, Buchhaltung und Ausschluss einer Doppelbuchung ausdrücklich geprüft')

    def action_book(self):
        self.ensure_one()
        self.check_access('write')
        if not self.confirmed or not isinstance(self.plan, dict) or self.delivered_delta != self.plan.get('distribution', {}).get('delivered_delta'):
            raise ValidationError(_('Angezeigten Kostenstand und kaufmännische Entscheidung ausdrücklich bestätigen.'))
        self.production_id._sab_record_finished_finance_review(self.plan, self.revision, self.decision, self.line_ids, self.reason)
        return {'type': 'ir.actions.client', 'tag': 'reload'}
