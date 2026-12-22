"""Prepare and explicitly post one validated final invoice for the original contract and approved purchasing NTG."""
from collections import defaultdict
from contextvars import ContextVar
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_purchase_ntg_billing import (
    _acquire_billing_gates, _lock_ntg_source_rows, _linked_invoice_quantities,
    _check_purchase_ntg_document_identity, _quantity_exceeds,
    _FINAL_BOOKING, _is_authorized_final_booking,
)
from .sab_purchase_ntg_invoice_draft import _approved_sale_rows, _same_number
from .sab_purchase_ntg_overview import _review_overview_status


_FINAL_FIELD = 'sab_purchase_ntg_final_origin_id'
_FINAL_CREATE = ContextVar('sab_purchase_ntg_final_create', default=None)


def _remaining_contract_line(line, empty_moves, existing):
    """Use actual posted history, not a quotation copy or a rounded progress field."""
    posted, current_qty, net, current_net = _linked_invoice_quantities(line, empty_moves)
    ordered, contract = line.product_uom_qty, line.price_subtotal
    if (not all(isfinite(v) for v in (posted, net, ordered, contract))
            or ordered < 0 or contract < 0 or posted < 0 or net < 0
            or _quantity_exceeds(posted, ordered)
            or line.currency_id.compare_amounts(net, contract) > 0):
        raise ValidationError(_('Schlussrechnung: Vertragsmenge oder gebuchte Nettosumme ist nicht eindeutig.'))
    qty = ordered - posted
    remaining = line.currency_id.round(contract - net)
    if qty <= 0:
        if not line.currency_id.is_zero(remaining):
            raise ValidationError(_('Schlussrechnung: Restwert ohne offene Vertragsmenge bitte kaufmännisch klären.'))
        return 0.0, 0.0
    own_qty = sum(row.quantity for row in line.invoice_lines if row.move_id in existing)
    if not _same_number(qty, line.qty_to_invoice + own_qty):
        raise ValidationError(_('Schlussrechnung: Native fakturierbare Menge stimmt nicht mit der offenen Vertragsmenge überein.'))
    return qty, remaining


def _validate_final_draft(move, expected):
    """Require exact native source identities, quantities, and residual net values."""
    nets = defaultdict(float)
    quantities = defaultdict(float)
    for row in move.invoice_line_ids:
        if row.display_type not in (False, 'product'):
            if row.sale_line_ids or not move.currency_id.is_zero(row.price_subtotal):
                raise ValidationError(_('Schlussrechnung: Unerwartete Rechnungszeile.'))
            continue
        ids = row.sale_line_ids.ids
        if len(ids) != 1 or ids[0] not in expected:
            raise ValidationError(_('Schlussrechnung: Fremde oder mehrdeutige Rechnungsposition.'))
        line, qty, net = expected[ids[0]]
        if (row.is_downpayment != line.is_downpayment or row.product_id != line.product_id
                or row.product_uom_id != line.product_uom_id or row.tax_ids != line.tax_ids
                or not isfinite(row.quantity) or not isfinite(row.price_subtotal)
                or (not line.is_downpayment and (ids[0] in nets
                    or not _same_number(row.price_unit, line.price_unit)
                    or not _same_number(row.discount, line.discount)))):
            raise ValidationError(_('Schlussrechnung: Rechnungsposition weicht von der Vertragsgrundlage ab.'))
        nets[ids[0]] += row.price_subtotal
        quantities[ids[0]] += row.quantity
    if set(nets) != set(expected):
        raise ValidationError(_('Schlussrechnung: Vertragspositionen fehlen im Entwurf.'))
    for key, (line, qty, net) in expected.items():
        if (not _same_number(quantities[key], qty)
                or move.currency_id.compare_amounts(nets[key], net) != 0):
            raise ValidationError(_('Schlussrechnung: Restmenge oder Nettobetrag stimmt nicht.'))
    if (move.currency_id.compare_amounts(move.amount_untaxed, sum(x[2] for x in expected.values())) != 0
            or move.currency_id.compare_amounts(move.amount_total, 0) < 0):
        raise ValidationError(_('Schlussrechnung: Gesamtsumme oder negativer Restbetrag bitte prüfen.'))


class SaleOrderPurchaseNtgFinalDraft(models.Model):
    _inherit = 'sale.order'

    sab_purchase_ntg_final_move_ids = fields.One2many('account.move', _FINAL_FIELD,
        string='Schlussrechnungsbelege', readonly=True, copy=False,
        groups='account.group_account_invoice,base.group_system')
    sab_purchase_ntg_final_document_id = fields.Many2one('account.move',
        string='Schlussrechnungsbeleg', compute='_compute_sab_ntg_final_document', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')
    sab_purchase_ntg_final_document_state = fields.Selection([
        ('none', 'Kein sichtbarer Schlussrechnungsbeleg'),
        ('draft', 'Schlussrechnung – Prüfentwurf'), ('posted', 'Schlussrechnung – gebucht'),
        ('cancel', 'Schlussrechnung – storniert'),
        ('not_included', 'Nicht im vorhandenen Schlussrechnungsbeleg enthalten'),
        ('review', 'Belegzuordnung prüfen / nicht lesbar')],
        string='Schlussrechnungsstand', compute='_compute_sab_ntg_final_document', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')

    def _sab_visible_ntg_final_document(self):
        self.ensure_one()
        Move = self.env['account.move']
        empty = Move.browse()
        try:
            self.check_access('read')
            origin = self.sab_revision_of_id if self.sab_purchase_ntg_review else self
            if not origin or origin.company_id != self.env.company:
                return empty, 'review'
            origin.check_access('read')
            moves = origin.sab_purchase_ntg_final_move_ids
            moves.check_access('read')
            if not moves:
                return empty, 'none'
            if (len(moves) != 1 or moves.company_id != origin.company_id
                    or moves.move_type != 'out_invoice' or moves.state not in ('draft', 'posted', 'cancel')):
                return empty, 'review'
            if self.sab_purchase_ntg_review:
                lines = moves.invoice_line_ids
                lines.check_access('read')
                sales = lines.sale_line_ids
                sales.check_access('read')
                if self not in sales.order_id:
                    return empty, 'not_included'
            return moves, moves.state
        except AccessError:
            return empty, 'review'

    @api.depends('company_id', 'sab_purchase_ntg_review', 'sab_revision_of_id',
        'sab_revision_of_id.company_id', 'sab_purchase_ntg_final_move_ids',
        'sab_purchase_ntg_final_move_ids.state', 'sab_purchase_ntg_final_move_ids.move_type',
        'sab_purchase_ntg_final_move_ids.company_id', 'sab_revision_of_id.sab_purchase_ntg_final_move_ids',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.state',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.move_type',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.company_id',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.invoice_line_ids.sale_line_ids.order_id')
    @api.depends_context('uid', 'company')
    def _compute_sab_ntg_final_document(self):
        for order in self:
            move, state = order._sab_visible_ntg_final_document()
            order.sab_purchase_ntg_final_document_id = move
            order.sab_purchase_ntg_final_document_state = state

    def action_sab_open_ntg_final_document(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        move, state = self._sab_visible_ntg_final_document()
        if not move:
            raise ValidationError(_('Kein eindeutig zugeordneter, lesbarer Schlussrechnungsbeleg vorhanden.'))
        return self._sab_ntg_final_draft_action(move)

    def action_sab_prepare_ntg_final_draft(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        if (self.sab_purchase_ntg_review or self.state != 'sale'
                or self.sab_offer_release_state != 'released' or not self.sab_project_id
                or self.company_id != self.env.company):
            raise ValidationError(_('Bitte einen beauftragten SAB-P-Ursprungsauftrag der aktiven Firma öffnen.'))
        Move = self.env['account.move'].with_company(self.company_id)
        with self.env.cr.savepoint():
            self.env.flush_all()
            reviews = self.sudo().sab_purchase_ntg_review_ids
            locked_ids = reviews.ids
            (self | self.browse(locked_ids))._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, self.ids)
            self.env.invalidate_all(flush=False)
            origin = self.sudo()
            reviews = origin.sab_purchase_ntg_review_ids
            if set(reviews.ids) != set(locked_ids):
                raise ValidationError(_('Nachtragsstand wurde geändert. Bitte erneut öffnen.'))
            if not reviews:
                raise ValidationError(_('Keine technischen Nachträge vorhanden. Bitte die normale Rechnungsfunktion nutzen.'))
            existing = Move.sudo().search([(_FINAL_FIELD, '=', self.id)])
            if existing and existing.state == 'posted':
                posted = Move.browse(existing.id)
                posted.check_access('read')
                return self._sab_ntg_final_draft_action(posted)
            self.browse(reviews.ids).check_access('read')
            rows = reviews.sab_purchase_ntg_source_ids
            _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
            pairs = []
            material_ids = set()
            for review in reviews.sorted('id'):
                status = _review_overview_status(review, origin)
                if status in ('cancelled', 'no_bill'):
                    continue
                if status != 'documented':
                    raise ValidationError(_('Schlussrechnung: Nicht alle Nachträge sind aktuell kaufmännisch entschieden.'))
                if any(getattr(review, name) != getattr(origin, name) for name in (
                        'partner_invoice_id', 'partner_shipping_id', 'fiscal_position_id', 'payment_term_id')):
                    raise ValidationError(_('Schlussrechnung: Abweichende Nachtragskonditionen bitte separat klären.'))
                for line, entry in _approved_sale_rows(review):
                    if entry['material_id'] in material_ids:
                        raise ValidationError(_('Schlussrechnung: Zusatzmaterial ist mehrfach genehmigt.'))
                    material_ids.add(entry['material_id'])
                    pairs.append((line, entry))
            if not pairs:
                raise ValidationError(_('Keine aktuell genehmigten abrechenbaren Nachträge vorhanden.'))
            if existing:
                existing = Move.browse(existing.id)
                existing.check_access('read')
                if existing.state != 'draft':
                    raise ValidationError(_('Vorhandener Schlussrechnungs-Prüfentwurf ist nicht offen. Bitte zuerst klären.'))
            ordinary = origin.order_line.filtered(lambda line: not line.display_type)
            eligible = ordinary | origin.env['sale.order.line'].browse([line.id for line, _ in pairs])
            self.env['sale.order.line'].browse(eligible.ids).check_access('read')
            history = (origin.invoice_ids | reviews.invoice_ids) - existing.sudo()
            Move.browse(history.ids).check_access('read')
            if history.filtered(lambda move: move.state == 'draft'):
                raise ValidationError(_('Schlussrechnung: Offene Rechnungs- oder Nachtragsprüfentwürfe zuerst klären; es wird kein Entwurf automatisch gelöscht.'))
            for move in history:
                if move.payment_state == 'invoicing_legacy':
                    raise ValidationError(_('Schlussrechnung: Legacy-Rechnung bitte kaufmännisch zuordnen.'))
                if move.state != 'posted':
                    continue
                if move.move_type not in ('out_invoice', 'out_refund'):
                    raise ValidationError(_('Schlussrechnung: Unbekannte Belegart in der Rechnungshistorie.'))
                _check_purchase_ntg_document_identity(origin, move)
                for row in move.invoice_line_ids.filtered(lambda line: line.display_type in (False, 'product')):
                    if len(row.sale_line_ids) != 1 or row.sale_line_ids not in eligible or not isfinite(row.price_subtotal):
                        raise ValidationError(_('Schlussrechnung: Nicht eindeutig zugeordnete oder gemischte Rechnungshistorie.'))
            expected = {}
            commands = []
            native_dp = origin._get_invoiceable_lines(final=True).filtered('is_downpayment')
            # Original contractual rows, new NTG rows, then native advance deductions.
            for line in ordinary.filtered(lambda line: not line.is_downpayment):
                if not line.product_id or not line.product_uom_id or line.product_id.type == 'combo':
                    raise ValidationError(_('Schlussrechnung: Nicht eindeutig fakturierbarer Vertragsartikel.'))
                qty, net = _remaining_contract_line(line, Move.sudo().browse(), existing.sudo())
                if qty:
                    expected[line.id] = (line, qty, net)
                    commands.append(Command.create(self.env['sale.order.line'].browse(line.id)._prepare_invoice_line(quantity=qty, sequence=len(commands)+1)))
            for line, entry in pairs:
                if line.invoice_lines.filtered(lambda row: row.move_id.state != 'cancel' and row.move_id not in existing):
                    raise ValidationError(_('Schlussrechnung: Nachtragsposition bereits in einer Rechnung verwendet.'))
                expected[line.id] = (line, entry['quantity'], entry['net'])
                commands.append(Command.create(self.env['sale.order.line'].browse(line.id)._prepare_invoice_line(quantity=entry['quantity'],
                    sequence=len(commands)+1, name='%s – %s' % (entry['lv_position'], entry['description']))))
            for line in ordinary.filtered('is_downpayment'):
                posted = line.invoice_lines.filtered(lambda row: row.move_id.state == 'posted')
                net = sum(row.price_subtotal * (1 if row.move_id.move_type == 'out_invoice' else -1) for row in posted)
                if not isfinite(net) or origin.currency_id.compare_amounts(net, 0) < 0:
                    raise ValidationError(_('Schlussrechnung: Ungültiger Abschlagsrest.'))
                if origin.currency_id.is_zero(net):
                    if not existing and line in native_dp:
                        raise ValidationError(_('Schlussrechnung: Native Abschlagsposition ohne gebuchten Restwert.'))
                    continue
                if ((not existing and line not in native_dp) or not line.extra_tax_data
                        or any(not row.is_downpayment for row in posted)):
                    raise ValidationError(_('Schlussrechnung: Abschlag kann nicht eindeutig nativ verrechnet werden.'))
                expected[line.id] = (line, -1.0, -net)
                vals_list = self.env['sale.order.line'].browse(line.id)._prepare_invoice_lines_vals_list(quantity=-1.0, sequence=len(commands)+1,
                    extra_tax_data=self.env['account.tax']._reverse_quantity_base_line_extra_tax_data(line.extra_tax_data))
                commands.extend(Command.create(vals) for vals in vals_list)
            if not commands or origin.currency_id.compare_amounts(sum(x[2] for x in expected.values()), 0) < 0:
                raise ValidationError(_('Schlussrechnung: Kein positiver oder ausgeglichener Restumfang.'))
            if existing:
                if (existing.move_type != 'out_invoice' or existing.company_id != self.company_id
                        or existing.currency_id != self.currency_id or existing.partner_id != self.partner_invoice_id
                        or existing.partner_shipping_id != self.partner_shipping_id
                        or existing.fiscal_position_id != self.fiscal_position_id
                        or existing.invoice_payment_term_id != self.payment_term_id
                        or existing.auto_post != 'no' or existing.transaction_ids):
                    raise ValidationError(_('Schlussrechnungs-Prüfentwurf ist veraltet. Bitte vorhandenen Entwurf prüfen und gegebenenfalls löschen.'))
                _validate_final_draft(existing.sudo(), expected)
                return self._sab_ntg_final_draft_action(existing)
            values = self._prepare_invoice()
            values.update({'transaction_ids': [Command.clear()], 'state': 'draft', 'auto_post': 'no',
                           'invoice_origin': '%s / NTG' % self.name, 'narration': False,
                           _FINAL_FIELD: self.id, 'invoice_line_ids': commands})
            token = _FINAL_CREATE.set((self.env.cr, self.env.uid, self.id))
            try:
                move = Move.with_context({}, allowed_company_ids=[self.company_id.id],
                                         default_move_type='out_invoice').create(values)
            finally:
                _FINAL_CREATE.reset(token)
            if (move.state != 'draft' or move.move_type != 'out_invoice' or move.company_id != self.company_id
                    or move.currency_id != self.currency_id or move.partner_id != self.partner_invoice_id
                    or move.sab_purchase_ntg_final_origin_id != self):
                raise ValidationError(_('Schlussrechnungsentwurf ist nicht eindeutig.'))
            _validate_final_draft(move.sudo(), expected)
            return self._sab_ntg_final_draft_action(move)


    def _sab_ntg_final_draft_action(self, move):
        action = self._sab_ntg_invoice_draft_action(move)
        action['name'] = {'posted': _('Schlussrechnung – gebucht'),
                          'cancel': _('Schlussrechnung – storniert')}.get(move.state, _('Schlussrechnung – Prüfentwurf'))
        return action


class SaleAdvancePaymentPurchaseNtgFinalDraft(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    def action_sab_prepare_ntg_final_draft(self):
        self.ensure_one()
        self.check_access('read')
        if len(self.sale_order_ids) != 1:
            raise ValidationError(_('Bitte genau einen Ursprungsauftrag für die Schlussrechnung wählen.'))
        return self.sale_order_ids.action_sab_prepare_ntg_final_draft()


class AccountMovePurchaseNtgFinalDraft(models.Model):
    _inherit = 'account.move'

    sab_purchase_ntg_final_origin_id = fields.Many2one('sale.order', string='Schlussrechnung – Ursprungsauftrag',
        readonly=True, copy=False, index=True, ondelete='restrict', check_company=True)
    _unique_ntg_final_draft = models.Constraint('UNIQUE(sab_purchase_ntg_final_origin_id)',
        'Für diesen Auftrag existiert bereits ein Schlussrechnungs-Prüfentwurf.')

    @api.model_create_multi
    def create(self, vals_list):
        default_origin = self.env.context.get('default_' + _FINAL_FIELD)
        for vals in vals_list:
            origin_id = vals.get(_FINAL_FIELD, default_origin)
            if origin_id and (_FINAL_CREATE.get() != (self.env.cr, self.env.uid, origin_id)
                    or vals.get('state') != 'draft' or vals.get('auto_post') != 'no'):
                raise AccessError(_('Schlussrechnungsprüfentwürfe werden nur über den Ursprungsauftrag erstellt.'))
        return super().create([dict(vals, **{_FINAL_FIELD: vals.get(_FINAL_FIELD, default_origin) or False})
                               for vals in vals_list])

    def write(self, vals):
        if _FINAL_FIELD in vals:
            raise AccessError(_('Die Herkunft des Schlussrechnungs-Prüfentwurfs ist festgeschrieben.'))
        marked = self.sudo().filtered(_FINAL_FIELD)
        if marked:
            if vals.get('auto_post', 'no') != 'no':
                raise ValidationError(_('Schlussrechnungen mit Nachträgen dürfen nicht automatisch gebucht werden.'))
            if vals.get('state') == 'posted' and not _is_authorized_final_booking(self):
                raise ValidationError(_('Bitte die geprüfte Schlussrechnung über die ausdrückliche Buchungsaktion buchen.'))
            if 'state' in vals and vals['state'] != 'posted' and marked.filtered(lambda move: move.state == 'posted'):
                raise ValidationError(_('Gebuchte Schlussrechnungen mit Nachträgen nicht direkt zurücksetzen. Eine nachvollziehbare Korrektur ist erforderlich.'))
        return super().write(vals)

    def copy_data(self, default=None):
        if self.sudo().filtered(_FINAL_FIELD):
            raise ValidationError(_('Schlussrechnungs-Prüfentwürfe dürfen nicht dupliziert werden.'))
        return super().copy_data(default)

    def action_sab_book_ntg_final(self):
        self.ensure_one()
        self.check_access('write')
        origin = self.sab_purchase_ntg_final_origin_id
        if not origin or self.company_id != self.env.company:
            raise ValidationError(_('Bitte eine Schlussrechnung mit Nachträgen der aktiven Firma öffnen.'))
        origin._sab_check_ntg_invoice_draft_user()
        if self.state == 'posted':
            return origin._sab_ntg_final_draft_action(self)
        if (self.state != 'draft' or self.move_type != 'out_invoice'
                or self.auto_post != 'no' or (self.date and self.date > fields.Date.context_today(self))):
            raise ValidationError(_('Nur ein offener, nicht automatisch oder zukünftig zu buchender Schlussrechnungsentwurf ist zulässig.'))
        with self.env.cr.savepoint():
            self.env.flush_all()
            # Reuse the complete origin/review/material/history validation and
            # its versioned billing fence before authorizing any native post.
            action = origin.action_sab_prepare_ntg_final_draft()
            if action.get('res_id') != self.id or self.state != 'draft':
                raise ValidationError(_('Der geprüfte Schlussrechnungsentwurf hat sich geändert.'))
            self.env.cr.execute('SELECT id FROM account_move WHERE id = %s FOR UPDATE', [self.id])
            self.env.cr.execute('SELECT id FROM account_move_line WHERE move_id = %s ORDER BY id FOR UPDATE', [self.id])
            self.env.invalidate_all(flush=False)
            action = origin.action_sab_prepare_ntg_final_draft()
            if action.get('res_id') != self.id or self.state != 'draft' or self.auto_post != 'no':
                raise ValidationError(_('Der geprüfte Schlussrechnungsentwurf hat sich geändert.'))
            net, gross = self.amount_untaxed, self.amount_total
            # A context flag supplied by RPC is not authorization. Limit the
            # native posting exception to this exact record and transaction.
            token = _FINAL_BOOKING.set((self.env.cr, self.env.uid, self.id, origin.id))
            try:
                self.action_post()
                if (self.state != 'posted'
                        or self.currency_id.compare_amounts(self.amount_untaxed, net) != 0
                        or self.currency_id.compare_amounts(self.amount_total, gross) != 0):
                    raise ValidationError(_('Die native Buchung konnte nicht mit unveränderten geprüften Beträgen abgeschlossen werden. Bitte Buchungshinweise klären.'))
            finally:
                _FINAL_BOOKING.reset(token)
            return origin._sab_ntg_final_draft_action(self)

    def _post(self, soft=True):
        if self.sudo().filtered(_FINAL_FIELD) and (soft or not _is_authorized_final_booking(self)):
            raise ValidationError(_('Schlussrechnung mit Nachträgen: Bitte die ausdrückliche Buchungsaktion mit erneuter Vertragsprüfung verwenden.'))
        return super()._post(soft=soft)
