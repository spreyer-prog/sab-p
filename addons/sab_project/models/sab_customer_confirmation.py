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


def _confirmation_sources_match(current, frozen):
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
        return dict(order=self.name, offer=self.sab_offer_reference or self.name, project=self.sab_project_id.display_name,
                    customer=self.partner_id.display_name, invoice_address=self.partner_invoice_id.contact_address,
                    shipping_address=self.partner_shipping_id.contact_address, source_ref=self.client_order_ref or '',
                    delivery_date=str(self.commitment_date or ''), payment=(self.payment_term_id.name or '') + ('\n' + _text(self.payment_term_id.note) if self.payment_term_id.note else ''),
                    delivery_terms=delivery_terms.strip(), terms=_text(self.note), pending=pending,
                    currency=self.currency_id.name, digits=self.currency_id.decimal_places, rows=rows,
                    main_net=main_net, approved_ntg_net=self.currency_id.round(approved_ntg_net),
                    approved_ntg_count=approved_ntg_count,
                    **{k: self.currency_id.round(sum(r[k] for r in rows)) for k in ('net', 'tax', 'gross')})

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
            doc = Model._sab_create({'order_id': self.id, 'version': version, 'name': 'AB-%s-%02d' % (self.name, version),
                                     'source': source, 'customer_reference': source['source_ref']})
            if correction_from:
                original = approved.with_context(bin_size=False)
                doc.write(dict({key: original[key] for key in _REVIEW_INPUTS},
                               customer_order_net_checked=False, comparison='open', comparison_note=False))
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
    currency_id = fields.Many2one(related='order_id.currency_id', readonly=True)
    state = fields.Selection([('draft', 'Entwurf'), ('approved', 'Freigegeben'), ('cancel', 'Verworfen')], default='draft', required=True, readonly=True)
    source = fields.Json(required=True, readonly=True)
    preview = fields.Html(compute='_compute_preview', sanitize=False)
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
            old = self.with_context(bin_size=False)
            values = {key: old[key] for key in _REVIEW_INPUTS}
            if _customer_order_expected(source, values['customer_order_scope']) is None:
                values['customer_order_scope'] = 'total'
            super().write({'state': 'cancel'})
            # Persist the old state before inserting against the partial unique draft index.
            self.flush_recordset(['state'])
            new = self._sab_create({'order_id': self.order_id.id, 'version': version,
                                    'name': 'AB-%s-%02d' % (self.order_id.name, version),
                                    'source': source, 'customer_reference': source['source_ref']})
            # Keep the received order evidence, but require a new commercial comparison.
            new.write(dict(values, customer_order_net_checked=False, comparison='open', comparison_note=False))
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
