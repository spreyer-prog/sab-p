"""Audited native valuation adjustments for an entirely undispatched finished output."""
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
        if (native != output or product.valuation != 'periodic' or product.cost_method not in ('fifo', 'average')
                or product.lot_valuated or output.account_move_id or order.invoice_ids
                or self._sab_finished_output_has_delivery()
                or (moves - native).filtered(lambda move: move.state != 'cancel')):
            raise ValidationError(_('Nur vollständig eingelagert, ohne Liefer- oder Rechnungsbeleg und mit periodischer Bewertung korrigierbar. Sonstige Fälle gesondert klären.'))
        distribution = self._sab_stored_value_distribution()
        scope = dispatch_scope(self)
        if (not distribution or distribution['stock_qty'] != scope['quantity'] or distribution['delivered_qty']):
            raise ValidationError(_('Nativer Fertigproduktbestand oder Werthistorie nicht vollständig nachgewiesen.'))
        previous = self._sab_finished_native_value(native)
        evidence = self._sab_direct_cost_latest(stored=True)
        _source, direct = self._sab_finished_output_material_source()
        auxiliary = evidence.auxiliary if evidence else snapshot['auxiliary']
        other = evidence.other if evidence else snapshot['other']
        currency = order.company_id.currency_id
        target = currency.round(direct + auxiliary + other)
        if (not _positive_value(previous) or not _positive_value(target)
                or not currency.compare_amounts(previous, target)
                or currency.compare_amounts(target - previous, distribution['stock_delta'])):
            raise ValidationError(_('Keine eindeutig nachgewiesene offene Wertabweichung.'))
        return dict(scope=scope, move_id=native.id, previous=previous, target=target,
                    direct=currency.round(direct), auxiliary=auxiliary, other=other,
                    cost_revision=evidence.revision if evidence else 0,
                    native_revision=len(self._sab_finished_native_reviews(native)))

    def action_sab_open_finished_revaluation(self):
        self.ensure_one()
        plan = self._sab_finished_revaluation_plan()
        return {'type': 'ir.actions.act_window', 'name': _('Herstellwert im Lager korrigieren'),
                'res_model': 'sab.finished.revaluation.wizard', 'view_mode': 'form', 'target': 'new',
                'views': [(self.env.ref('sab_project.view_sab_finished_revaluation_wizard').id, 'form')],
                'context': {'default_production_id': self.id, 'default_plan': plan,
                            'default_previous_value': plan['previous'], 'default_target_value': plan['target']}}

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
                if (self._sab_finished_native_value(move) != plan['target'] or not distribution
                        or distribution['stock_qty'] != plan['scope']['quantity'] or distribution['delivered_qty']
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
    reason = fields.Text(string='Belegreferenz und Begründung', required=True)
    confirmed = fields.Boolean(string='Kosten, Bestand und Belege geprüft; native Wertkorrektur ausdrücklich freigegeben')

    def action_book(self):
        self.ensure_one()
        self.check_access('write')
        if (not self.confirmed or not isinstance(self.plan, dict)
                or self.previous_value != self.plan.get('previous') or self.target_value != self.plan.get('target')):
            raise ValidationError(_('Angezeigten Bewertungsstand und Wertkorrektur ausdrücklich bestätigen.'))
        self.production_id._sab_apply_finished_revaluation(self.plan, self.reason)
        return {'type': 'ir.actions.client', 'tag': 'reload'}
