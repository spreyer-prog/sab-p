"""Invoice the cabinets on one posted outbound document. Never infer delivery from an order."""
from contextvars import ContextVar

from psycopg2.errors import LockNotAvailable

from odoo import Command, _, api, fields, models
from odoo.exceptions import ValidationError

from .sab_cabinet_delivery import _cabinet_history_totals, _has_unlinked_customer_delivery
from .sab_production_dispatch import dispatch_quantity, dispatch_state, lock_dispatch_rows
from .sab_purchase_ntg_billing import _acquire_billing_gates
from .sab_purchase_ntg_final_draft import _remaining_contract_line, _validate_final_draft, _lock_final_history_rows
from .sab_purchase_ntg_overview import _review_overview_status

_SOURCE = 'sab_invoice_cabinet_picking_id'
_CREATING = ContextVar('sab_create_cabinet_invoice', default=None)
_POSTING = ContextVar('sab_post_cabinet_invoice', default=None)


class ProductionSelection(models.Model):
    _inherit = 'sab.production.order'

    def action_sab_prepare_selected_cabinets(self):
        """Preselect only the marked jobs. No release, reservation or shipment here."""
        if not self or len(self.ids) != len(set(self.ids)):
            raise ValidationError(_('Bitte die fertigen Verteiler einmal auswählen.'))
        order = self[0]._sab_check_dispatch_navigation()
        for job in self:
            if job._sab_check_dispatch_navigation() != order or dispatch_state(job) not in ('ready', 'released'):
                raise ValidationError(_('Nur fertige Verteiler desselben Kundenauftrags auswählen.'))
        action = order.action_sab_create_order_cabinet_delivery()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        selected = wizard.line_ids.filtered(lambda line: line.production_id in self)
        if len(selected) != len(self) or selected.production_id != self:
            raise ValidationError(_('Die Auswahl stimmt nicht mehr mit den Fertigungsaufträgen überein.'))
        for line in selected:
            if line.review or line.available_quantity <= 0:
                raise ValidationError(_('Für %s ist keine eindeutige offene Liefermenge vorhanden.') % line.cabinet_name)
            if not line.product_id or line.product_id not in line.eligible_product_ids:
                raise ValidationError(_('Für %s zuerst das Fertigprodukt einlagern oder den einzelnen Lieferschein öffnen.') % line.cabinet_name)
            line.quantity = line.available_quantity
        return action


class DeliveryInvoice(models.Model):
    _inherit = 'stock.picking'

    def _sab_delivered_contract_lines(self, order, existing):
        """Exact whole cabinets only. Split quantities and mixed prior billing need review."""
        self.ensure_one()
        order.ensure_one()
        if (self.state != 'done' or self.return_id or self.sab_dispatch_order_id != order
                or self.company_id != self.env.company or order.company_id != self.company_id
                or order.sab_purchase_ntg_review or order.state != 'sale' or not order.sab_project_id
                or order.sab_offer_release_state != 'released' or self.sab_cabinet_report_review_reason()
                or _has_unlinked_customer_delivery(self.env, order)):
            raise ValidationError(_('Bitte einen eindeutig gebuchten Kundenlieferschein des freigegebenen Auftrags öffnen.'))
        order._sab_check_offer_header_billing_total(by_delivery=True)
        jobs = self.move_ids.sab_dispatch_production_id
        if not jobs or len(jobs) != len(self.move_ids) or len(jobs.bom_id.cabinet_line_id) != len(jobs):
            raise ValidationError(_('Jede Lieferposition muss genau einem Verteiler zugeordnet sein.'))
        try:
            lock_dispatch_rows(self.env.cr, 'sab_production_order', jobs.ids)
        except (LockNotAvailable, ValueError) as exc:
            raise ValidationError(_('Die Lieferung wird gerade bearbeitet. Bitte erneut öffnen.')) from exc
        for job in jobs:
            header = job.bom_id.cabinet_line_id
            qty = dispatch_quantity(header.quantity)
            history = self.env['stock.move'].search([('sab_dispatch_production_id', '=', job.id)])
            if not qty:
                raise ValidationError(_('Ungültige beauftragte Stückzahl.'))
            reserved, delivered, remaining, unclear = _cabinet_history_totals(job, history, qty)
            if (job.order_id != order or job.project_id != order.sab_project_id
                    or job.bom_id.bom_scope != 'cabinet' or header.order_id != order
                    or header.line_type != 'cabinet' or dispatch_state(job) != 'released'
                    or job.sab_dispatch_approved_quantity != qty
                    or reserved or remaining or unclear or delivered != qty
                    or history.filtered(lambda m: m.state != 'cancel').picking_id != self):
                raise ValidationError(_('Geteilte Stückzahlen, Rücknahmen oder unklare Lieferungen bitte am Auftrag prüfen.'))
        headers = jobs.bom_id.cabinet_line_id
        for review in order.sab_purchase_ntg_review_ids:
            status = _review_overview_status(review, order)
            if status in ('cancelled', 'no_bill'):
                continue
            if status != 'documented':
                raise ValidationError(_('Offene Nachträge zuerst kaufmännisch klären.'))
            if any(not entry.get('cabinet_origin_id') or entry['cabinet_origin_id'] in headers.ids
                   for entry in review.sab_purchase_ntg_approved_snapshot['lines']):
                raise ValidationError(_('Dieser Lieferschein enthält Nachträge. Bitte die geprüfte Nachtragsabrechnung verwenden.'))
        if order.order_line.filtered('is_downpayment'):
            raise ValidationError(_('Aufträge mit Abschlägen bitte über die Abrechnung im Auftrag prüfen.'))
        expected = {}
        selected = self.env['sale.order.line']
        for line in order.order_line.filtered(lambda row: not row.display_type):
            source = line.sab_calculation_source_line_id
            if not line.sab_generated_from_calculation or not source or source.order_id != order or not source.parent_cabinet_id:
                raise ValidationError(_('Auftragsposition ohne eindeutigen Verteiler. Bitte am Auftrag abrechnen.'))
            if source.parent_cabinet_id not in headers:
                continue
            if (not line.product_id or not line.product_uom_id or line.product_id.type == 'combo'
                    or line.invoice_lines.filtered(lambda r: r.move_id.state != 'cancel' and r.move_id != existing)):
                raise ValidationError(_('Eine Position hat bereits einen Rechnungsbezug oder ist nicht eindeutig fakturierbar.'))
            qty, net = _remaining_contract_line(line, self.env['account.move'], existing)
            if qty <= 0 or qty != line.product_uom_qty:
                raise ValidationError(_('Keine eindeutige offene Vertragsmenge für diesen Verteiler.'))
            expected[line.id] = (line, qty, net)
            selected |= line
        if selected.sab_calculation_source_line_id.parent_cabinet_id != headers:
            raise ValidationError(_('Mindestens ein gelieferter Verteiler hat keine zugeordnete Vertragsposition.'))
        return expected

    def _sab_prepare_delivery_invoice(self, *, posting=None):
        self.ensure_one()
        self.check_access('read')
        order = self.sab_dispatch_order_id
        if not order or order.company_id != self.env.company:
            raise ValidationError(_('Kein Kundenauftrag der aktiven Firma.'))
        order._sab_check_ntg_invoice_draft_user()
        self.env.flush_all()
        order._sab_lock_bom_order()
        _acquire_billing_gates(self.env.cr, order.ids)
        self.env.invalidate_all(flush=False)
        Move = self.env['account.move']
        linked = Move.sudo().search([(_SOURCE, '=', self.id), ('state', '!=', 'cancel')])
        if len(linked) > 1 or (posting is not None and posting != linked):
            raise ValidationError(_('Rechnungszuordnung geändert. Bitte den Lieferschein neu öffnen.'))
        _lock_final_history_rows(self.env, linked)
        if linked:
            Move.browse(linked.id).check_access('read')
            if linked.state == 'posted' and posting is None:
                return Move.browse(linked.id)
        expected = self.sudo()._sab_delivered_contract_lines(order.sudo(), linked)
        delivery_day = self._sab_booked_delivery_day()
        if not delivery_day:
            raise ValidationError(_('Kein eindeutig gebuchtes Lieferdatum vorhanden.'))
        rows = self.env['sale.order.line'].browse(list(expected))
        rows.check_access('read')
        prepared = {line.id: line._prepare_invoice_line(quantity=expected[line.id][1], sequence=n)
                    for n, line in enumerate(rows, 1)}
        if not linked:
            values = order._prepare_invoice()
            values.update({
                _SOURCE: self.id, 'transaction_ids': [Command.clear()], 'state': 'draft', 'auto_post': 'no',
                'invoice_origin': '%s / %s' % (order.name, self.name),
                'delivery_date': delivery_day,
                'invoice_line_ids': [Command.create(dict(vals)) for vals in prepared.values()],
            })
            token = _CREATING.set((self.env.cr, self.env.uid, self.id))
            try:
                linked = Move.with_context({}, allowed_company_ids=self.company_id.ids,
                                           default_move_type='out_invoice').create(values)
            finally:
                _CREATING.reset(token)
        if (linked.state != 'draft' or linked.move_type != 'out_invoice' or linked.sab_invoice_cabinet_picking_id != self
                or linked.company_id != order.company_id or linked.currency_id != order.currency_id
                or linked.partner_id != order.partner_invoice_id or linked.partner_shipping_id != order.partner_shipping_id
                or linked.fiscal_position_id != order.fiscal_position_id or linked.invoice_payment_term_id != order.payment_term_id
                or linked.auto_post != 'no' or linked.transaction_ids):
            raise ValidationError(_('Rechnungsentwurf und Lieferauftrag stimmen nicht überein.'))
        if linked.delivery_date != delivery_day:
            raise ValidationError(_('Das Lieferdatum der Rechnung weicht vom gebuchten Lieferschein ab.'))
        _validate_final_draft(linked.sudo(), expected)
        for row in linked.sudo().invoice_line_ids.filtered(lambda line: line.display_type == 'product'):
            cabinet = row.sale_line_ids.sab_calculation_source_line_id.parent_cabinet_id
            if not (cabinet.description or '').strip() or row.name != prepared[row.sale_line_ids.id]['name']:
                raise ValidationError(_('Die Verteilerbezeichnung oder der Positionstext weicht vom Auftrag ab.'))
        return Move.browse(linked.id)

    def action_sab_invoice_picking(self):
        with self.env.cr.savepoint():
            move = self._sab_prepare_delivery_invoice()
            return {'type': 'ir.actions.act_window', 'name': _('Rechnung zum Lieferschein'),
                    'res_model': 'account.move', 'res_id': move.id, 'view_mode': 'form',
                    'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}


class CabinetInvoiceMove(models.Model):
    _inherit = 'account.move'

    sab_invoice_cabinet_picking_id = fields.Many2one('stock.picking', string='SAB-P Kundenlieferschein',
        readonly=True, copy=False, ondelete='restrict', check_company=True)
    _active_cabinet_invoice = models.UniqueIndex(
        "(sab_invoice_cabinet_picking_id) WHERE sab_invoice_cabinet_picking_id IS NOT NULL AND state != 'cancel'")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            picking = vals.get(_SOURCE, self.env.context.get('default_' + _SOURCE))
            if picking and _CREATING.get() != (self.env.cr, self.env.uid, picking):
                raise ValidationError(_('Nur der gebuchte SAB-P-Lieferschein kann diese Zuordnung erstellen.'))
        records = super().create(vals_list)
        for invoice in records.sudo().filtered(_SOURCE):
            if _CREATING.get() != (self.env.cr, self.env.uid, invoice.sab_invoice_cabinet_picking_id.id):
                raise ValidationError(_('Ungültige Vorgabe des Lieferscheins.'))
        return records

    def write(self, vals):
        if _SOURCE in vals and any(row.sab_invoice_cabinet_picking_id.id != vals[_SOURCE] for row in self):
            raise ValidationError(_('Der Ursprungslieferschein ist unveränderlich.'))
        if 'state' in vals:
            linked = self.sudo().filtered(_SOURCE)
            if linked and vals['state'] == 'posted' and (
                    len(self) != 1 or _POSTING.get() != (self.env.cr, self.env.uid, self.id)):
                raise ValidationError(_('Rechnung zum Lieferschein nur über die geprüfte Buchungsaktion buchen.'))
            if vals['state'] != 'posted' and any(move.state == 'posted' for move in linked):
                raise ValidationError(_('Gebuchte Rechnungen zum Lieferschein bitte über eine Berichtigung korrigieren.'))
        return super().write(vals)

    def _post(self, soft=True):
        linked = self.filtered(_SOURCE)
        if not linked:
            return super()._post(soft=soft)
        if len(self) != 1 or soft:
            raise ValidationError(_('Die Rechnung zum Lieferschein bitte einzeln prüfen und buchen.'))
        with self.env.cr.savepoint():
            self.check_access('write')
            self.sab_invoice_cabinet_picking_id._sab_prepare_delivery_invoice(posting=self)
            token = _POSTING.set((self.env.cr, self.env.uid, self.id))
            try:
                return super()._post(soft=False)
            finally:
                _POSTING.reset(token)
