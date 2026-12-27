"""One physical order for all technical revisions, one final invoice after delivery."""

from psycopg2.errors import LockNotAvailable

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .sab_cabinet_delivery import (
    _cabinet_history_totals, _cabinet_selection_totals, _has_unlinked_customer_delivery,
)
from .sab_production_dispatch import dispatch_quantity, dispatch_state, lock_dispatch_rows


_BILLING_GROUPS = 'account.group_account_invoice,base.group_system'


def _order_delivery_problem(order, *, lock=False):
    """Inspect the full physical scope, including moves hidden by stock record rules."""
    translate = order.env._
    if (order.company_id != order.env.company or order.state not in ('sale', 'done')
            or not order.sab_project_id or order.sab_purchase_ntg_review):
        return translate('Bitte den bestätigten Hauptauftrag der aktiven Firma prüfen.')
    order = order.with_context({}, allowed_company_ids=order.company_id.ids).sudo()
    env = order.env
    jobs = env['sab.production.order'].search([
        ('order_id', '=', order.id), ('bom_id.bom_scope', '=', 'cabinet')])
    if lock:
        try:
            lock_dispatch_rows(env.cr, 'sab_production_order', jobs.ids)
        except (LockNotAvailable, ValueError) as exc:
            raise ValidationError(translate('Lieferstand wird geändert. Bitte den Auftrag neu öffnen.')) from exc
    active = jobs.filtered(lambda job: job.state != 'cancel')
    cabinets = order.sab_calculation_line_ids.filtered(lambda line: line.line_type == 'cabinet')
    if not cabinets or len(active) != len(cabinets) or active.bom_id.cabinet_line_id != cabinets:
        return translate('Für die Schlussrechnung muss jeder Verteiler des Auftrags eindeutig gefertigt und geliefert sein.')
    if _has_unlinked_customer_delivery(env, order):
        return translate('Bitte Kundenbewegungen ohne Verteilerzuordnung prüfen.')
    moves = env['stock.move'].search([
        '|', ('sab_dispatch_production_id', 'in', jobs.ids),
        ('picking_id.sab_dispatch_order_id', '=', order.id)])
    if any(move.sab_dispatch_production_id not in active
           or move.state not in ('done', 'cancel') for move in moves):
        return translate('Es gibt offene oder ungeklärte Lieferungen oder Rücknahmen zum Auftrag.')
    by_job = moves.grouped('sab_dispatch_production_id')
    for job in active:
        expected = dispatch_quantity(job.bom_id.cabinet_line_id.quantity)
        if (dispatch_state(job) != 'released' or not expected
                or job.sab_dispatch_approved_quantity != expected):
            return translate('Noch nicht alle Verteiler des Auftrags sind fertig und zur Auslieferung freigegeben.')
        history = by_job.get(job, env['stock.move'])
        reserved, delivered, remaining, review = _cabinet_history_totals(job, history, expected)
        if review or len(history.filtered(lambda move: move.state == 'done').product_id) > 1:
            return translate('Bitte die Lieferhistorie und die Zuordnung der Fertigprodukte prüfen.')
        if reserved or remaining or delivered != expected:
            return translate('Die Schlussrechnung ist erst nach vollständiger Auslieferung aller Verteiler möglich. Rücknahmen zählen mit.')
    return False


class SaleOrderNtgDelivery(models.Model):
    _inherit = 'sale.order'

    def _sab_ntg_delivery_origin(self):
        self.ensure_one()
        self.check_access('read')
        origin = self.sab_revision_of_id
        if not origin or not self.sab_purchase_ntg_review or self.state != 'draft':
            return False
        origin.check_access('read')
        if (self.company_id != self.env.company or origin.company_id != self.company_id
                or origin.sab_purchase_ntg_review or origin.state not in ('sale', 'done')
                or origin.sab_offer_release_state != 'released' or not self.sab_project_id
                or self.sab_project_id != origin.sab_project_id or self.partner_id != origin.partner_id):
            return False
        return origin

    @api.depends('sab_revision_of_id.state', 'sab_revision_of_id.sab_offer_release_state',
                 'partner_id', 'state', 'sab_project_id', 'company_id', 'sab_purchase_ntg_review')
    @api.depends_context('uid', 'company')
    def _compute_sab_can_create_order_cabinet_delivery(self):
        super()._compute_sab_can_create_order_cabinet_delivery()
        if not self.env['project.project']._sab_has_cabinet_delivery_role():
            return
        for review in self.filtered('sab_purchase_ntg_review'):
            origin = review._sab_ntg_delivery_origin()
            if not origin:
                continue
            jobs = self.env['sab.production.order'].search([
                ('order_id', '=', origin.id), ('project_id', '=', origin.sab_project_id.id),
                ('state', '=', 'done'), ('bom_id.bom_scope', '=', 'cabinet')])
            moves = self.env['stock.move'].sudo().search([
                ('sab_dispatch_production_id', 'in', jobs.ids)])
            by_job = moves.grouped('sab_dispatch_production_id')
            for job in jobs:
                release = dispatch_state(job)
                if release in ('ready', 'released'):
                    history = by_job.get(job, self.env['stock.move'])
                    *_, available, review_needed = _cabinet_selection_totals(job, history, release)
                    if available and not review_needed:
                        review.sab_can_create_order_cabinet_delivery = True
                        break

    def _sab_checked_delivery_origin(self):
        origin = self._sab_ntg_delivery_origin()
        if not origin:
            raise ValidationError(_('Kein passender beauftragter Hauptauftrag für dieses Nachtragsangebot.'))
        return origin

    def action_sab_create_order_cabinet_delivery(self):
        self.ensure_one()
        if self.sab_purchase_ntg_review:
            return self._sab_checked_delivery_origin().action_sab_create_order_cabinet_delivery()
        return super().action_sab_create_order_cabinet_delivery()

    def action_sab_view_order_cabinet_documents(self):
        self.ensure_one()
        if self.sab_purchase_ntg_review:
            return self._sab_checked_delivery_origin().action_sab_view_order_cabinet_documents()
        return super().action_sab_view_order_cabinet_documents()

    def _sab_actual_delivery_day(self, cabinet_ids=None):
        """Use only the cabinets billed now, never a promised date or a return."""
        self.ensure_one()
        if (not self.sab_project_id or self.sab_purchase_ntg_review or self.state not in ('sale', 'done')
                or self.company_id != self.env.company):
            return False
        docs = self.env['stock.picking'].sudo().search([
            ('sab_dispatch_order_id', '=', self.id), ('state', '!=', 'cancel')])
        if not docs or docs.filtered('return_id') or _order_delivery_problem(self):
            return False
        if cabinet_ids is not None:
            # Unknown references may not be silently omitted from the invoice date.
            if not cabinet_ids or not all(cabinet_ids):
                return False
            moves = docs.move_ids.filtered(
                lambda m: m.state == 'done' and m.sab_dispatch_production_id.bom_id.cabinet_line_id.id in cabinet_ids)
            if set(moves.sab_dispatch_production_id.bom_id.cabinet_line_id.ids) != set(cabinet_ids):
                return False
            docs = moves.picking_id
        dates = {doc._sab_booked_delivery_day() for doc in docs}
        return dates.pop() if len(dates) == 1 else False

    def _prepare_invoice(self):
        values = super()._prepare_invoice()
        if not values.get('delivery_date'):
            day = self._sab_actual_delivery_day()
            if day:
                values['delivery_date'] = day
        return values

    def _sab_check_started_delivery_for_final(self):
        """Recheck at preparation AND posting. Preserve existing non-dispatch orders."""
        self.ensure_one()
        if self.env['stock.picking'].sudo().search_count([
                ('sab_dispatch_order_id', '=', self.id), ('state', '!=', 'cancel')], limit=1):
            problem = _order_delivery_problem(self, lock=True)
            if problem:
                raise ValidationError(problem)


class PickingNtgDelivery(models.Model):
    _inherit = 'stock.picking'

    sab_ntg_can_invoice = fields.Boolean(compute='_compute_sab_ntg_delivery', groups=_BILLING_GROUPS)
    sab_ntg_delivery_notice = fields.Char(compute='_compute_sab_ntg_delivery', groups=_BILLING_GROUPS)

    def _sab_booked_delivery_day(self):
        """Use one business timezone even if the two operators have different preferences."""
        self.ensure_one()
        if (self.state != 'done' or self.return_id or not self.date_done
                or self.date_done != self.sab_dispatch_booked_at):
            return False
        tz = self.company_id.sudo().resource_calendar_id.tz or self.company_id.partner_id.tz or 'UTC'
        return fields.Datetime.context_timestamp(self.with_context(tz=tz), self.date_done).date()

    def _sab_ntg_full_delivery_problem(self):
        self.ensure_one()
        self.check_access('read')
        if (self.state != 'done' or self.return_id or not self.sab_dispatch_order_id
                or self.company_id != self.env.company or self.sab_cabinet_report_review_reason()):
            return _('Bitte einen gebuchten SAB-P-Lieferschein der aktiven Firma öffnen.')
        self.sab_dispatch_order_id.check_access('read')
        return _order_delivery_problem(self.sab_dispatch_order_id)

    @api.depends('state', 'return_id', 'sab_dispatch_order_id',
                 'sab_dispatch_order_id.sab_purchase_ntg_review_ids',
                 'sab_dispatch_order_id.sab_purchase_ntg_open_count',
                 'sab_dispatch_order_id.sab_purchase_ntg_documented_count',
                 'sab_dispatch_order_id.sab_purchase_ntg_stale_count')
    @api.depends_context('uid', 'company')
    def _compute_sab_ntg_delivery(self):
        for picking in self:
            picking.sab_ntg_can_invoice = False
            picking.sab_ntg_delivery_notice = False
            order = picking.sab_dispatch_order_id
            if (picking.state != 'done' or picking.return_id or picking.company_id != self.env.company
                    or not order or not order.has_access('read') or not order.sudo().sab_purchase_ntg_review_ids):
                continue
            reason = picking._sab_ntg_full_delivery_problem()
            if not reason and (order.sab_purchase_ntg_open_count or order.sab_purchase_ntg_stale_count):
                reason = _('Bitte am Hauptauftrag unter „Beauftragung und Abrechnung“ die offenen Nachträge klären.')
            picking.sab_ntg_can_invoice = not reason and order.sab_purchase_ntg_documented_count > 0
            picking.sab_ntg_delivery_notice = reason

    def action_sab_invoice_delivered_order(self):
        self.ensure_one()
        self.check_access('read')
        order = self.sab_dispatch_order_id
        order._sab_check_ntg_invoice_draft_user()
        problem = self._sab_ntg_full_delivery_problem()
        if problem:
            raise ValidationError(problem)
        return order.action_sab_prepare_ntg_final_draft()
