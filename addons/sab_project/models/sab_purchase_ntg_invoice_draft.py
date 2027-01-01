"""Prepare and explicitly post a native invoice for one fully documented purchasing NTG review."""
from contextvars import ContextVar
from math import isclose, isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_purchase_ntg_billing import (
    _acquire_billing_gates, _lock_ntg_source_rows,
    _FINAL_BOOKING, _is_authorized_final_booking,
    _is_authorized_ntg_correction_copy, _is_authorized_separate_ntg_correction,
)
from .sab_purchase_ntg_overview import _documented_approval_matches


_DRAFT_FIELD = 'sab_purchase_ntg_draft_review_id'
_DRAFT_CREATE = ContextVar('sab_purchase_ntg_draft_create', default=None)


def _same_number(a, b):
    return isfinite(a) and isfinite(b) and isclose(a, b, rel_tol=0, abs_tol=1e-8)


def _approved_sale_rows(review):
    """Only documented additions, including explicit increases of original quantities."""
    result = []
    for entry in review.sab_purchase_ntg_approved_snapshot['lines']:
        lines = review.order_line.filtered(lambda row:
            row.sab_calculation_source_line_id.id == entry['calculation_line_id'])
        if len(lines) != 1:
            raise ValidationError(_('Die genehmigte NTG-Position benötigt genau eine native Verkaufsposition.'))
        line = lines.ensure_one()
        increase = entry.get('kind') == 'quantity'
        qty = entry['quantity'] + (entry['base_quantity'] if increase else 0)
        expected = review.currency_id.round(qty * entry['unit_vk']) if increase else entry['net']
        if (line.display_type or line.is_downpayment or not line.sab_generated_from_calculation
                or bool(line.sab_calculation_source_line_id.sab_purchase_ntg_origin_line_id) != increase
                or (increase and (line.sab_calculation_source_line_id.sab_increase_material_id.id != entry['material_id']
                                  or entry['quantity'] <= 0 or entry['base_quantity'] <= 0))
                or not line.product_id or not line.product_uom_id or line.product_id.type == 'combo'
                or line.discount or not _same_number(line.product_uom_qty, qty)
                or not _same_number(line.price_unit, entry['unit_vk'])
                or review.currency_id.compare_amounts(line.price_subtotal, expected) != 0):
            raise ValidationError(_('Native Verkaufsposition und dokumentierter Nachtragsumfang stimmen nicht überein.'))
        result.append((line, entry))
    if not result or len({line.id for line, entry in result}) != len(result):
        raise ValidationError(_('Der Nachtragsumfang ist nicht eindeutig.'))
    return result


def _check_draft_amounts(move, pairs, *, rows=None):
    expected = {line.id: (line, entry) for line, entry in pairs}
    seen = set()
    for row in (move.invoice_line_ids if rows is None else rows):
        ids = row.sale_line_ids.ids
        if len(ids) != 1 or ids[0] not in expected or ids[0] in seen:
            raise ValidationError(_('Der Prüfentwurf enthält eine fremde oder doppelte Position.'))
        line, entry = expected[ids[0]]
        seen.add(line.id)
        if (row.display_type not in (False, 'product') or row.product_id != line.product_id
                or row.product_uom_id != line.product_uom_id or row.tax_ids != line.tax_ids
                or row.discount or not _same_number(row.quantity, entry['quantity'])
                or not _same_number(row.price_unit, entry['unit_vk'])
                or move.currency_id.compare_amounts(row.price_subtotal, entry['net']) != 0):
            raise ValidationError(_('Der Prüfentwurf weicht vom dokumentierten NTG ab.'))
    if seen != set(expected) or (rows is None and move.currency_id.compare_amounts(
            move.amount_untaxed, sum(entry['net'] for line, entry in pairs)) != 0):
        raise ValidationError(_('Der Prüfentwurf enthält nicht den vollständigen genehmigten Netto-Umfang.'))


def _partial_ntg_remaining(move, pairs, *, rows=None):
    """Validate exact approved prices and split quantities; return open balances."""
    expected = {line.id: (line, entry) for line, entry in pairs}
    selected = {}
    for row in (move.invoice_line_ids if rows is None else rows):
        ids = row.sale_line_ids.ids
        if len(ids) != 1 or ids[0] not in expected or ids[0] in selected:
            raise ValidationError(_('Teilnachtragsrechnung: Fremde oder doppelte Position.'))
        selected[ids[0]] = row.quantity
    if not selected:
        raise ValidationError(_('Teilnachtragsrechnung: Mindestens eine Position auswählen.'))
    adjusted = []
    remaining = {}
    currency = move.currency_id
    for key, (line, entry) in expected.items():
        approved = entry['quantity']
        net = entry['net']
        qty = selected.get(key, 0.0)
        if not all(isfinite(v) for v in (approved, net, qty, entry['unit_vk'])) or approved <= 0 or net < 0:
            raise ValidationError(_('Teilnachtragsrechnung: Ungültiger genehmigter Umfang.'))
        if key not in selected:
            remaining[key] = (approved, net)
            continue
        if qty <= 0 or qty > approved:
            raise ValidationError(_('Teilnachtragsrechnung: Menge muss positiv und höchstens genehmigt sein.'))
        if _same_number(qty, approved):
            adjusted.append((line, entry))
            remaining[key] = (0.0, 0.0)
            continue
        rest = approved - qty
        step = line.product_uom_id.rounding
        if (not isfinite(step) or step <= 0
                or any(not _same_number(value, round(value / step) * step) for value in (qty, rest))):
            raise ValidationError(_('Teilnachtragsrechnung: Teil- und Restmenge müssen der Einheit entsprechen.'))
        part_net = currency.round(qty * entry['unit_vk'])
        rest_net = currency.round(net - part_net)
        if (part_net < 0 or rest_net < 0
                or currency.compare_amounts(rest_net, currency.round(rest * entry['unit_vk']))):
            raise ValidationError(_('Teilnachtragsrechnung: Teil- und Restwert nicht ohne Rundungsdifferenz abrechenbar.'))
        adjusted.append((line, dict(entry, quantity=qty, net=part_net)))
        remaining[key] = (rest, rest_net)
    _check_draft_amounts(move, adjusted, rows=rows)
    return remaining


def _check_separate_ntg_document(move, origin, review, pairs, *, allow_partial=False):
    """Only the exact approved additional scope, never original/advance rows."""
    if (move.move_type != 'out_invoice' or move.state not in ('draft', 'posted')
            or move.sab_purchase_ntg_draft_review_id != review
            or move.sab_purchase_ntg_final_origin_id or move.sab_purchase_ntg_correction_of_id
            or move.reversed_entry_id or move.company_id != origin.company_id
            or move.currency_id != origin.currency_id or move.partner_id != origin.partner_invoice_id
            or move.partner_shipping_id != origin.partner_shipping_id
            or move.fiscal_position_id != origin.fiscal_position_id
            or move.invoice_payment_term_id != origin.payment_term_id
            or move.auto_post != 'no' or move.transaction_ids
            or not isfinite(move.amount_total) or move.currency_id.compare_amounts(move.amount_total, 0) < 0
            or any(row.is_downpayment for row in move.invoice_line_ids)):
        raise ValidationError(_('Separate Nachtragsrechnung: Herkunft, Konditionen oder Rechnungsumfang stimmen nicht überein.'))
    if allow_partial:
        return _partial_ntg_remaining(move, pairs)
    _check_draft_amounts(move, pairs)


def _ntg_remaining_pairs(pairs, balances):
    return [(line, dict(entry, quantity=balances[line.id][0], net=balances[line.id][1]))
            for line, entry in pairs if balances[line.id][0] > 0]


def _checked_delivery_headers(move, origin):
    """Only unambiguous original delivery invoices can reduce a later bill."""
    deliveries = move._sab_invoice_deliveries()
    headers = set(deliveries.move_ids.sab_dispatch_production_id.bom_id.cabinet_line_id.ids)
    if (move.move_type != 'out_invoice' or move.state not in ('draft', 'posted')
            or move.sab_invoice_cabinet_picking_id not in deliveries
            or move.sab_purchase_ntg_draft_review_id or move.sab_purchase_ntg_final_origin_id
            or move.sab_purchase_ntg_correction_of_id or move.reversed_entry_id
            or move.reversal_move_ids.filtered(lambda doc: doc.state != 'cancel')
            or move.company_id != origin.company_id or move.currency_id != origin.currency_id
            or move.partner_id != origin.partner_invoice_id or move.partner_shipping_id != origin.partner_shipping_id
            or move.fiscal_position_id != origin.fiscal_position_id or move.invoice_payment_term_id != origin.payment_term_id
            or move.payment_state == 'invoicing_legacy' or not isfinite(move.amount_untaxed) or not headers
            or any(doc.sab_dispatch_order_id != origin or doc.company_id != origin.company_id
                   or doc.state != 'done' or doc.return_id or not doc._sab_booked_delivery_day()
                   for doc in deliveries)
            or deliveries.move_ids.returned_move_ids.filtered(lambda m: m.state != 'cancel')):
        raise ValidationError(_('Lieferscheinrechnung: Herkunft, Rücknahme oder Berichtigung zuerst klären.'))
    return headers


def _delivery_ntg_rows(move, origin, review, pairs, cabinet_ids):
    """Isolate one revision on a mixed delivery invoice, using original cabinet IDs."""
    headers = _checked_delivery_headers(move, origin)
    approved = {line.id: entry.get('cabinet_origin_id') for line, entry in pairs}
    rows = move.invoice_line_ids.filtered(lambda row: review in row.sale_line_ids.order_id)
    if not rows or any(len(row.sale_line_ids) != 1 or row.is_downpayment
                       or approved.get(row.sale_line_ids.id) not in headers for row in rows):
        raise ValidationError(_('Nachtragsabrechnung: Lieferschein, Position oder Berichtigung nicht eindeutig.'))
    # Other drafts are reservations, never a payment or a deduction. Only the
    # delivery path may coexist with a draft for entirely different cabinets.
    if move.state == 'draft' and (not cabinet_ids or not headers.isdisjoint(cabinet_ids)):
        raise ValidationError(_('Nachtragsabrechnung: Offenen Lieferschein-Rechnungsentwurf zuerst klären.'))
    return rows


def _delivery_ntg_balances(origin, review, pairs, reader_env, *, existing=None, cabinet_ids=None):
    """Balance documented deltas, never copied quantities from the base order."""
    review = review.sudo()
    balances, _settled = _check_separate_ntg_ledger(
        review.sab_purchase_ntg_separate_move_ids, origin.sudo(), review, pairs, reader_env,
        allowed=existing, cabinet_ids=cabinet_ids)
    return balances


def _check_separate_ntg_ledger(moves, origin, review, pairs, reader_env, *, allowed=None,
                               final=None, final_credit=None, prior_final_history=None, cabinet_ids=None):
    """Balance posted installments, delivery shares and exact reversals once per sale line."""

    all_moves = moves.sudo()
    cancelled = all_moves.filtered(lambda move: move.state == 'cancel')
    moves = all_moves - cancelled
    allowed = allowed.sudo() if allowed else moves.browse()
    prior_final_history = prior_final_history.sudo() if prior_final_history else moves.browse()
    allowed |= prior_final_history
    history = review.sudo().invoice_ids | review.sudo().order_line.invoice_lines.move_id
    credits = all_moves.sab_purchase_ntg_correction_ids
    other = history - all_moves - credits - allowed
    deliveries = other.filtered(lambda doc: doc.sab_invoice_cabinet_picking_id and doc.state != 'cancel')
    reversals = moves.env['account.move'].search([
        ('reversed_entry_id', 'in', all_moves.ids), ('state', '!=', 'cancel')])
    visible = (all_moves | history | credits | reversals | allowed).with_env(reader_env)
    visible.check_access('read')
    visible.invoice_line_ids.check_access('read')
    visible.invoice_line_ids.sale_line_ids.check_access('read')
    if (any(move.posted_before or move.move_type != 'out_invoice'
            or move.company_id != origin.company_id or move.sab_purchase_ntg_draft_review_id != review
            or move.sab_purchase_ntg_final_origin_id or move.sab_purchase_ntg_correction_of_id
            or move.reversed_entry_id or move.sab_purchase_ntg_correction_ids for move in cancelled)
            or any(move.state != 'posted' for move in moves)
            or reversals != credits
            or (other - deliveries).filtered(lambda move: move.state != 'cancel' or move.posted_before)):
        raise ValidationError(_('Nachtragsabrechnung: Offene oder nicht eindeutig zugeordnete Belege zuerst klären.'))
    balances = {line.id: (entry['quantity'], entry['net']) for line, entry in pairs}
    for move in moves.sorted('sab_purchase_ntg_installment_no'):
        _check_separate_ntg_document(move, origin, review, pairs, allow_partial=True)
        credit = move.sab_purchase_ntg_correction_ids
        if credit:
            if len(credit) != 1 or credit.state != 'posted':
                raise ValidationError(_('Nachtragsabrechnung: Offene Berichtigung zuerst klären.'))
            linked_final = final if final and review in final.invoice_line_ids.sale_line_ids.order_id else None
            linked_final_credit = final_credit if linked_final else None
            pending_separate = allowed.filtered(lambda doc: doc.state == 'draft'
                and doc.sab_purchase_ntg_draft_review_id == review)
            move._sab_validate_ntg_correction(credit, allowed_final=linked_final,
                allowed_final_credit=linked_final_credit, allowed_separate_draft=pending_separate,
                allowed_final_history=prior_final_history,
                allowed_deliveries=deliveries | allowed.filtered('sab_invoice_cabinet_picking_id'))
            continue
        remaining = _ntg_remaining_pairs(pairs, balances)
        balances.update(_check_separate_ntg_document(move, origin, review, remaining, allow_partial=True))
    posted = deliveries.filtered(lambda doc: doc.state == 'posted')
    reserved = set()
    for doc in posted.sorted('id') | (deliveries - posted):
        rows = _delivery_ntg_rows(doc, origin, review, pairs, cabinet_ids)
        remaining = _ntg_remaining_pairs(pairs, balances)
        after = _partial_ntg_remaining(doc, remaining, rows=rows)
        if doc.state == 'posted':
            balances.update(after)
        else:
            if reserved.intersection(rows.sale_line_ids.ids):
                raise ValidationError(_('Nachtragsposition ist in mehreren offenen Lieferscheinrechnungen enthalten.'))
            reserved.update(rows.sale_line_ids.ids)
    return balances, moves | credits | posted


def _check_separate_ntg_final_history(Move, origin, review, pairs, *, lock=True):
    """Allow a distinct NTG only after an intact current final and exact prior reversals.

    Read-only previews may skip row locks; all creation and posting callers
    must use the default locked validation under the original billing gate.
    """
    # Local import avoids a module-level cycle with the final invoice model.
    from .sab_purchase_ntg_final_draft import _checked_final_chain, _lock_final_history_rows

    finals = Move.sudo().search([('sab_purchase_ntg_final_origin_id', '=', origin.id)])
    if not finals:
        return
    Move.browse(finals.ids).check_access('read')
    # Both callers already hold the original order billing gate.
    if lock:
        _lock_final_history_rows(Move.env, finals)
    current, _past = _checked_final_chain(origin, finals, Move.env)
    if (len(current) != 1 or current.state != 'posted' or current.move_type != 'out_invoice'
            or current.company_id != origin.company_id or current.currency_id != origin.currency_id
            or current.partner_id != origin.partner_invoice_id
            or current.partner_shipping_id != origin.partner_shipping_id
            or current.fiscal_position_id != origin.fiscal_position_id
            or current.invoice_payment_term_id != origin.payment_term_id
            or current.sab_purchase_ntg_draft_review_id or current.sab_purchase_ntg_correction_of_id
            or current.reversed_entry_id or current.sab_purchase_ntg_correction_ids
            or Move.sudo().search_count([('reversed_entry_id', '=', current.id), ('state', '!=', 'cancel')])):
        raise ValidationError(_('Vorhandene Schlussrechnung ist nicht eindeutig gebucht oder wird berichtigt. Bitte zuerst klären.'))
    visible = finals.with_env(Move.env).invoice_line_ids
    visible.check_access('read')
    visible.sale_line_ids.check_access('read')
    for final in finals:
        rows = final.invoice_line_ids.filtered(lambda row: row.display_type in (False, 'product'))
        for transport in rows.filtered('sab_delivery_charge'):
            transport._sab_check_delivery_charge(origin)
        rows = rows.filtered(lambda r: not r.sab_delivery_charge)
        if (not rows or any(len(row.sale_line_ids) != 1 for row in rows)
                or review in rows.sale_line_ids.order_id
                or any(other != origin and (not other.sab_purchase_ntg_review or other.sab_revision_of_id != origin)
                       for other in rows.sale_line_ids.order_id)):
            raise ValidationError(_('Der Nachtrag ist bereits in einer Schlussrechnung enthalten oder deren Positionsherkunft ist unklar.'))
    materials = {entry['material_id'] for line, entry in pairs}
    for other in (origin.sab_purchase_ntg_review_ids - review).filtered('sab_purchase_ntg_approved_at'):
        snapshot = other.sab_purchase_ntg_approved_snapshot
        entries = snapshot.get('lines') if isinstance(snapshot, dict) else None
        if (not isinstance(entries, list) or not entries
                or any(not isinstance(entry, dict) or not entry.get('material_id') for entry in entries)
                or materials.intersection(entry['material_id'] for entry in entries)):
            raise ValidationError(_('Zusatzmaterial ist bereits in einem anderen genehmigten Nachtrag enthalten oder dessen Herkunft ist unklar.'))


class SaleOrderPurchaseNtgInvoiceDraft(models.Model):
    _inherit = 'sale.order'

    def _sab_check_ntg_invoice_draft_user(self):
        if not (self.env.is_superuser() or self.env.user.has_group('account.group_account_invoice')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Die Vorbereitung einer Nachtragsrechnung benötigt Rechnungsrechte.'))
        self.check_access('read')

    def action_sab_prepare_ntg_invoice_draft(self):
        return self._sab_prepare_ntg_invoice_draft(continuation=False)

    def action_sab_prepare_ntg_next_invoice_draft(self):
        return self._sab_prepare_ntg_invoice_draft(continuation=True)

    def _sab_prepare_ntg_invoice_draft(self, *, continuation):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        origin = self.sab_revision_of_id
        if not origin or not self.sab_purchase_ntg_review:
            raise ValidationError(_('Bitte einen dokumentierten technischen Nachtrag öffnen.'))
        origin.check_access('read')
        if self.company_id != self.env.company or origin.company_id != self.company_id:
            raise AccessError(_('Die Nachtragsrechnung gehört nicht zur aktiven Firma.'))
        Move = self.env['account.move'].with_company(self.company_id)
        with self.env.cr.savepoint():
            self.env.flush_all()
            (origin | self)._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, origin.ids)
            self.env.invalidate_all(flush=False)
            review = self.sudo()
            rows = review.sab_purchase_ntg_source_ids | review.sab_calculation_line_ids.sab_increase_material_id
            _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
            if not _documented_approval_matches(review, origin.sudo()):
                raise ValidationError(_('Nur ein aktuell übereinstimmender, dokumentierter Nachtrag kann vorbereitet werden.'))
            existing = Move.sudo().search([(_DRAFT_FIELD, '=', self.id)])
            Move.browse(existing.ids).check_access('read')
            if existing and not continuation:
                move = Move.browse(existing.sorted('sab_purchase_ntg_installment_no')[-1:].id)
                return self._sab_ntg_invoice_draft_action(move)
            if continuation:
                if not existing.filtered(lambda move: move.state in ('posted', 'cancel')):
                    raise ValidationError(_('Weitere Teilrechnung: Zuerst eine separate Rechnung buchen oder einen ungebuchten Entwurf stornieren.'))
            elif review.invoice_ids:
                raise ValidationError(_('Es existieren bereits Rechnungsverknüpfungen zu diesem Nachtrag. Bitte kaufmännisch prüfen.'))
            if any(getattr(review, field) != getattr(origin.sudo(), field) for field in (
                    'partner_invoice_id', 'partner_shipping_id', 'fiscal_position_id', 'payment_term_id')):
                raise ValidationError(_('Rechnungskunde oder Konditionen des Nachtrags weichen vom Ursprungsauftrag ab.'))
            # The user must be entitled to read each source line and create
            # an invoice. No sudo creation or new accounting authorization.
            pairs = _approved_sale_rows(review)
            _check_separate_ntg_final_history(Move, origin.sudo(), review, pairs)
            if continuation:
                open_drafts = existing.filtered(lambda move: move.state == 'draft')
                if len(open_drafts) > 1:
                    raise ValidationError(_('Weitere Teilrechnung: Mehrere offene Entwürfe zuerst klären.'))
                balances, _settled = _check_separate_ntg_ledger(
                    existing - open_drafts, origin.sudo(), review, pairs, self.env, allowed=open_drafts)
                pairs = _ntg_remaining_pairs(pairs, balances)
                if not pairs:
                    raise ValidationError(_('Der Nachtrag ist vollständig separat abgerechnet.'))
                if open_drafts:
                    return self._sab_ntg_invoice_draft_action(Move.browse(open_drafts.id))
            sequence_no = max(existing.mapped('sab_purchase_ntg_installment_no'), default=0) + 1
            sale_lines = self.env['sale.order.line'].browse([line.id for line, entry in pairs])
            sale_lines.check_access('read')
            values = origin._prepare_invoice()
            # Separate review must not consume payment transactions or down
            # payments from the original contract.
            values.update({'transaction_ids': [Command.clear()], 'state': 'draft', 'auto_post': 'no',
                           'invoice_origin': '%s / %s' % (origin.name, self.name),
                           'narration': False, _DRAFT_FIELD: self.id,
                           'sab_purchase_ntg_installment_no': sequence_no,
                           'invoice_line_ids': [Command.create(sale_lines.browse(line.id)._prepare_invoice_line(
                               quantity=entry['quantity'], sequence=sequence,
                               name='%s – %s' % (entry['lv_position'], entry['description'])))
                               for sequence, (line, entry) in enumerate(pairs, 1)]})
            token = _DRAFT_CREATE.set((self.env.cr, self.env.uid, self.id, sequence_no))
            try:
                move = Move.with_context({}, allowed_company_ids=[self.company_id.id],
                                         default_move_type='out_invoice').create(values)
            finally:
                _DRAFT_CREATE.reset(token)
            if (move.state != 'draft' or move.move_type != 'out_invoice'
                    or move.company_id != origin.company_id or move.currency_id != origin.currency_id
                    or move.partner_id != origin.partner_invoice_id
                    or move.sab_purchase_ntg_draft_review_id != self):
                raise ValidationError(_('Der native Nachtrags-Prüfentwurf ist nicht eindeutig.'))
            _check_separate_ntg_document(move.sudo(), origin.sudo(), review, pairs)
            return self._sab_ntg_invoice_draft_action(move)

    def _sab_ntg_invoice_draft_action(self, move):
        return {'type': 'ir.actions.act_window', 'name': {'posted': _('Nachtragsrechnung – gebucht'), 'cancel': _('Nachtragsrechnung – storniert')}.get(move.state, _('Nachtragsrechnung – Prüfentwurf')),
                'res_model': 'account.move', 'res_id': move.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}

    def action_sab_open_ntg_invoice_drafts(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        reviews = self.sab_purchase_ntg_review_ids if not self.sab_purchase_ntg_review else self
        reviews.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Nachtragsrechnungen'),
                'res_model': 'account.move', 'view_mode': 'list,form', 'target': 'current',
                'domain': [(_DRAFT_FIELD, 'in', reviews.ids)], 'context': {'create': False}}


class AccountMovePurchaseNtgInvoiceDraft(models.Model):
    _inherit = 'account.move'

    sab_purchase_ntg_draft_review_id = fields.Many2one('sale.order', string='Technischer Nachtragsentwurf',
        readonly=True, copy=False, index=True, ondelete='restrict', check_company=True)
    sab_purchase_ntg_installment_no = fields.Integer(string='Nachtragsrechnungsfolge',
        default=1, required=True, readonly=True, copy=False)
    _unique_ntg_draft = models.Constraint('UNIQUE(sab_purchase_ntg_draft_review_id, sab_purchase_ntg_installment_no)',
        'Für diesen Nachtrag existiert bereits ein Rechnungsbeleg dieser Folge.')

    @api.model_create_multi
    def create(self, vals_list):
        default_review = self.env.context.get('default_' + _DRAFT_FIELD)
        for vals in vals_list:
            review_id = vals.get(_DRAFT_FIELD, default_review)
            sequence_no = vals.get('sab_purchase_ntg_installment_no',
                                   self.env.context.get('default_sab_purchase_ntg_installment_no', 1))
            if review_id and (_DRAFT_CREATE.get() != (self.env.cr, self.env.uid, review_id, sequence_no)
                    or type(sequence_no) is not int or sequence_no < 1
                    or vals.get('state') != 'draft' or vals.get('auto_post') != 'no'):
                raise AccessError(_('Nachtragsrechnungsentwürfe werden nur über den dokumentierten Nachtrag erstellt.'))
        return super().create([dict(vals, **{_DRAFT_FIELD: vals.get(_DRAFT_FIELD, default_review) or False})
                               for vals in vals_list])

    def write(self, vals):
        if _DRAFT_FIELD in vals or 'sab_purchase_ntg_installment_no' in vals:
            raise AccessError(_('Die Herkunft und Folge des Nachtrags-Prüfentwurfs sind festgeschrieben.'))
        marked = self.sudo().filtered(_DRAFT_FIELD)
        if marked:
            if ('state' in vals and vals['state'] != 'cancel'
                    and marked.filtered(lambda move: move.state == 'cancel')):
                raise ValidationError(_('Stornierte Nachtragsentwürfe nicht zurücksetzen. Bitte einen neuen Folgeentwurf vorbereiten.'))
            if vals.get('auto_post', 'no') != 'no':
                raise ValidationError(_('Separate Nachtragsrechnungen dürfen nicht automatisch gebucht werden.'))
            if vals.get('state') == 'posted' and not _is_authorized_final_booking(self):
                raise ValidationError(_('Bitte die geprüfte Nachtragsrechnung über die ausdrückliche Buchungsaktion buchen.'))
            if 'state' in vals and vals['state'] != 'posted' and marked.filtered(lambda move: move.state == 'posted'):
                raise ValidationError(_('Gebuchte Nachtragsrechnungen nicht direkt zurücksetzen.'))
        return super().write(vals)

    def copy_data(self, default=None):
        if (self.sudo().filtered(_DRAFT_FIELD)
                and not _is_authorized_ntg_correction_copy(self, default or {})):
            raise ValidationError(_('Nachtragsrechnungen dürfen nicht dupliziert werden. Nur die geprüfte vollständige Berichtigung ist zulässig.'))
        return super().copy_data(default)

    def action_sab_book_ntg_partial(self):
        """Book part of the currently unbilled approved quantity."""
        return self.action_sab_book_ntg_separate(partial=True)

    def action_sab_book_ntg_separate(self, *, partial=False):
        self.ensure_one()
        self.check_access('write')
        review = self.sab_purchase_ntg_draft_review_id
        origin = review.sab_revision_of_id
        if not review or not origin or self.company_id != self.env.company:
            raise ValidationError(_('Bitte eine separate Nachtragsrechnung der aktiven Firma öffnen.'))
        review._sab_check_ntg_invoice_draft_user()
        origin.check_access('read')
        if self.state == 'posted':
            return review._sab_ntg_invoice_draft_action(self)
        if self.state != 'draft' or self.move_type != 'out_invoice':
            raise ValidationError(_('Nur ein offener Nachtrags-Prüfentwurf kann gebucht werden.'))
        with self.env.cr.savepoint():
            self.env.flush_all()
            (origin | review)._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, (origin | review).ids)
            self.env.cr.execute('SELECT id FROM account_move WHERE id = %s FOR UPDATE', [self.id])
            self.env.cr.execute('SELECT id FROM account_move_line WHERE move_id = %s ORDER BY id FOR UPDATE', [self.id])
            self.env.invalidate_all(flush=False)
            source, original = review.sudo(), origin.sudo()
            rows = source.sab_purchase_ntg_source_ids | source.sab_calculation_line_ids.sab_increase_material_id
            _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
            if (self.state != 'draft' or self.sab_purchase_ntg_draft_review_id != review
                    or source.sab_revision_of_id != original or source.company_id != self.env.company
                    or original.company_id != source.company_id or original.state != 'sale'
                    or original.sab_offer_release_state != 'released'
                    or not _documented_approval_matches(source, original)
                    or self.date and self.date > fields.Date.context_today(self)):
                raise ValidationError(_('Der dokumentierte Nachtrag oder Beleg ist nicht mehr aktuell.'))
            if any(getattr(source, field) != getattr(original, field) for field in (
                    'partner_invoice_id', 'partner_shipping_id', 'fiscal_position_id', 'payment_term_id')):
                raise ValidationError(_('Nachtragskonditionen weichen vom Ursprungsauftrag ab.'))
            pairs = _approved_sale_rows(source)
            _check_separate_ntg_final_history(self.env['account.move'], original, source, pairs)
            previous = source.sab_purchase_ntg_separate_move_ids - self.sudo()
            if any(move.sab_purchase_ntg_installment_no >= self.sab_purchase_ntg_installment_no
                   for move in previous):
                raise ValidationError(_('Nachtragsrechnung: Belegfolge wurde geändert.'))
            balances_before, _settled = _check_separate_ntg_ledger(
                previous, original, source, pairs, self.env, allowed=self.sudo())
            pairs = _ntg_remaining_pairs(pairs, balances_before)
            if not pairs:
                raise ValidationError(_('Der Nachtrag ist bereits vollständig abgerechnet.'))
            self.env['sale.order.line'].browse([line.id for line, _entry in pairs]).check_access('read')
            balances = _check_separate_ntg_document(self.sudo(), original, source, pairs, allow_partial=True) if partial else None
            if partial:
                if not any(qty > 0 for qty, _net in balances.values()):
                    raise ValidationError(_('Teilnachtragsrechnung: Bitte Menge reduzieren oder nicht abzurechnende Positionen entfernen.'))
            else:
                _check_separate_ntg_document(self.sudo(), original, source, pairs)
            net, gross = self.amount_untaxed, self.amount_total
            token = _FINAL_BOOKING.set((self.env.cr, self.env.uid, self.id, origin.id))
            try:
                self.action_post()
                if partial:
                    if _check_separate_ntg_document(self.sudo(), original, source, pairs, allow_partial=True) != balances:
                        raise ValidationError(_('Teilnachtragsrechnung: Mengen oder Restwerte haben sich bei der Buchung geändert.'))
                else:
                    _check_separate_ntg_document(self.sudo(), original, source, pairs)
                if (self.state != 'posted' or self.currency_id.compare_amounts(self.amount_untaxed, net)
                        or self.currency_id.compare_amounts(self.amount_total, gross)):
                    raise ValidationError(_('Native Nachtragsbuchung nicht mit unveränderten Beträgen abgeschlossen.'))
            finally:
                _FINAL_BOOKING.reset(token)
            return review._sab_ntg_invoice_draft_action(self)

    def _post(self, soft=True):
        if self.sudo().filtered(_DRAFT_FIELD) and (soft or not _is_authorized_final_booking(self)):
            raise ValidationError(_('Bitte die geprüfte Nachtragsrechnung über die ausdrückliche Buchungsaktion buchen.'))
        if self.sudo().filtered(lambda move: move.move_type == 'out_refund'
                                and move.reversed_entry_id.sab_purchase_ntg_draft_review_id
                                and not _is_authorized_separate_ntg_correction(move)):
            raise ValidationError(_('Separate Nachtragsrechnung: Nur die geprüfte vollständige Berichtigung ist zulässig.'))
        return super()._post(soft=soft)
