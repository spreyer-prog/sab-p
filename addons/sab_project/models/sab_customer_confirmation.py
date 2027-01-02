"""Commercial confirmation of the frozen contract; never an invoice or order mutation."""
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from math import isfinite

from markupsafe import escape
from odoo import _, api, Command, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import html2plaintext
from odoo.tools.mail import email_normalize

from .sab_purchase_ntg_billing import _acquire_billing_gates
from .sab_purchase_ntg_invoice_draft import _approved_sale_rows
from .sab_purchase_ntg_overview import _review_overview_status


GROUPS = 'sales_team.group_sale_manager,base.group_system'


EVIDENCE_LIMIT = 20 * 1024 * 1024


_SPLIT_KEYS = ('main_net', 'approved_ntg_net', 'approved_ntg_count')


_REVIEW_INPUTS = (
    'customer_reference', 'customer_order_date', 'customer_order_scope',
    'customer_order_net', 'customer_order_document', 'customer_order_document_filename',
)


def _review_input_value(key, value):
    if key == 'customer_order_net':
        return value or 0
    if key == 'customer_order_document' and isinstance(value, bytes):
        return value.decode('ascii')
    return str(value) if value else ''


def _reset_comparison_on_change(vals, current):
    if not any(_review_input_value(key, vals[key]) != _review_input_value(key, current[key])
               for key in _REVIEW_INPUTS if key in vals):
        return vals
    clean = dict(vals)
    if not (clean.get('customer_order_net_checked') is True
            and clean.get('comparison') in ('match', 'resolved')
            and (clean.get('comparison_note') or '').strip()):
        clean['customer_order_net_checked'] = False
        clean['comparison'] = 'open'
    clean.setdefault('comparison_note', False)
    return clean


_CONFIRMATION_ID_KEYS = ('order_id', 'company_id', 'customer_id', 'invoice_partner_id',
                         'shipping_partner_id', 'currency_id')


def _confirmation_identity_matches(current, frozen):
    """Never infer historical customer identity from labels or postal addresses."""
    return all(type(current.get(key)) is int and current[key] > 0
               and type(frozen.get(key)) is int and current[key] == frozen[key]
               for key in _CONFIRMATION_ID_KEYS)


def _confirmation_sources_match(current, frozen):
    if not _confirmation_identity_matches(current, frozen):
        return False
    if current == frozen:
        return True
    if any(key in frozen for key in _SPLIT_KEYS) or not all(key in current for key in _SPLIT_KEYS):
        return False
    return {key: value for key, value in current.items() if key not in _SPLIT_KEYS} == frozen


def _customer_order_expected(source, scope):
    if scope == 'total':
        value = source.get('net')
    elif scope == 'main' and source.get('approved_ntg_count', 0) > 0:
        value = source.get('main_net')
    else:
        return None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) else None


def _customer_order_evidence(source, previous):
    """Carry order evidence only for a proven, unchanged record identity."""
    identity = ('order', 'customer', 'invoice_address', 'source_ref', 'currency')
    if not previous or not _confirmation_identity_matches(source, previous.source) or not all(
            key in source and key in previous.source and source[key] == previous.source[key]
            for key in identity):
        return {}
    original = previous.with_context(bin_size=False)
    values = {key: original[key] for key in _REVIEW_INPUTS}
    if _customer_order_expected(source, values['customer_order_scope']) is None:
        values['customer_order_scope'] = 'total'
    return dict(values, customer_order_net_checked=False, comparison='open', comparison_note=False)


def _check_evidence_values(vals):
    """Check upload envelope only; no rendering, parsing or external transmission."""
    for key in ('customer_order_document', 'send_document', 'ack_document'):
        data = vals.get(key)
        if data:
            if not isinstance(data, (str, bytes)) or len(data) > 4 * ((EVIDENCE_LIMIT + 2) // 3):
                raise ValidationError(_('PDF-Nachweis ist zu groß oder ungültig (maximal 20 MB).'))
            try:
                raw = b64decode(data, validate=True)
            except (Base64Error, ValueError, TypeError):
                raise ValidationError(_('PDF-Nachweis ist ungültig.')) from None
            if len(raw) > EVIDENCE_LIMIT or not raw.startswith(b'%PDF-'):
                raise ValidationError(_('Nur PDF-Nachweise bis 20 MB sind zulässig.'))
        name = vals.get(key + '_filename')
        if name and (not isinstance(name, str) or len(name) > 255 or not name.lower().endswith('.pdf')
                     or any(c in name for c in ('/', '\\')) or any(ord(c) < 32 or ord(c) == 127 for c in name)):
            raise ValidationError(_('Bitte einen gültigen PDF-Dateinamen verwenden.'))


def _check_manager(env):
    if not any(env.user.has_group(group) for group in GROUPS.split(',')):
        raise AccessError(_('Nur die Verkaufsleitung darf Auftragsbestätigungen bearbeiten.'))


def _text(value):
    return html2plaintext(value or '').strip()


def _money(value, source):
    return ('%.*f' % (source['digits'], value)).replace('.', ',') + ' ' + source['currency']


def _contract_rows(order, specs):
    """Use native tax calculation for the actual quantities, including NTG deltas."""
    tax = order.env['account.tax']
    bases = [line._prepare_base_line_for_taxes_computation(quantity=qty) for line, qty, *_ in specs]
    for base in bases:
        tax._add_tax_details_in_base_line(base, order.company_id)
    tax._round_base_lines_tax_details(bases, order.company_id)
    rows = []
    for (line, qty, expected, cabinet, position, reference), base in zip(specs, bases):
        details = base['tax_details']
        net, gross = details['total_excluded_currency'], details['total_included_currency']
        if (not all(isfinite(x) for x in (qty, line.price_unit, line.discount, expected, net, gross))
                or qty <= 0 or order.currency_id.compare_amounts(net, expected)):
            raise ValidationError(_('Vertragsmenge, Preis oder Steuerbasis ist nicht eindeutig.'))
        rows.append(dict(cabinet=cabinet, position=position, reference=reference, name=line.name,
                         qty=qty, unit=line.product_uom_id.name, price=line.price_unit,
                         discount=line.discount, taxes=', '.join(line.tax_ids.mapped('name')),
                         net=net, tax=order.currency_id.round(gross-net), gross=gross))
    return rows


def _delivery_progress_numbers(included, numbers, statuses):
    if (not isinstance(included, int) or isinstance(included, bool) or included < 0
            or len(numbers) != len(statuses)
            or any(not isinstance(n, int) or isinstance(n, bool) for n in numbers)
            or sorted(numbers) != list(range(1, len(numbers) + 1))
            or any(s not in ('open', 'draft', 'posted', 'review') for s in statuses)):
        raise ValidationError(_('Anlieferungsnummern oder Abrechnungsstatus sind nicht eindeutig.'))
    return dict(included=included, delivered=len(numbers), remaining=max(included - len(numbers), 0),
                extra=max(len(numbers) - included, 0),
                **{s: statuses.count(s) for s in ('open', 'draft', 'posted', 'review')})


def _delivery_progress_table(values, money):
    """Present the confirmed trip ledger, without implying a charge from invoice status."""
    billing = {'open': 'Offen', 'draft': 'Entwurf', 'posted': 'Gebucht', 'review': 'Prüfen'}
    freight = {'included': 'Enthalten', 'open': 'Noch nicht gebucht',
               'posted': 'Gebucht', 'review': 'Offen / prüfen'}
    parts = ['<p>Offene Lieferentwürfe: %d · Gebuchte Rücknahmen: %d '
             '(keine zusätzlichen Anlieferungen)</p>' % (values['pending_count'], values['return_count'])]
    if not values['trips']:
        return ''.join(parts)
    parts.append('<table class="table table-sm"><thead><tr><th>Tour</th><th>Lieferschein</th>'
                 '<th>Liefertag</th><th>Vertragsumfang</th><th>Lieferschein-Abrechnung</th>'
                 '<th>Transport netto / Abrechnung</th><th>Transportrechnung</th></tr></thead><tbody>')
    for trip in values['trips']:
        cells = (trip['number'], trip['name'], trip['day'],
                 'Zusatzlieferung' if trip['extra'] else 'Enthalten', billing[trip['billing']],
                 freight[trip['freight']], trip['invoice'] or '–')
        parts.append('<tr>' + ''.join('<td>%s</td>' % escape(str(value)) if index != 5 else
                     '<td>%s · %s</td>' % (escape(value), money(trip['rate']))
                     for index, value in enumerate(cells)) + '</tr>')
    return ''.join(parts) + '</tbody></table>'


def _delivery_progress_trip_rows(done, included):
    return [dict(number=p.sab_trip_number, name=p.name, day=str(p._sab_booked_delivery_day()),
                 extra=p.sab_trip_number > included, billing=p.sab_billing_status,
                 freight='review' if p.sab_trip_number > included else 'included',
                 rate=None if p.sab_trip_number > included else 0, invoice=False)
            for p in done.sorted('sab_trip_number')]


def _delivery_progress_apply_freight(trips, rate, charged):
    """Call only after validating the complete, readable charge history."""
    for trip in trips:
        if trip['extra']:
            trip['rate'] = rate
            trip['invoice'] = charged.get(trip['number'], False)
            trip['freight'] = 'posted' if trip['invoice'] else 'open'


_ORDER_CONDITION_FIELDS = (
    ('scope', 'sab_service_description', 'Leistungsbeschreibung', True),
    ('delivery_time', 'sab_delivery_time_text', 'Lieferzeit laut Angebot', False),
    ('payment_text', 'sab_payment_text', 'Zahlung laut Angebot', False),
    ('reservations', 'sab_reservations_text', 'Vorbehalte', True),
    ('additional_terms', 'sab_additional_terms_text', 'Weitere Bedingungen', True),
)


def _order_condition_snapshot(order):
    """Use stored order fields, never a later mutable shared print template."""
    result = {}
    for key, field, _label, is_html in _ORDER_CONDITION_FIELDS:
        value = getattr(order, field)
        text = _text(value) if is_html else (value or '').strip()
        if text:
            result[key] = text
    return result


def _order_condition_preview(source):
    conditions = source.get('order_conditions') or {}
    rows = ['<p style="white-space:pre-line"><strong>%s:</strong> %s</p>' % (
        escape(label), escape(conditions[key]))
        for key, _field, label, _is_html in _ORDER_CONDITION_FIELDS if conditions.get(key)]
    if not rows:
        return ''
    return '<h4>Auftragsbezogene Angebotsbedingungen</h4>' + ''.join(rows)


def _preview(source):
    def cell(value):
        return '<td style="vertical-align:top;white-space:pre-line">%s</td>' % escape(str(value or '–'))
    def row(values):
        return '<tr>' + ''.join(cell(v) for v in values) + '</tr>'
    parts = ['<p><strong>%s · %s</strong></p>' % (escape(source['order']), escape(source['project'])),
             '<p>Angebot: %s · Kundenreferenz im Hauptauftrag: %s</p>' % (escape(source['offer']), escape(source['source_ref'] or '–')),
             '<p style="white-space:pre-line">Kunde: %s\nRechnungsanschrift: %s\nLieferanschrift: %s</p>' % tuple(
                 escape(source[k] or '') for k in ('customer', 'invoice_address', 'shipping_address')),
             '<table class="table table-sm" style="font-size:9pt"><thead><tr>' + ''.join(
                 '<th>%s</th>' % label for label in ('Verteiler / Pos.', 'Beschreibung / Bezug', 'Menge', 'EP', 'Rabatt', 'Steuer', 'Netto')) + '</tr></thead><tbody>']
    for item in source['rows']:
        parts.append(row((item['cabinet'] + ' / ' + item['position'], item['name'] + '\n' + item['reference'],
                          '%g %s' % (item['qty'], item['unit']), _money(item['price'], source),
                          '%g %%' % item['discount'], item['taxes'] or '–', _money(item['net'], source))))
    parts.append('</tbody></table>')
    if all(key in source for key in _SPLIT_KEYS):
        parts.append('<p>Hauptauftrag netto: %s · Genehmigte Nachträge netto: %s</p>' % (
            escape(_money(source['main_net'], source)), escape(_money(source['approved_ntg_net'], source))))
    parts.append('<p><strong>Netto %s · Steuer %s · Brutto %s</strong></p>' % tuple(
        escape(_money(source[k], source)) for k in ('net', 'tax', 'gross')))
    parts.append('<p style="white-space:pre-line">Liefertermin: %s\nZahlungsbedingungen: %s\n%s\n%s</p>' % tuple(
        escape(source[k] or 'nicht angegeben') for k in ('delivery_date', 'payment', 'delivery_terms', 'terms')))
    parts.append(_order_condition_preview(source))
    if source['pending']:
        parts.append('<p>Nicht beauftragte Nachträge sind nicht enthalten.</p>')
    return ''.join(parts)


class SaleOrderCustomerConfirmation(models.Model):
    _inherit = 'sale.order'

    def _sab_confirmation_lock(self):
        self.ensure_one()
        _check_manager(self.env)
        self.check_access('read')
        self.env.flush_all()
        reviews = self.sudo().sab_purchase_ntg_review_ids.with_env(self.env)
        reviews.check_access('read')
        (self | reviews)._sab_lock_bom_order()
        _acquire_billing_gates(self.env.cr, self.ids)
        self.env.invalidate_all(flush=False)
        if (self.company_id != self.env.company or self.state not in ('sale', 'done')
                or self.sab_offer_release_state != 'released' or not self.sab_project_id
                or self.sab_purchase_ntg_review or set(self.sudo().sab_purchase_ntg_review_ids.ids) != set(reviews.ids)):
            raise ValidationError(_('Bitte den freigegebenen Hauptauftrag der aktiven Firma erneut öffnen.'))
        return reviews

    def _sab_confirmation_source(self, reviews):
        self.ensure_one()
        self._sab_check_offer_header_billing_total()
        lines = self.order_line.filtered(lambda line: not line.display_type and not line.is_downpayment)
        lines.check_access('read')
        specs = []
        for line in lines.sorted(lambda l: (l.sequence, l.id)):
            calc = line.sab_calculation_source_line_id
            if not line.sab_generated_from_calculation or (not calc and not line.sab_generated_freight):
                raise ValidationError(_('Ungeklärte native Vertragsposition.'))
            specs.append((line, line.product_uom_qty, line.price_subtotal,
                          calc.parent_cabinet_id.description or '–', calc.lv_position or calc.schematic_reference or '–',
                          self.sab_offer_reference or self.name))
        if not specs:
            raise ValidationError(_('Der Hauptauftrag enthält keine Vertragspositionen.'))
        rows = _contract_rows(self, specs)
        if self.currency_id.compare_amounts(sum(r['net'] for r in rows), self.sab_offer_net_total):
            raise ValidationError(_('Die Vertragspositionen stimmen nicht mit der freigegebenen Nettosumme überein.'))
        main_net = self.currency_id.round(sum(r['net'] for r in rows))
        approved_ntg_net, approved_ntg_count = 0, 0
        pending, material_ids = [], set()
        for review in reviews.sorted('id'):
            status = _review_overview_status(review, self)
            if status in ('cancelled', 'no_bill'):
                continue
            if status == 'open':
                pending.append(review.sab_offer_reference or review.name)
                continue
            if status != 'documented' or any(getattr(review, name) != getattr(self, name) for name in (
                    'partner_invoice_id', 'partner_shipping_id', 'fiscal_position_id', 'payment_term_id')):
                raise ValidationError(_('Nachtragsumfang oder abweichende Vertragsbedingungen zuerst klären.'))
            specs = []
            for line, entry in _approved_sale_rows(review):
                line.check_access('read')
                cabinet = self.sab_calculation_line_ids.filtered(lambda l: l.id == entry['cabinet_origin_id'])
                if len(cabinet) != 1 or cabinet.line_type != 'cabinet' or entry['material_id'] in material_ids:
                    raise ValidationError(_('Der genehmigte Nachtrag ist nicht eindeutig einem Verteiler zugeordnet.'))
                material_ids.add(entry['material_id'])
                specs.append((line, entry['quantity'], entry['net'], cabinet.description or '–',
                              entry['lv_position'], review.sab_offer_reference or review.name))
            extra = _contract_rows(review, specs)
            if self.currency_id.compare_amounts(sum(r['net'] for r in extra), review.sab_purchase_ntg_approved_net):
                raise ValidationError(_('Die genehmigte Nachtragssumme stimmt nicht überein.'))
            approved_ntg_net += sum(r['net'] for r in extra)
            approved_ntg_count += 1
            rows.extend(extra)
        delivery_terms = _text(self.sab_delivery_clause) + '\n' + _text(self.sab_transport_text)
        if self.sab_per_slip_delivery and self.sab_later_delivery_price:
            delivery_terms += '\nNachträglich vereinbarter Nettopreis je weiterer Anlieferung: %s %s' % (
                self.sab_later_delivery_price, self.currency_id.name)
        conditions = _order_condition_snapshot(self)
        return dict(order_id=self.id, company_id=self.company_id.id, customer_id=self.partner_id.id,
                    invoice_partner_id=self.partner_invoice_id.id, shipping_partner_id=self.partner_shipping_id.id,
                    currency_id=self.currency_id.id,
                    order=self.name, offer=self.sab_offer_reference or self.name, project=self.sab_project_id.display_name,
                    customer=self.partner_id.display_name, invoice_address=self.partner_invoice_id.contact_address,
                    shipping_address=self.partner_shipping_id.contact_address, source_ref=self.client_order_ref or '',
                    delivery_date=str(self.commitment_date or ''), payment=(self.payment_term_id.name or '') + ('\n' + _text(self.payment_term_id.note) if self.payment_term_id.note else ''),
                    delivery_terms=delivery_terms.strip(), terms=_text(self.note), pending=pending,
                    currency=self.currency_id.name, digits=self.currency_id.decimal_places, rows=rows,
                    main_net=main_net, approved_ntg_net=self.currency_id.round(approved_ntg_net),
                    approved_ntg_count=approved_ntg_count,
                    **({'order_conditions': conditions} if conditions else {}),
                    **{k: self.currency_id.round(sum(r[k] for r in rows)) for k in ('net', 'tax', 'gross')})

    def _sab_live_delivery_progress(self):
        """Current delivery ledger, separate from the archived contract and PDF."""
        self.ensure_one()
        _check_manager(self.env)
        self.check_access('read')
        self._sab_check_ntg_invoice_draft_user()
        if (not self.env.user.has_group('stock.group_stock_user')
                or self.company_id != self.env.company or not self.sab_project_id
                or self.sab_purchase_ntg_review or self.state not in ('sale', 'done')
                or self.sab_offer_release_state != 'released'):
            raise AccessError(_('Lager- und Rechnungsrechte für den Hauptauftrag der aktiven Firma erforderlich.'))
        self.sab_project_id.check_access('read')
        if not self.sab_per_slip_delivery:
            return None
        docs = self.env['stock.picking'].sudo().search([
            ('sab_dispatch_order_id', '=', self.id), ('state', '!=', 'cancel')]).with_env(self.env)
        docs.check_access('read')
        if any(p.company_id != self.company_id or p.sab_dispatch_project_id != self.sab_project_id for p in docs):
            raise ValidationError(_('Lieferscheinzuordnung prüfen.'))
        done = docs.filtered(lambda p: p.state == 'done' and not p.return_id)
        if any(p.sab_trip_anchor_id != p or not p._sab_booked_delivery_day() for p in done):
            raise ValidationError(_('Bestätigte Anlieferungsnummer fehlt.'))
        progress = _delivery_progress_numbers(self.sab_included_deliveries,
            done.mapped('sab_trip_number'), done.mapped('sab_billing_status'))
        extra = self._sab_billable_slips()
        if extra != done.filtered(lambda p: p.sab_trip_number > self.sab_included_deliveries):
            raise ValidationError(_('Zusatzlieferungen stimmen nicht überein.'))
        progress.update(extra_net=None, unbilled_net=None,
                        trips=_delivery_progress_trip_rows(done, self.sab_included_deliveries),
                        pending_count=len(docs.filtered(lambda p: p.state != 'done' and not p.return_id)),
                        return_count=len(docs.filtered(lambda p: p.state == 'done' and p.return_id)))
        if not extra:
            progress.update(extra_net=0, unbilled_net=0)
            return progress
        try:
            rate = self._sab_agreed_delivery_rate()
            progress['extra_net'] = self._sab_trip_extra_net()
            for trip in progress['trips']:
                if trip['extra']:
                    trip['rate'] = rate
            # Never estimate remaining freight from a general invoice status. Require
            # access to the exact freight lines, including any reversal evidence.
            lines = self.env['account.move.line'].sudo().search([
                ('sab_charge_slip_ids', 'in', extra.ids), ('move_id.state', '!=', 'cancel')]).with_env(self.env)
            lines.check_access('read')
            moves = lines.move_id
            moves.check_access('read')
            reversals = moves.sudo().reversal_move_ids.filtered(lambda m: m.state != 'cancel').with_env(self.env)
            reversals.check_access('read')
            reversals.invoice_line_ids.check_access('read')
            if any(m.company_id != self.company_id or m.currency_id != self.currency_id for m in moves | reversals):
                raise ValidationError(_('Währung oder Firma der Transportabrechnung prüfen.'))
            if any(p.sab_billing_status in ('draft', 'review') for p in extra):
                return progress
            seen = set()
            charged = {}
            for line in lines:
                if line.move_id.state != 'posted':
                    raise ValidationError(_('Offener Transportrechnungsentwurf.'))
                line._sab_check_delivery_charge(self)
                if line.move_id.move_type == 'out_invoice' and not line.move_id.sudo().reversal_move_ids.filtered(lambda m: m.state != 'cancel'):
                    slips = line.sab_charge_slip_ids
                    ids = set(slips.ids)
                    if (seen & ids or ids - set(extra.ids)
                            or not line.move_id.name or line.move_id.name == '/'):
                        raise ValidationError(_('Doppelte oder uneindeutige Transportabrechnung prüfen.'))
                    seen.update(ids)
                    charged.update({p.sab_trip_number: line.move_id.name for p in slips})
            charge = extra._sab_delivery_charge(self, final=True)
            remaining = set(extra.ids) - seen
            if (set(charge['slips'].ids if charge else []) != remaining
                    or self.currency_id.compare_amounts(
                        charge['net'] if charge else 0, self.currency_id.round(len(remaining) * rate))):
                raise ValidationError(_('Offene Transportkosten und Lieferscheinzuordnung prüfen.'))
            _delivery_progress_apply_freight(progress['trips'], rate, charged)
            progress['unbilled_net'] = charge['net'] if charge else 0
        except (AccessError, ValidationError):
            pass
        return progress

    def action_sab_customer_confirmation(self):
        return self._sab_open_or_create_customer_confirmation()

    def _sab_open_or_create_customer_confirmation(self, correction_from=None):
        with self.env.cr.savepoint():
            reviews = self._sab_confirmation_lock()
            Model = self.env['sab.customer.confirmation']
            previous = Model.search([('order_id', '=', self.id)], order='version desc')
            approved = previous.filtered(lambda d: d.state == 'approved')[:1]
            if correction_from and (not approved or approved.id != correction_from):
                raise ValidationError(_('Nur die letzte freigegebene Bestätigung kann korrigiert werden.'))
            draft = previous.filtered(lambda d: d.state == 'draft')
            if draft:
                return draft.ensure_one()._sab_open()
            source = self._sab_confirmation_source(reviews)
            unchanged = approved and _confirmation_sources_match(source, approved.source)
            if correction_from and not unchanged:
                raise ValidationError(_('Vertragsstand geändert. Bitte die Auftragsbestätigung aus dem Hauptauftrag öffnen.'))
            if unchanged and not correction_from:
                return approved._sab_open()
            version = (previous[:1].version or 0) + 1
            predecessor = approved or previous[:1]
            doc = Model._sab_create({'order_id': self.id, 'version': version, 'name': 'AB-%s-%02d' % (self.name, version),
                                     'source': source, 'customer_reference': source['source_ref'],
                                     'previous_confirmation_id': predecessor.id or False})
            # Never revive evidence from an explicitly discarded draft here.
            values = _customer_order_evidence(source, approved)
            if values:
                doc.write(values)
            return doc._sab_open()

    def action_sab_customer_confirmation_history(self):
        self.ensure_one()
        _check_manager(self.env)
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Auftragsbestätigungen'),
                'res_model': 'sab.customer.confirmation', 'view_mode': 'list,form',
                'domain': [('order_id', '=', self.id)], 'context': {'create': False}}


class CustomerConfirmation(models.Model):
    _name = 'sab.customer.confirmation'
    _description = 'SAB-P Kaufmännische Auftragsbestätigung'
    _order = 'version desc, id desc'

    name = fields.Char(required=True, readonly=True)
    order_id = fields.Many2one('sale.order', required=True, readonly=True, ondelete='restrict', index=True)
    company_id = fields.Many2one(related='order_id.company_id', store=True, readonly=True)
    version = fields.Integer(required=True, readonly=True)
    previous_confirmation_id = fields.Many2one('sab.customer.confirmation', string='Vorversion / Nachweisbezug',
                                              readonly=True, copy=False, ondelete='restrict')
    currency_id = fields.Many2one(related='order_id.currency_id', readonly=True)
    state = fields.Selection([('draft', 'Entwurf'), ('approved', 'Freigegeben'), ('cancel', 'Verworfen')], default='draft', required=True, readonly=True)
    source = fields.Json(required=True, readonly=True)
    preview = fields.Html(compute='_compute_preview', sanitize=False)
    delivery_progress = fields.Html(string='Aktueller Liefer- und Abrechnungsstand', compute='_compute_delivery_progress', compute_sudo=False)
    customer_reference = fields.Char(string='Kundenbestellnummer')
    customer_order_date = fields.Date(string='Kundenbestelldatum')
    customer_order_document = fields.Binary(string='Original-Kundenbestellung (PDF)', attachment=False)
    customer_order_document_filename = fields.Char()
    customer_order_scope = fields.Selection([
        ('total', 'Gesamter Vertragsstand inkl. genehmigter Nachträge'),
        ('main', 'Nur Hauptauftrag; Nachträge separat beauftragt'),
    ], string='Umfang der Kundenbestellung', required=True, default='total')
    customer_order_net = fields.Monetary(string='Netto laut Kundenbestellung')
    customer_order_net_expected = fields.Monetary(string='Erwartetes Netto laut gewähltem Umfang', compute='_compute_preview')
    customer_order_scope_valid = fields.Boolean(compute='_compute_preview')
    customer_order_net_checked = fields.Boolean(string='Nettobetrag der Kundenbestellung geprüft')
    customer_order_delta = fields.Monetary(string='Abweichung Kundenbestellung / Vertragsstand', compute='_compute_preview')
    comparison = fields.Selection([('open', 'Offene Abweichungen / ungeprüft'), ('match', 'Übereinstimmend'), ('resolved', 'Abweichungen geklärt')], default='open', required=True)
    comparison_note = fields.Text(string='Prüfnachweis / Abweichungen')
    approved_at = fields.Datetime(readonly=True)
    approved_by = fields.Many2one('res.users', readonly=True)
    pdf = fields.Binary(string='Festgeschriebenes PDF', attachment=False, readonly=True)
    pdf_filename = fields.Char(readonly=True)
    dispatch_email = fields.Char(string='E-Mail-Empfänger (einzeln)')
    dispatch_mail_id = fields.Many2one('mail.mail', readonly=True, copy=False, ondelete='restrict')
    dispatch_queued_at = fields.Datetime(string='In Versandwarteschlange seit', readonly=True)
    dispatch_queued_by = fields.Many2one('res.users', string='Versand beauftragt von', readonly=True)
    dispatch_state = fields.Selection([
        ('outgoing', 'Versand ausstehend'), ('sent', 'SMTP-Versand erfolgreich'),
        ('exception', 'Versandfehler – prüfen'), ('cancel', 'Versand storniert'),
        ('received', 'Unklarer Mailstatus'),
    ], string='E-Mail-Status', compute='_compute_dispatch_state', compute_sudo=True)
    send_note = fields.Text(string='Versandnachweis')
    send_document = fields.Binary(string='Versandnachweis (PDF)', attachment=False)
    send_document_filename = fields.Char()
    sent_at = fields.Datetime(readonly=True)
    sent_by = fields.Many2one('res.users', readonly=True)
    ack_note = fields.Text(string='Nachweis der Kundenbestätigung')
    ack_document = fields.Binary(string='Kundenbestätigung (PDF)', attachment=False)
    ack_document_filename = fields.Char()
    ack_at = fields.Datetime(readonly=True)
    ack_by = fields.Many2one('res.users', readonly=True)
    _unique_version = models.Constraint('UNIQUE(order_id, version)', 'Bestätigungsversion bereits vorhanden.')
    _one_draft = models.UniqueIndex("(order_id) WHERE state = 'draft'")

    @api.depends('source', 'customer_order_net', 'customer_order_scope')
    def _compute_preview(self):
        for doc in self:
            doc.preview = _preview(doc.source) if doc.source else False
            expected = _customer_order_expected(doc.source or {}, doc.customer_order_scope or 'total')
            doc.customer_order_scope_valid = expected is not None
            doc.customer_order_net_expected = expected if expected is not None else 0
            doc.customer_order_delta = doc.customer_order_net - expected if expected is not None else 0

    @api.depends('order_id', 'order_id.sab_trip_slip_ids.state',
                 'order_id.sab_trip_slip_ids.sab_trip_number',
                 'order_id.sab_later_delivery_price')
    @api.depends_context('uid', 'company')
    def _compute_delivery_progress(self):
        for doc in self:
            doc.delivery_progress = False
            try:
                values = doc.order_id._sab_live_delivery_progress()
                if values is None:
                    doc.delivery_progress = '<p>Keine vertragliche Abrechnung je Lieferschein.</p>'
                    continue
                currency = doc.order_id.currency_id
                fmt = dict(digits=currency.decimal_places, currency=currency.name)
                money = lambda value: escape(_money(value, fmt) if value is not None else _('offen / prüfen'))
                doc.delivery_progress = (
                    '<p>Enthalten: %(included)d · Bestätigte Anlieferungen: %(delivered)d · '
                    'Noch enthalten: %(remaining)d · Zusatzlieferungen: %(extra)d</p>' % values
                    + '<p>Lieferschein-Abrechnung: %(posted)d gebucht · %(open)d offen · '
                    '%(draft)d Entwurf · %(review)d prüfen</p>' % values
                    + '<p>Zusatztransport netto gesamt: %s · Noch nicht gebuchte Zusatztransportkosten netto: %s</p>' % (
                        money(values['extra_net']), money(values['unbilled_net']))
                    + _delivery_progress_table(values, money))
            except (AccessError, ValidationError):
                doc.delivery_progress = '<p>Abgleich nicht verfügbar: Rechte oder Belegzuordnung prüfen.</p>'

    def action_sab_open_delivery_progress(self):
        self.ensure_one()
        _check_manager(self.env)
        self.check_access('read')
        return self.order_id.action_sab_view_order_cabinet_documents()

    @api.onchange(*_REVIEW_INPUTS)
    def _onchange_customer_order_inputs(self):
        self.customer_order_net_checked = False
        self.comparison = 'open'
        self.comparison_note = False

    @api.depends('dispatch_mail_id.state')
    def _compute_dispatch_state(self):
        for doc in self:
            doc.dispatch_state = doc.dispatch_mail_id.state or False

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Auftragsbestätigungen nur aus dem Hauptauftrag erzeugen.'))

    @api.model
    def _sab_create(self, vals):
        _check_manager(self.env)
        clean = self.sudo().with_context({k: v for k, v in self.env.context.items() if not k.startswith('default_')})
        vals = dict(vals, state='draft', comparison='open', customer_order_date=False,
                    customer_order_scope='total', customer_order_net=0, customer_order_net_checked=False, comparison_note=False,
                    approved_at=False, approved_by=False, pdf=False, pdf_filename=False,
                    send_note=False, sent_at=False, sent_by=False, ack_note=False, ack_at=False, ack_by=False,
                    dispatch_email=False, dispatch_mail_id=False, dispatch_queued_at=False, dispatch_queued_by=False,
                    customer_order_document=False, customer_order_document_filename=False,
                    send_document=False, send_document_filename=False,
                    ack_document=False, ack_document_filename=False)
        return super(CustomerConfirmation, clean).create(vals).with_env(self.env)

    def _sab_open(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form'}

    def _sab_lock(self):
        self.ensure_one()
        _check_manager(self.env)
        self.check_access('write')
        self.order_id.check_access('read')
        if self.company_id != self.env.company:
            raise AccessError(_('Bitte die aktive Firma wechseln.'))
        self.env.flush_all()
        self.env.cr.execute('SELECT id FROM sab_customer_confirmation WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()

    def write(self, vals):
        self._sab_lock()
        allowed = {'customer_reference', 'customer_order_date', 'customer_order_scope', 'customer_order_net', 'customer_order_net_checked', 'comparison', 'comparison_note',
                   'customer_order_document', 'customer_order_document_filename'} if self.state == 'draft' else set()
        if self.state == 'approved' and not self.sent_at:
            allowed.update({'send_note', 'send_document', 'send_document_filename'})
            if not self.sudo().dispatch_mail_id:
                allowed.add('dispatch_email')
        if self.state == 'approved' and self.sent_at and not self.ack_at:
            allowed.update({'ack_note', 'ack_document', 'ack_document_filename'})
        if set(vals) - allowed:
            raise AccessError(_('Festgeschriebene Bestätigungsdaten dürfen nicht geändert werden.'))
        _check_evidence_values(vals)
        if self.state == 'draft':
            review_record = self.with_context(bin_size=False)
            current = {key: review_record[key] for key in _REVIEW_INPUTS if key in vals}
            vals = _reset_comparison_on_change(vals, current)
        return super().write(vals)

    def unlink(self):
        raise AccessError(_('Bestätigungsversionen bleiben nachvollziehbar erhalten.'))

    def action_approve(self):
        self.ensure_one()
        with self.env.cr.savepoint():
            reviews = self.order_id._sab_confirmation_lock()
            self._sab_lock()
            if self.state == 'approved':
                return self._sab_open()
            expected = _customer_order_expected(self.source or {}, self.customer_order_scope or 'total')
            if (self.state != 'draft' or expected is None or not (self.customer_reference or '').strip() or not self.customer_order_date
                    or self.customer_order_date > fields.Date.today() or self.comparison not in ('match', 'resolved')
                    or not self.customer_order_net_checked or not isfinite(self.customer_order_net)
                    or self.currency_id.compare_amounts(self.customer_order_net, expected)
                    or not (self.comparison_note or '').strip() or (self.source['source_ref']
                    and self.source['source_ref'] != self.customer_reference.strip() and self.comparison != 'resolved')):
                raise ValidationError(_('Kundenbestellung, Datum und geklärten Prüfnachweis ergänzen.'))
            if not _confirmation_sources_match(self.order_id._sab_confirmation_source(reviews), self.source):
                raise ValidationError(_('Vertragsstand geändert. Entwurf verwerfen und neue Bestätigung erstellen.'))
            super().write({'state': 'approved', 'approved_at': fields.Datetime.now(), 'approved_by': self.env.uid})
            report = self.env.ref('sab_project.action_sab_customer_confirmation_pdf')
            pdf, kind = report.with_context(force_report_rendering=True)._render_qweb_pdf(report.id, self.ids)
            if kind != 'pdf' or not pdf.startswith(b'%PDF-'):
                raise ValidationError(_('Die Auftragsbestätigung konnte nicht als PDF archiviert werden.'))
            super().write({'pdf': b64encode(pdf), 'pdf_filename': self.name.replace('/', '-') + '.pdf'})
        return self._sab_open()

    def action_refresh_draft(self):
        """Replace a stale draft without overwriting its original evidence."""
        self.ensure_one()
        with self.env.cr.savepoint():
            reviews = self.order_id._sab_confirmation_lock()
            self._sab_lock()
            if self.state != 'draft':
                raise ValidationError(_('Nur Entwürfe können aktualisiert werden.'))
            source = self.order_id._sab_confirmation_source(reviews)
            if _confirmation_sources_match(source, self.source):
                raise ValidationError(_('Der Vertragsstand ist bereits aktuell.'))
            latest = self.search([('order_id', '=', self.order_id.id)], order='version desc', limit=1)
            version = latest.version + 1
            values = _customer_order_evidence(source, self)
            super().write({'state': 'cancel'})
            # Persist the old state before inserting against the partial unique draft index.
            self.flush_recordset(['state'])
            new = self._sab_create({'order_id': self.order_id.id, 'version': version,
                                    'name': 'AB-%s-%02d' % (self.order_id.name, version),
                                    'source': source, 'customer_reference': source['source_ref'],
                                    'previous_confirmation_id': self.id})
            # Keep matching order evidence, but require a new commercial comparison.
            if values:
                new.write(values)
            return new._sab_open()

    def action_create_correction(self):
        self.ensure_one()
        self.check_access('read')
        return self.order_id._sab_open_or_create_customer_confirmation(correction_from=self.id)

    def action_download_pdf(self):
        """Download the frozen document, never render the current contract again."""
        self.ensure_one()
        _check_manager(self.env)
        self.check_access('read')
        self.order_id.check_access('read')
        if self.company_id != self.env.company:
            raise AccessError(_('Bitte die aktive Firma wechseln.'))
        if self.state != 'approved' or not self.pdf or not self.pdf_filename:
            raise ValidationError(_('Nur ein freigegebenes archiviertes PDF kann heruntergeladen werden.'))
        return {'type': 'ir.actions.act_url', 'target': 'download',
                'url': '/web/content/sab.customer.confirmation/%s/pdf?filename_field=pdf_filename&download=true' % self.id}

    def action_discard(self):
        self._sab_lock()
        if self.state != 'draft':
            raise ValidationError(_('Nur Entwürfe können verworfen werden.'))
        return super().write({'state': 'cancel'})

    def action_queue_mail(self):
        """One explicit native mail-queue entry for the archived PDF, never a new render."""
        self.ensure_one()
        with self.env.cr.savepoint():
            reviews = self.order_id._sab_confirmation_lock()
            self._sab_lock()
            if self.sudo().dispatch_mail_id:
                return self._sab_open()
            if self.state != 'approved' or not self.pdf or self.sent_at:
                raise ValidationError(_('Nur freigegebene, noch nicht versandte Auftragsbestätigungen versenden.'))
            if self.search_count([('order_id', '=', self.order_id.id), ('state', '=', 'approved'),
                                  ('version', '>', self.version)]) or not _confirmation_sources_match(self.order_id._sab_confirmation_source(reviews), self.source):
                raise ValidationError(_('Vertragsstand geändert oder neuere Freigabe vorhanden. Bitte aktuelle Version prüfen.'))
            raw = (self.dispatch_email or '').strip()
            recipient = email_normalize(raw)
            sender = email_normalize(self.env.user.email or '')
            if (not recipient or not sender or any(c in raw for c in ('\r', '\n', ',', ';'))
                    or raw.lower() != recipient.lower()):
                raise ValidationError(_('Bitte genau eine E-Mail-Adresse und eine gültige Absenderadresse prüfen.'))
            # Privilege elevation is limited to creating the native technical mail and
            # its private attachment after the explicit manager and company checks.
            clean = {k: v for k, v in self.env.context.items() if not k.startswith('default_')}
            attachment = self.env['ir.attachment'].sudo().with_context(clean).create({
                'name': self.pdf_filename, 'datas': self.with_context(bin_size=False).pdf,
                'mimetype': 'application/pdf', 'res_model': self._name, 'res_id': self.id,
                'company_id': self.company_id.id, 'public': False,
            })
            subject = _('Auftragsbestätigung %s', self.name)
            mail = self.env['mail.mail'].sudo().with_context(clean).create({
                'subject': subject, 'body_html': '<p>%s</p><p>%s</p>' % (
                    escape(_('Guten Tag, anbei erhalten Sie unsere Auftragsbestätigung %s.', self.name)),
                    escape(_('Mit freundlichen Grüßen'))),
                'email_from': sender, 'reply_to': sender, 'email_to': recipient,
                'email_cc': False, 'recipient_ids': [Command.clear()],
                'author_id': self.env.user.partner_id.id, 'model': self._name, 'res_id': self.id,
                'attachment_ids': [Command.set(attachment.ids)], 'auto_delete': False, 'state': 'outgoing',
            })
            super().write({'dispatch_email': recipient, 'dispatch_mail_id': mail.id,
                           'dispatch_queued_at': fields.Datetime.now(), 'dispatch_queued_by': self.env.uid})
        return self._sab_open()

    def action_record_send(self):
        self._sab_lock()
        mail = self.sudo().dispatch_mail_id
        if self.state != 'approved' or not self.pdf or self.sent_at:
            raise ValidationError(_('Freigegebenes PDF und tatsächlichen Versandnachweis prüfen.'))
        if mail and mail.state != 'sent':
            raise ValidationError(_('E-Mail noch nicht erfolgreich versandt. Bitte Versandstatus prüfen.'))
        if not mail and not (self.send_note or '').strip():
            raise ValidationError(_('Tatsächlichen externen Versandnachweis ergänzen.'))
        vals = {'sent_at': fields.Datetime.now(), 'sent_by': self.env.uid}
        if mail:
            vals['send_note'] = (_('Native E-Mail %s: SMTP-Versand erfolgreich; Status zum Zeitpunkt der Quittierung geprüft.', mail.id)
                                 + ('\n' + self.send_note if self.send_note else ''))
        return super().write(vals)

    def action_record_ack(self):
        self._sab_lock()
        if self.state != 'approved' or not self.sent_at or self.ack_at or not (self.ack_note or '').strip():
            raise ValidationError(_('Versandnachweis und tatsächliche Kundenbestätigung prüfen.'))
        return super().write({'ack_at': fields.Datetime.now(), 'ack_by': self.env.uid})
