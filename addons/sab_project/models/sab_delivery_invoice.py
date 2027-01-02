"""Invoice the cabinets on one posted outbound document. Never infer delivery from an order."""
from contextvars import ContextVar
from fractions import Fraction

from psycopg2.errors import LockNotAvailable

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_cabinet_delivery import _cabinet_history_totals, _has_unlinked_customer_delivery
from .sab_offer_calculation_group import checked_freight_line
from .sab_production_dispatch import dispatch_quantity, dispatch_state, lock_dispatch_rows
from .sab_purchase_ntg_billing import _acquire_billing_gates
from .sab_purchase_ntg_final_draft import _remaining_contract_line, _validate_final_draft, _lock_final_history_rows
from .sab_purchase_ntg_overview import _review_overview_status
from .sab_purchase_ntg_approval import _customer_approval_snapshot
from .sab_purchase_ntg_invoice_draft import _approved_sale_rows, _delivery_ntg_balances

_BILLING_GROUPS = 'account.group_account_invoice,base.group_system'
_SOURCE = 'sab_invoice_cabinet_picking_id'
_GROUP = 'sab_invoice_delivery_ids'
_CREATING = ContextVar('sab_create_cabinet_invoice', default=None)
_POSTING = ContextVar('sab_post_cabinet_invoice', default=None)


def _exact_delivery_share(quantity, net, approved, shipped, quantity_rounding, currency_rounding):
    """Split frozen contract quantities, never round away an unpaid remainder."""
    try:
        q, n, qr, cr = (Fraction(str(v)) for v in (quantity, net, quantity_rounding, currency_rounding))
        if (type(approved) is not int or type(shipped) is not int or not 0 < shipped <= approved
                or q <= 0 or n < 0 or qr <= 0 or cr <= 0):
            raise ValueError
        per_q, per_n = q / approved, n / approved
        if (per_q / qr).denominator != 1 or (per_n / cr).denominator != 1:
            raise ValueError
        return float(per_q * shipped), float(per_n * shipped)
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValidationError(_('Teilrechnung: Vertragsmenge oder Nettobetrag nicht exakt je Verteilerstück teilbar.')) from exc


def _pending_ntg_outside_delivery(review, origin, entries, headers, delivered):
    """Only a fully mapped, never-approved open supplement can be outside this invoice."""
    if (not review.sab_purchase_ntg_review or review.sab_revision_of_id != origin
            or review.state != 'draft' or review.sab_offer_release_state != 'draft'
            or review.sab_purchase_ntg_approved_at or review.sab_purchase_ntg_no_bill_at
            or not origin.sab_project_id or review.sab_project_id != origin.sab_project_id
            or any(getattr(review, name) != getattr(origin, name) for name in (
                'company_id', 'currency_id', 'partner_id', 'partner_invoice_id',
                'partner_shipping_id', 'fiscal_position_id', 'payment_term_id'))):
        return False
    affected = {row.get('cabinet_origin_id') for row in entries}
    return bool(affected and affected <= set(headers.ids) and affected.isdisjoint(delivered.ids))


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

    sab_delivery_invoice_ids = fields.One2many('account.move', _SOURCE, readonly=True, copy=False,
        groups=_BILLING_GROUPS)
    sab_delivery_invoice_id = fields.Many2one('account.move', string='Rechnung zum Lieferschein',
        compute='_compute_sab_delivery_invoice_documents', compute_sudo=False, groups=_BILLING_GROUPS)
    sab_delivery_invoice_state = fields.Selection([
        ('none', 'Kein direkter Rechnungsbeleg'), ('draft', 'Entwurf'), ('posted', 'Gebucht'),
        ('reversal', 'Gebucht / Berichtigung vorhanden'), ('review', 'Belegzuordnung prüfen / nicht lesbar'),
    ], string='Direkter Rechnungsstand', compute='_compute_sab_delivery_invoice_documents',
        compute_sudo=False, groups=_BILLING_GROUPS)
    sab_delivery_final_invoice_id = fields.Many2one('account.move', string='Schlussrechnungsbeleg des Auftrags',
        compute='_compute_sab_delivery_invoice_documents', compute_sudo=False, groups=_BILLING_GROUPS)

    sab_group_invoice_ids = fields.Many2many(
        'account.move', 'sab_delivery_invoice_rel', 'picking_id', 'invoice_id',
        copy=False, readonly=True, groups=_BILLING_GROUPS)
    sab_billing_status = fields.Selection([
        ('waiting', 'Nicht ausgeliefert'), ('open', 'Offen'), ('draft', 'Rechnungsentwurf'),
        ('posted', 'Abgerechnet'), ('review', 'Prüfen'), ('excluded', 'Rücknahme / storniert'),
    ], string='Abrechnung', compute='_compute_sab_billing_status', groups=_BILLING_GROUPS,
        compute_sudo=False)
    sab_billing_document_id = fields.Many2one('account.move', string='Rechnung',
        compute='_compute_sab_billing_status', groups=_BILLING_GROUPS, compute_sudo=False)
    sab_billing_open = fields.Boolean(string='Noch nicht abgerechnet',
        compute='_compute_sab_billing_status', search='_search_sab_billing_open',
        groups=_BILLING_GROUPS, compute_sudo=False)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('default_sab_group_invoice_ids') or any(
                vals.get('sab_group_invoice_ids') for vals in vals_list):
            raise ValidationError(_('Rechnungen werden aus gebuchten Lieferscheinen erstellt.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'sab_group_invoice_ids' in vals:
            raise ValidationError(_('Die Zuordnung einer Sammelrechnung ist geschützt.'))
        return super().write(vals)

    @api.depends('state', 'return_id', 'sab_delivery_invoice_state', 'sab_delivery_invoice_id',
                 'sab_delivery_final_invoice_id',
                 'sab_dispatch_order_id.sab_purchase_ntg_final_move_ids.state',
                 'sab_dispatch_order_id.sab_purchase_ntg_final_move_ids.reversal_move_ids.state')
    @api.depends_context('uid', 'company')
    def _compute_sab_billing_status(self):
        for doc in self:
            move = doc.sab_delivery_invoice_id or doc.sab_delivery_final_invoice_id
            doc.sab_billing_document_id = move
            if doc.return_id or doc.state == 'cancel':
                status = 'excluded'
            elif doc.state != 'done':
                status = 'waiting'
            elif doc.sab_delivery_invoice_state in ('review', 'reversal'):
                status = 'review'
            elif move:
                status = ('review' if move.sudo().reversal_move_ids.filtered(lambda m: m.state != 'cancel')
                          else move.state if move.state in ('draft', 'posted') else 'review')
            elif doc.sudo().sab_dispatch_order_id.sab_purchase_ntg_final_move_ids.filtered(
                    lambda m: m.state != 'cancel'):
                status = 'review'
            else:
                status = 'open' if doc.sab_delivery_invoice_state == 'none' else 'review'
            doc.sab_billing_status = status
            doc.sab_billing_open = status == 'open'

    @api.model
    def _search_sab_billing_open(self, operator, value):
        """Use the same live accounting status as the badge, never a stored guess."""
        if operator not in ('in', 'not in') or tuple(value) != (True,):
            return NotImplemented
        if not (self.env.is_superuser() or self.env.user.has_group('account.group_account_invoice')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Die Lieferscheinabrechnung benötigt Rechnungsrechte.'))
        candidates = self.search([
            ('company_id', '=', self.env.company.id), ('state', '=', 'done'),
            ('return_id', '=', False), ('sab_dispatch_order_id', '!=', False),
        ])
        # Native record rules remain in force. Inaccessible or ambiguous invoice
        # evidence is already marked review by the existing status calculation.
        ids = candidates.filtered(lambda doc: doc.sab_billing_status == 'open').ids
        return [('id', operator, ids)]

    def _sab_active_invoice_links(self):
        docs = self.sudo()
        return (docs.sab_delivery_invoice_ids | docs.sab_group_invoice_ids).filtered(
            lambda move: move.state != 'cancel')

    def _sab_delivery_invoice_navigation_order(self):
        self.ensure_one()
        self.check_access('read')
        order = self.sab_dispatch_order_id
        if (self.state != 'done' or self.return_id or not order or order.company_id != self.env.company
                or self.company_id != order.company_id or order.sab_purchase_ntg_review
                or not order.sab_project_id or self.sab_dispatch_project_id != order.sab_project_id):
            raise ValidationError(_('Kein gebuchter SAB-P-Kundenlieferschein der aktiven Firma.'))
        order._sab_check_ntg_invoice_draft_user()
        return order

    def _sab_visible_delivery_invoice(self, order):
        """Resolve the complete explicit link, but disclose only normally readable documents."""
        empty = self.env['account.move'].browse()
        linked = self._sab_active_invoice_links()
        if not linked:
            return empty, 'none'
        if len(linked) != 1 or linked.company_id != order.company_id or linked.move_type != 'out_invoice':
            return empty, 'review'
        move = linked.with_env(self.env)
        try:
            move.check_access('read')
            reversals = move.sudo().reversal_move_ids.filtered(lambda entry: entry.state != 'cancel').with_env(self.env)
            reversals.check_access('read')
        except AccessError:
            return empty, 'review'
        if move.state not in ('draft', 'posted'):
            return empty, 'review'
        return move, 'reversal' if move.state == 'posted' and reversals else move.state

    @api.depends('state', 'return_id', 'company_id', 'sab_dispatch_order_id', 'sab_dispatch_project_id',
                 'sab_dispatch_order_id.company_id', 'sab_dispatch_order_id.sab_project_id',
                 'sab_dispatch_order_id.sab_purchase_ntg_review', 'sab_delivery_invoice_ids',
                 'sab_group_invoice_ids', 'sab_group_invoice_ids.state', 'sab_group_invoice_ids.reversal_move_ids.state',
                 'sab_delivery_invoice_ids.state', 'sab_delivery_invoice_ids.company_id',
                 'sab_delivery_invoice_ids.move_type', 'sab_delivery_invoice_ids.reversal_move_ids.state',
                 'sab_dispatch_order_id.sab_purchase_ntg_final_move_ids',
                 'sab_dispatch_order_id.sab_purchase_ntg_final_move_ids.state',
                 'sab_dispatch_order_id.sab_purchase_ntg_final_move_ids.sab_purchase_ntg_final_generation',
                 'sab_dispatch_order_id.sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.state')
    @api.depends_context('uid', 'company')
    def _compute_sab_delivery_invoice_documents(self):
        for picking in self:
            picking.sab_delivery_invoice_id = False
            picking.sab_delivery_invoice_state = False
            picking.sab_delivery_final_invoice_id = False
            if picking.state != 'done' or picking.return_id or not picking.sab_dispatch_order_id:
                continue
            try:
                order = picking._sab_delivery_invoice_navigation_order()
                move, status = picking._sab_visible_delivery_invoice(order)
                picking.sab_delivery_invoice_id = move
                picking.sab_delivery_invoice_state = status
                picking.sab_delivery_final_invoice_id = order.sab_purchase_ntg_final_document_id
            except (AccessError, ValidationError):
                picking.sab_delivery_invoice_state = 'review'

    def action_sab_open_existing_delivery_invoice(self):
        order = self._sab_delivery_invoice_navigation_order()
        move, _status = self._sab_visible_delivery_invoice(order)
        if not move:
            raise ValidationError(_('Kein eindeutig zugeordneter, lesbarer Rechnungsbeleg zum Lieferschein.'))
        return {'type': 'ir.actions.act_window', 'name': _('Rechnung zum Lieferschein'),
                'res_model': 'account.move', 'res_id': move.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}

    def action_sab_open_existing_delivery_final(self):
        order = self._sab_delivery_invoice_navigation_order()
        return order.action_sab_open_ntg_final_document()

    def _sab_split_delivery_line(self, line, existing, approved, shipped, done_by_picking):
        expected = _exact_delivery_share(line.product_uom_qty, line.price_subtotal, approved, shipped,
                                         line.product_uom_id.rounding, line.currency_id.rounding)
        seen, previous_units = set(), 0
        for entry in line.invoice_lines.filtered(lambda r: r.move_id.state != 'cancel' and r.move_id != existing):
            previous = entry.move_id
            sources = previous._sab_invoice_deliveries().filtered(lambda p: p.id in done_by_picking)
            units = sum(done_by_picking[p.id] or 0 for p in sources)
            if (previous.state != 'posted' or previous.move_type != 'out_invoice' or self in sources
                    or not units or seen.intersection(sources.ids) or entry.sale_line_ids != line
                    or previous.company_id != line.order_id.company_id or previous.currency_id != line.currency_id
                    or previous.reversal_move_ids.filtered(lambda m: m.state != 'cancel')
                    or entry.product_id != line.product_id or entry.product_uom_id != line.product_uom_id
                    or entry.tax_ids != line.tax_ids or entry.price_unit != line.price_unit
                    or entry.discount != line.discount or entry.is_downpayment):
                raise ValidationError(_('Teilrechnung: Frühere Rechnungsposition nicht eindeutig einem gebuchten Lieferschein zugeordnet.'))
            prior_qty, prior_net = _exact_delivery_share(
                line.product_uom_qty, line.price_subtotal, approved, units,
                line.product_uom_id.rounding, line.currency_id.rounding)
            if entry.quantity != prior_qty or line.currency_id.compare_amounts(entry.price_subtotal, prior_net):
                raise ValidationError(_('Teilrechnung: Frühere Rechnung weicht von der zugehörigen Liefermenge ab.'))
            seen.update(sources.ids)
            previous_units += units
        remaining_qty, remaining_net = _remaining_contract_line(line, self.env['account.move'], existing)
        if (previous_units + shipped > approved or expected[0] > remaining_qty
                or line.currency_id.compare_amounts(expected[1], remaining_net) > 0
                or (previous_units + shipped == approved and (expected[0] != remaining_qty
                    or line.currency_id.compare_amounts(expected[1], remaining_net)))):
            raise ValidationError(_('Teilrechnung: Offene Vertragsmenge oder Restbetrag stimmt nicht.'))
        return expected

    def _sab_delivery_freight_due(self, order, freight, *, lock=False, allow_deferred=False, whole_order=False):
        """Assign a single contractual freight charge to the last completed delivery."""
        self.ensure_one()
        from .sab_ntg_delivery import _order_delivery_problem
        problem = _order_delivery_problem(order, lock=lock)
        docs = self.env['stock.picking'].sudo().search([
            ('sab_dispatch_order_id', '=', order.id), ('state', '!=', 'cancel')])
        booked = docs.filtered(lambda doc: doc.state == 'done')
        if (self not in booked or docs.filtered('return_id')
                or docs.move_ids.filtered(lambda move: move.state != 'cancel' and move.origin_returned_move_id)
                or any(not doc._sab_booked_delivery_day() for doc in booked)):
            raise ValidationError(_('Fracht: Lieferhistorie oder Rücknahmen bitte kaufmännisch prüfen.'))
        if problem:
            return False
        last = booked.sorted(lambda doc: (doc.date_done, doc.id))[-1]
        linked = last._sab_active_invoice_links()
        if len(linked) > 1 or (not allow_deferred and any(freight not in move.invoice_line_ids.sale_line_ids for move in linked)):
            raise ValidationError(_('Fracht: Letzter Lieferschein hat bereits eine abweichende Rechnung. Bitte am Auftrag klären.'))
        return whole_order or self == last

    def _sab_delivery_freight_scope(self, order, freight, *, approved_ntg=False, final=False, lock=False):
        """Keep contractual freight on the last delivery or the checked NTG final invoice."""
        due = self._sab_delivery_freight_due(
            order, freight, lock=lock, allow_deferred=approved_ntg,
            whole_order=final)
        if final and not due:
            raise ValidationError(_('Fracht: Bitte die Schlussrechnung am letzten gebuchten Lieferschein öffnen.'))
        return due

    def _sab_delivery_supplements(self, origin, review, pairs, existing, reader_env):
        """Use only the documented delta. Revisions also contain the entire base order."""
        self.ensure_one()
        counts = {m.sab_dispatch_production_id.bom_id.cabinet_line_id.id:
                  (dispatch_quantity(m.sab_dispatch_production_id.bom_id.cabinet_line_id.quantity),
                   dispatch_quantity(m.quantity)) for m in self.sudo().move_ids}
        chosen = [(line, item) for line, item in pairs if item['cabinet_origin_id'] in counts]
        if not chosen:
            return {}
        if any(getattr(review, name) != getattr(origin, name) for name in (
                'partner_invoice_id', 'partner_shipping_id', 'fiscal_position_id', 'payment_term_id')):
            raise ValidationError(_('Nachtragskonditionen stimmen nicht mit dem Auftrag überein.'))
        balances = _delivery_ntg_balances(origin, review, pairs, reader_env, existing=existing,
                                          cabinet_ids=set(counts))
        result = {}
        for line, item in chosen:
            qty, net = balances[line.id]
            if not qty:
                continue
            approved, shipped = counts[item['cabinet_origin_id']]
            if approved != shipped:
                dq, dn = _exact_delivery_share(item['quantity'], item['net'], approved, shipped,
                                              line.product_uom_id.rounding, origin.currency_id.rounding)
                if dq > qty or origin.currency_id.compare_amounts(dn, net) > 0:
                    raise ValidationError(_('Die Nachtragsmenge ist nicht mehr vollständig verfügbar.'))
                qty, net = dq, dn
            result[line.id] = (line, qty, net)
        return result

    def _sab_delivered_contract_lines(self, order, existing, *, checked=False, reader_env=None):
        """Invoice exact delivered shares; returns and ambiguous prior bills still require review."""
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
        split_by_header = {}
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
                    or job.sab_dispatch_approved_quantity != qty or unclear):
                raise ValidationError(_('Geteilte Stückzahlen, Rücknahmen oder unklare Lieferungen bitte am Auftrag prüfen.'))
            active = history.filtered(lambda m: m.state != 'cancel')
            current = self.move_ids.filtered(lambda m: m.sab_dispatch_production_id == job).ensure_one()
            shipped = dispatch_quantity(current.quantity)
            if not shipped or shipped > delivered or shipped > qty:
                raise ValidationError(_('Keine eindeutige gebuchte Liefermenge.'))
            if shipped == qty:
                if reserved or remaining or delivered != qty or active.picking_id != self:
                    raise ValidationError(_('Geteilte Stückzahlen, Rücknahmen oder unklare Lieferungen bitte am Auftrag prüfen.'))
            else:
                if (active.origin_returned_move_id or active.picking_id.return_id
                        or len(active.picking_id) != len(active) or len(active.product_id) != 1
                        or any(bool(p.sab_direct_dispatch) != bool(self.sab_direct_dispatch)
                               for p in active.picking_id)):
                    raise ValidationError(_('Geteilte Stückzahlen, Rücknahmen oder unklare Lieferungen bitte am Auftrag prüfen.'))
                done = {m.picking_id.id: dispatch_quantity(m.quantity)
                        for m in active if m.state == 'done'}
                split_by_header[header.id] = (qty, shipped, done)
        headers = jobs.bom_id.cabinet_line_id
        has_approved_ntg = False
        expected, seen = {}, set()
        for review in order.sab_purchase_ntg_review_ids:
            status = _review_overview_status(review, order)
            if status in ('cancelled', 'no_bill'):
                continue
            if status != 'documented':
                pending = []
                if status == 'open':
                    try:
                        pending = _customer_approval_snapshot(review, order)['lines']
                    except ValidationError:
                        pass
                order_headers = order.sab_calculation_line_ids.filtered(lambda line: line.line_type == 'cabinet')
                if not _pending_ntg_outside_delivery(review, order, pending, order_headers, headers):
                    raise ValidationError(_('Offene Nachträge zuerst kaufmännisch klären.'))
                # An open supplement outside this delivery is not an approved
                # contractual change. Keep the original freight rule; the
                # pending supplement and final-invoice guards remain in force.
                continue
            has_approved_ntg = True
            pairs = _approved_sale_rows(review)
            for _line, item in pairs:
                if not item.get('cabinet_origin_id') or item['material_id'] in seen:
                    raise ValidationError(_('Nachtrag nicht eindeutig zugeordnet.'))
                seen.add(item['material_id'])
                if item['cabinet_origin_id'] in headers.ids and not checked:
                    raise ValidationError(_('Nachträge bitte im Rechnungsvorschlag zum Lieferschein prüfen.'))
            expected.update(self._sab_delivery_supplements(order, review, pairs, existing, reader_env))
        if order.order_line.filtered('is_downpayment'):
            raise ValidationError(_('Aufträge mit Abschlägen bitte über die Abrechnung im Auftrag prüfen.'))
        freight = checked_freight_line(order)
        if freight:
            if self._sab_delivery_freight_scope(
                    order, freight, approved_ntg=has_approved_ntg, lock=True):
                if freight.invoice_lines.filtered(lambda row: row.move_id.state != 'cancel' and row.move_id != existing):
                    raise ValidationError(_('Fracht ist bereits einer Rechnung zugeordnet.'))
                qty, net = _remaining_contract_line(freight, self.env['account.move'], existing)
                if qty != 1 or order.currency_id.compare_amounts(net, freight.price_subtotal):
                    raise ValidationError(_('Fracht: Offene Vertragsmenge oder Nettobetrag stimmt nicht.'))
                expected[freight.id] = (freight, qty, net)
        selected = self.env['sale.order.line']
        for line in order.order_line.filtered(lambda row: not row.display_type) - freight:
            source = line.sab_calculation_source_line_id
            if not line.sab_generated_from_calculation or not source or source.order_id != order or not source.parent_cabinet_id:
                raise ValidationError(_('Auftragsposition ohne eindeutigen Verteiler. Bitte am Auftrag abrechnen.'))
            if source.parent_cabinet_id not in headers:
                continue
            if not line.product_id or not line.product_uom_id or line.product_id.type == 'combo':
                raise ValidationError(_('Eine Position hat bereits einen Rechnungsbezug oder ist nicht eindeutig fakturierbar.'))
            split = split_by_header.get(source.parent_cabinet_id.id)
            if split:
                qty, net = self._sab_split_delivery_line(line, existing, *split)
            else:
                if line.invoice_lines.filtered(lambda r: r.move_id.state != 'cancel' and r.move_id != existing):
                    raise ValidationError(_('Eine Position hat bereits einen Rechnungsbezug oder ist nicht eindeutig fakturierbar.'))
                qty, net = _remaining_contract_line(line, self.env['account.move'], existing)
                if qty <= 0 or qty != line.product_uom_qty:
                    raise ValidationError(_('Keine eindeutige offene Vertragsmenge für diesen Verteiler.'))
            expected[line.id] = (line, qty, net)
            selected |= line
        if selected.sab_calculation_source_line_id.parent_cabinet_id != headers:
            raise ValidationError(_('Mindestens ein gelieferter Verteiler hat keine zugeordnete Vertragsposition.'))
        return expected

    def _sab_prepare_delivery_invoice(self, *, posting=None, checked=False):
        """One invoice per selected set and order. The billing fence serialises overlapping sets."""
        if not self or len(self) != len(set(self.ids)):
            raise ValidationError(_('Bitte eindeutige Lieferscheine wählen.'))
        self.check_access('read')
        self = self.sorted('id')
        anchor = self[0]
        order = self.sab_dispatch_order_id
        if len(order) != 1 or order.company_id != self.env.company:
            raise ValidationError(_('Bitte nur Lieferscheine eines Kundenauftrags abrechnen.'))
        order._sab_check_ntg_invoice_draft_user()
        self.env.flush_all()
        reviews = order.sudo().sab_purchase_ntg_review_ids
        (order | reviews.with_env(self.env))._sab_lock_bom_order()
        _acquire_billing_gates(self.env.cr, order.ids)
        self.env.invalidate_all(flush=False)
        Move = self.env['account.move']
        linked = self._sab_active_invoice_links()
        if (len(linked) > 1 or (linked and linked._sab_invoice_deliveries() != self)
                or (posting is not None and posting != linked)):
            raise ValidationError(_('Mindestens ein Lieferschein ist bereits einer anderen Rechnung zugeordnet.'))
        _lock_final_history_rows(self.env, linked | (order.sudo() | reviews).order_line.invoice_lines.move_id)
        if linked:
            Move.browse(linked.id).check_access('read')
            if linked.state == 'posted' and posting is None:
                return Move.browse(linked.id)
        if order.sudo().sab_purchase_ntg_final_move_ids.filtered(lambda m: m.state != 'cancel'):
            raise ValidationError(_('Es gibt bereits eine Schlussrechnung oder einen Schlussrechnungsentwurf.'))
        expected, sources, dates = {}, {}, {}
        for doc in self:
            dates[doc.id] = doc._sab_booked_delivery_day()
            if not dates[doc.id]:
                raise ValidationError(_('Kein eindeutig gebuchtes Lieferdatum vorhanden.'))
            parts = doc.sudo()._sab_delivered_contract_lines(
                order.sudo(), linked, checked=checked, reader_env=self.env)
            for key, (line, qty, net) in parts.items():
                sources.setdefault(key, []).append(doc)
                if key in expected:
                    _previous_line, prior_qty, prior_net = expected[key]
                    qty, net = prior_qty + qty, order.currency_id.round(prior_net + net)
                expected[key] = (line, qty, net)
        delivery_day = max(dates.values())
        rows = self.env['sale.order.line'].browse(list(expected))
        rows.check_access('read')
        # Keep the native journal/EDI rows linked separately, in the same order as
        # the customer offer. Put increases immediately after their base position.
        def offer_sequence(line):
            source = line.sab_calculation_source_line_id
            base = source.sab_purchase_ntg_origin_line_id or source
            cabinet = base.parent_cabinet_id
            cabinet = cabinet.sab_purchase_ntg_origin_line_id or cabinet
            return (bool(line.sab_generated_freight), cabinet.sequence or 0, cabinet.id or 0,
                    base.sequence or 0, base.id or 0, bool(source.sab_increase_material_id), line.id)

        prepared = {}
        for n, line in enumerate(rows.sorted(offer_sequence), 1):
            qty, net = expected[line.id][1:]
            kwargs = {}
            if line.order_id.sab_purchase_ntg_review:
                pairs = _approved_sale_rows(line.order_id.sudo())
                entry = next(item for source, item in pairs if source == line)
                if len(sources[line.id]) > 1:
                    limit = _delivery_ntg_balances(order.sudo(), line.order_id.sudo(), pairs, self.env,
                        existing=linked, cabinet_ids={entry['cabinet_origin_id']})[line.id]
                    if qty > limit[0] + 1e-8 or order.currency_id.compare_amounts(net, limit[1]) > 0:
                        raise ValidationError(_('Der Nachtrag übersteigt die noch offene Menge oder den Restbetrag.'))
                kwargs['name'] = '%s – %s' % (entry['lv_position'], entry['description'])
            vals = line._prepare_invoice_line(quantity=qty, sequence=n, **kwargs)
            if len(self) > 1:
                references = ', '.join('%s (%s)' % (doc.name, dates[doc.id].strftime('%d.%m.%Y'))
                                       for doc in sources[line.id])
                vals['name'] = '%s · %s' % (references, vals['name'])
            prepared[line.id] = vals
        charge = self._sab_delivery_charge(order, existing=linked)
        if not linked:
            if charge:
                prepared['delivery'] = self._sab_charge_line(charge, len(prepared) + 1)
            values = order._prepare_invoice()
            values.update({
                _SOURCE: anchor.id, _GROUP: [Command.set(self.ids)] if len(self) > 1 else [],
                'transaction_ids': [Command.clear()], 'state': 'draft', 'auto_post': 'no',
                'invoice_origin': '%s / %s' % (order.name, ', '.join(self.mapped('name'))),
                'delivery_date': delivery_day,
                'invoice_line_ids': [Command.create(dict(vals)) for vals in prepared.values()],
            })
            token = _CREATING.set((self.env.cr, self.env.uid, anchor.id, tuple(self.ids)))
            try:
                linked = Move.with_context({}, allowed_company_ids=order.company_id.ids,
                                           default_move_type='out_invoice').create(values)
            finally:
                _CREATING.reset(token)
        if (linked.state != 'draft' or linked.move_type != 'out_invoice' or linked._sab_invoice_deliveries() != self
                or linked.company_id != order.company_id or linked.currency_id != order.currency_id
                or linked.partner_id != order.partner_invoice_id or linked.partner_shipping_id != order.partner_shipping_id
                or linked.fiscal_position_id != order.fiscal_position_id or linked.invoice_payment_term_id != order.payment_term_id
                or linked.auto_post != 'no' or linked.transaction_ids):
            raise ValidationError(_('Rechnungsentwurf und Lieferauftrag stimmen nicht überein.'))
        if linked.delivery_date != delivery_day:
            raise ValidationError(_('Das Lieferdatum der Rechnung weicht vom gebuchten Lieferschein ab.'))
        _validate_final_draft(linked.sudo(), expected, charge=charge)
        for row in linked.sudo().invoice_line_ids.filtered(lambda line: line.display_type == 'product'):
            if row.sab_delivery_charge:
                continue
            if row.sale_line_ids.sab_generated_freight:
                if row.name != prepared[row.sale_line_ids.id]['name']:
                    raise ValidationError(_('Frachttext weicht vom Auftrag ab.'))
                continue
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


def _prepare_eur_test_basis(document, base):
    """Use the printed line net for global VAT in the dedicated EUR sandbox.

    Scale only the temporary tax input. Preserve the actual agreed unit price
    separately so that electronic invoices match the offer and the line net.
    """
    if (not document.env['sab.batch.import']._sab_is_test_database()
            or document.company_id.name != 'SAB-P Test EUR' or document.currency_id.name != 'EUR'
            or document.company_id.currency_id != document.currency_id
            or document.company_id.tax_calculation_rounding_method != 'round_globally'
            or base.get('special_type') or base.get('manual_total_excluded_currency') is not None
            or base.get('manual_tax_amounts') or base['discount'] or base['quantity'] <= 0):
        return
    tax = base['tax_ids']
    if (len(tax) == 1 and tax.amount_type == 'percent' and not tax.price_include
            and tax.amount == 19 and tax.type_tax_use == 'sale' and base['price_unit'] > 0):
        raw = base['quantity'] * base['price_unit']
        net = document.currency_id.round(raw)
        if abs(net - raw) > 1e-8:
            base['_sab_contract_unit'] = base['price_unit']
            base['price_unit'] = net / base['quantity']


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _prepare_base_line_for_taxes_computation(self, **kwargs):
        base = super()._prepare_base_line_for_taxes_computation(**kwargs)
        if self.sab_generated_from_calculation:
            _prepare_eur_test_basis(self.order_id, base)
        return base


class CabinetInvoiceMove(models.Model):
    _inherit = 'account.move'

    sab_invoice_cabinet_picking_id = fields.Many2one('stock.picking', string='SAB-P Kundenlieferschein',
        readonly=True, copy=False, ondelete='restrict', check_company=True)
    sab_invoice_delivery_ids = fields.Many2many(
        'stock.picking', 'sab_delivery_invoice_rel', 'invoice_id', 'picking_id',
        string='Lieferscheine der Sammelrechnung', readonly=True, copy=False, check_company=True)

    def _prepare_product_base_line_for_taxes_computation(self, product_line):
        base = super()._prepare_product_base_line_for_taxes_computation(product_line)
        if self.move_type == 'out_invoice' and not self.invoice_cash_rounding_id:
            _prepare_eur_test_basis(self, base)
        return base

    def _sab_invoice_deliveries(self):
        self.ensure_one()
        return (self.sab_invoice_cabinet_picking_id | self.sab_invoice_delivery_ids).sorted('id')

    _active_cabinet_invoice = models.UniqueIndex(
        "(sab_invoice_cabinet_picking_id) WHERE sab_invoice_cabinet_picking_id IS NOT NULL AND state != 'cancel'")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            picking = vals.get(_SOURCE, self.env.context.get('default_' + _SOURCE))
            token = _CREATING.get()
            if (picking or vals.get(_GROUP) or self.env.context.get('default_' + _GROUP)) and (
                    not token or token[:3] != (self.env.cr, self.env.uid, picking)):
                raise ValidationError(_('Nur der gebuchte SAB-P-Lieferschein kann diese Zuordnung erstellen.'))
        records = super().create(vals_list)
        for invoice in records.sudo().filtered(lambda m: m[_SOURCE] or m[_GROUP]):
            if _CREATING.get() != (self.env.cr, self.env.uid, invoice.sab_invoice_cabinet_picking_id.id,
                                   tuple(invoice._sab_invoice_deliveries().ids)):
                raise ValidationError(_('Ungültige Vorgabe des Lieferscheins.'))
        return records

    def write(self, vals):
        if _GROUP in vals:
            raise ValidationError(_('Die Lieferscheine einer Sammelrechnung sind unveränderlich.'))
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
            self._sab_invoice_deliveries()._sab_prepare_delivery_invoice(posting=self, checked=True)
            token = _POSTING.set((self.env.cr, self.env.uid, self.id))
            try:
                return super()._post(soft=False)
            finally:
                _POSTING.reset(token)
