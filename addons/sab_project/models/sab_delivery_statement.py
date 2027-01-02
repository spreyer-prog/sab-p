"""Read-only delivery reconciliation. A settled order needs no new account.move."""
from math import isfinite

from odoo import _, models
from odoo.exceptions import AccessError, ValidationError

from .sab_ntg_delivery import _order_delivery_problem
from .sab_purchase_ntg_billing import _linked_invoice_quantities
from .sab_purchase_ntg_final_draft import _ntg_correction_lines, _ntg_history_net
from .sab_purchase_ntg_invoice_draft import _approved_sale_rows, _same_number
from .sab_purchase_ntg_overview import _review_overview_status


def _readable(records, env):
    """Resolve complete sets first, then check every record as the report user."""
    records = records.with_env(env)
    if records:
        records.check_access('read')
    return records


def _statement_rows(order, posted, *, complete=False):
    """Each invoice contributes its totals once, even when it covers many deliveries."""
    currency = order.currency_id
    empty = order.env['stock.picking']
    covered = empty
    rows = []
    reversed_invoices = posted.filtered(lambda m: m.move_type == 'out_refund').reversed_entry_id
    for move in posted.sorted(lambda m: (m.invoice_date or m.date, m.id)):
        credit = move.move_type == 'out_refund'
        source = move.reversed_entry_id if credit else move
        if (not source or source not in posted or source.move_type != 'out_invoice'
                or not move.invoice_date or not move.name or move.name == '/'
                or not all(isfinite(x) for x in (move.amount_untaxed, move.amount_tax, move.amount_total))
                or currency.compare_amounts(move.amount_untaxed + move.amount_tax, move.amount_total)):
            raise ValidationError(_('Rechnungsnummer, Datum, Gutschrift oder Belegsumme bitte prüfen.'))
        if complete and credit and (
                len(posted.filtered(lambda m: m.reversed_entry_id == source)) != 1
                or _ntg_correction_lines(source) != _ntg_correction_lines(move)
                or currency.compare_amounts(source.amount_total, move.amount_total)):
            raise ValidationError(_('Gutschrift und zugehörige Rechnung bitte zuerst vollständig klären.'))
        slips = _readable(source.sudo()._sab_invoice_deliveries(), order.env)
        if not complete and not slips:
            continue
        if any(s.sab_dispatch_order_id != order or s.company_id != order.company_id
               or s.state != 'done' or s.return_id or not s._sab_booked_delivery_day() for s in slips):
            raise ValidationError(_('Die Lieferscheine sind dem Auftrag nicht eindeutig zugeordnet.'))
        if not credit and move not in reversed_invoices:
            if covered & slips:
                raise ValidationError(_('Ein Lieferschein ist mehreren aktiven Rechnungen zugeordnet.'))
            covered |= slips
        sign = -1 if credit else 1
        rows.append({'move': move, 'deliveries': slips, 'net': sign * move.amount_untaxed,
                     'tax': sign * move.amount_tax, 'gross': sign * move.amount_total})
    totals = {key: currency.round(sum(row[key] for row in rows)) for key in ('net', 'tax', 'gross')}
    return dict(totals, rows=rows, covered=covered, currency=currency)


class SaleOrderDeliveryStatement(models.Model):
    _inherit = 'sale.order'

    def _sab_delivery_statement_scope(self):
        self.ensure_one()
        origin, orders, moves = self._sab_ntg_billing_history_scope()
        if (self.company_id != self.env.company or self.sab_purchase_ntg_review or not self.sab_project_id
                or self.state not in ('sale', 'done') or self.sab_offer_release_state != 'released'):
            raise ValidationError(_('Bitte den freigegebenen Hauptauftrag der aktuellen Firma öffnen.'))
        self.sab_project_id.check_access('read')
        if origin != self:
            raise ValidationError(_('Die Abrechnung gehört zu einem anderen Hauptauftrag.'))
        _readable(orders.sudo().order_line, self.env)
        rows = _readable(moves.sudo().invoice_line_ids, self.env)
        _readable(rows.sudo().sale_line_ids, self.env)
        return orders, moves.filtered(lambda m: m.state != 'cancel')

    def _sab_statement_contract_net(self, orders, posted):
        """Check quantities and net per source. Opposite errors must not offset each other."""
        self._sab_check_offer_header_billing_total(by_delivery=True)
        ordinary = self.order_line.filtered(lambda line: not line.display_type)
        expected = {line.id: (line, line.product_uom_qty, line.price_subtotal)
                    for line in ordinary if not line.is_downpayment}
        materials = set()
        for review in (orders - self).sudo():
            status = _review_overview_status(review, self.sudo())
            if status in ('cancelled', 'no_bill'):
                continue
            if status != 'documented':
                raise ValidationError(_('Offene oder geänderte Nachträge bitte zuerst klären.'))
            for line, entry in _approved_sale_rows(review):
                if entry['material_id'] in materials or line.id in expected:
                    raise ValidationError(_('Eine Nachtragsposition ist doppelt zugeordnet.'))
                materials.add(entry['material_id'])
                # Quantity increases are billed only for the additional units.
                expected[line.id] = (line.with_env(self.env), entry['quantity'], entry['net'])
        used = posted.invoice_line_ids.sale_line_ids
        if not expected or set(used.ids) - set(expected) - set(ordinary.filtered('is_downpayment').ids):
            raise ValidationError(_('Die gebuchten Positionen lassen sich dem Vertragsumfang nicht zuordnen.'))
        for line, quantity, net in expected.values():
            billed, _current, amount, _pending = _linked_invoice_quantities(line, posted.browse())
            if (not _same_number(billed, quantity) or not isfinite(net)
                    or self.currency_id.compare_amounts(amount, net)):
                raise ValidationError(_('Es bestehen offene oder abweichende Mengen oder Nettobeträge.'))
        return self.currency_id.round(sum(entry[2] for entry in expected.values()) + self._sab_trip_extra_net())

    def _sab_settled_delivery_statement(self):
        """Revalidate on both the action and direct report requests. Never post or send."""
        self.ensure_one()
        orders, moves = self._sab_delivery_statement_scope()
        if not moves or any(m.state != 'posted' for m in moves):
            raise ValidationError(_('Es fehlen gebuchte Rechnungen oder es ist noch ein Entwurf offen.'))
        problem = _order_delivery_problem(self)
        if problem:
            raise ValidationError(problem)
        slips = _readable(self.env['stock.picking'].sudo().search([
            ('sab_dispatch_order_id', '=', self.id), ('state', '!=', 'cancel')]), self.env)
        _readable(slips.sudo().move_ids, self.env)
        if not slips or any(s.return_id or s.state != 'done' or not s._sab_booked_delivery_day()
                            or s.sab_cabinet_report_review_reason() for s in slips):
            raise ValidationError(_('Rücknahmen oder unvollständige Lieferscheine bitte zuerst prüfen.'))
        if _readable(slips._sab_active_invoice_links(), self.env) - moves:
            raise ValidationError(_('Ein Rechnungsbezug am Lieferschein fehlt in der Abrechnungshistorie.'))
        posted = _ntg_history_net(self, orders, moves)
        contract = self._sab_statement_contract_net(orders, moves)
        result = _statement_rows(self, moves, complete=True)
        if self.currency_id.compare_amounts(posted, contract) or self.currency_id.compare_amounts(result['net'], posted):
            raise ValidationError(_('Der gebuchte Nettobetrag stimmt nicht mit dem Auftrag einschließlich Nachträgen überein.'))
        # A regular final can settle the remaining deliveries without a direct picking link.
        unassigned = slips - result['covered']
        if unassigned:
            finals = moves.filtered(lambda m: m.sab_purchase_ntg_final_origin_id == self) - moves.reversed_entry_id
            if len(finals) != 1:
                raise ValidationError(_('Mindestens ein Lieferschein ist noch keiner gebuchten Rechnung zugeordnet.'))
            for row in result['rows']:
                if row['move'] == finals:
                    row['deliveries'] |= unassigned
                    result['covered'] |= unassigned
        if result['covered'] != slips:
            raise ValidationError(_('Die Rechnungsbezüge decken die Lieferungen nicht eindeutig ab.'))
        return dict(result, contract=contract, remaining=self.currency_id.round(contract - posted))

    def action_sab_print_settled_deliveries(self):
        self._sab_settled_delivery_statement()
        return self.env.ref('sab_project.action_sab_delivery_statement').report_action(self, config=False)


class AccountMoveDeliveryStatement(models.Model):
    _inherit = 'account.move'

    def _sab_prior_delivery_statement(self):
        """The current final is never counted among the prior delivery invoices."""
        self.ensure_one()
        if (self.move_type != 'out_invoice' or self.state == 'cancel' or not self.sab_purchase_ntg_final_origin_id):
            return False
        try:
            move = self.sudo(False)
            move.check_access('read')
            order = move.sab_purchase_ntg_final_origin_id
            orders, moves = order._sab_delivery_statement_scope()
            if move not in moves:
                return False
            prior = (moves - move).filtered(lambda m: m.state == 'posted' and m.reversed_entry_id != move)
            if not prior:
                return False
            _ntg_history_net(order, orders, prior)
            result = _statement_rows(order, prior)
            return result if result['rows'] else False
        except (AccessError, ValidationError):
            # Do not expose hidden/ambiguous documents or break unrelated invoice rendering.
            return False
