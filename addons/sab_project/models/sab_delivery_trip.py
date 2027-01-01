"""One physical trip per confirmed selection. Never infer trips from cabinet counts."""
from contextvars import ContextVar

from odoo import Command, _, api, fields, models
from odoo.exceptions import ValidationError

from .sab_purchase_ntg_billing import _acquire_billing_gates

_BILLING = 'account.group_account_invoice,base.group_system'
_ANCHOR = 'sab_trip_anchor_id'
_LINK = 'sab_trip_picking_id'
_TRIP_FIELDS = {_ANCHOR, 'sab_trip_number', 'sab_trip_confirmed_by'}
_CREATING = ContextVar('sab_create_trip_invoice', default=None)
_POSTING = ContextVar('sab_post_trip_invoice', default=None)


class DeliveryTrip(models.Model):
    _inherit = 'stock.picking'

    sab_trip_anchor_id = fields.Many2one('stock.picking', string='Erster Lieferschein der Fahrt',
                                         index=True, readonly=True, copy=False, ondelete='restrict')
    sab_trip_number = fields.Integer(string='Anlieferung Nr.', readonly=True, copy=False)
    sab_trip_bill_ids = fields.One2many('account.move', 'sab_trip_picking_id', readonly=True, copy=False,
                                         groups=_BILLING)
    sab_trip_confirmed_by = fields.Many2one('res.users', readonly=True, copy=False)
    sab_trip_status = fields.Char(string='Anlieferung', compute='_compute_sab_trip_status', groups=_BILLING)
    sab_trip_invoice_id = fields.Many2one('account.move', string='Transportrechnung',
                                          compute='_compute_sab_trip_status', groups=_BILLING)
    sab_trip_billable = fields.Boolean(compute='_compute_sab_trip_status', groups=_BILLING)
    _trip_per_order = models.UniqueIndex(
        '(sab_dispatch_order_id, sab_trip_number) WHERE sab_trip_anchor_id = id')

    @api.model_create_multi
    def create(self, vals_list):
        if (any(_TRIP_FIELDS.intersection(vals) for vals in vals_list)
                or any(self.env.context.get('default_' + key) for key in _TRIP_FIELDS)):
            raise ValidationError(_('Eine Fahrt erst nach der Auslieferung bestätigen.'))
        result = super().create(vals_list)
        if any(p.sab_trip_anchor_id or p.sab_trip_number or p.sab_trip_confirmed_by for p in result.sudo()):
            raise ValidationError(_('Unzulässige Vorgabe für die Anlieferung.'))
        return result

    def write(self, vals):
        if _TRIP_FIELDS.intersection(vals):
            raise ValidationError(_('Anlieferungen nur über die Lieferscheinliste bestätigen.'))
        return super().write(vals)

    @api.depends('state', 'return_id', 'sab_trip_anchor_id', 'sab_trip_number',
                 'sab_trip_anchor_id.sab_trip_bill_ids.state',
                 'sab_dispatch_order_id.sab_included_deliveries', 'sab_dispatch_order_id.sab_delivery_terms_active',
                 'sab_dispatch_order_id.sab_extra_delivery_price', 'sab_dispatch_order_id.sab_transport_cost')
    @api.depends_context('uid', 'company')
    def _compute_sab_trip_status(self):
        leads = self.mapped('sab_trip_anchor_id')
        bills = self.env['account.move'].search([(_LINK, 'in', leads.ids), ('state', '!=', 'cancel')]) if leads else ()
        invoices = {m.sab_trip_picking_id.id: m for m in bills}
        for slip in self:
            order = slip.sab_dispatch_order_id
            invoice = invoices.get(slip.sab_trip_anchor_id.id)
            slip.sab_trip_invoice_id = invoice or False
            slip.sab_trip_billable = False
            if (not order or not order.sab_delivery_terms_active or slip.state != 'done' or slip.return_id):
                slip.sab_trip_status = False
            elif not slip.sab_trip_number:
                slip.sab_trip_status = _('Fahrt offen')
            else:
                if slip.sab_trip_number <= order.sab_included_deliveries:
                    label = _('enthalten')
                elif invoice:
                    label = _('berechnet') if invoice.state == 'posted' else _('Entwurf')
                elif order.sab_transport_cost:
                    label = _('Pauschale prüfen')
                elif not order.sab_extra_delivery_price:
                    label = _('Preis vereinbaren')
                else:
                    label = ('%.2f' % order.sab_extra_delivery_price).replace('.', ',') + ' ' + order.currency_id.symbol
                    slip.sab_trip_billable = True
                slip.sab_trip_status = '%d · %s' % (slip.sab_trip_number, label)

    def _sab_trip_order(self, *, lock=True):
        if not self or len(set(self.ids)) != len(self):
            raise ValidationError(_('Bitte die Lieferscheine einer Fahrt auswählen.'))
        self.check_access('read')
        order = self[0]._sab_delivery_invoice_navigation_order()
        if lock:
            self.env.flush_all()
            order._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, order.ids)
            self.env.invalidate_all(flush=False)
        if (not order.sab_delivery_terms_active or order.sab_offer_release_state != 'released'
                or order.state not in ('sale', 'done') or order.currency_id != order.company_id.currency_id
                or order.sab_included_deliveries < 1):
            raise ValidationError(_('Die Liefervereinbarung des freigegebenen Hauptauftrags fehlt.'))
        for doc in self:
            if (doc._sab_delivery_invoice_navigation_order() != order or doc.partner_id != self[0].partner_id
                    or not doc._sab_booked_delivery_day() or doc.picking_type_id.code != 'outgoing'
                    or doc.sab_cabinet_report_review_reason()):
                raise ValidationError(_('Nur gebuchte Auslieferungen eines Auftrags an dieselbe Lieferadresse wählen.'))
        return order

    def action_sab_confirm_trip(self):
        order = self._sab_trip_order()
        if any(self.mapped('sab_trip_anchor_id')):
            raise ValidationError(_('Ein Lieferschein ist bereits einer Anlieferung zugeordnet.'))
        previous = self.sudo().search([('sab_dispatch_order_id', '=', order.id), (_ANCHOR, '!=', False)],
                                      order='sab_trip_number desc', limit=1)
        number = (previous.sab_trip_number if previous else 0) + 1
        anchor = self.sorted(lambda p: (p.sab_dispatch_booked_at, p.id))[0]
        # Only a server-verified group can set these three readonly fields.
        super(DeliveryTrip, self.sudo()).write({
            _ANCHOR: anchor.id, 'sab_trip_number': number, 'sab_trip_confirmed_by': self.env.uid})
        order.sab_project_id.invalidate_recordset(['sab_contract_overview'])
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_sab_undo_trip(self):
        order = self._sab_trip_order()
        lead = self[0].sab_trip_anchor_id
        if (not lead or self.sudo().search([(_ANCHOR, '=', lead.id)]) != self
                or self.sudo().search_count([('sab_dispatch_order_id', '=', order.id),
                                             ('sab_trip_number', '>', lead.sab_trip_number)])
                or self.env['account.move'].sudo().search_count([(_LINK, '=', lead.id)])):
            raise ValidationError(_('Nur die letzte vollständige Fahrt ohne Rechnungsbeleg kann gelöst werden.'))
        super(DeliveryTrip, self.sudo()).write({_ANCHOR: False, 'sab_trip_number': 0, 'sab_trip_confirmed_by': False})
        order.sab_project_id.invalidate_recordset(['sab_contract_overview'])
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _sab_trip_terms(self, *, lock=True):
        self.ensure_one()
        order = self._sab_trip_order(lock=lock)
        if (self.sab_trip_anchor_id != self or self.sab_trip_number <= order.sab_included_deliveries
                or order.sab_extra_delivery_price <= 0 or order.sab_transport_cost):
            raise ValidationError(_('Keine Zusatzfahrt mit eindeutig vereinbartem Preis. Pauschale und Freimenge prüfen.'))
        docs = self.sudo().search([(_ANCHOR, '=', self.id)], order='id').with_env(self.env)
        docs._sab_trip_order(lock=False)
        # Reuse the confirmed service product and exact taxes. Never use a physical cabinet
        # or invent an income account, a tax rate, a quantity or a sales-order link.
        base = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment
                                         and l.sab_generated_from_calculation and not l.sab_generated_freight)
        product = self.env['product.product'].search([
            ('default_code', '=', 'SAB-CALC'), ('type', '=', 'service'),
            ('company_id', 'in', [False, order.company_id.id])])
        if (len(product) != 1 or not base or any(row.tax_ids != base[0].tax_ids for row in base)):
            raise ValidationError(_('Serviceartikel oder Steuern für die Anlieferung sind nicht eindeutig.'))
        label = _('Zusätzliche Anlieferung Nr. %(number)s · %(order)s · %(docs)s',
                  number=self.sab_trip_number, order=order.name, docs=', '.join(docs.mapped('name')))
        return order, product, base[0].tax_ids, label, max(doc._sab_booked_delivery_day() for doc in docs)

    def action_sab_bill_trip(self):
        self.ensure_one()
        self._sab_delivery_invoice_navigation_order()
        lead = self.sab_trip_anchor_id
        if not lead:
            raise ValidationError(_('Zuerst die gemeinsame Fahrt bestätigen.'))
        with self.env.cr.savepoint():
            order, product, taxes, title, day = lead._sab_trip_terms()
            moves = self.env['account.move']
            invoice = moves.sudo().search([(_LINK, '=', lead.id), ('state', '!=', 'cancel')]).with_env(self.env)
            if invoice:
                invoice.check_access('read')
            else:
                vals = order._prepare_invoice()
                vals.update({_LINK: lead.id, 'auto_post': 'no', 'transaction_ids': [Command.clear()],
                             'invoice_origin': title, 'delivery_date': day,
                             'invoice_line_ids': [Command.create({
                                 'product_id': product.id, 'product_uom_id': product.uom_id.id,
                                 'name': title, 'quantity': 1, 'price_unit': order.sab_extra_delivery_price,
                                 'discount': 0, 'tax_ids': [Command.set(taxes.ids)]})]})
                token = _CREATING.set((self.env.cr, self.env.uid, lead.id))
                try:
                    invoice = moves.create(vals)
                finally:
                    _CREATING.reset(token)
                invoice._sab_verify_trip_invoice()
            self.invalidate_model(['sab_trip_status', 'sab_trip_invoice_id', 'sab_trip_billable'])
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move',
                    'view_mode': 'form', 'res_id': invoice.id, 'target': 'current'}


class DeliveryTripInvoice(models.Model):
    _inherit = 'account.move'

    sab_trip_picking_id = fields.Many2one('stock.picking', string='Zusatzfahrt', readonly=True,
                                           copy=False, index=True, ondelete='restrict')
    _unique_trip_invoice = models.UniqueIndex(
        "(sab_trip_picking_id) WHERE sab_trip_picking_id IS NOT NULL AND state != 'cancel'")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for move in records.sudo().filtered(_LINK):
            if _CREATING.get() != (self.env.cr, self.env.uid, move.sab_trip_picking_id.id) or move.state != 'draft':
                raise ValidationError(_('Transportrechnung nur über eine bestätigte Zusatzfahrt erstellen.'))
        return records

    def write(self, vals):
        if _LINK in vals:
            raise ValidationError(_('Der Fahrtbezug ist unveränderlich.'))
        if 'state' in vals:
            for move in self.sudo().filtered(_LINK):
                if ((vals['state'] == 'posted' and _POSTING.get() != (self.env.cr, self.env.uid, move.id))
                        or (move.state == 'posted' and vals['state'] != 'posted')):
                    raise ValidationError(_('Transportrechnung geprüft buchen oder über eine Gutschrift berichtigen.'))
        return super().write(vals)

    def copy_data(self, default=None):
        for move in self.sudo().filtered(_LINK):
            if (default or {}).get('reversed_entry_id') != move.id or (default or {}).get('move_type') != 'out_refund':
                raise ValidationError(_('Eine Transportrechnung darf nicht dupliziert werden.'))
        return super().copy_data(default)

    def _sab_verify_trip_invoice(self):
        self.ensure_one()
        order, product, taxes, title, day = self.sab_trip_picking_id._sab_trip_terms(lock=False)
        lines = self.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
        if (self.move_type != 'out_invoice' or self.company_id != order.company_id
                or self.currency_id != order.currency_id or self.partner_id != order.partner_invoice_id
                or self.delivery_date != day or self.auto_post != 'no' or len(lines) != 1
                or lines.product_id != product or lines.product_uom_id != product.uom_id
                or lines.name != title or lines.quantity != 1 or lines.discount or lines.tax_ids != taxes
                or self.invoice_line_ids.sale_line_ids or self._sab_invoice_deliveries()
                or order.currency_id.compare_amounts(lines.price_unit, order.sab_extra_delivery_price)
                or order.currency_id.compare_amounts(self.amount_untaxed, order.sab_extra_delivery_price)):
            raise ValidationError(_('Der Rechnungsentwurf entspricht nicht der vereinbarten Zusatzfahrt.'))

    def _post(self, soft=True):
        if not self.sudo().filtered(_LINK):
            return super()._post(soft=soft)
        if len(self) != 1 or soft:
            raise ValidationError(_('Die Transportrechnung bitte einzeln prüfen und buchen.'))
        with self.env.cr.savepoint():
            self.check_access('write')
            self.sab_trip_picking_id._sab_trip_order()
            self._sab_verify_trip_invoice()
            token = _POSTING.set((self.env.cr, self.env.uid, self.id))
            try:
                result = super()._post(soft=False)
                self._sab_verify_trip_invoice()
                return result
            finally:
                _POSTING.reset(token)


class DeliveryTripOrder(models.Model):
    _inherit = 'sale.order'

    sab_trip_slip_ids = fields.One2many('stock.picking', 'sab_dispatch_order_id', readonly=True, copy=False)

    def _sab_trip_extra_net(self):
        self.ensure_one()
        if not self.sab_delivery_terms_active:
            return 0.0
        trips = self.sudo().sab_trip_slip_ids.filtered(
            lambda doc: doc.sab_trip_anchor_id == doc and doc.sab_trip_number > self.sab_included_deliveries)
        if not trips:
            return 0.0
        trips.with_env(self.env).check_access('read')
        if self.sab_transport_cost or not self.sab_extra_delivery_price:
            raise ValidationError(_('Zusatzfahrt ohne eindeutigen Preis. Liefervereinbarung prüfen.'))
        return self.currency_id.round(len(trips) * self.sab_extra_delivery_price)

    def _sab_trip_history(self):
        """Independent service invoices never settle any cabinet or reduce a final delivery invoice."""
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        Move = self.env['account.move']
        bills = Move.sudo().search([('sab_trip_picking_id.sab_dispatch_order_id', '=', self.id),
                                    ('state', '!=', 'cancel')])
        if not bills:
            return Move, 0.0, False
        credits = Move.sudo().search([('reversed_entry_id', 'in', bills.ids), ('state', '!=', 'cancel')])
        if credits and Move.sudo().search_count([('reversed_entry_id', 'in', credits.ids), ('state', '!=', 'cancel')]):
            raise ValidationError(_('Mehrstufige Korrektur der Transportrechnung prüfen.'))
        docs = (bills | credits).with_env(self.env)
        docs.check_access('read')
        docs.sudo().invoice_line_ids.with_env(self.env).check_access('read')
        for move in docs:
            if (move.company_id != self.company_id or move.currency_id != self.currency_id
                    or move.partner_id != self.partner_invoice_id or move.invoice_line_ids.sale_line_ids
                    or move.move_type != ('out_invoice' if move in bills else 'out_refund')):
                raise ValidationError(_('Unklare Belegzuordnung einer Zusatzfahrt.'))
            if move in bills:
                move._sab_verify_trip_invoice()
        posted = docs.filtered(lambda m: m.state == 'posted')
        amount = sum((-1 if m.move_type == 'out_refund' else 1) * m.amount_untaxed for m in posted)
        return posted, self.currency_id.round(amount), bool(docs - posted)
