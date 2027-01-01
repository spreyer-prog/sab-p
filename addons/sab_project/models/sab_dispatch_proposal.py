"""Reconcile the dispatched quotation with the contract. Never invoice a quotation copy."""
import os
from math import isfinite
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_invoice_offer import proposal_preview
from .sab_offer_amount_check import _money
from .sab_delivery_invoice import _exact_delivery_share, _pending_ntg_outside_delivery
from .sab_offer_calculation_group import checked_freight_line
from .sab_production_dispatch import dispatch_quantity
from .sab_ntg_delivery import _order_delivery_problem
from .sab_ntg_offer_mail import _digest
from .sab_purchase_ntg_approval import _customer_approval_snapshot
from .sab_purchase_ntg_billing import _acquire_billing_gates
from .sab_purchase_ntg_invoice_draft import _approved_sale_rows
from .sab_purchase_ntg_overview import _review_overview_status
from .sab_purchase_ntg_final_draft import _ntg_history_net

_PROOF = 'sab_dispatch_proposal_proof'


def _direct_proposal_share(original, approved, shipped, offer_net, currency):
    """Use exactly the same frozen line shares as the delivery invoice."""
    if not 0 < shipped <= approved:
        raise ValidationError(_('Ungültige Lieferstückzahl im Rechnungsvorschlag.'))
    shares = [_exact_delivery_share(line.product_uom_qty, line.price_subtotal, approved, shipped,
                                    line.product_uom_id.rounding, currency.rounding)[1]
              for line in original]
    return currency.round(sum(shares)), currency.round(offer_net * shipped / approved)


def _final_net_comparison(contract, posted, currency):
    """Signed comparison of verified net invoices, not the receivable balance."""
    if not all(isfinite(value) for value in (contract, posted, contract - posted)):
        raise ValueError('Invalid net comparison')
    return currency.round(posted), currency.round(contract - posted)


def _dispatch_audit_text(proof):
    """Display the saved review, never reconstruct a historical comparison."""
    if not isinstance(proof, dict) or not proof.get('scope'):
        return False
    currency = proof.get('currency') or ''

    def amount(key):
        value = proof.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            return _('Nicht nachgewiesen')
        return ('%s %s' % (value, currency)).strip()

    reviewer = proof.get('reviewer_name') or _('Benutzer-ID %s') % (proof.get('uid') or '—')
    lines = [
        _('Geprüfter Rechnungsvorschlag – gespeicherter Stand, keine erneute Prüfung.'),
        _('Geprüft von: %s') % reviewer,
        _('Prüfzeitpunkt (UTC): %s') % (proof.get('date') or '—'),
        _('Angebotsstand netto: %s') % amount('proposed'),
        _('Beauftragter Umfang netto: %s') % amount('contract'),
        _('Rechnungsentwurf netto bei Prüfung: %s') % amount('net'),
    ]
    if not currency:
        lines.append(_('Währung im älteren Prüfnachweis nicht gespeichert.'))
    if proof.get('final') is True and proof.get('history_known') is True:
        lines.extend([
            _('Bereits gebucht netto bei Prüfung: %s') % amount('history_posted'),
            _('Rechnerischer Vertragsrest bei Prüfung: %s') % amount('history_delta'),
        ])
    if proof.get('reason'):
        lines.append(_('Prüfbegründung: %s') % proof['reason'])
    if proof.get('review_summary'):
        lines.extend(['', _('Gespeicherter Angebots-/Auftragsvergleich:'), proof['review_summary']])
    else:
        lines.append(_('Der vollständige Vergleichstext wurde in diesem älteren Prüfnachweis nicht gespeichert.'))
    return '\n'.join(lines)


def _sent_revision(review):
    """Only evidence for this exact PDF scope, never an outgoing or test message."""
    log = review.sab_ntg_external_log or []
    mails = review.sab_ntg_dispatch_mail_ids
    if not log and not mails:
        return False
    scopes = review._sab_ntg_offer_scopes()
    for entry in reversed(log):
        if entry['scope'] in scopes and entry.get('reference') and entry.get('date'):
            return entry['date'], 'extern', entry['scope']
    for mail in mails.sorted('id', reverse=True):
        if (mail.state == 'sent' and mail.date and not mail.sab_ntg_test and mail.sab_ntg_scope in scopes
                and mail.sab_ntg_envelope == mail._sab_ntg_envelope_digest()):
            return fields.Date.to_string(mail.date), 'Odoo', mail.sab_ntg_scope
    return False


def _original_message(order):
    """Ordinary Odoo quotations have no SAB-P scope hash. Look for actual customer PDF mail."""
    if os.environ.get('ODOO_STAGE') != 'production' or not order.sab_offer_released_at:
        return False
    sent = order.env['mail.notification'].search([
        ('notification_type', '=', 'email'), ('notification_status', '=', 'sent'),
        ('res_partner_id', '=', order.partner_id.id), ('mail_message_id.model', '=', 'sale.order'),
        ('mail_message_id.res_id', '=', order.id), ('mail_message_id.date', '>=', order.sab_offer_released_at)])
    for message in sent.mail_message_id.sorted('date', reverse=True):
        if any(a.mimetype == 'application/pdf' and order.name in (a.name or '')
               for a in message.attachment_ids):
            return fields.Date.to_string(message.date), message.id
    return False


class SaleOrderDispatchProposal(models.Model):
    _inherit = 'sale.order'

    sab_dispatch_proposal_picking_ids = fields.One2many(
        'stock.picking', 'sab_dispatch_order_id', readonly=True, copy=False,
        groups='account.group_account_invoice,base.group_system')


class DispatchProposalPicking(models.Model):
    _inherit = 'stock.picking'

    sab_dispatch_proposal_required = fields.Boolean(
        compute='_compute_sab_dispatch_proposal_required', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')

    def _sab_dispatch_has_direct_delivery(self, order):
        return bool(order and self.sudo().search_count([
            ('sab_dispatch_order_id', '=', order.id), ('company_id', '=', order.company_id.id),
            ('sab_direct_dispatch', '=', True), ('state', '=', 'done'),
            ('return_id', '=', False)], limit=1))

    def _sab_dispatch_uses_proposal(self):
        self.ensure_one()
        return bool(self.sab_direct_dispatch or self._sab_dispatch_has_direct_delivery(self.sab_dispatch_order_id))

    @api.depends('sab_direct_dispatch', 'state', 'return_id', 'company_id', 'sab_dispatch_order_id',
                 'sab_dispatch_order_id.sab_dispatch_proposal_picking_ids.state',
                 'sab_dispatch_order_id.sab_dispatch_proposal_picking_ids.sab_direct_dispatch',
                 'sab_dispatch_order_id.sab_dispatch_proposal_picking_ids.return_id')
    @api.depends_context('uid', 'company')
    def _compute_sab_dispatch_proposal_required(self):
        for picking in self:
            order = picking.sab_dispatch_order_id
            picking.sab_dispatch_proposal_required = bool(
                picking.state == 'done' and not picking.return_id and order
                and picking.company_id == self.env.company == order.company_id
                and order.has_access('read')
                and picking._sab_dispatch_uses_proposal())

    def action_sab_dispatch_proposal(self):
        self.ensure_one()
        self._sab_delivery_invoice_navigation_order()
        linked = self._sab_active_invoice_links()
        docs = self
        if linked:
            if len(linked) != 1 or linked.state != 'draft':
                raise ValidationError(_('Dieser Lieferschein wurde bereits abgerechnet. Bitte die Rechnung öffnen.'))
            linked.with_env(self.env).check_access('read')
            docs = linked._sab_invoice_deliveries().with_env(self.env)
        return self.env['sab.dispatch.proposal']._open(docs)

    def action_sab_bill_delivery(self):
        """One click for an unambiguous shipment. Always leave posting to accounting."""
        self.ensure_one()
        action = self.action_sab_dispatch_proposal()
        proposal = self.env['sab.dispatch.proposal'].browse(action['res_id'])
        if (proposal.blocked or proposal.requires_confirmation or not proposal.sab_offer_invoice_preview
                or self._sab_active_invoice_links()):
            return action
        return proposal.action_prepare()

    def action_sab_invoice_selection(self):
        if not self or len(self) != len(set(self.ids)):
            raise ValidationError(_('Bitte offene Lieferscheine genau einmal auswählen.'))
        self.check_access('read')
        for doc in self:
            doc._sab_delivery_invoice_navigation_order()
            if doc.sab_billing_status != 'open':
                raise ValidationError(_('%s ist nicht offen. Bitte nur offene Lieferscheine auswählen.') % doc.name)
        if len(self) == 1:
            return self.action_sab_bill_delivery()
        return self.env['sab.dispatch.proposal']._open(self)

    def action_sab_final_proposal(self):
        self.ensure_one()
        return self.env['sab.dispatch.proposal']._open(self, final=True)

    def _sab_selection_values(self, *, lock=False, final=False, preview=None):
        if not self or len(self) != len(set(self.ids)) or (final and len(self) != 1):
            raise ValidationError(_('Ungültige Lieferscheinauswahl.'))
        self.check_access('read')
        self = self.sorted('id')
        for doc in self:
            doc._sab_delivery_invoice_navigation_order()
        orders = self.sab_dispatch_order_id.sorted('id')
        if len(orders.sab_project_id) != 1 or len(orders.currency_id) != 1:
            raise ValidationError(_('Bitte Lieferscheine des gleichen Projekts in einer Währung auswählen.'))
        if len(self) == 1:
            return self._sab_dispatch_proposal_values(lock=lock, final=final, preview=preview)
        values = []
        for order in orders:
            docs = self.filtered(lambda doc: doc.sab_dispatch_order_id == order)
            for i, doc in enumerate(docs):
                row = doc._sab_dispatch_proposal_values(lock=lock and i == 0, preview=preview)
                row['summary'] = '%s · %s\n%s' % (doc.name, order.name, row['summary'])
                if row['review_warnings']:
                    row['review_warnings'] = '%s · %s' % (doc.name, row['review_warnings'])
                if row['blocked']:
                    row['blocked'] = '%s · %s' % (doc.name, row['blocked'])
                values.append(row)
        currency = orders.currency_id
        return dict(picking_id=self[0].id, currency_id=currency.id, final=False,
                    history_known=False, history_posted=0.0, history_delta=0.0,
                    proposal_net=currency.round(sum(v['proposal_net'] for v in values)),
                    contract_net=currency.round(sum(v['contract_net'] for v in values)),
                    summary='\n\n'.join(v['summary'] for v in values),
                    blocked='\n'.join(v['blocked'] for v in values if v['blocked']) or False,
                    review_warnings='\n'.join(v['review_warnings'] for v in values if v['review_warnings']) or False,
                    requires_confirmation=any(v['requires_confirmation'] for v in values),
                    scope=_digest('selection', [(v['picking_id'], v['scope']) for v in values]))

    def _sab_dispatch_proposal_values(self, *, lock=False, final=False, preview=None):
        self.ensure_one()
        self.check_access('read')
        order = self.sab_dispatch_order_id
        order._sab_check_ntg_invoice_draft_user()
        if (self.state != 'done' or self.return_id
                or self.company_id != self.env.company or not order or order.company_id != self.company_id
                or order.sab_purchase_ntg_review or order.state != 'sale'
                or order.sab_offer_release_state != 'released' or self.sab_cabinet_report_review_reason()):
            raise ValidationError(_('Bitte einen gebuchten SAB-P-Lieferschein des freigegebenen Kundenauftrags öffnen.'))
        if lock:
            self.env.flush_all()
            (order | order.sudo().sab_purchase_ntg_review_ids.with_env(self.env))._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, order.ids)
            self.env.invalidate_all(flush=False)
        # Read only sales evidence, never expose BOM costs or individual mail recipients.
        reviews = order.sudo().sab_purchase_ntg_review_ids.sorted('id')
        reviews.with_env(self.env).check_access('read')
        origin = order.sudo()
        currency = order.currency_id
        def money(amount):
            return _money(amount, currency)

        existing = self._sab_active_invoice_links()
        if not final and (len(existing) > 1 or (existing and existing.state != 'draft')
                          or origin.sab_purchase_ntg_final_move_ids.filtered(lambda m: m.state != 'cancel')):
            raise ValidationError(_('Dieser Lieferschein ist bereits abgerechnet oder Teil einer Schlussrechnung.'))
        delivered = self.sudo().move_ids.sab_dispatch_production_id.bom_id.cabinet_line_id
        headers = origin.sab_calculation_line_ids.filtered(lambda line: line.line_type == 'cabinet')
        if not delivered or delivered - headers or len(delivered) != len(self.move_ids):
            raise ValidationError(_('Die gelieferten Verteiler sind nicht eindeutig dem Hauptauftrag zugeordnet.'))
        notes, warnings, blockers, evidence = [], [], [], []
        additions = defaultdict(float)
        seen = set()
        latest = False
        by_cabinet = {}
        pending_elsewhere = False
        for review in reviews:
            status = _review_overview_status(review, origin)
            evidence.append((review.id, status, review.sab_purchase_ntg_approved_at,
                             review.sab_purchase_ntg_approved_snapshot))
            if status in ('cancelled', 'no_bill'):
                continue
            sent = _sent_revision(review)
            evidence.append((sent, review.sab_ntg_offer_mail_status, review.sab_ntg_offer_test))
            if sent:
                # A revised PDF contains the entire base order. Never sum successive PDFs.
                if latest and sent[0] == latest[0][0]:
                    warnings.append(_('Mehrere Versandstände am selben Tag. Reihenfolge prüfen.'))
                if not latest or sent[0] >= latest[0][0]:
                    latest = sent, review
                changes = review.sab_calculation_line_ids.filtered(
                    lambda line: line.sab_purchase_ntg_material_line_id or line.sab_increase_material_id)
                for cabinet in changes.parent_cabinet_id.sab_purchase_ntg_origin_line_id:
                    if cabinet.id not in by_cabinet or sent[0] >= by_cabinet[cabinet.id][0]:
                        by_cabinet[cabinet.id] = sent[0], review
            if status == 'documented':
                pairs = _approved_sale_rows(review)
                parts = {} if final else self.sudo()._sab_delivery_supplements(
                    origin, review, pairs, existing, self.env)
                selected = False
                for line, row in pairs:
                    if row['material_id'] in seen or row['cabinet_origin_id'] not in headers.ids:
                        raise ValidationError(_('Doppelte oder nicht zugeordnete Nachtragsposition.'))
                    seen.add(row['material_id'])
                    if not final and line.id not in parts:
                        continue
                    selected = True
                    amount = row['net'] if final else parts[line.id][2]
                    if preview is not None and not final:
                        preview.append((self.id, line.id, parts[line.id][1], amount))
                    additions[row['cabinet_origin_id']] += amount
                    cabinet = headers.browse(row['cabinet_origin_id'])
                    notes.append(_('%(uv)s · %(ref)s · %(pos)s · %(net)s', uv=cabinet.description,
                                   ref=review.name, pos=row['lv_position'], net=money(amount)))
                if selected and not sent:
                    warnings.append(_('%s ist beauftragt, der Kundenversand ist nicht belegt.') % review.name)
                continue
            state = dict(review._fields['sab_ntg_offer_mail_status']._description_selection(self.env))
            label = state.get(review.sab_ntg_offer_mail_status, '')
            if review.sab_ntg_offer_test:
                label = _('Testversand · %s') % label
            pending = []
            try:
                pending = _customer_approval_snapshot(review, origin)['lines']
            except ValidationError:
                notes.append(_('%s · Kalkulation oder Zuordnung unvollständig.') % review.name)
            else:
                for row in pending:
                    cabinet = headers.filtered(lambda line: line.id == row['cabinet_origin_id'])
                    if not cabinet:
                        raise ValidationError(_('Der Nachtrag gehört nicht zu diesem Auftrag.'))
                    notes.append(_('%(uv)s · %(pos)s · offen %(net)s vor Nachlass, nicht beauftragt.',
                                   uv=cabinet.description, pos=row['lv_position'], net=money(row['net'])))
                evidence.append(pending)
            if status == 'open' and _pending_ntg_outside_delivery(review, origin, pending, headers, delivered):
                pending_elsewhere = True
                warnings.append(_('%s · Offener Nachtrag ausschließlich anderer Verteiler. '
                                  'Nur den beauftragten Lieferumfang abrechnen; Schlussrechnung bleibt gesperrt.') % review.name)
                evidence.append(('pending-outside', review.id))
            else:
                blockers.append(_('%(ref)s · %(status)s · Nachtrag kaufmännisch klären.',
                                  ref=review.name, status=label))

        if final:
            problem = _order_delivery_problem(order, lock=lock)
            if problem:
                blockers.append(problem)
            if pending_elsewhere:
                blockers.append(_('Offene Nachträge vor der Schlussrechnung kaufmännisch klären.'))
            if (origin | reviews).invoice_ids.filtered(
                    lambda m: m.state == 'draft' and m.sab_purchase_ntg_final_origin_id != origin):
                blockers.append(_('Bitte offene Rechnungsentwürfe zuerst buchen oder stornieren.'))
        scope = headers if final else delivered
        delivered_counts = {}
        for move in self.sudo().move_ids:
            job = move.sab_dispatch_production_id
            header = job.bom_id.cabinet_line_id
            approved = dispatch_quantity(header.quantity)
            shipped = dispatch_quantity(move.quantity)
            if (not approved or not shipped or shipped > approved
                    or job.sab_dispatch_approved_quantity != approved):
                raise ValidationError(_('Lieferstückzahl und freigegebener Verteiler stimmen nicht überein.'))
            delivered_counts[header.id] = (approved, shipped)
        source = origin
        if latest:
            (day, channel, _scope), source = latest
            notes.insert(0, _('Letzter belegter Angebotsstand: %(ref)s · %(date)s · %(channel)s',
                              ref=source.name, date=day, channel=channel))
        else:
            message = _original_message(origin)
            evidence.append(message)
            if message:
                notes.insert(0, _('Kundenmail mit PDF zum Hauptauftrag %s vom %s.') % (order.name, message[0]))
                warnings.append(_('PDF-Inhalt ohne eindeutige Versionsbindung. Bitte den Versandbeleg prüfen.'))
            else:
                warnings.append(_('Kein eindeutiger Kundenversand belegt. Vergleichsbasis ist der freigegebene Hauptauftrag %s.') % order.name)

        rows = origin.order_line.filtered(lambda line: not line.display_type and not line.is_downpayment)
        try:
            freight = checked_freight_line(origin)
        except ValidationError as exc:
            freight = self.env['sale.order.line']
            blockers.append(str(exc))
        if any(not line.sab_generated_from_calculation or line.sab_calculation_source_line_id.parent_cabinet_id not in headers
               for line in rows - freight):
            blockers.append(_('Vertragspositionen ohne eindeutigen Verteiler bitte am Hauptauftrag prüfen.'))
        if currency.compare_amounts(sum(rows.mapped('price_subtotal')), order.sab_offer_net_total):
            blockers.append(_('Vertragszeilen und Angebotsnetto weichen ab. Fracht, Nachlass und Rundung prüfen.'))
        totals, proposed = [], []
        for header in scope.sorted('sequence'):
            # A later revision for another cabinet copies this one's original rows.
            # Retain this cabinet's last explicitly quoted revision, if any.
            revision = by_cabinet[header.id][1] if header.id in by_cabinet else source
            original = rows.filtered(lambda line: line.sab_calculation_source_line_id.parent_cabinet_id == header)
            basis = currency.round(sum(original.mapped('price_subtotal')))
            delta = currency.round(additions[header.id])
            offer = (revision.sab_calculation_line_ids.filtered(
                lambda line: line.sab_purchase_ntg_origin_line_id == header) if latest else header)
            if len(offer) != 1 or not original:
                raise ValidationError(_('Angebotsstand und Verteiler sind nicht eindeutig verknüpft.'))
            price = currency.round(offer.cabinet_total * (1 - revision.sab_object_discount_percent / 100))
            if not final:
                approved, shipped = delivered_counts[header.id]
                if preview is not None:
                    for line in original:
                        qty, amount = line.product_uom_qty, line.price_subtotal
                        if shipped != approved:
                            qty, amount = _exact_delivery_share(qty, amount, approved, shipped,
                                                                line.product_uom_id.rounding, currency.rounding)
                        preview.append((self.id, line.id, qty, amount))
                if shipped != approved:
                    basis, price = _direct_proposal_share(original, approved, shipped, price, currency)
                    evidence.append(('partial', header.id, approved, shipped))
                    notes.append(_('%(uv)s · Teillieferung %(shipped)s von %(approved)s Stück.',
                                   uv=header.description, shipped=shipped, approved=approved))
            net = currency.round(basis + delta)
            if currency.compare_amounts(price, net):
                warnings.append(_('%s · Differenz Angebot zu Auftrag %s.') % (header.description, money(price - net)))
            notes.append(_('%(uv)s · %(ref)s · Angebot %(price)s · Auftrag %(basis)s + beauftragte Nachträge %(delta)s = %(net)s',
                           uv=header.description, ref=revision.name, price=money(price), basis=money(basis),
                           delta=money(delta), net=money(net)))
            evidence.append((header.id, header.description, revision.id, original.ids, price, net))
            totals.append(net)
            proposed.append(price)
        if freight or source.sab_transport_cost:
            try:
                if not freight or currency.compare_amounts(
                        source.sab_transport_cost or 0.0, freight.price_subtotal):
                    raise ValidationError(_('Fracht: Angebotsstand und verbindlicher Frachtbetrag weichen ab. Bitte am Auftrag klären.'))
                freight_due = self.sudo()._sab_delivery_freight_scope(
                    origin, freight, approved_ntg=bool(seen), final=final, lock=lock)
            except ValidationError as exc:
                blockers.append(str(exc))
            else:
                amount = currency.round(freight.price_subtotal)
                if freight_due:
                    if preview is not None and not final:
                        preview.append((self.id, freight.id, freight.product_uom_qty, amount))
                    proposed.append(amount)
                    totals.append(amount)
                    notes.append((_('Verbindliche Fracht in der geprüften Schlussrechnung (vor Verrechnung): %s')
                                  if final else _('Fracht zum letzten vollständig gebuchten Lieferschein: %s'))
                                 % money(amount))
                    evidence.append(('freight', freight.id, amount))
                else:
                    notes.append(_('Fracht gehört zum letzten vollständig gebuchten Lieferschein.'))
                    evidence.append(('freight-deferred', freight.id, amount))
        try:
            # A final proposal shows the whole contract before deducting prior bills.
            charge = self._sab_delivery_charge(order, final=final, full=final, existing=existing)
            if charge:
                proposed.append(charge['net'])
                totals.append(charge['net'])
                evidence.append(('transport', charge['slips'].ids, charge['price'], charge['net']))
                notes.append('%s · %s × %s = %s' % (charge['name'], charge['qty'],
                                                   money(charge['price']), money(charge['net'])))
        except ValidationError as exc:
            blockers.append(str(exc))
        history = (origin | reviews).invoice_ids.filtered(lambda move: move.state == 'posted')
        if final and history:
            warnings.append(_('Bereits gebuchte Rechnungen oder Gutschriften vorhanden. Die Beträge oben sind vor Verrechnung.'))
            evidence.append([(m.id, m.move_type, m.amount_untaxed) for m in history.sorted('id')])
        contract_net = currency.round(sum(totals))
        history_known = False
        history_posted = history_delta = 0.0
        if final and not blockers:
            try:
                checked_origin, checked_orders, checked_moves = order._sab_ntg_billing_history_scope()
                checked_rows = checked_moves.sudo().invoice_line_ids.with_env(order.env)
                checked_rows.check_access('read')
                checked_rows.sudo().sale_line_ids.with_env(order.env).check_access('read')
                posted = _ntg_history_net(checked_origin, checked_orders, checked_moves)
                history_posted, history_delta = _final_net_comparison(contract_net, posted, currency)
                history_known = True
                if currency.compare_amounts(history_delta, 0) < 0:
                    blockers.append(_('Bereits mehr als der Vertragsbetrag abgerechnet. Bitte Belege prüfen.'))
                for bill in checked_moves.filtered(lambda m: m.state == 'posted').sorted('id'):
                    slips = bill.sudo()._sab_invoice_deliveries().with_env(self.env)
                    slips.check_access('read')
                    notes.append('%s · %s · %s' % (bill.name, ', '.join(slips.mapped('name')) or order.name,
                                 money(bill.amount_untaxed * (-1 if bill.move_type == 'out_refund' else 1))))
                # Only posted evidence: creating the checked draft must not change its own scope.
                evidence.append(('verified-final-net', history_posted, history_delta,
                    [(m.id, m.move_type, m.amount_untaxed) for m in
                     checked_moves.filtered(lambda m: m.state == 'posted').sorted('id')]))
            except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                blockers.append(_('Abrechnungshistorie nicht vollständig nachgewiesen. Bitte Belege prüfen.'))
                evidence.append(('verified-final-net-unknown',))
        return dict(picking_id=self.id, currency_id=currency.id, final=final,
                    proposal_net=currency.round(sum(proposed)), contract_net=contract_net,
                    history_known=history_known, history_posted=history_posted, history_delta=history_delta,
                    summary='\n'.join(notes + warnings), blocked='\n'.join(blockers) or False,
                    review_warnings='\n'.join(warnings) or False,
                    requires_confirmation=bool(warnings), scope=_digest(self.id, order.id, self.date_done,
                        self.move_ids.ids, source.id, final, evidence, bool(warnings), bool(blockers)))


class DispatchProposal(models.TransientModel):
    _name = 'sab.dispatch.proposal'
    _description = 'Rechnungsvorschlag zum SAB-P-Lieferschein'

    picking_id = fields.Many2one('stock.picking', string='Lieferschein', readonly=True, required=True, ondelete='cascade')
    currency_id = fields.Many2one('res.currency', readonly=True, required=True)
    selection_ids = fields.Json(readonly=True)
    delivery_names = fields.Text(string='Lieferscheine', readonly=True)
    settled = fields.Boolean(readonly=True)
    sab_delivery_overview = fields.Html(string='Abrechnungsumfang', readonly=True)
    sab_offer_invoice_preview = fields.Html(string='Rechnungspositionen', readonly=True)
    summary = fields.Text(readonly=True)
    review_warnings = fields.Text(readonly=True)
    blocked = fields.Text(readonly=True)
    final = fields.Boolean(readonly=True)
    proposal_net = fields.Monetary(string='Angebotsstand netto', readonly=True)
    contract_net = fields.Monetary(string='Beauftragt netto', readonly=True)
    history_known = fields.Boolean(readonly=True)
    history_posted = fields.Monetary(string='Bereits gebucht netto (Rechnungen minus Gutschriften)', readonly=True)
    history_delta = fields.Monetary(string='Rechnerisch verbleibender Vertragsbetrag netto', readonly=True)
    scope = fields.Char(required=True, readonly=True)
    requires_confirmation = fields.Boolean(readonly=True)
    reason = fields.Text(string='Prüfergebnis / Versandnachweis')
    confirmed = fields.Boolean(string='Abweichungen geprüft. Nur den beauftragten Umfang abrechnen.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Bitte den Rechnungsvorschlag am Lieferschein öffnen.'))

    def write(self, vals):
        if set(vals) - {'confirmed', 'reason'}:
            raise AccessError(_('Der ermittelte Rechnungsumfang ist geschützt.'))
        return super().write(vals)

    @api.model
    def _open(self, picking, *, final=False):
        clean = self.with_context({}, allowed_company_ids=self.env.company.ids, lang=self.env.lang)
        picking = picking.with_env(clean.env).sorted('id')
        parts = [] if not final else None
        values = picking._sab_selection_values(final=final, preview=parts)
        if parts and not values['blocked']:
            values['sab_offer_invoice_preview'], values['sab_delivery_overview'] = proposal_preview(
                picking, parts, values['contract_net'])
        settled = final and values['history_known'] and picking.sab_dispatch_order_id.currency_id.is_zero(
            values['history_delta']) and bool(values['history_posted'])
        wizard = super(DispatchProposal, clean).create(dict(
            values, selection_ids=picking.ids, delivery_names=', '.join(picking.mapped('name')),
            settled=settled, confirmed=False, reason=False))
        return {'type': 'ir.actions.act_window', 'name': _('Rechnungsvorschlag'),
                'res_model': self._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_dispatch_proposal_form').id, 'form')],
                'target': 'new', 'context': {'form_view_initial_mode': 'edit'}}

    def action_prepare(self):
        self.ensure_one()
        self.check_access('write')
        self = self.with_context({}, allowed_company_ids=self.env.company.ids, lang=self.env.lang)
        with self.env.cr.savepoint():
            picking = self.env['stock.picking'].browse(self.selection_ids or self.picking_id.ids)
            data = picking._sab_selection_values(lock=True, final=self.final)
            if data['scope'] != self.scope or data['summary'] != self.summary or data['blocked']:
                raise ValidationError(data['blocked'] or _('Der Stand hat sich geändert. Bitte den Vorschlag erneut öffnen.'))
            reason = (self.reason or '').strip()
            if data['requires_confirmation'] and not (self.confirmed and reason):
                raise ValidationError(_('Bitte Abweichungen prüfen, begründen und bestätigen.'))
            if self.settled and data['final'] and data['history_known'] and self.currency_id.is_zero(data['history_delta']):
                return picking.sab_dispatch_order_id.action_sab_print_settled_deliveries()
            moves = self.env['account.move']
            for order in picking.sab_dispatch_order_id.sorted('id'):
                docs = picking.filtered(lambda doc: doc.sab_dispatch_order_id == order)
                part = data if docs == picking else docs._sab_selection_values(lock=True)
                if data['final']:
                    action = docs.action_sab_invoice_delivered_order()
                    invoice = moves.browse(action['res_id'])
                else:
                    invoice = docs._sab_prepare_delivery_invoice(checked=True)
                expected = part['history_delta'] if part['final'] else part['contract_net']
                if invoice.state != 'draft' or self.currency_id.compare_amounts(expected, invoice.amount_untaxed):
                    raise ValidationError(_('Rechnung und geprüfter Restbetrag stimmen nicht überein.'))
                invoice._sab_record_proposal(part, reason)
                moves |= invoice
            if len(moves) == 1:
                return {'type': 'ir.actions.act_window', 'name': _('Rechnungsentwurf'),
                        'res_model': 'account.move', 'res_id': moves.id, 'view_mode': 'form',
                        'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}
            return {'type': 'ir.actions.act_window', 'name': _('Rechnungsentwürfe je Auftrag'),
                    'res_model': 'account.move', 'view_mode': 'list,form',
                    'domain': [('id', 'in', moves.ids)], 'context': {'create': False}}


class DispatchProposalInvoice(models.Model):
    _inherit = 'account.move'

    sab_dispatch_proposal_proof = fields.Json(readonly=True, copy=False,
        groups='account.group_account_invoice,base.group_system')
    sab_dispatch_proposal_audit = fields.Text(
        string='Gespeicherter Rechnungsvorschlag', compute='_compute_sab_dispatch_proposal_audit',
        compute_sudo=False, groups='account.group_account_invoice,base.group_system')
    sab_dispatch_proposal_audit_source_id = fields.Many2one(
        'stock.picking', string='Geprüfter Lieferschein', compute='_compute_sab_dispatch_proposal_audit',
        compute_sudo=False, groups='account.group_account_invoice,base.group_system')

    def _sab_dispatch_proposal_audit_source(self):
        self.ensure_one()
        empty = self.env['stock.picking']
        proof = self.sab_dispatch_proposal_proof or {}
        picking_id = proof.get('picking_id') if isinstance(proof, dict) else False
        if (self.move_type != 'out_invoice' or self.company_id != self.env.company
                or type(picking_id) is not int or picking_id <= 0):
            return empty
        source = empty.browse(picking_id).exists()
        if not source or not source.has_access('read'):
            return empty
        try:
            picking = self.sab_invoice_cabinet_picking_id
            final = self.sab_purchase_ntg_final_origin_id
            if (source.company_id != self.company_id or source.state != 'done' or source.return_id
                    or not (picking or final) or (picking and picking != source)
                    or (final and source.sab_dispatch_order_id != final)):
                return empty
        except AccessError:
            return empty
        return source

    @api.depends(_PROOF, 'move_type', 'company_id', 'sab_invoice_cabinet_picking_id',
                 'sab_purchase_ntg_final_origin_id')
    @api.depends_context('uid', 'company', 'lang')
    def _compute_sab_dispatch_proposal_audit(self):
        for move in self:
            move.sab_dispatch_proposal_audit = _dispatch_audit_text(move.sab_dispatch_proposal_proof)
            move.sab_dispatch_proposal_audit_source_id = move._sab_dispatch_proposal_audit_source()

    def action_sab_open_proposal_source(self):
        self.ensure_one()
        self.check_access('read')
        source = self._sab_dispatch_proposal_audit_source()
        if not source:
            raise AccessError(_('Kein eindeutig zugeordneter, lesbarer Lieferschein im Prüfnachweis.'))
        return {'type': 'ir.actions.act_window', 'name': _('Geprüfter Lieferschein'),
                'res_model': 'stock.picking', 'res_id': source.id, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_cabinet_delivery_picking_form').id, 'form')],
                'target': 'current', 'context': {'create': False}}

    @api.model_create_multi
    def create(self, vals_list):
        if any(_PROOF in values for values in vals_list) or 'default_' + _PROOF in self.env.context:
            raise AccessError(_('Die Bestätigung entsteht ausschließlich im Rechnungsvorschlag.'))
        return super().create(vals_list)

    def write(self, vals):
        if _PROOF in vals:
            raise AccessError(_('Die Prüfung des Rechnungsvorschlags ist geschützt.'))
        return super().write(vals)

    def _sab_record_proposal(self, data, reason):
        self.ensure_one()
        self.check_access('write')
        if self.state != 'draft':
            raise ValidationError(_('Ein gebuchter Prüfnachweis darf nicht geändert werden.'))
        record = dict(picking_id=data['picking_id'], scope=data['scope'], reason=reason,
                      uid=self.env.uid, date=fields.Datetime.to_string(fields.Datetime.now()),
                      net=self.amount_untaxed, contract=data['contract_net'], proposed=data['proposal_net'],
                      reviewer_name=self.env.user.name, currency=self.currency_id.name,
                      final=data['final'], review_summary=data['summary'],
                      history_known=data['history_known'], history_posted=data['history_posted'],
                      history_delta=data['history_delta'])
        super(DispatchProposalInvoice, self).write({_PROOF: record})

    def _post(self, soft=True):
        for move in self.filtered(lambda m: m.move_type == 'out_invoice'):
            picking = move.sab_invoice_cabinet_picking_id
            final = move.sab_purchase_ntg_final_origin_id
            if not (picking or final):
                continue
            proof = move.sudo().sab_dispatch_proposal_proof or {}
            if not proof and not (picking and (picking.sudo()._sab_dispatch_uses_proposal()
                    or move.sudo().sab_invoice_delivery_ids
                    or move.sudo().invoice_line_ids.sale_line_ids.order_id.filtered('sab_purchase_ntg_review'))) and not (
                    final and self.env['stock.picking']._sab_dispatch_has_direct_delivery(final)):
                continue
            source = self.env['stock.picking'].browse(proof.get('picking_id'))
            if not source or (picking and picking != source) or (final and source.sab_dispatch_order_id != final):
                raise ValidationError(_('Bitte den Rechnungsvorschlag am gebuchten SAB-P-Lieferschein prüfen.'))
            docs = move._sab_invoice_deliveries() if picking else source
            data = docs._sab_selection_values(lock=True, final=bool(final))
            if (data['blocked'] or data['scope'] != proof.get('scope') or data['final'] != bool(final)
                    or move.currency_id.compare_amounts(proof['net'], move.amount_untaxed)
                    or (data['requires_confirmation'] and not proof.get('reason'))):
                raise ValidationError(_('Der Rechnungsstand weicht ab. Bitte den Vorschlag am Lieferschein erneut prüfen.'))
        return super()._post(soft=soft)
