"""Prepare and explicitly post a validated final invoice, retaining any fully reversed predecessors."""
from collections import Counter, defaultdict
from contextvars import ContextVar
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_purchase_ntg_billing import (
    _acquire_billing_gates, _lock_ntg_source_rows, _linked_invoice_quantities,
    _check_purchase_ntg_document_identity, _quantity_exceeds,
    _FINAL_BOOKING, _is_authorized_final_booking,
    _CORRECTION_CREATE, _CORRECTION_POST, _is_sab_ntg_invoice,
    _is_authorized_ntg_correction_copy,
)
from .sab_purchase_ntg_invoice_draft import (
    _approved_sale_rows, _same_number, _check_separate_ntg_document, _check_separate_ntg_ledger,
    _check_separate_ntg_final_history, _check_draft_amounts, _ntg_remaining_pairs, _checked_delivery_headers,
)
from .sab_purchase_ntg_overview import _review_overview_status
from .sab_purchase_ntg_scope import invoice_customer_matches


_FINAL_FIELD = 'sab_purchase_ntg_final_origin_id'
_FINAL_GENERATION = 'sab_purchase_ntg_final_generation'
_FINAL_CREATE = ContextVar('sab_purchase_ntg_final_create', default=None)
_FINAL_REOPEN = ContextVar('sab_purchase_ntg_final_reopen', default=None)
_CORRECTION_REOPEN = ContextVar('sab_purchase_ntg_correction_reopen', default=None)
_CORRECTION_FIELD = 'sab_purchase_ntg_correction_of_id'
_HISTORY_GROUPS = 'account.group_account_invoice,base.group_system'
_HISTORY_MOVE_PATHS = ('sab_purchase_ntg_final_move_ids',
    'sab_purchase_ntg_review_ids.sab_purchase_ntg_separate_move_ids',
    'order_line.invoice_lines.move_id', 'sab_purchase_ntg_review_ids.order_line.invoice_lines.move_id')
_HISTORY_MOVE_FIELDS = ('state', 'move_type', 'payment_state', 'company_id', 'currency_id',
    'partner_id.commercial_partner_id', 'amount_untaxed', 'invoice_line_ids',
    'invoice_line_ids.display_type', 'invoice_line_ids.price_subtotal', 'invoice_line_ids.sale_line_ids',
    'invoice_line_ids.sale_line_ids.order_id', 'invoice_line_ids.sale_line_ids.sab_calculation_source_line_id')
_HISTORY_DEPENDS = tuple(
    path + suffix + field
    for path in _HISTORY_MOVE_PATHS
    for suffix in ('.', '.reversal_move_ids.')
    for field in _HISTORY_MOVE_FIELDS)


def _ntg_correction_lines(move):
    """Compare native business rows, preserving the original allocation."""
    result = Counter()
    for row in move.invoice_line_ids:
        if row.display_type not in (False, 'product'):
            if row.sale_line_ids or not move.currency_id.is_zero(row.price_subtotal):
                raise ValidationError(_('Schlussrechnungskorrektur: Unerwartete Belegposition.'))
            continue
        numbers = (row.quantity, row.price_unit, row.discount, row.price_subtotal, row.price_total)
        if row.sab_delivery_charge:
            order = row.sab_charge_slip_ids.sab_dispatch_order_id
            row._sab_check_delivery_charge(order)
            key = ('delivery', tuple(sorted(row.sab_charge_slip_ids.ids)))
        else:
            key = row.sale_line_ids.id if len(row.sale_line_ids) == 1 else False
        if not key or not all(isfinite(v) for v in numbers):
            raise ValidationError(_('Schlussrechnungskorrektur: Nicht eindeutige oder ungültige Rechnungsposition.'))
        result[(key, row.product_id.id, row.product_uom_id.id,
                row.account_id.id, tuple(sorted(row.tax_ids.ids)), bool(row.is_downpayment),
                tuple(sorted((row.analytic_distribution or {}).items())), *numbers)] += 1
    if not result:
        raise ValidationError(_('Schlussrechnungskorrektur: Keine eindeutigen Rechnungspositionen.'))
    return result


def _check_ntg_sibling_receipt(source, sibling, review):
    """A different posted installment may coexist with a correction, never an unknown refund."""
    rows = sibling.invoice_line_ids.filtered(lambda row: row.display_type in (False, 'product'))
    if (sibling.state != 'posted' or sibling.move_type != 'out_invoice'
            or sibling.sab_purchase_ntg_draft_review_id != review
            or sibling.company_id != source.company_id or sibling.currency_id != source.currency_id
            or sibling.partner_id != source.partner_id or sibling.sab_purchase_ntg_final_origin_id
            or sibling.sab_purchase_ntg_correction_of_id or sibling.reversed_entry_id
            or not rows or rows.sale_line_ids.order_id != review
            or any(len(row.sale_line_ids) != 1 or row.is_downpayment for row in rows)):
        raise ValidationError(_('Nachtragsberichtigung: Weitere Teilrechnung nicht eindeutig gebucht.'))
    credits = sibling.sab_purchase_ntg_correction_ids
    actual = sibling.env['account.move'].sudo().search([
        ('reversed_entry_id', '=', sibling.id), ('state', '!=', 'cancel')])
    if actual != credits:
        raise ValidationError(_('Nachtragsberichtigung: Weitere Gutschriften zuerst klären.'))
    if credits:
        if (len(credits) != 1 or credits.state != 'posted'
                or credits.sab_purchase_ntg_correction_of_id != sibling
                or credits.reversed_entry_id != sibling or credits.move_type != 'out_refund'
                or credits.company_id != sibling.company_id or credits.currency_id != sibling.currency_id
                or credits.partner_id != sibling.partner_id
                or credits.partner_shipping_id != sibling.partner_shipping_id
                or credits.fiscal_position_id != sibling.fiscal_position_id
                or credits.invoice_currency_rate != sibling.invoice_currency_rate
                or credits.sab_purchase_ntg_final_origin_id or credits.sab_purchase_ntg_draft_review_id
                or credits.auto_post != 'no' or credits.transaction_ids or not (credits.ref or '').strip()
                or _ntg_correction_lines(sibling) != _ntg_correction_lines(credits)
                or sibling.currency_id.compare_amounts(sibling.amount_untaxed, credits.amount_untaxed)
                or sibling.currency_id.compare_amounts(sibling.amount_total, credits.amount_total)):
            raise ValidationError(_('Nachtragsberichtigung: Andere Teilrechnung nicht vollständig berichtigt.'))
    return credits


def _check_final_generation_order(moves):
    ordered = moves.sorted('sab_purchase_ntg_final_generation')
    if ordered.mapped('sab_purchase_ntg_final_generation') != list(range(1, len(ordered) + 1)):
        raise ValidationError(_('Schlussrechnung: Lückenhafte oder doppelte Belegfolge.'))
    return ordered


def _check_reissued_final_pair(origin, move, reader_env):
    credits = move.sab_purchase_ntg_correction_ids
    actual = move.env['account.move'].sudo().search([('reversed_entry_id', '=', move.id)])
    (move | credits | actual).with_env(reader_env).check_access('read')
    (move | credits | actual).invoice_line_ids.with_env(reader_env).check_access('read')
    if (move.state != 'posted' or move.move_type != 'out_invoice'
            or move.sab_purchase_ntg_final_origin_id != origin
            or move.sab_purchase_ntg_draft_review_id or move.sab_purchase_ntg_correction_of_id
            or move.reversed_entry_id or move.auto_post != 'no' or move.transaction_ids
            or len(credits) != 1 or credits != actual):
        raise ValidationError(_('Schlussrechnung: Nur eindeutig vollständig berichtigte Vorgänger sind zulässig.'))
    credit = credits
    if (credit.state != 'posted' or credit.move_type != 'out_refund'
            or credit.sab_purchase_ntg_correction_of_id != move or credit.reversed_entry_id != move
            or credit.sab_purchase_ntg_final_origin_id or credit.sab_purchase_ntg_draft_review_id
            or credit.company_id != move.company_id or credit.currency_id != move.currency_id
            or credit.partner_id != move.partner_id or credit.partner_shipping_id != move.partner_shipping_id
            or credit.fiscal_position_id != move.fiscal_position_id
            or credit.invoice_currency_rate != move.invoice_currency_rate
            or credit.auto_post != 'no' or credit.transaction_ids or not (credit.ref or '').strip()
            or _ntg_correction_lines(move) != _ntg_correction_lines(credit)
            or move.currency_id.compare_amounts(move.amount_untaxed, credit.amount_untaxed)
            or move.currency_id.compare_amounts(move.amount_total, credit.amount_total)):
        raise ValidationError(_('Schlussrechnung: Vorgänger nicht vollständig und positionsgleich berichtigt.'))
    return move | credit


def _checked_final_chain(origin, moves, reader_env):
    """Select the sole current invoice; all predecessors must net to zero exactly."""
    moves = _check_final_generation_order(moves.sudo())
    moves.with_env(reader_env).check_access('read')
    if any(move.sab_purchase_ntg_final_origin_id != origin
           or move.company_id != origin.company_id or move.currency_id != origin.currency_id
           or move.move_type != 'out_invoice' or move.state not in ('draft', 'posted', 'cancel')
           or move.sab_purchase_ntg_draft_review_id or move.sab_purchase_ntg_correction_of_id
           or move.reversed_entry_id for move in moves):
        raise ValidationError(_('Schlussrechnung: Nicht eindeutig zugeordnete Belegfolge.'))
    past = moves.browse()
    for previous in moves[:-1]:
        past |= _check_reissued_final_pair(origin, previous, reader_env)
    if past:
        (moves | past).invoice_line_ids.sale_line_ids.with_env(reader_env).check_access('read')
    return moves[-1:], past


def _verified_final_history(origin, history, reader_env):
    """Only exact fully reversed final pairs may be excluded from a separate ledger."""
    history = history.sudo()
    verified = history.browse()
    for move in history.filtered(lambda move: move.move_type == 'out_invoice'):
        verified |= _check_reissued_final_pair(origin, move, reader_env)
    if verified != history:
        raise ValidationError(_('Nachtragsberichtigung: Schlussrechnungshistorie nicht vollständig belegt.'))
    return verified


def _lock_final_history_rows(env, moves):
    # The origin billing gate is already held by the caller.
    documents = moves | moves.sab_purchase_ntg_correction_ids
    if documents:
        env.cr.execute('SELECT id FROM account_move WHERE id IN %s ORDER BY id FOR UPDATE',
                       [tuple(documents.ids)])
        env.cr.execute('SELECT id FROM account_move_line WHERE move_id IN %s ORDER BY id FOR UPDATE',
                       [tuple(documents.ids)])
        env.invalidate_all(flush=False)


def _has_completed_sab_delivery(origin):
    """Keep regular non-SAB orders outside the optional final invoice workflow."""
    from .sab_ntg_delivery import _order_delivery_problem
    deliveries = origin.env['stock.picking'].sudo().search([
        ('sab_dispatch_order_id', '=', origin.id), ('company_id', '=', origin.company_id.id),
        ('state', '=', 'done'), ('return_id', '=', False)])
    return bool(deliveries and all(doc._sab_booked_delivery_day() for doc in deliveries)
                and not _order_delivery_problem(origin))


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


def _validate_final_draft(move, expected, *, charge=None):
    """Require exact native source identities, quantities, and residual net values."""
    nets = defaultdict(float)
    quantities = defaultdict(float)
    transport = move.invoice_line_ids.filtered(lambda r: r.sab_delivery_charge or r.sab_charge_slip_ids)
    if len(transport) != int(bool(charge)):
        raise ValidationError(_('Transportkosten fehlen oder wurden doppelt angesetzt.'))
    extra_net = 0.0
    if charge:
        extra_net = transport._sab_check_delivery_charge(charge['slips'].sab_dispatch_order_id, charge)
    for row in move.invoice_line_ids - transport:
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
    if (move.currency_id.compare_amounts(move.amount_untaxed, extra_net + sum(x[2] for x in expected.values())) != 0
            or move.currency_id.compare_amounts(move.amount_total, 0) < 0):
        raise ValidationError(_('Schlussrechnung: Gesamtsumme oder negativer Restbetrag bitte prüfen.'))

    # Odoo allows manual tax totals even with unchanged prices and tax IDs.
    # Recalculate from the invoice lines with the company's own rounding policy.
    base_lines, _tax_lines = move._get_rounded_base_and_tax_lines(round_from_tax_lines=False)
    totals = move.env['account.tax']._get_tax_totals_summary(
        base_lines=base_lines, currency=move.currency_id, company=move.company_id,
        cash_rounding=move.invoice_cash_rounding_id)
    if (move.currency_id.compare_amounts(move.amount_tax, totals['tax_amount_currency'])
            or move.currency_id.compare_amounts(move.amount_total, totals['total_amount_currency'])):
        raise ValidationError(_('Steuerbetrag oder Bruttosumme weicht von der Neuberechnung ab.'))


def _ntg_history_net(origin, orders, moves):
    """Signed posted net of exact native documents, never a receivable balance."""
    currency = origin.currency_id
    if any(order.currency_id != currency for order in orders):
        raise ValidationError(_('Abrechnungshistorie: Abweichende Auftragswährung.'))
    total = 0.0
    for move in moves:
        if move.payment_state == 'invoicing_legacy':
            raise ValidationError(_('Abrechnungshistorie: Legacy-Beleg zuerst zuordnen.'))
        if move.state != 'posted':
            continue
        if (move.company_id != origin.company_id or move.currency_id != currency
                or move.move_type not in ('out_invoice', 'out_refund')
                or not invoice_customer_matches(origin, move)):
            raise ValidationError(_('Abrechnungshistorie: Abweichende Belegkonditionen.'))
        subtotal = 0.0
        business_rows = 0
        for row in move.invoice_line_ids:
            if row.display_type not in (False, 'product'):
                if not isfinite(row.price_subtotal) or not currency.is_zero(row.price_subtotal):
                    raise ValidationError(_('Abrechnungshistorie: Nicht zuordenbare Belegzeile.'))
                continue
            if row.sab_delivery_charge or row.sab_charge_slip_ids:
                subtotal += row._sab_check_delivery_charge(origin)
                continue
            line = row.sale_line_ids
            if len(line) != 1 or line.order_id not in orders or not isfinite(row.price_subtotal):
                raise ValidationError(_('Abrechnungshistorie: Nicht eindeutig zugeordnete Rechnungsposition.'))
            review = line.order_id
            if review.sab_purchase_ntg_review:
                snapshot = review.sab_purchase_ntg_approved_snapshot
                entries = snapshot.get('lines') if isinstance(snapshot, dict) else None
                approved_ids = {entry['calculation_line_id'] for entry in entries
                                if isinstance(entry, dict) and type(entry.get('calculation_line_id')) is int} if isinstance(entries, list) else set()
                if line.sab_calculation_source_line_id.id not in approved_ids:
                    raise ValidationError(_('Abrechnungshistorie: Nicht genehmigte oder kopierte Nachtragsposition.'))
            business_rows += 1
            subtotal += row.price_subtotal
        if (not business_rows or not isfinite(move.amount_untaxed)
                or currency.compare_amounts(subtotal, move.amount_untaxed)):
            raise ValidationError(_('Abrechnungshistorie: Nettosumme nicht eindeutig zuordenbar.'))
        total += subtotal if move.move_type == 'out_invoice' else -subtotal
    if not isfinite(total):
        raise ValidationError(_('Abrechnungshistorie: Ungültige Nettosumme.'))
    return currency.round(total)


class SaleOrderPurchaseNtgFinalDraft(models.Model):
    _inherit = 'sale.order'

    sab_purchase_ntg_history_net_available = fields.Boolean(string='Abrechnungshistorie eindeutig lesbar',
        compute='_compute_sab_ntg_history_totals', compute_sudo=False, groups=_HISTORY_GROUPS)
    sab_purchase_ntg_history_posted_net = fields.Monetary(string='Auftrag und Nachträge – gebucht netto',
        currency_field='currency_id', compute='_compute_sab_ntg_history_totals', compute_sudo=False, groups=_HISTORY_GROUPS)
    sab_purchase_ntg_history_delta_available = fields.Boolean(string='Netto-Differenz berechenbar',
        compute='_compute_sab_ntg_history_totals', compute_sudo=False, groups=_HISTORY_GROUPS)
    sab_purchase_ntg_history_basis = fields.Monetary(string='Ursprungsvertrag + dokumentierte NTG netto',
        currency_field='currency_id', compute='_compute_sab_ntg_history_totals', compute_sudo=False, groups=_HISTORY_GROUPS)
    sab_purchase_ntg_history_delta = fields.Monetary(string='Rechnerische Netto-Differenz',
        currency_field='currency_id', compute='_compute_sab_ntg_history_totals', compute_sudo=False, groups=_HISTORY_GROUPS)

    def _sab_ntg_billing_history_scope(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        origin = self.sab_revision_of_id if self.sab_purchase_ntg_review else self
        if not origin or origin.company_id != self.env.company or origin.sab_purchase_ntg_review:
            raise AccessError(_('Bitte einen Ursprungsauftrag der aktiven Firma öffnen.'))
        origin.check_access('read')
        reviews = origin.sudo().sab_purchase_ntg_review_ids.with_env(self.env)
        orders = origin | reviews
        orders.check_access('read')
        if (self not in orders or not origin.sab_project_id or (not reviews and not _has_completed_sab_delivery(origin))
                or any(not review.sab_purchase_ntg_review or review.sab_revision_of_id != origin
                       or review.company_id != origin.company_id or review.sab_project_id != origin.sab_project_id
                       for review in reviews)):
            raise ValidationError(_('Abrechnungshistorie: Uneindeutige Nachtragszuordnung.'))
        # Resolve the full scope under sudo only to avoid silently omitting
        # hidden records. Nothing is returned before the normal access checks.
        full = orders.sudo()
        moves = (full.invoice_ids | full.order_line.invoice_lines.move_id
                 | origin.sudo().sab_purchase_ntg_final_move_ids | reviews.sudo().sab_purchase_ntg_separate_move_ids)
        Move = self.env['account.move'].sudo()
        frontier = moves
        while frontier:
            related = (frontier.sab_purchase_ntg_correction_ids
                       | Move.search([('reversed_entry_id', 'in', frontier.ids)])) - moves
            moves |= related
            frontier = related
        moves = moves.with_env(self.env)
        moves.check_access('read')
        if any(move.company_id != origin.company_id or move.move_type not in ('out_invoice', 'out_refund') for move in moves):
            raise ValidationError(_('Abrechnungshistorie: Fremde Firma oder Belegart.'))
        return origin, orders, moves

    def action_sab_open_ntg_separate_history(self):
        """Show the complete readable separate invoice/reversal scope, not the contract final."""
        origin, orders, moves = self._sab_ntg_billing_history_scope()
        reviews = self if self.sab_purchase_ntg_review else orders - origin
        separate = moves.filtered(lambda move: move.sab_purchase_ntg_draft_review_id in reviews)
        related = separate
        frontier = separate
        while frontier:
            frontier = moves.filtered(lambda move: move.reversed_entry_id in frontier
                                      or move.sab_purchase_ntg_correction_of_id in frontier) - related
            related |= frontier
        return {'type': 'ir.actions.act_window', 'name': _('Separate Nachtragsrechnungen und Berichtigungen'),
                'res_model': 'account.move', 'view_mode': 'list,form', 'target': 'current',
                'views': [(self.env.ref('sab_project.view_account_move_sab_ntg_billing_history_list').id, 'list'), (False, 'form')],
                'domain': [('id', 'in', related.ids)],
                'context': {'create': False, 'edit': False, 'delete': False}}

    def action_sab_open_ntg_billing_history(self):
        _origin, _orders, moves = self._sab_ntg_billing_history_scope()
        return {'type': 'ir.actions.act_window', 'name': _('Abrechnungshistorie – Auftrag und Nachträge'),
                'res_model': 'account.move', 'view_mode': 'list,form', 'target': 'current',
                'views': [(self.env.ref('sab_project.view_account_move_sab_ntg_billing_history_list').id, 'list'), (False, 'form')],
                'domain': [('id', 'in', moves.ids)],
                'context': {'create': False, 'edit': False, 'delete': False}}

    @api.depends('company_id', 'currency_id', 'partner_invoice_id.commercial_partner_id', 'sab_project_id',
        'sab_purchase_ntg_review', 'sab_revision_of_id', 'sab_purchase_ntg_review_ids',
        'sab_purchase_ntg_review_ids.company_id', 'sab_purchase_ntg_review_ids.currency_id',
        'sab_purchase_ntg_review_ids.sab_project_id', 'sab_purchase_ntg_review_ids.sab_revision_of_id',
        'sab_purchase_ntg_review_ids.sab_purchase_ntg_review', 'sab_purchase_ntg_review_ids.sab_purchase_ntg_approved_snapshot',
        'sab_purchase_ntg_open_count', 'sab_purchase_ntg_stale_count', 'sab_purchase_ntg_documented_current_net',
        'order_line.price_subtotal', 'order_line.display_type', 'order_line.is_downpayment',
        'sab_trip_slip_ids.sab_trip_number', 'sab_trip_slip_ids.state', 'sab_later_delivery_price',
        'sab_included_deliveries', 'sab_extra_delivery_price', 'sab_per_slip_delivery',
        *_HISTORY_MOVE_PATHS, *_HISTORY_DEPENDS)
    @api.depends_context('uid', 'company')
    def _compute_sab_ntg_history_totals(self):
        for order in self:
            order.sab_purchase_ntg_history_net_available = False
            order.sab_purchase_ntg_history_posted_net = 0.0
            order.sab_purchase_ntg_history_delta_available = False
            order.sab_purchase_ntg_history_basis = 0.0
            order.sab_purchase_ntg_history_delta = 0.0
            if order.sab_purchase_ntg_review or not order.sab_purchase_ntg_review_ids:
                continue
            try:
                origin, orders, moves = order._sab_ntg_billing_history_scope()
                rows = moves.sudo().invoice_line_ids.with_env(order.env)
                rows.check_access('read')
                rows.sudo().sale_line_ids.with_env(order.env).check_access('read')
                net = _ntg_history_net(origin, orders, moves)
                order.sab_purchase_ntg_history_posted_net = net
                order.sab_purchase_ntg_history_net_available = True
                if origin.sab_purchase_ntg_open_count or origin.sab_purchase_ntg_stale_count:
                    continue
                lines = origin.sudo().order_line.with_env(order.env)
                lines.check_access('read')
                base = sum(line.price_subtotal for line in lines if not line.display_type and not line.is_downpayment)
                approved = origin.sab_purchase_ntg_documented_current_net
                if not all(isfinite(value) and value >= 0 for value in (base, approved)):
                    continue
                if not isfinite(base + approved) or not isfinite(base + approved - net):
                    continue
                basis = origin.currency_id.round(base + approved + origin._sab_trip_extra_net())
                order.sab_purchase_ntg_history_basis = basis
                order.sab_purchase_ntg_history_delta = origin.currency_id.round(basis - net)
                order.sab_purchase_ntg_history_delta_available = True
            except (AccessError, ValidationError):
                continue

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
        ('correction_draft', 'Schlussrechnung – Berichtigungsentwurf'),
        ('correction_cancelled', 'Schlussrechnung – Berichtigungsentwurf storniert'),
        ('corrected', 'Schlussrechnung – vollständig berichtigt'),
        ('not_included', 'Nicht im vorhandenen Schlussrechnungsbeleg enthalten'),
        ('not_included_posted', 'Nicht in gebuchter Schlussrechnung enthalten – separate Abrechnung prüfen'),
        ('review', 'Belegzuordnung prüfen / nicht lesbar')],
        string='Schlussrechnungsstand', compute='_compute_sab_ntg_final_document', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')

    sab_purchase_ntg_separate_move_ids = fields.One2many(
        'account.move', 'sab_purchase_ntg_draft_review_id',
        string='Separate Nachtragsrechnungen', readonly=True, copy=False,
        groups='account.group_account_invoice,base.group_system')
    sab_purchase_ntg_separate_document_id = fields.Many2one('account.move',
        string='Separate Nachtragsrechnung', compute='_compute_sab_ntg_separate_document', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')
    sab_purchase_ntg_separate_document_state = fields.Selection([
        ('none', 'Keine sichtbare separate Nachtragsrechnung'),
        ('draft', 'Separater Prüfentwurf'), ('posted', 'Separat gebucht'),
        ('cancel', 'Separate Rechnung storniert'), ('correction_draft', 'Separater Berichtigungsentwurf'),
        ('correction_cancelled', 'Separater Berichtigungsentwurf storniert'),
        ('corrected', 'Separate Rechnung vollständig berichtigt'),
        ('review', 'Belegzuordnung prüfen / nicht lesbar')],
        string='Separate Nachtragsabrechnung', compute='_compute_sab_ntg_separate_document', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')
    sab_purchase_ntg_separate_correction_document_id = fields.Many2one('account.move',
        string='Separate Nachtragsberichtigung', compute='_compute_sab_ntg_separate_document', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')
    sab_purchase_ntg_correction_document_id = fields.Many2one('account.move',
        string='Schlussrechnungsberichtigung', compute='_compute_sab_ntg_final_document', compute_sudo=False,
        groups='account.group_account_invoice,base.group_system')

    def _sab_visible_ntg_separate_document(self):
        self.ensure_one()
        empty = self.env['account.move'].browse()
        try:
            self.check_access('read')
            if not self.sab_purchase_ntg_review:
                return empty, 'none'
            origin = self.sab_revision_of_id
            if not origin or self.company_id != self.env.company or origin.company_id != self.company_id:
                return empty, 'review'
            origin.check_access('read')
            moves = self.sab_purchase_ntg_separate_move_ids
            moves.check_access('read')
            if not moves:
                return empty, 'none'
            if (any(move.sab_purchase_ntg_draft_review_id != self
                    or move.company_id != self.company_id or move.move_type != 'out_invoice'
                    or move.state not in ('draft', 'posted', 'cancel')
                    or move.sab_purchase_ntg_final_origin_id or move.sab_purchase_ntg_correction_of_id
                    for move in moves) or len(moves.filtered(lambda move: move.state == 'draft')) > 1):
                return empty, 'review'
            all_corrections = moves.sab_purchase_ntg_correction_ids
            all_corrections.check_access('read')
            for move in moves:
                if (len(move.sab_purchase_ntg_correction_ids) > 1
                        or any(credit.reversed_entry_id != move or credit.company_id != move.company_id
                               or credit.move_type != 'out_refund' or credit.state not in ('draft', 'posted', 'cancel')
                               or (credit.state == 'cancel' and credit.posted_before)
                               or move.state != 'posted' for credit in move.sab_purchase_ntg_correction_ids)):
                    return empty, 'review'
            pending_correction = moves.filtered(lambda move: any(
                credit.state in ('draft', 'cancel') for credit in move.sab_purchase_ntg_correction_ids))
            moves = (pending_correction or moves).sorted('sab_purchase_ntg_installment_no')[-1:]
            corrections = moves.sab_purchase_ntg_correction_ids
            if corrections:
                if (len(corrections) != 1 or moves.state != 'posted'
                        or corrections.reversed_entry_id != moves or corrections.company_id != moves.company_id
                        or corrections.move_type != 'out_refund'):
                    return empty, 'review'
                if corrections.state == 'posted':
                    return moves, 'corrected'
                if corrections.state == 'draft':
                    return moves, 'correction_draft'
                if corrections.state == 'cancel' and not corrections.posted_before:
                    return moves, 'correction_cancelled'
                return empty, 'review'
            return moves, moves.state
        except AccessError:
            return empty, 'review'

    @api.depends('company_id', 'sab_purchase_ntg_review', 'sab_revision_of_id',
        'sab_revision_of_id.company_id', 'sab_purchase_ntg_separate_move_ids',
        'sab_purchase_ntg_separate_move_ids.state', 'sab_purchase_ntg_separate_move_ids.move_type',
        'sab_purchase_ntg_separate_move_ids.company_id',
        'sab_purchase_ntg_separate_move_ids.sab_purchase_ntg_final_origin_id',
        'sab_purchase_ntg_separate_move_ids.sab_purchase_ntg_correction_of_id',
        'sab_purchase_ntg_separate_move_ids.sab_purchase_ntg_correction_ids.state',
        'sab_purchase_ntg_separate_move_ids.sab_purchase_ntg_correction_ids.posted_before',
        'sab_purchase_ntg_separate_move_ids.sab_purchase_ntg_correction_ids.reversed_entry_id',
        'sab_purchase_ntg_separate_move_ids.sab_purchase_ntg_correction_ids.company_id',
        'sab_purchase_ntg_separate_move_ids.sab_purchase_ntg_correction_ids.move_type')
    @api.depends_context('uid', 'company')
    def _compute_sab_ntg_separate_document(self):
        for order in self:
            move, state = order._sab_visible_ntg_separate_document()
            order.sab_purchase_ntg_separate_document_id = move
            order.sab_purchase_ntg_separate_document_state = state
            order.sab_purchase_ntg_separate_correction_document_id = (
                move.sab_purchase_ntg_correction_ids if state in ('correction_draft', 'correction_cancelled', 'corrected') else False)

    sab_purchase_ntg_residual_note = fields.Text(string='Offene genehmigte NTG-Restmengen',
        compute='_compute_sab_purchase_ntg_residual_note', compute_sudo=False, groups=_HISTORY_GROUPS)

    def _sab_ntg_residual_scope(self):
        self.ensure_one()
        origin, orders, moves = self._sab_ntg_billing_history_scope()
        if not self.sab_purchase_ntg_review or self.sab_revision_of_id != origin:
            raise ValidationError(_('Bitte einen technischen Nachtrag öffnen.'))
        separate, status = self._sab_visible_ntg_separate_document()
        finals = origin.sudo().sab_purchase_ntg_final_move_ids.with_env(self.env)
        finals.check_access('read')
        late = bool(finals and all(move.state == 'posted' for move in finals))
        if (status not in ('posted', 'corrected', 'cancel') or not separate or separate not in moves
                or (not late and (len(finals) > 1 or any(move.state != 'draft' for move in finals)))
                or _review_overview_status(self.sudo(), origin.sudo()) != 'documented'):
            raise ValidationError(_('Keine eindeutig offene separate Nachtragsrechnung.'))
        self.sudo().order_line.with_env(self.env).check_access('read')
        pairs = _approved_sale_rows(self.sudo())
        if late:
            # Preview only: creation and posting revalidate the complete final
            # chain under the billing gate. No posted final may contain this NTG.
            _check_separate_ntg_final_history(
                self.env['account.move'], origin.sudo(), self.sudo(), pairs, lock=False)
        allowed_final = finals.browse() if late else finals
        balances, _settled = _check_separate_ntg_ledger(
            self.sudo().sab_purchase_ntg_separate_move_ids, origin.sudo(), self.sudo(),
            pairs, self.env, allowed=allowed_final, final=allowed_final)
        rows = []
        for line, entry in pairs:
            qty, net = balances[line.id]
            if qty > 0:
                rows.append(_('%(position)s: genehmigt %(approved)s, separat gebucht %(billed)s, Rest %(rest)s %(unit)s – %(net)s %(currency)s netto',
                    position=entry['lv_position'], approved=entry['quantity'], billed=entry['quantity'] - qty,
                    rest=qty, unit=line.product_uom_id.name, net=net, currency=origin.currency_id.name))
        if not rows:
            raise ValidationError(_('Dieser Nachtrag wurde bereits vollständig separat abgerechnet.'))
        return origin, '\n'.join(rows)

    @api.depends('sab_purchase_ntg_review', 'sab_purchase_ntg_overview_status',
        'sab_purchase_ntg_approved_snapshot', 'sab_purchase_ntg_separate_document_state',
        'sab_purchase_ntg_separate_move_ids.invoice_line_ids.quantity',
        'sab_purchase_ntg_separate_move_ids.invoice_line_ids.price_subtotal',
        'sab_purchase_ntg_separate_move_ids.reversal_move_ids.state',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.state',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.state',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.invoice_line_ids.sale_line_ids.order_id',
        'sab_purchase_ntg_final_document_state',
        'invoice_ids.state', 'order_line.product_uom_qty', 'order_line.price_unit')
    @api.depends_context('uid', 'company')
    def _compute_sab_purchase_ntg_residual_note(self):
        for review in self:
            review.sab_purchase_ntg_residual_note = False
            if not review.sab_purchase_ntg_review:
                continue
            try:
                _origin, note = review._sab_ntg_residual_scope()
                review.sab_purchase_ntg_residual_note = note
            except (AccessError, ValidationError):
                continue

    def action_sab_prepare_ntg_residual_final(self):
        # The preview is never billing authority: recompute and delegate to the
        # existing locked, exact contract and full-history validation.
        origin, _note = self._sab_ntg_residual_scope()
        if origin.sudo().sab_purchase_ntg_final_move_ids.filtered(lambda move: move.state == 'posted'):
            raise ValidationError(_('Die Schlussrechnung bleibt unverändert. Bitte eine separate Nachtragsrechnung über die Restmengen vorbereiten.'))
        return origin.action_sab_prepare_ntg_final_draft()

    def action_sab_prepare_ntg_reissued_final(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        _move, status = self._sab_visible_ntg_separate_document()
        origin = self.sab_revision_of_id
        if status != 'corrected' or not origin:
            raise ValidationError(_('Nur vollständig gebuchte separate Berichtigungen können erneut in der Schlussrechnung geprüft werden.'))
        origin.check_access('read')
        _final, final_status = origin._sab_visible_ntg_final_document()
        if final_status not in ('none', 'draft'):
            raise ValidationError(_('Eine bereits gebuchte oder berichtigte Schlussrechnung wird nicht neu ausgestellt.'))
        return origin.action_sab_prepare_ntg_final_draft()

    def action_sab_open_ntg_separate_document(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        move, state = self._sab_visible_ntg_separate_document()
        if not move:
            raise ValidationError(_('Keine eindeutig zugeordnete, lesbare separate Nachtragsrechnung vorhanden.'))
        return self._sab_ntg_invoice_draft_action(move)

    def action_sab_open_ntg_separate_correction_document(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        move, state = self._sab_visible_ntg_separate_document()
        if not move or state not in ('correction_draft', 'correction_cancelled', 'corrected'):
            raise ValidationError(_('Keine eindeutig zugeordnete, lesbare Nachtragsberichtigung vorhanden.'))
        correction = move.sab_purchase_ntg_correction_ids
        correction.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Nachtragsrechnungsberichtigung'),
                'res_model': 'account.move', 'res_id': correction.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}

    def action_sab_open_ntg_correction_document(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        move, state = self._sab_visible_ntg_final_document()
        if not move or state not in ('correction_draft', 'correction_cancelled', 'corrected'):
            raise ValidationError(_('Keine eindeutig zugeordnete, lesbare Schlussrechnungsberichtigung vorhanden.'))
        correction = move.sab_purchase_ntg_correction_ids
        correction.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Schlussrechnungsberichtigung'),
                'res_model': 'account.move', 'res_id': correction.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}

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
            full = origin.sudo().sab_purchase_ntg_final_move_ids
            moves, _past = _checked_final_chain(origin.sudo(), full, self.env)
            if not moves:
                return empty, 'none'
            moves = moves.with_env(self.env)
            if self.sab_purchase_ntg_review:
                lines = moves.invoice_line_ids
                lines.check_access('read')
                sales = lines.sale_line_ids
                sales.check_access('read')
                if self not in sales.order_id:
                    corrections = moves.sab_purchase_ntg_correction_ids
                    corrections.check_access('read')
                    if moves.state == 'posted' and not corrections:
                        return empty, 'not_included_posted'
                    return empty, 'not_included'
            corrections = moves.sab_purchase_ntg_correction_ids
            corrections.check_access('read')
            if corrections and moves.state == 'posted':
                if (len(corrections) != 1 or corrections.reversed_entry_id != moves
                        or corrections.company_id != moves.company_id or corrections.move_type != 'out_refund'):
                    return empty, 'review'
                if corrections.state == 'posted':
                    return moves, 'corrected'
                if corrections.state == 'draft':
                    return moves, 'correction_draft'
                if corrections.state == 'cancel' and not corrections.posted_before:
                    return moves, 'correction_cancelled'
                return empty, 'review'
            return moves, moves.state
        except (AccessError, ValidationError):
            return empty, 'review'

    @api.depends('company_id', 'sab_purchase_ntg_review', 'sab_revision_of_id',
        'sab_revision_of_id.company_id', 'sab_purchase_ntg_final_move_ids',
        'sab_purchase_ntg_final_move_ids.sab_purchase_ntg_final_generation',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.sab_purchase_ntg_final_generation',
        'sab_purchase_ntg_final_move_ids.state', 'sab_purchase_ntg_final_move_ids.move_type',
        'sab_purchase_ntg_final_move_ids.company_id', 'sab_revision_of_id.sab_purchase_ntg_final_move_ids',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.state',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.move_type',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.company_id',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.invoice_line_ids.sale_line_ids.order_id',
        'sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.state',
        'sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.posted_before',
        'sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.reversed_entry_id',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.state',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.posted_before',
        'sab_revision_of_id.sab_purchase_ntg_final_move_ids.sab_purchase_ntg_correction_ids.reversed_entry_id')
    @api.depends_context('uid', 'company')
    def _compute_sab_ntg_final_document(self):
        for order in self:
            move, state = order._sab_visible_ntg_final_document()
            order.sab_purchase_ntg_final_document_id = move
            order.sab_purchase_ntg_final_document_state = state
            order.sab_purchase_ntg_correction_document_id = (
                move.sab_purchase_ntg_correction_ids if state in ('correction_draft', 'correction_cancelled', 'corrected') else False)

    def action_sab_open_ntg_final_document(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        move, state = self._sab_visible_ntg_final_document()
        if not move:
            raise ValidationError(_('Kein eindeutig zugeordneter, lesbarer Schlussrechnungsbeleg vorhanden.'))
        return self._sab_ntg_final_draft_action(move)

    def action_sab_resume_cancelled_ntg_final(self):
        """Explicitly reopen only a never-posted final draft; verify it atomically."""
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        if (self.sab_purchase_ntg_review or self.state != 'sale'
                or self.sab_offer_release_state != 'released' or not self.sab_project_id
                or self.company_id != self.env.company):
            raise ValidationError(_('Bitte einen beauftragten SAB-P-Ursprungsauftrag der aktiven Firma öffnen.'))
        with self.env.cr.savepoint():
            self.env.flush_all()
            reviews = self.sudo().sab_purchase_ntg_review_ids
            locked_ids = reviews.ids
            (self | self.browse(locked_ids))._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, self.ids)
            self.env.invalidate_all(flush=False)
            if set(self.sudo().sab_purchase_ntg_review_ids.ids) != set(locked_ids):
                raise ValidationError(_('Nachtragsstand wurde geändert. Bitte erneut öffnen.'))
            finals = self.sudo().sab_purchase_ntg_final_move_ids
            _lock_final_history_rows(self.env, finals)
            current, _past = _checked_final_chain(self.sudo(), finals, self.env)
            if not current:
                raise ValidationError(_('Kein eindeutig zugeordneter Schlussrechnungsentwurf vorhanden.'))
            move = current.with_env(self.env)
            move.check_access('write')
            self.env.cr.execute('SELECT id FROM account_move WHERE id = %s FOR UPDATE', [move.id])
            self.env.cr.execute('SELECT id FROM account_move_line WHERE move_id = %s ORDER BY id FOR UPDATE', [move.id])
            self.env.invalidate_all(flush=False)
            if (move.sab_purchase_ntg_final_origin_id != self or move.company_id != self.company_id
                    or move.move_type != 'out_invoice' or move.posted_before
                    or move.sab_purchase_ntg_draft_review_id or move.sab_purchase_ntg_correction_of_id
                    or move.reversed_entry_id or move.sudo().sab_purchase_ntg_correction_ids
                    or self.env['account.move'].sudo().search_count([('reversed_entry_id', '=', move.id)])
                    or move.auto_post != 'no' or move.transaction_ids or move.state not in ('cancel', 'draft')):
                raise ValidationError(_('Nur ein nie gebuchter, eindeutig zugeordneter Schlussrechnungsentwurf ohne Gegenbelege kann wieder geöffnet werden.'))
            if move.state == 'cancel':
                token = _FINAL_REOPEN.set((self.env.cr, self.env.uid, move.id))
                try:
                    move.button_draft()
                finally:
                    _FINAL_REOPEN.reset(token)
            if move.state != 'draft':
                raise ValidationError(_('Der Schlussrechnungsentwurf konnte nicht geöffnet werden.'))
            action = self.action_sab_prepare_ntg_final_draft()
            if action.get('res_id') != move.id or move.state != 'draft':
                raise ValidationError(_('Der Schlussrechnungsentwurf hat sich geändert.'))
            return action

    def action_sab_prepare_ntg_final_draft(self):
        return self._sab_prepare_ntg_final_draft(reissue=False)

    def action_sab_reissue_ntg_final(self):
        """Explicit replacement after a full posted reversal; never reset old moves."""
        return self._sab_prepare_ntg_final_draft(reissue=True)

    def _sab_prepare_ntg_final_draft(self, *, reissue):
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
            if not reviews and not _has_completed_sab_delivery(origin):
                raise ValidationError(_('Schlussrechnung ohne Nachträge erst nach vollständiger bestätigter Auslieferung möglich.'))
            finals = Move.sudo().search([(_FINAL_FIELD, '=', self.id)])
            _lock_final_history_rows(self.env, finals)
            existing, prior_history = _checked_final_chain(origin, finals, self.env)
            if reissue:
                if not existing:
                    raise ValidationError(_('Keine gebuchte und vollständig berichtigte Schlussrechnung vorhanden.'))
                if existing.state == 'posted' and existing.sab_purchase_ntg_correction_ids:
                    prior_history |= _check_reissued_final_pair(origin, existing, self.env)
                    existing = Move.sudo().browse()
                elif not prior_history or existing.state not in ('draft', 'posted'):
                    raise ValidationError(_('Eine neue Schlussrechnung ist erst nach vollständiger gebuchter Berichtigung zulässig.'))
            if existing and existing.state == 'posted':
                posted = Move.browse(existing.id)
                posted.check_access('read')
                return self._sab_ntg_final_draft_action(posted)
            origin._sab_check_started_delivery_for_final()
            origin._sab_check_offer_header_billing_total()
            self.browse(reviews.ids).check_access('read')
            rows = reviews.sab_purchase_ntg_source_ids | reviews.sab_calculation_line_ids.sab_increase_material_id
            _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
            pairs = []
            separate_balances = {}
            settled_history = {}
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
                review_pairs = _approved_sale_rows(review)
                separate = Move.sudo().search([('sab_purchase_ntg_draft_review_id', '=', review.id)])
                deliveries = (review.invoice_ids | review.order_line.invoice_lines.move_id).filtered(
                    'sab_invoice_cabinet_picking_id')
                if separate or deliveries:
                    _lock_final_history_rows(self.env, separate | deliveries)
                    balances, settled = _check_separate_ntg_ledger(
                        separate, origin, review, review_pairs, self.env, allowed=existing, final=existing,
                        prior_final_history=prior_history)
                    separate_balances.update(balances)
                    settled_history.update({line.id: settled for line, entry in review_pairs})
                for line, entry in review_pairs:
                    if entry['material_id'] in material_ids:
                        raise ValidationError(_('Schlussrechnung: Zusatzmaterial ist mehrfach genehmigt.'))
                    material_ids.add(entry['material_id'])
                    pairs.append((line, entry))
            if not pairs and reviews and not _has_completed_sab_delivery(origin):
                raise ValidationError(_('Keine aktuell genehmigten abrechenbaren Nachträge vorhanden.'))
            if existing:
                existing = Move.browse(existing.id)
                existing.check_access('read')
                if existing.state != 'draft':
                    raise ValidationError(_('Vorhandener Schlussrechnungs-Prüfentwurf ist nicht offen. Bitte zuerst klären.'))
            ordinary = origin.order_line.filtered(lambda line: not line.display_type)
            eligible = ordinary | origin.env['sale.order.line'].browse([line.id for line, _ in pairs])
            self.env['sale.order.line'].browse(eligible.ids).check_access('read')
            history = (origin.invoice_ids | reviews.invoice_ids | prior_history
                       | (origin | reviews).order_line.invoice_lines.move_id) - existing.sudo()
            Move.browse(history.ids).check_access('read')
            if history.filtered(lambda move: move.state == 'draft'):
                raise ValidationError(_('Schlussrechnung: Offene Rechnungs- oder Nachtragsprüfentwürfe zuerst klären; es wird kein Entwurf automatisch gelöscht.'))
            for delivery_bill in history.filtered('sab_invoice_cabinet_picking_id'):
                if delivery_bill.state != 'cancel' or delivery_bill.posted_before:
                    _checked_delivery_headers(delivery_bill, origin)
            for move in history:
                if move.payment_state == 'invoicing_legacy':
                    raise ValidationError(_('Schlussrechnung: Legacy-Rechnung bitte kaufmännisch zuordnen.'))
                if move.state != 'posted':
                    continue
                if move.move_type not in ('out_invoice', 'out_refund'):
                    raise ValidationError(_('Schlussrechnung: Unbekannte Belegart in der Rechnungshistorie.'))
                _check_purchase_ntg_document_identity(origin, move)
                for row in move.invoice_line_ids.filtered(lambda line: line.display_type in (False, 'product')):
                    if row.sab_delivery_charge or row.sab_charge_slip_ids:
                        row._sab_check_delivery_charge(origin)
                        continue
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
                qty, net = separate_balances.get(line.id, (entry['quantity'], entry['net']))
                settled = settled_history.get(line.id, Move.sudo().browse())
                if line.invoice_lines.filtered(lambda row:
                        row.move_id.state != 'cancel' and row.move_id not in existing
                        and row.move_id not in settled and row.move_id not in prior_history):
                    raise ValidationError(_('Schlussrechnung: Nachtragsposition bereits in einer Rechnung verwendet.'))
                if not qty:
                    continue
                expected[line.id] = (line, qty, net)
                commands.append(Command.create(self.env['sale.order.line'].browse(line.id)._prepare_invoice_line(quantity=qty,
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
            slips = self.env['stock.picking']
            charge = slips._sab_delivery_charge(self, final=True, existing=existing)
            if charge and commands:
                commands.append(Command.create(slips._sab_charge_line(charge, len(commands) + 1)))
            if not commands or origin.currency_id.compare_amounts(
                    sum(x[2] for x in expected.values()) + charge.get('net', 0), 0) < 0:
                raise ValidationError(_('Schlussrechnung: Kein positiver oder ausgeglichener Restumfang.'))
            # A settled cabinet on an earlier day is not part of this invoice.
            ntg_cabinets = {line.id: entry.get('cabinet_origin_id') for line, entry in pairs}
            cabinet_ids = {ntg_cabinets[line.id] if line.id in ntg_cabinets
                           else line.sab_calculation_source_line_id.parent_cabinet_id.id
                           for line, qty, net in expected.values()
                           if not line.is_downpayment and not line.sab_generated_freight}
            day = origin._sab_actual_delivery_day(cabinet_ids)
            if day and existing and existing.delivery_date != day:
                raise ValidationError(_('Das Lieferdatum der Schlussrechnung stimmt nicht mit der Auslieferung überein.'))
            if existing:
                if (existing.move_type != 'out_invoice' or existing.company_id != self.company_id
                        or existing.currency_id != self.currency_id or existing.partner_id != self.partner_invoice_id
                        or existing.partner_shipping_id != self.partner_shipping_id
                        or existing.fiscal_position_id != self.fiscal_position_id
                        or existing.invoice_payment_term_id != self.payment_term_id
                        or existing.auto_post != 'no' or existing.transaction_ids):
                    raise ValidationError(_('Schlussrechnungs-Prüfentwurf ist veraltet. Bitte vorhandenen Entwurf prüfen und gegebenenfalls löschen.'))
                _validate_final_draft(existing.sudo(), expected, charge=charge)
                return self._sab_ntg_final_draft_action(existing)
            generation = len(finals) + 1
            values = self._prepare_invoice()
            if day:
                values['delivery_date'] = day
            values.update({'transaction_ids': [Command.clear()], 'state': 'draft', 'auto_post': 'no',
                           'invoice_origin': '%s / NTG' % self.name if pairs else self.name, 'narration': False,
                           _FINAL_FIELD: self.id, _FINAL_GENERATION: generation, 'invoice_line_ids': commands})
            token = _FINAL_CREATE.set((self.env.cr, self.env.uid, self.id, generation))
            try:
                move = Move.with_context({}, allowed_company_ids=[self.company_id.id],
                                         default_move_type='out_invoice').create(values)
            finally:
                _FINAL_CREATE.reset(token)
            if (move.state != 'draft' or move.move_type != 'out_invoice' or move.company_id != self.company_id
                    or move.currency_id != self.currency_id or move.partner_id != self.partner_invoice_id
                    or move.sab_purchase_ntg_final_origin_id != self
                    or move.sab_purchase_ntg_final_generation != generation):
                raise ValidationError(_('Schlussrechnungsentwurf ist nicht eindeutig.'))
            _validate_final_draft(move.sudo(), expected, charge=charge)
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
    sab_purchase_ntg_final_generation = fields.Integer(string='Schlussrechnungsfolge',
        default=1, required=True, readonly=True, copy=False)
    _unique_ntg_final_draft = models.Constraint(
        'UNIQUE(sab_purchase_ntg_final_origin_id, sab_purchase_ntg_final_generation)',
        'Für diese Schlussrechnungsfolge existiert bereits ein Beleg.')
    _positive_ntg_final_generation = models.Constraint(
        'CHECK(sab_purchase_ntg_final_generation > 0)',
        'Die Schlussrechnungsfolge muss positiv sein.')

    sab_purchase_ntg_correction_of_id = fields.Many2one('account.move', string='Berichtigung der SAB-P-Rechnung',
        readonly=True, copy=False, index=True, ondelete='restrict', check_company=True)
    sab_purchase_ntg_correction_ids = fields.One2many('account.move', _CORRECTION_FIELD,
        string='SAB-P-Rechnungsberichtigung', readonly=True, copy=False)
    _unique_ntg_correction = models.Constraint('UNIQUE(sab_purchase_ntg_correction_of_id)',
        'Für diese SAB-P-Rechnung existiert bereits eine Berichtigung.')

    def action_sab_open_ntg_contract_source(self):
        """Navigate back to the exact original order or technical review, without changing it."""
        self.ensure_one()
        self.check_access('read')
        document = self.sab_purchase_ntg_correction_of_id or self
        document.check_access('read')
        if document != self and self.reversed_entry_id != document:
            raise ValidationError(_('Die Berichtigung ist nicht eindeutig zugeordnet.'))
        review = document.sab_purchase_ntg_draft_review_id
        final_origin = document.sab_purchase_ntg_final_origin_id
        if bool(review) == bool(final_origin):
            raise ValidationError(_('Keine eindeutige SAB-P-Abrechnungsgrundlage vorhanden.'))
        source = review or final_origin
        origin, orders, moves = source._sab_ntg_billing_history_scope()
        if (self not in moves or document not in moves or source not in orders
                or self.company_id != origin.company_id or document.company_id != origin.company_id
                or (review and not review.sab_purchase_ntg_review)
                or (final_origin and final_origin != origin)):
            raise ValidationError(_('Die Abrechnungsgrundlage gehört nicht eindeutig zu diesem Beleg.'))
        return {'type': 'ir.actions.act_window', 'name': _('Abrechnungsgrundlage öffnen'),
                'res_model': 'sale.order', 'res_id': source.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}

    def _sab_lock_ntg_correction_scope(self, correction=None):
        self.ensure_one()
        self.check_access('read')
        review = self.sab_purchase_ntg_draft_review_id
        origin = self.sab_purchase_ntg_final_origin_id or review.sab_revision_of_id
        if (not origin or self.company_id != self.env.company or origin.company_id != self.company_id
                or (review and (self.sab_purchase_ntg_final_origin_id or not review.sab_purchase_ntg_review
                                or review.company_id != self.company_id))):
            raise ValidationError(_('Bitte eine eindeutig zugeordnete SAB-P-Rechnung der aktiven Firma öffnen.'))
        origin._sab_check_ntg_invoice_draft_user()
        if review:
            review._sab_check_ntg_invoice_draft_user()
        self.env.flush_all()
        orders = origin.sudo() | review.sudo() | self.sudo().invoice_line_ids.sale_line_ids.order_id
        orders._sab_lock_bom_order()
        _acquire_billing_gates(self.env.cr, orders.ids)
        documents = self.sudo() | (correction.sudo() if correction else self.sudo().browse())
        if self.sab_purchase_ntg_final_origin_id:
            finals = origin.sudo().sab_purchase_ntg_final_move_ids
            documents |= finals | finals.sab_purchase_ntg_correction_ids
        ids = sorted(documents.ids)
        self.env.cr.execute('SELECT id FROM account_move WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(ids)])
        self.env.cr.execute('SELECT id FROM account_move_line WHERE move_id IN %s ORDER BY id FOR UPDATE', [tuple(ids)])
        self.env.invalidate_all(flush=False)
        if self.state != 'posted' or self.move_type != 'out_invoice':
            raise ValidationError(_('Nur gebuchte Schlussrechnungen können berichtigt werden.'))

    def _sab_validate_ntg_correction(self, correction, *, allowed_final=None, allowed_final_credit=None,
                                     allowed_separate_draft=None, allowed_final_history=None, allowed_deliveries=None):
        self.ensure_one()
        correction.ensure_one()
        source, credit = self.sudo(), correction.sudo()
        empty = self.env['account.move'].sudo().browse()
        allowed_final = allowed_final.sudo() if allowed_final else empty
        allowed_final_credit = allowed_final_credit.sudo() if allowed_final_credit else empty
        allowed_separate_draft = allowed_separate_draft.sudo() if allowed_separate_draft else empty
        allowed_final_history = allowed_final_history.sudo() if allowed_final_history else empty
        allowed_deliveries = allowed_deliveries.sudo() if allowed_deliveries else empty
        if (source.state != 'posted' or source.move_type != 'out_invoice'
                or credit.move_type != 'out_refund' or credit.reversed_entry_id != source
                or credit.sab_purchase_ntg_correction_of_id != source
                or credit.sab_purchase_ntg_final_origin_id or credit.sab_purchase_ntg_draft_review_id
                or credit.company_id != source.company_id or credit.currency_id != source.currency_id
                or credit.partner_id != source.partner_id
                or credit.partner_shipping_id != source.partner_shipping_id
                or credit.fiscal_position_id != source.fiscal_position_id
                or credit.invoice_currency_rate != source.invoice_currency_rate
                or credit.auto_post != 'no' or credit.transaction_ids or not (credit.ref or '').strip()):
            raise ValidationError(_('Schlussrechnungskorrektur: Herkunft oder Konditionen stimmen nicht überein.'))
        review = source.sab_purchase_ntg_draft_review_id
        historical_credits = empty
        if review:
            original = review.sab_revision_of_id
            if allowed_deliveries and (credit.state != 'posted' or any(
                    not doc.sab_invoice_cabinet_picking_id or doc.move_type != 'out_invoice'
                    or doc.sab_invoice_cabinet_picking_id.sab_dispatch_order_id != original
                    or doc.company_id != original.company_id or doc.state not in ('draft', 'posted')
                    for doc in allowed_deliveries)):
                raise ValidationError(_('Nachtragsberichtigung: Lieferbelege nicht eindeutig zugeordnet.'))
            if allowed_final_history:
                if (credit.state != 'posted' or allowed_final_history & (allowed_final | allowed_final_credit)):
                    raise ValidationError(_('Nachtragsberichtigung: Historische Schlussrechnungen nur bei gebuchter Berichtigung berücksichtigen.'))
                allowed_final_history = _verified_final_history(original, allowed_final_history, self.env)
                historical_credits |= allowed_final_history.filtered(lambda move: move.move_type == 'out_refund')
            rows = source.invoice_line_ids.filtered(lambda row: row.display_type in (False, 'product'))
            if allowed_final and (len(allowed_final) != 1
                    or allowed_final.sab_purchase_ntg_final_origin_id != original
                    or allowed_final.company_id != source.company_id
                    or allowed_final.move_type != 'out_invoice'
                    or allowed_final.state not in ('draft', 'posted')
                    or review not in allowed_final.invoice_line_ids.sale_line_ids.order_id
                    or allowed_final.sab_purchase_ntg_draft_review_id):
                raise ValidationError(_('Nachtragsberichtigung: Nachfolgende Schlussrechnung nicht eindeutig.'))
            if allowed_final_credit and (not allowed_final or len(allowed_final_credit) != 1
                    or allowed_final_credit.sab_purchase_ntg_correction_of_id != allowed_final
                    or allowed_final_credit.reversed_entry_id != allowed_final
                    or allowed_final_credit.company_id != source.company_id
                    or allowed_final_credit.move_type != 'out_refund'
                    or allowed_final_credit.state not in ('draft', 'posted')
                    or review not in allowed_final_credit.invoice_line_ids.sale_line_ids.order_id):
                raise ValidationError(_('Nachtragsberichtigung: Berichtigung des Nachfolgebelegs nicht eindeutig.'))
            if allowed_separate_draft and (len(allowed_separate_draft) != 1
                    or allowed_separate_draft.state != 'draft'
                    or allowed_separate_draft.sab_purchase_ntg_draft_review_id != review
                    or allowed_separate_draft.company_id != source.company_id
                    or allowed_separate_draft.move_type != 'out_invoice'
                    or allowed_separate_draft.sab_purchase_ntg_final_origin_id
                    or allowed_separate_draft.sab_purchase_ntg_correction_of_id
                    or allowed_separate_draft.reversed_entry_id):
                raise ValidationError(_('Nachtragsberichtigung: Offener Folgentwurf nicht eindeutig.'))
            siblings = (review.sab_purchase_ntg_separate_move_ids - source - allowed_separate_draft).filtered(
                lambda move: move.state != 'cancel')
            for sibling in siblings:
                historical_credits |= _check_ntg_sibling_receipt(source, sibling, review)
            if (source.sab_purchase_ntg_final_origin_id or source.reversed_entry_id
                    or not review.sab_purchase_ntg_review or not original
                    or original.company_id != source.company_id or review.company_id != source.company_id
                    or not rows or rows.sale_line_ids.order_id != review
                    or any(len(row.sale_line_ids) != 1 or row.is_downpayment for row in rows)
                    or (review.invoice_ids - source - credit - siblings - historical_credits - allowed_deliveries
                        - allowed_final - allowed_final_credit - allowed_separate_draft - allowed_final_history).filtered(
                        lambda move: move.state != 'cancel')):
                raise ValidationError(_('Nachtragsberichtigung: Weitere Belege oder unklare historische Positionsherkunft zuerst klären.'))
        elif allowed_final or allowed_final_credit or allowed_separate_draft or allowed_final_history or allowed_deliveries:
            raise ValidationError(_('Nur eine separat vollständig berichtigte Nachtragsrechnung darf einen Nachfolgebeleg haben.'))
        elif source.sab_purchase_ntg_final_origin_id:
            # When this final invoice included a previously reversed separate
            # NTG, the earlier credit must not be mistaken for a second credit
            # of the final invoice. Verify the entire historical pair again.
            origin = source.sab_purchase_ntg_final_origin_id
            latest, prior_history = _checked_final_chain(
                origin, origin.sab_purchase_ntg_final_move_ids, self.env)
            if source != latest:
                if credit.state != 'posted' or credit not in _check_reissued_final_pair(origin, source, self.env):
                    raise ValidationError(_('Historische Schlussrechnung darf nicht erneut berichtigt werden.'))
                return
            historical_credits |= prior_history.filtered(lambda move: move.move_type == 'out_refund')
            reviews = source.invoice_line_ids.sale_line_ids.order_id.filtered(
                lambda order: order.sab_purchase_ntg_review and order.sab_revision_of_id == origin)
            for prior_review in reviews:
                # A final may cover the remainder of an NTG already partly
                # billed by delivery. Revalidate that remainder before allowing
                # its reversal. Never reverse the earlier delivery installments.
                if prior_review.order_line.invoice_lines.move_id.filtered(
                        lambda doc: doc.sab_invoice_cabinet_picking_id and doc.state != 'cancel'):
                    pairs = _approved_sale_rows(prior_review)
                    balances, settled = _check_separate_ntg_ledger(
                        prior_review.sab_purchase_ntg_separate_move_ids, origin, prior_review, pairs, self.env,
                        allowed=source | credit, final=source, final_credit=credit,
                        prior_final_history=prior_history)
                    _check_draft_amounts(source, _ntg_remaining_pairs(pairs, balances),
                        rows=source.invoice_line_ids.filtered(lambda line: prior_review in line.sale_line_ids.order_id))
                    historical_credits |= settled.filtered(lambda doc: doc.move_type == 'out_refund')
                    continue
                prior = prior_review.sab_purchase_ntg_separate_move_ids.filtered(lambda move: move.state != 'cancel')
                prior_credits = empty
                for installment in prior:
                    prior_credits |= _check_ntg_sibling_receipt(source, installment, prior_review)
                if (prior_review.invoice_ids - prior - prior_credits - prior_history - source - credit).filtered(
                        lambda move: move.state != 'cancel'):
                    raise ValidationError(_('Schlussrechnungskorrektur: Frühere Nachtragsbelege nicht eindeutig.'))
                for installment in prior:
                    prior_credit = installment.sab_purchase_ntg_correction_ids
                    if prior_credit:
                        installment._sab_validate_ntg_correction(prior_credit,
                            allowed_final=source, allowed_final_credit=credit,
                            allowed_final_history=prior_history)
                historical_credits |= prior_credits
        # Complete reversal, not a partial refund. Other active linked credits
        # require individual reconciliation.
        other = self.env['account.move'].sudo().search([
            ('reversed_entry_id', '=', source.id), ('id', '!=', credit.id), ('state', '!=', 'cancel')])
        linked = source.invoice_line_ids.sale_line_ids.invoice_lines.move_id
        if other or (linked - credit - allowed_final_credit - historical_credits).filtered(
                lambda move: move.move_type == 'out_refund' and move.state != 'cancel'):
            raise ValidationError(_('Schlussrechnungskorrektur: Weitere Gutschriften zuerst kaufmännisch klären.'))
        if (_ntg_correction_lines(source) != _ntg_correction_lines(credit)
                or source.currency_id.compare_amounts(source.amount_untaxed, credit.amount_untaxed)
                or source.currency_id.compare_amounts(source.amount_total, credit.amount_total)):
            raise ValidationError(_('Schlussrechnungskorrektur: Nur die vollständige betrags- und positionsgleiche Berichtigung ist freigegeben.'))

    def action_sab_resume_cancelled_ntg_correction(self):
        """Reopen only a never-posted full reversal under the existing billing fence."""
        self.ensure_one()
        self.check_access('write')
        source = self.sab_purchase_ntg_correction_of_id
        if not source or not _is_sab_ntg_invoice(source):
            raise ValidationError(_('Bitte eine eindeutig zugeordnete SAB-P-Berichtigung öffnen.'))
        with self.env.cr.savepoint():
            source._sab_lock_ntg_correction_scope(self)
            if (self.sab_purchase_ntg_correction_of_id != source
                    or self.company_id != self.env.company or self.company_id != source.company_id
                    or self.state not in ('cancel', 'draft') or self.posted_before
                    or self.auto_post != 'no' or self.transaction_ids
                    or source.sudo().sab_purchase_ntg_correction_ids != self.sudo()
                    or self.env['account.move'].sudo().search([
                        ('reversed_entry_id', '=', source.id)]) != self.sudo()):
                raise ValidationError(_('Nur ein nie gebuchter, eindeutig zugeordneter Berichtigungsentwurf kann wieder geöffnet werden.'))
            source._sab_validate_ntg_correction(self)
            if self.state == 'cancel':
                token = _CORRECTION_REOPEN.set((self.env.cr, self.env.uid, self.id))
                try:
                    self.button_draft()
                finally:
                    _CORRECTION_REOPEN.reset(token)
            if self.state != 'draft':
                raise ValidationError(_('Der Berichtigungsentwurf konnte nicht geöffnet werden.'))
            source._sab_validate_ntg_correction(self)
            return {'type': 'ir.actions.act_window', 'name': _('SAB-P-Berichtigung'),
                    'res_model': 'account.move', 'res_id': self.id, 'view_mode': 'form',
                    'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}

    def _reverse_moves(self, default_values_list=None, cancel=False):
        if not self.sudo().filtered(_is_sab_ntg_invoice):
            return super()._reverse_moves(default_values_list=default_values_list, cancel=cancel)
        self.ensure_one()
        self.check_access('write')
        if cancel or not default_values_list or len(default_values_list) != 1:
            raise ValidationError(_('SAB-P-Schlussrechnung: Nur eine einzelne Gutschrift als Entwurf erstellen.'))
        values = dict(default_values_list[0])
        if values.get('auto_post', 'no') != 'no' or not (values.get('ref') or '').strip():
            raise ValidationError(_('Bitte eine begründete Gutschrift ohne automatische Buchung erstellen.'))
        with self.env.cr.savepoint():
            self._sab_lock_ntg_correction_scope()
            existing = self.sudo().sab_purchase_ntg_correction_ids
            if existing:
                correction = self.browse(existing.id)
                correction.check_access('read')
                if (correction.state not in ('draft', 'posted', 'cancel')
                        or (correction.state == 'cancel' and correction.posted_before)):
                    raise ValidationError(_('Vorhandene Berichtigung zuerst klären.'))
                self._sab_validate_ntg_correction(correction)
                return correction
            values.update({_CORRECTION_FIELD: self.id, 'auto_post': 'no', 'state': 'draft',
                           'transaction_ids': [Command.clear()]})
            token = _CORRECTION_CREATE.set((self.env.cr, self.env.uid, self.id))
            try:
                correction = super()._reverse_moves(default_values_list=[values], cancel=False)
            finally:
                _CORRECTION_CREATE.reset(token)
            self._sab_validate_ntg_correction(correction)
            if correction.state != 'draft':
                raise ValidationError(_('Berichtigung muss als ungebuchter Entwurf entstehen.'))
            return correction

    @api.model_create_multi
    def create(self, vals_list):
        default_correction = self.env.context.get('default_' + _CORRECTION_FIELD)
        default_reversed = self.env.context.get('default_reversed_entry_id')
        normalized = []
        for vals in vals_list:
            correction_id = vals.get(_CORRECTION_FIELD, default_correction)
            reversed_id = vals.get('reversed_entry_id', default_reversed)
            if correction_id or (reversed_id and _is_sab_ntg_invoice(self.sudo().browse(reversed_id))):
                if (not correction_id or correction_id != reversed_id
                        or _CORRECTION_CREATE.get() != (self.env.cr, self.env.uid, correction_id)
                        or vals.get('move_type') != 'out_refund' or vals.get('auto_post') != 'no'
                        or vals.get('state', 'draft') != 'draft'):
                    raise AccessError(_('Schlussrechnungsberichtigungen nur aus dem ursprünglichen Beleg erstellen.'))
            normalized.append(dict(vals, **{_CORRECTION_FIELD: correction_id or False}))
        vals_list = normalized
        default_origin = self.env.context.get('default_' + _FINAL_FIELD)
        default_generation = self.env.context.get('default_' + _FINAL_GENERATION, 1)
        final_values = []
        for vals in vals_list:
            origin_id = vals.get(_FINAL_FIELD, default_origin)
            generation = vals.get(_FINAL_GENERATION, default_generation)
            if (type(generation) is not int or generation < 1
                    or (not origin_id and generation != 1)
                    or (origin_id and (_FINAL_CREATE.get() != (self.env.cr, self.env.uid, origin_id, generation)
                        or vals.get('state') != 'draft' or vals.get('auto_post') != 'no'))):
                raise AccessError(_('Schlussrechnungsprüfentwürfe werden nur über den Ursprungsauftrag erstellt.'))
            final_values.append(dict(vals, **{_FINAL_FIELD: origin_id or False, _FINAL_GENERATION: generation}))
        return super().create(final_values)

    def write(self, vals):
        if _CORRECTION_FIELD in vals:
            raise AccessError(_('Die Herkunft der Schlussrechnungsberichtigung ist festgeschrieben.'))
        corrections = self.sudo().filtered(_CORRECTION_FIELD)
        if corrections:
            if ('state' in vals and vals['state'] != 'cancel'
                    and corrections.filtered(lambda move: move.state == 'cancel')
                    and (len(self) != 1 or _CORRECTION_REOPEN.get() != (self.env.cr, self.env.uid, self.id))):
                raise ValidationError(_('Stornierte Berichtigungsentwürfe nur über die geprüfte Wiederöffnung zurücksetzen.'))
            if 'reversed_entry_id' in vals or vals.get('auto_post', 'no') != 'no':
                raise ValidationError(_('Berichtigungsherkunft und manuelle Buchung sind festgeschrieben.'))
            if vals.get('state') == 'posted' and (len(self) != 1 or
                    _CORRECTION_POST.get() != (self.env.cr, self.env.uid, self.id)):
                raise ValidationError(_('Bitte die vollständige Berichtigung über die native Rechnungsbuchung bestätigen.'))
            if 'state' in vals and vals['state'] != 'posted' and corrections.filtered(lambda move: move.state == 'posted'):
                raise ValidationError(_('Gebuchte Berichtigungen nicht direkt zurücksetzen.'))
        if vals.get('reversed_entry_id') and _is_sab_ntg_invoice(self.sudo().browse(vals['reversed_entry_id'])):
            raise ValidationError(_('Eine Berichtigung muss aus der ursprünglichen SAB-P-Rechnung erzeugt werden.'))
        if _FINAL_FIELD in vals or _FINAL_GENERATION in vals:
            raise AccessError(_('Die Herkunft und Folge des Schlussrechnungs-Prüfentwurfs sind festgeschrieben.'))
        marked = self.sudo().filtered(_FINAL_FIELD)
        if marked:
            if ('state' in vals and vals['state'] != 'cancel'
                    and marked.filtered(lambda move: move.state == 'cancel')
                    and (len(self) != 1 or _FINAL_REOPEN.get() != (self.env.cr, self.env.uid, self.id))):
                raise ValidationError(_('Stornierte Schlussrechnungsentwürfe nur über die geprüfte Wiederöffnung des Ursprungsauftrags zurücksetzen.'))
            if vals.get('auto_post', 'no') != 'no':
                raise ValidationError(_('Schlussrechnungen mit Nachträgen dürfen nicht automatisch gebucht werden.'))
            if vals.get('state') == 'posted' and not _is_authorized_final_booking(self):
                raise ValidationError(_('Bitte die geprüfte Schlussrechnung über die ausdrückliche Buchungsaktion buchen.'))
            if 'state' in vals and vals['state'] != 'posted' and marked.filtered(lambda move: move.state == 'posted'):
                raise ValidationError(_('Gebuchte Schlussrechnungen mit Nachträgen nicht direkt zurücksetzen. Eine nachvollziehbare Korrektur ist erforderlich.'))
        return super().write(vals)

    def copy_data(self, default=None):
        if self.sudo().filtered(_CORRECTION_FIELD):
            raise ValidationError(_('Schlussrechnungsberichtigungen dürfen nicht dupliziert werden.'))
        if self.sudo().filtered(_FINAL_FIELD):
            if not _is_authorized_ntg_correction_copy(self, default or {}):
                raise ValidationError(_('Schlussrechnungen dürfen nicht dupliziert werden. Nur eine kontrollierte Berichtigung ist zulässig.'))
        return super().copy_data(default)

    def action_sab_book_ntg_final(self):
        self.ensure_one()
        self.check_access('write')
        origin = self.sab_purchase_ntg_final_origin_id
        if not origin or self.company_id != self.env.company:
            raise ValidationError(_('Bitte eine SAB-P-Schlussrechnung der aktiven Firma öffnen.'))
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
        corrections = self.sudo().filtered(lambda move: move.sab_purchase_ntg_correction_of_id
                                          or _is_sab_ntg_invoice(move.reversed_entry_id))
        if not corrections:
            return super()._post(soft=soft)
        self.ensure_one()
        self.check_access('write')
        source = self.sab_purchase_ntg_correction_of_id
        if (not source or soft or self.state != 'draft' or self.auto_post != 'no'
                or (self.date and self.date > fields.Date.context_today(self))):
            raise ValidationError(_('Nur einen geprüften, nicht automatisch oder zukünftig zu buchenden Berichtigungsentwurf bestätigen.'))
        with self.env.cr.savepoint():
            source._sab_lock_ntg_correction_scope(self)
            if (self.state != 'draft' or self.auto_post != 'no'
                    or (self.date and self.date > fields.Date.context_today(self))):
                raise ValidationError(_('Der Berichtigungsentwurf wurde zwischenzeitlich verändert.'))
            source._sab_validate_ntg_correction(self)
            token = _CORRECTION_POST.set((self.env.cr, self.env.uid, self.id))
            try:
                result = super()._post(soft=False)
                if self.state != 'posted':
                    raise ValidationError(_('Native Berichtigungsbuchung nicht abgeschlossen.'))
                source._sab_validate_ntg_correction(self)
            finally:
                _CORRECTION_POST.reset(token)
            return result


class AccountMoveReversalPurchaseNtgFinal(models.TransientModel):
    _inherit = 'account.move.reversal'

    def reverse_moves(self, is_modify=False):
        self.ensure_one()
        if not self.move_ids.sudo().filtered(_is_sab_ntg_invoice):
            return super().reverse_moves(is_modify=is_modify)
        if len(self.move_ids) != 1 or is_modify or not (self.reason or '').strip():
            raise ValidationError(_('SAB-P-Rechnung: Eine begründete vollständige Gutschrift ohne automatische Neuausstellung wählen.'))
        self.check_access('write')
        move = self.move_ids
        values = {'partner_bank_id': False, **self._prepare_default_reversal(move)}
        correction = move._reverse_moves(default_values_list=[values], cancel=False)
        # Reopening an already posted correction must not recompute its bank
        # details or log another reversal on the historical source document.
        if correction.state == 'draft':
            correction._compute_partner_bank_id()
        self.new_move_ids = correction
        return {'name': (_('Nachtragsrechnungsberichtigung') if move.sab_purchase_ntg_draft_review_id
                         else _('Schlussrechnungsberichtigung')), 'type': 'ir.actions.act_window',
                'res_model': 'account.move', 'view_mode': 'form', 'res_id': correction.id,
                'context': {'default_move_type': 'out_refund', 'create': False}}
