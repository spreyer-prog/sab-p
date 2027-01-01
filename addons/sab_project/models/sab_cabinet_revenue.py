"""Read-only, signed allocation of posted sales by original cabinet identity."""
from odoo import _
from odoo.exceptions import ValidationError

from .sab_delivery_statement import _readable, _statement_rows
from .sab_purchase_ntg_final_draft import _ntg_history_net


def _posted_scope(order):
    """Include partial deliveries even before the final-invoice workflow is available."""
    env = order.env
    order._sab_check_ntg_invoice_draft_user()
    if (order.company_id != env.company or order.currency_id != env.company.currency_id
            or order.sab_purchase_ntg_review or not order.sab_project_id
            or order.state not in ('sale', 'done') or order.sab_offer_release_state != 'released'):
        raise ValidationError(_('Für die Auswertung ist ein freigegebener Hauptauftrag in Firmenwährung erforderlich.'))
    order.sab_project_id.check_access('read')
    full = order.sudo()
    if full.sab_purchase_ntg_review_ids:
        orders, moves = order._sab_delivery_statement_scope()
    else:
        # Without revisions the final-invoice scope requires *all* deliveries.
        # Follow native links here as in _project_billing_history, even after the first slip.
        orders = order
        moves = full.invoice_ids | full.order_line.invoice_lines.move_id | full.sab_purchase_ntg_final_move_ids
        frontier = moves
        while frontier:
            frontier = (frontier.sab_purchase_ntg_correction_ids | env['account.move'].sudo().search([
                ('reversed_entry_id', 'in', frontier.ids)])) - moves
            moves |= frontier
        moves = _readable(moves, env)
    posted = moves.filtered(lambda move: move.state == 'posted')
    slips = env['stock.picking'].sudo().search([('sab_dispatch_order_id', '=', order.id)])
    linked = _readable(slips._sab_active_invoice_links(), env)
    if linked.filtered(lambda move: move.state == 'posted') - posted:
        raise ValidationError(_('Gebuchte Lieferscheinrechnung ohne eindeutigen Auftragsbezug.'))
    lines = _readable(posted.sudo().invoice_line_ids, env)
    sales = _readable(lines.sudo().sale_line_ids, env)
    _readable(sales.sudo().sab_calculation_source_line_id, env)
    return orders, posted, bool(moves.filtered(lambda m: m.state == 'draft'))


def _delivery_headers(order, slips):
    """Check all physical links as the requesting user, including grouped deliveries."""
    env = order.env
    moves = _readable(slips.sudo().move_ids, env)
    jobs = _readable(moves.sudo().sab_dispatch_production_id, env)
    boms = _readable(jobs.sudo().bom_id, env)
    headers = _readable(boms.sudo().cabinet_line_id, env)
    if (not moves or any(not slip.move_ids for slip in slips)
            or any(move.state != 'done' or not move.sab_dispatch_production_id for move in moves)
            or any(job.order_id != order or not job.bom_id for job in jobs)
            or any(bom.order_id != order or bom.bom_scope != 'cabinet' or not bom.cabinet_line_id for bom in boms)
            or any(header.order_id != order or header.line_type != 'cabinet' for header in headers)):
        raise ValidationError(_('Der Liefernachweis passt nicht eindeutig zu den Verteilern des Auftrags.'))
    return set(headers.ids)


def _cabinet_id(order, line):
    sale = line.sale_line_ids  # _ntg_history_net requires a single sale line per business row.
    source = sale.sab_calculation_source_line_id
    if sale.is_downpayment or sale.sab_generated_freight or not source:
        return None
    if (not sale.sab_generated_from_calculation or sale.display_type or source.order_id != sale.order_id
            or source.line_type != 'item' or line.product_id != sale.product_id
            or line.product_uom_id != sale.product_uom_id):
        raise ValidationError(_('Rechnungsposition und Kalkulationsursprung stimmen nicht überein.'))
    header = source.parent_cabinet_id
    if not header:
        return None
    header.check_access('read')
    if header.order_id != sale.order_id or header.line_type != 'cabinet':
        raise ValidationError(_('Ungültige Verteilerzuordnung der Kalkulationsposition.'))
    if sale.order_id == order:
        return header.id
    review = sale.order_id
    approved = [entry for entry in review.sab_purchase_ntg_approved_snapshot['lines']
                if isinstance(entry, dict) and entry.get('calculation_line_id') == source.id]
    origin = header.sab_purchase_ntg_origin_line_id
    if (not origin or not review.sab_purchase_ntg_approved_at or len(approved) != 1
            or approved[0].get('cabinet_origin_id') != origin.id):
        raise ValidationError(_('Nachtragsposition und dokumentierter Ursprungsverteiler stimmen nicht überein.'))
    return origin.id


def cabinet_revenue(order, cabinet_ids):
    """Amounts are actual invoice line nets. Complete means allocated, never fully billed."""
    order.ensure_one()
    orders, posted, pending = _posted_scope(order)
    currency = order.currency_id
    cabinets = _readable(order.sudo().sab_calculation_line_ids, order.env).filtered(
        lambda line: line.line_type == 'cabinet')
    amounts = dict.fromkeys(cabinet_ids, 0.0)
    if set(amounts) != set(cabinets.ids):
        raise ValidationError(_('Für die Umsatzzuordnung werden alle Originalverteiler des Auftrags benötigt.'))
    net = _ntg_history_net(order, orders, posted)
    # Reuse the statement's exact reversal check. Never distribute a partial,
    # unverified credit or an invoice spanning multiple orders by percentage.
    statement = _statement_rows(order, posted, complete=True)
    unassigned = 0.0
    complete = True
    for item in statement['rows']:
        move, slips = item['move'], item['deliveries']
        delivered = _delivery_headers(order, slips) if slips else None
        sign = -1 if move.move_type == 'out_refund' else 1
        for line in move.invoice_line_ids:
            if line.display_type not in (False, 'product'):
                continue
            key = _cabinet_id(order, line)
            amount = sign * line.price_subtotal
            if key is None:
                unassigned += amount
                if not currency.is_zero(amount):
                    complete = False
            elif key not in amounts or (delivered is not None and key not in delivered):
                raise ValidationError(_('Rechnungsverteiler passt nicht zum Auftrag oder Lieferschein.'))
            else:
                amounts[key] += amount
    amounts = {key: currency.round(value) for key, value in amounts.items()}
    unassigned = currency.round(unassigned)
    if (currency.compare_amounts(net, statement['net'])
            or currency.compare_amounts(net, sum(amounts.values()) + unassigned)):
        raise ValidationError(_('Die Verteilersummen stimmen nicht mit dem gebuchten Netto überein.'))
    trips, trip_net, trip_pending = order._sab_trip_history()
    if trips & posted:
        raise ValidationError(_('Doppelte Zuordnung einer Transportrechnung.'))
    posted |= trips
    net = currency.round(net + trip_net)
    unassigned = currency.round(unassigned + trip_net)
    complete = complete and not trips
    pending = pending or trip_pending
    return dict(by_cabinet=amounts, net=net, unassigned=unassigned, count=len(posted),
                complete=complete, pending=pending, references=', '.join(posted.mapped('name')))
