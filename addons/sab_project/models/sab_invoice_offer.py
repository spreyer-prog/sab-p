"""Customer presentation only. Keep the accounting and EDI source lines intact."""
from collections import defaultdict
from math import isfinite

from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


def _root(line):
    return line.sab_purchase_ntg_origin_line_id or line


def _row(kind, description, **values):
    return dict(dict(kind=kind, description=description, position='', quantity=0.0, unit='St.',
                     unit_price=0.0, amount=0.0, ntg=False, increase=0.0, base_quantity=0.0,
                     discount=0.0, taxes='', deliveries=''), **values)


def _offer_layout(order, docs, parts, net, *, charge=None, deductions=()):
    """Use only the selected financial rows. The offer supplies text and ordering, never quantities."""
    if len(order) != 1 or not (parts or charge):
        return False
    currency = order.currency_id
    reviews = order.env['sale.order']
    base_net = extra_net = freight_net = 0.0
    for sale, _qty, amount, *_rest in parts:
        if len(sale) != 1 or sale.currency_id != currency:
            return False
        if sale.order_id != order:
            review = sale.order_id
            if (not review.sab_purchase_ntg_review or review.sab_revision_of_id != order
                    or not review.sab_purchase_ntg_approved_at):
                return False
            reviews |= review
            extra_net += amount
        elif sale.sab_generated_freight:
            freight_net += amount
        else:
            base_net += amount
    reviews = reviews.sorted(lambda rec: (rec.sab_purchase_ntg_approved_at, rec.id))
    entries = {entry['calculation_line_id']: entry for review in reviews
               for entry in (review.sab_purchase_ntg_approved_snapshot or {}).get('lines', [])}
    # Copied positions keep the identity of the original. Never merge by article or by label.
    positions, ranks = {}, {}
    for offer in order | reviews:
        position = 0
        for index, line in enumerate(offer.sab_calculation_line_ids.sorted(lambda l: (l.sequence, l.id))):
            key = _root(line).id
            ranks[key] = (line.sequence, index, line.id)
            if line.line_type == 'item':
                position += 1
                positions[key] = str(line.lv_position or line.schematic_reference or position)
    references = defaultdict(list)
    if len(docs) > 1:
        for doc in docs:
            for cabinet in doc.move_ids.sab_dispatch_production_id.bom_id.cabinet_line_id:
                references[cabinet.id].append(doc.name)
    buckets = defaultdict(list)
    freight = []
    units = {'pcs': 'St.', 'm': 'm', 'kg': 'kg'}
    for sale, qty, amount, unit_price, discount, taxes in parts:
        source = sale.sab_calculation_source_line_id
        tax_text = ', '.join(filter(None, taxes.mapped('invoice_label')))
        if sale.sab_generated_freight:
            freight.append(_row('item', _('Transportkosten'), quantity=qty, amount=amount,
                                unit_price=unit_price, discount=discount, taxes=tax_text))
            continue
        if (not source or source.line_type != 'item' or source.order_id != sale.order_id
                or _root(source).id not in ranks):
            return False
        entry = entries.get(source.id)
        if sale.order_id != order and not entry:
            return False
        key = _root(source).id
        cabinet = _root(source.parent_cabinet_id)
        if entry and cabinet.id != entry['cabinet_origin_id']:
            return False
        increase = bool(entry and entry.get('kind') == 'quantity')
        unit = 'St.'
        if entry:
            unit = (units.get(entry['material_unit'], 'Einh.')
                    if entry['quantity'] == entry['material_quantity'] else 'Einh.')
        item = _row('item', (entry or {}).get('description') or source.description
                    or source.calculation_item_id.name or '',
                    position=positions[key], unit=unit, quantity=qty, amount=amount,
                    unit_price=unit_price, discount=discount, taxes=tax_text,
                    ntg=bool((entry and not increase) or source.is_ntg), increase=qty if increase else 0,
                    base_quantity=entry['base_quantity'] if increase else 0)
        identity = (sale.product_id.id, sale.product_uom_id.id, unit_price, discount, tuple(sorted(taxes.ids)))
        buckets[key].append((source, item, identity))
    groups = defaultdict(list)
    for key in sorted(buckets, key=ranks.get):
        values = sorted(buckets[key], key=lambda part: bool(part[1]['increase']))
        base = None
        for source, item, identity in values:
            cabinet, section = _root(source.parent_cabinet_id), _root(source.parent_section_id)
            if item['increase'] and base and identity == base[0]:
                original = base[1]
                qty = original['quantity'] + item['quantity']
                amount = currency.round(original['amount'] + item['amount'])
                if (not original['increase'] and not currency.compare_amounts(
                        qty * item['unit_price'] * (1 - item['discount'] / 100), amount)):
                    original.update(base_quantity=original['quantity'], quantity=qty, amount=amount,
                                    unit=item['unit'], increase=item['quantity'])
                    continue
            if not item['increase'] and not item['ntg']:
                base = (identity, item)
            groups[cabinet].append((section, item))
    rows = []
    for cabinet in sorted(groups, key=lambda c: ranks.get(c.id, (-1, 0, 0))):
        items = groups[cabinet]
        if cabinet:
            rows.append(_row('cabinet', cabinet.description, deliveries=', '.join(references[cabinet.id]),
                             amount=currency.round(sum(item['amount'] for _, item in items))))
        previous = None
        for section, item in items:
            if section and section != previous:
                rows.append(_row('section', section.description, quantity=section.quantity,
                                 amount=currency.round(sum(row['amount'] for group, row in items if group == section))))
            rows.append(item)
            previous = section
    # Previously paid advances and contract-wide transport never belong to the last cabinet.
    deduction_net = sum(row['amount'] for row in deductions)
    rows.extend(deductions)
    rows.extend(freight)
    if charge:
        qty, price, amount = charge['qty'], charge['price'], charge['net']
        if (freight or not all(isfinite(v) and v > 0 for v in (qty, price, amount)) or int(qty) != qty
                or currency.compare_amounts(qty * price, amount)):
            return False
        rows.append(_row('item', charge['name'], unit=_('Fahrt'), quantity=qty,
                         unit_price=price, amount=amount,
                         taxes=', '.join(filter(None, charge['taxes'].mapped('invoice_label')))))
        freight_net += amount
    if currency.compare_amounts(sum(row['amount'] for row in rows if row['kind'] == 'item'), net):
        return False
    if currency.compare_amounts(base_net + extra_net + freight_net + deduction_net, net):
        return False
    return dict(rows=rows, order=order.sab_offer_reference or order.name,
                base_net=currency.round(base_net), extra_net=currency.round(extra_net),
                deduction_net=currency.round(deduction_net),
                freight_net=currency.round(freight_net), net=currency.round(net),
                offer_vat=order.sab_vat_rate,
                offer=', '.join(rec.sab_offer_reference or rec.name for rec in (reviews or order)),
                project=order.sab_project_id.name or '', delivery=', '.join(docs.mapped('name')))


def _render_preview(record, layout):
    return record.env['ir.qweb']._render('sab_project.sab_invoice_offer_positions',
                                         {'o': record, 'layout': layout, 'sab_preview': True})


def proposal_preview(docs, parts, expected):
    """The proposal already checked the delivery scope. Aggregate shares exactly as in the draft."""
    sections, headings = [], []
    total = 0
    for order in docs.sab_dispatch_order_id.sorted('id'):
        selected = docs.filtered(lambda doc: doc.sab_dispatch_order_id == order)
        amounts = defaultdict(lambda: [0.0, 0.0])
        for doc_id, sale_id, qty, amount in parts:
            if doc_id in selected.ids:
                amounts[sale_id][0] += qty
                amounts[sale_id][1] += amount
        lines = order.env['sale.order.line'].browse(list(amounts))
        lines.check_access('read')
        values = [(sale, *amounts[sale.id], sale.price_unit, sale.discount, sale.tax_ids) for sale in lines.sudo()]
        # Price the selection once per order, even when a slip contains multiple cabinets.
        try:
            charge = selected._sab_delivery_charge(
                order, existing=selected._sab_active_invoice_links().with_env(selected.env))
        except ValidationError as exc:
            # A missing preview prevents the one-click action from skipping the warning.
            return False, Markup('<div class="alert alert-warning">%s</div>') % str(exc)
        net = order.currency_id.round(sum(value[2] for value in values) + charge.get('net', 0))
        layout = _offer_layout(order.sudo(), selected.sudo(), values, net, charge=charge)
        if not layout:
            return False, False
        headings.append(order.env['ir.qweb']._render('sab_project.sab_invoice_delivery_totals',
                                                      {'o': order, 'layout': layout}))
        sections.append(_render_preview(order, layout))
        total += net
    if docs.sab_dispatch_order_id.currency_id.compare_amounts(total, expected):
        return False, False
    return Markup('').join(sections), Markup('').join(headings)


class InvoiceOffer(models.Model):
    _inherit = 'account.move'

    sab_offer_invoice_preview = fields.Html(string='Rechnung wie Angebot', compute='_compute_sab_offer_preview')

    @api.depends('invoice_line_ids.sale_line_ids', 'invoice_line_ids.price_subtotal',
                 'invoice_line_ids.name', 'invoice_line_ids.sab_delivery_charge',
                 'invoice_line_ids.quantity', 'invoice_line_ids.price_unit', 'invoice_line_ids.discount',
                 'invoice_line_ids.tax_ids', 'amount_untaxed', 'amount_tax', 'amount_total', 'currency_id', 'state')
    @api.depends_context('lang', 'uid')
    def _compute_sab_offer_preview(self):
        for move in self:
            layout = move._sab_offer_invoice_layout()
            move.sab_offer_invoice_preview = _render_preview(move, layout) if layout else False

    def _sab_offer_invoice_language(self, default):
        """Use German for German recipients of the German SAB-P offer, even in a US demo company."""
        self.ensure_one()
        if self.move_type == 'out_invoice' and self.partner_id.country_id.code == 'DE':
            move = self.sudo()
            if (move.sab_invoice_cabinet_picking_id or move.sab_purchase_ntg_final_origin_id
                    or move.sab_purchase_ntg_draft_review_id):
                if 'de_DE' in dict(self.env['res.lang'].get_installed()):
                    return 'de_DE'
        return default

    def _sab_offer_invoice_layout(self):
        self.ensure_one()
        if self.move_type != 'out_invoice' or not self.id:
            return False
        self.check_access('read')
        # A portal customer may read the invoice but has no direct access to technical records.
        move = self.sudo()
        docs = move._sab_invoice_deliveries()
        order = (docs.sab_dispatch_order_id or move.sab_purchase_ntg_final_origin_id
                 or move.sab_purchase_ntg_draft_review_id.sab_revision_of_id)
        if (len(order) != 1 or order.currency_id != move.currency_id or order.company_id != move.company_id
                or order.partner_invoice_id.commercial_partner_id != move.partner_id.commercial_partner_id):
            return False
        parts, deductions = [], []
        charge = None
        for line in move.invoice_line_ids:
            if line.display_type not in (False, 'product'):
                return False
            if line.sab_delivery_charge:
                # The actual invoiced amount is authoritative for drafts and reprints.
                # Do not look up the current number of deliveries on historical invoices.
                if (charge or line.sale_line_ids or line.discount or line.is_downpayment
                        or not (docs or move.sab_purchase_ntg_final_origin_id)):
                    return False
                charge = dict(qty=line.quantity, price=line.price_unit, net=line.price_subtotal,
                              name=line.name, taxes=line.tax_ids)
                continue
            if (len(line.sale_line_ids) != 1
                    or line.product_id != line.sale_line_ids.product_id
                    or line.product_uom_id != line.sale_line_ids.product_uom_id):
                return False
            if line.is_downpayment:
                if (not move.sab_purchase_ntg_final_origin_id or not line.sale_line_ids.is_downpayment
                        or line.sale_line_ids.order_id != order):
                    return False
                deductions.append(_row('item', line.name, quantity=line.quantity,
                                       amount=line.price_subtotal, unit_price=line.price_unit,
                                       discount=line.discount,
                                       taxes=', '.join(filter(None, line.tax_ids.mapped('invoice_label')))))
                continue
            parts.append((line.sale_line_ids, line.quantity, line.price_subtotal, line.price_unit,
                          line.discount, line.tax_ids))
        return _offer_layout(order, docs, parts, move.amount_untaxed, charge=charge, deductions=deductions)
