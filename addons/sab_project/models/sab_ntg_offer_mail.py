"""Send a complete revised quotation without accepting or invoicing its NTG."""
import base64
import hashlib
import json
import os

from odoo import api, fields, models, tools, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_native_stock_extra import _check_purchase_ntg_review
from .sab_purchase_ntg_approval import _customer_approval_snapshot
from .sab_purchase_ntg_billing import _acquire_billing_gates, _lock_ntg_source_rows
from .sab_purchase_ntg_manual import _check_manual_user
from .sab_purchase_ntg_overview import _documented_approval_matches
from .sab_vendor_contact import DEV_KEY, _email


def _digest(*parts):
    return hashlib.sha256(json.dumps(parts, default=str, sort_keys=True).encode()).hexdigest()


def _routing(review):
    # Unknown, local and staging instances must never fall back to a real contact.
    test = os.environ.get('ODOO_STAGE', '').lower() != 'production'
    address = (_email(review.env['ir.config_parameter'].sudo().get_param(DEV_KEY)) if test
               else _email(review.partner_id.email))
    if not address:
        raise ValidationError(_('Bitte in den Einstellungen die Testadresse für Bestellungen hinterlegen.')
                              if test else _('Bitte am Angebotskontakt eine gültige E-Mail-Adresse hinterlegen.'))
    return test, address


def _offer_contact_data(partner):
    # Posting a first invoice can update customer_rank and write_date. Only
    # changes to the customer, the address or the recipient affect this offer.
    return (partner.id, partner.name, partner.ref, partner.street, partner.street2,
            partner.zip, partner.city, partner.state_id.id, partner.country_id.id,
            partner.phone, partner.email, partner.vat, partner.lang)


def _offer_line_data(line):
    return (line.line_type, line.description, line.lv_position, line.schematic_reference,
            line.quantity, line.unit_recommended_net_price, line.recommended_net_price)


class NtgOfferSource(models.Model):
    _inherit = 'sab.project.bom.line'

    sab_ntg_offer_position = fields.Char(compute='_compute_ntg_offer_line')
    sab_ntg_customer_text = fields.Text(compute='_compute_ntg_offer_line')
    sab_ntg_offer_minutes = fields.Float(compute='_compute_ntg_offer_line')

    @api.depends('sab_purchase_ntg_calculation_ids.lv_position', 'sab_purchase_ntg_calculation_ids.description', 'sab_purchase_ntg_calculation_ids.unit_total_minutes')
    def _compute_ntg_offer_line(self):
        for row in self:
            line = row.sab_purchase_ntg_calculation_ids[:1]
            row.sab_ntg_offer_position = line.lv_position
            row.sab_ntg_customer_text = line.description
            row.sab_ntg_offer_minutes = line.unit_total_minutes


class NtgOfferOrder(models.Model):
    _inherit = 'sale.order'

    sab_ntg_offer_mail_status = fields.Selection([
        ('draft', 'Angebotsentwurf'), ('outgoing', 'Im Postausgang'), ('sent', 'Angebot versendet'),
        ('exception', 'Versand fehlgeschlagen'), ('cancel', 'Versand abgebrochen'),
        ('external', 'Extern versendet'), ('changed', 'Angebot geändert'), ('closed', 'Storniert')],
        compute='_compute_ntg_offer_mail_status', string='Angebotsversand')

    sab_ntg_offer_test = fields.Boolean(compute='_compute_ntg_offer_mail_status')
    sab_ntg_queued_changed = fields.Boolean(compute='_compute_ntg_offer_mail_status')
    sab_ntg_external_log = fields.Json(copy=False, readonly=True, groups='base.group_system')
    sab_ntg_external_summary = fields.Text(compute='_compute_ntg_offer_mail_status',
        groups='sales_team.group_sale_salesman,account.group_account_invoice,base.group_system')
    sab_ntg_dispatch_mail_ids = fields.One2many('mail.mail', 'sab_ntg_offer_id', readonly=True,
        copy=False, groups='base.group_system')

    @api.model_create_multi
    def create(self, vals_list):
        for key in ('sab_ntg_external_log', 'sab_ntg_dispatch_mail_ids'):
            if any(key in vals for vals in vals_list) or 'default_' + key in self.env.context:
                raise AccessError(_('Versandnachweise werden über die Versandprüfung angelegt.'))
        return super().create(vals_list)

    def write(self, vals):
        if {'sab_ntg_external_log', 'sab_ntg_dispatch_mail_ids'}.intersection(vals):
            raise AccessError(_('Versandnachweise können nicht überschrieben werden.'))
        return super().write(vals)

    @api.depends('state', 'sab_purchase_ntg_review', 'sab_calculation_line_ids.write_date',
                 'partner_id.write_date', 'partner_id.commercial_partner_id.write_date',
                 'sab_purchase_ntg_source_ids.write_date', 'sab_offer_net_total', 'sab_ntg_external_log',
                 'sab_ntg_dispatch_mail_ids.state', 'sab_ntg_dispatch_mail_ids.sab_ntg_scope',
                 'sab_ntg_dispatch_mail_ids.sab_ntg_test', 'sab_calculation_line_ids.description')
    @api.depends_context('uid', 'company', 'lang')
    def _compute_ntg_offer_mail_status(self):
        for review in self:
            review.sab_ntg_offer_mail_status = False
            review.sab_ntg_offer_test = False
            review.sab_ntg_queued_changed = False
            review.sab_ntg_external_summary = False
            if not review.sab_purchase_ntg_review:
                continue
            if review.state == 'cancel':
                review.sab_ntg_offer_mail_status = 'closed'
                continue
            if not review._origin or not review._origin.has_access('read'):
                review.sab_ntg_offer_mail_status = 'draft'
                continue
            stored = review._origin.sudo()
            history = stored.sab_ntg_external_log or []
            mails = stored.sab_ntg_dispatch_mail_ids.sorted('id', reverse=True)
            scopes = stored._sab_ntg_offer_scopes() if history or mails else ()
            external = next((e for e in reversed(history) if e['scope'] in scopes), None)
            queued = mails.filtered(lambda m: m.state == 'outgoing')[:1]
            sent = mails.filtered(lambda m: m.state == 'sent' and m.sab_ntg_scope in scopes)[:1]
            last = queued or sent or mails[:1]
            if external:
                review.sab_ntg_external_summary = _('Extern versendet am %(day)s · %(ref)s · erfasst von %(author)s',
                    day=external['date'], ref=external['reference'], author=external['author'])
            if queued:
                status = 'outgoing'
                review.sab_ntg_queued_changed = queued.sab_ntg_scope not in scopes
            elif external:
                status = 'external'
            elif sent:
                status = 'sent'
            elif last and last.sab_ntg_scope in scopes and last.state in ('cancel', 'exception'):
                status = last.state
            else:
                status = 'changed' if history or mails else 'draft'
            review.sab_ntg_offer_mail_status = status
            review.sab_ntg_offer_test = bool(status in ('sent', 'outgoing', 'exception', 'cancel')
                                             and last.sab_ntg_test)

    def action_sab_ntg_refresh(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def _sab_ntg_check_dispatch(self, scope, *, current_mail=None, preview=False,
                                resend=False, previous_dispatch=False):
        """Check evidence under the same versioned guard for external and queued dispatch."""
        self.ensure_one()
        if not preview:
            _acquire_billing_gates(self.env.cr, self.ids)
        domain = [('sab_ntg_offer_id', '=', self.id)]
        if current_mail:
            domain.append(('id', '!=', current_mail.id))
        Mail = self.env['mail.mail'].sudo()
        if Mail.search_count(domain + [('state', '=', 'outgoing')], limit=1):
            raise ValidationError(_('Das Angebot ist bereits im Postausgang. Bitte den Status aktualisieren.'))
        scopes = self.sudo()._sab_ntg_offer_scopes()
        if scope not in scopes:
            raise ValidationError(_('Angebot oder Empfänger geändert. Bitte Versand erneut vorbereiten.'))
        external = [e for e in self.sudo().sab_ntg_external_log or [] if e['scope'] in scopes]
        sent = Mail.search(domain + [('state', '=', 'sent'), ('sab_ntg_scope', 'in', scopes)], order='id desc')
        if not (resend or previous_dispatch):
            if external:
                raise ValidationError(_('Für diesen Angebotsstand ist bereits ein externer Versand dokumentiert.'))
            if sent:
                raise ValidationError(_('Diesen Angebotsstand hat Odoo bereits versendet.'))
            return False, Mail
        # _sab_ntg_locked_offer has verified the signed scope. Bind a deliberate repeat
        # to its precise predecessors so two open dialogs cannot queue the same repeat.
        if not self.sab_purchase_ntg_approved_at or not (external or sent):
            raise ValidationError(_('Erneuter Versand erfordert eine bereits versendete, beauftragte Fassung.'))
        history = _digest(scope, external, [(m.id, m.sab_ntg_envelope, m.sab_ntg_test) for m in sent])
        if not preview and history != previous_dispatch:
            raise ValidationError(_('Der Versandstatus hat sich geändert. Bitte das Angebot erneut öffnen.'))
        original = sent[:1]
        if original and (len(original.attachment_ids) != 1
                         or original.sab_ntg_envelope != original._sab_ntg_envelope_digest()):
            raise ValidationError(_('Der bisherige Versandbeleg stimmt nicht mehr mit der E-Mail überein.'))
        return history, original

    def action_sab_ntg_external(self):
        self.ensure_one()
        wizard = self.env['sab.ntg.offer.external'].create({'review_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Externen Versand dokumentieren'),
                'res_model': wizard._name, 'res_id': wizard.id, 'target': 'new',
                'view_mode': 'form', 'views': [(False, 'form')]}

    def _sab_record_ntg_external(self, scope, sent_date, reference):
        self.ensure_one()
        details = self._sab_ntg_locked_offer()
        if self.sab_purchase_ntg_approved_at or self._sab_ntg_offer_fingerprint() != scope:
            raise ValidationError(_('Das Angebot wurde geändert oder bereits beauftragt. Bitte erneut prüfen.'))
        self._sab_ntg_check_dispatch(scope)
        entry = dict(scope=scope, date=fields.Date.to_string(sent_date), reference=reference,
                     uid=self.env.uid, author=self.env.user.name, net=details['net'],
                     recorded=fields.Datetime.to_string(fields.Datetime.now()))
        # The public writer rejects this field. Append only server-checked evidence
        # on the very revision for which the caller passed the original write ACL.
        history = self.sudo().sab_ntg_external_log or []
        super(NtgOfferOrder, self.sudo()).write({'sab_ntg_external_log': [*history, entry]})

    def _sab_ntg_offer_data(self):
        """One checked customer document for print, preview and outgoing mail."""
        self.ensure_one()
        self.check_access('read')
        _check_manual_user(self.env)
        origin = self.sab_revision_of_id
        origin.check_access('read')
        if (not self.sab_purchase_ntg_review or not origin or self.company_id != self.env.company
                or self.sab_purchase_ntg_no_bill_at or origin.state not in ('sale', 'done')
                or origin.sab_offer_release_state != 'released'):
            raise ValidationError(_('Kein aktives Nachtragsangebot zu einem bestätigten Auftrag.'))
        if self.sab_purchase_ntg_approved_at:
            if not _documented_approval_matches(self.sudo(), origin.sudo()):
                raise ValidationError(_('Die Positionen weichen vom dokumentierten Nachtrag ab.'))
        else:
            _check_purchase_ntg_review(origin, self)
            if origin.sab_purchase_ntg_open_review_id != self:
                raise ValidationError(_('Bitte die aktuelle Angebotsrevision öffnen.'))
        pending = self.sab_purchase_ntg_source_ids.filtered(
            lambda row: not row.sab_material_removed and not row.sab_purchase_ntg_calculation_ids)
        if pending:
            raise ValidationError(_('Im Reiter „Technische Nachträge“ fehlen noch Kalkulationen für %s.') %
                                  ', '.join(dict.fromkeys(row.sab_cabinet_label or row.display_name for row in pending)))
        snapshot = _customer_approval_snapshot(self.sudo(), origin.sudo())
        # Only price-checked increases may differ from their contractual quantities.
        increases = {r['calculation_line_id'] for r in snapshot['lines'] if r.get('kind') == 'quantity'}
        copied = self.sab_calculation_line_ids.filtered('sab_purchase_ntg_origin_line_id')
        if (set(copied.sab_purchase_ntg_origin_line_id.ids) != set(origin.sab_calculation_line_ids.ids)
                or any(row.id not in increases and _offer_line_data(row) != _offer_line_data(row.sab_purchase_ntg_origin_line_id)
                       for row in copied)):
            raise ValidationError(_('Die kopierten Positionen stimmen nicht mit dem Hauptauftrag überein.'))
        rows = snapshot['lines']
        units = {'pcs': 'St.', 'm': 'm', 'kg': 'kg'}
        return {'origin': origin.sab_offer_reference or origin.name,
                'line_ids': [r['calculation_line_id'] for r in rows if r.get('kind') != 'quantity'],
                'increases': {r['calculation_line_id']: r for r in rows if r.get('kind') == 'quantity'},
                'units': {r['calculation_line_id']: units.get(r['material_unit'], 'Einh.')
                          if r['quantity'] == r['material_quantity'] else 'Einh.' for r in rows},
                'net': self.currency_id.round(sum(r['net'] for r in rows))}

    def _sab_ntg_offer_scopes(self):
        # Keep the original proof intact. A historical timestamp-based proof
        # counts only when the old comparison still matches exactly.
        return (self._sab_ntg_offer_fingerprint(), self._sab_ntg_offer_fingerprint(legacy=True))

    def _sab_ntg_offer_fingerprint(self, *, legacy=False):
        self.ensure_one()
        template = self.env['sab.offer.print.template'].effective_template(self.company_id)
        contact = self.partner_id
        commercial = contact.commercial_partner_id
        return ('' if legacy else 'v2:') + _digest(
            self.id, self.sab_offer_reference, self.name, self.date_order, self.company_id.id,
            self.currency_id.id, contact.id,
            contact.write_date if legacy else _offer_contact_data(contact),
            commercial.write_date if legacy else _offer_contact_data(commercial), self.user_id.id,
            self.sab_revision_of_id.id, self.client_order_ref, self.sab_project_id.name,
            template.id, template.write_date, self.sab_object_discount_percent, self.sab_transport_cost,
            self.sab_vat_rate, self.sab_offer_net_total, self.sab_offer_gross_total, self.sab_service_description,
            self.sab_delivery_time_text, self.sab_payment_text, self.sab_reservations_text, self.sab_additional_terms_text,
            # Preserve the exact digest for legacy offers without the new agreement.
            *((self.sab_delivery_clause, self.sab_transport_text) if self.sab_delivery_terms_active else ()),
            *(("per-slip", self.sab_included_deliveries, self.sab_extra_delivery_price)
              if self.sab_per_slip_delivery else ()),
            [(line.id, line.sequence, line.unit_total_minutes, line.sab_purchase_ntg_material_line_id.id,
              _offer_line_data(line)) for line in self.sab_calculation_line_ids.sorted('id')],
            [(row.id, row.sab_material_removed, row.quantity,
              (row.sab_ntg_purchase_basis or {}).get('unit_purchase_price', row.unit_purchase_price))
             for row in self.sab_purchase_ntg_source_ids.sorted('id')])

    def _sab_ntg_locked_offer(self):
        self.ensure_one()
        self.check_access('write')
        _check_manual_user(self.env)
        self.env.flush_all()
        (self.sab_revision_of_id | self)._sab_lock_bom_order()
        self.env.cr.execute('SELECT id FROM sab_offer_calculation_line WHERE order_id = %s ORDER BY id FOR UPDATE',
                            [self.id])
        rows = self.sab_purchase_ntg_source_ids | self.sab_calculation_line_ids.sab_increase_material_id
        _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
        self.env.invalidate_all(flush=False)
        return self._sab_ntg_offer_data()

    def action_sab_open_updated_offer(self):
        self.ensure_one()
        self.check_access('read')
        if not self.sab_purchase_ntg_review:
            raise ValidationError(_('Bitte eine vorhandene Angebotsrevision auswählen.'))
        return {'type': 'ir.actions.act_window', 'name': _('Aktualisiertes Angebot'),
                'res_model': self._name, 'res_id': self.id, 'target': 'current',
                'view_mode': 'form', 'views': [(self.env.ref('sale.view_order_form').id, 'form')],
                'context': {'create': False}}

    def action_sab_ntg_commercial(self):
        self.ensure_one()
        self.check_access('read')
        if not (self.env.is_superuser() or self.env.user.has_group('sales_team.group_sale_manager')
                or self.env.user.has_group('account.group_account_invoice')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Für diese Prüfung sind Vertriebsleitungs- oder Rechnungsrechte erforderlich.'))
        if not self.sab_purchase_ntg_review or self.company_id != self.env.company:
            raise ValidationError(_('Bitte die passende Angebotsrevision am Hauptauftrag auswählen.'))
        self.sab_revision_of_id.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Kaufmännische Prüfung'),
                'res_model': self._name, 'res_id': self.id, 'target': 'new',
                'view_mode': 'form', 'views': [(self.env.ref('sab_project.view_sab_ntg_commercial_form').id, 'form')],
                'context': {'create': False}}

    def action_sab_send_ntg_offer(self):
        if self.env.context.get("sab_prompt_delivery_terms") and self._sab_delivery_price_missing():
            return self._sab_delivery_terms_dialog("send")
        return self._sab_open_ntg_mail()

    def action_sab_resend_ntg_offer(self):
        return self._sab_open_ntg_mail(resend=True)

    def _sab_open_ntg_mail(self, *, resend=False):
        self.ensure_one()
        wizard = self.env['sab.purchase.ntg.offer.mail'].with_context(
            {'allowed_company_ids': [self.env.company.id], 'lang': self.env.lang}).create(
                {'review_id': self.id, 'resend': resend})
        return {'type': 'ir.actions.act_window',
                'name': _('Angebot erneut versenden') if resend else _('Angebot versenden'),
                'res_model': wizard._name, 'res_id': wizard.id, 'target': 'new',
                'view_mode': 'form', 'views': [(False, 'form')]}


class NtgOfferExternal(models.TransientModel):
    _name = 'sab.ntg.offer.external'
    _description = 'Nachweis für extern versendetes Nachtragsangebot'

    review_id = fields.Many2one('sale.order', string='Angebot', required=True, readonly=True, ondelete='cascade')
    scope = fields.Char(readonly=True)
    currency_id = fields.Many2one(related='review_id.currency_id')
    ntg_net = fields.Monetary(string='Zusätzlich netto vor Nachlass', readonly=True)
    sent_date = fields.Date(string='Versanddatum', default=fields.Date.context_today)
    reference = fields.Char(string='Versandnachweis')

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        clean = self.with_context({'allowed_company_ids': [self.env.company.id], 'lang': self.env.lang})
        for vals in vals_list:
            if set(vals) != {'review_id'} or type(vals['review_id']) is not int:
                raise AccessError(_('Die Suite legt den Angebotsstand fest.'))
            order = clean.env['sale.order'].browse(vals['review_id']).exists()
            if not order or order.sab_purchase_ntg_approved_at:
                raise ValidationError(_('Bitte einen offenen Nachtragsentwurf auswählen.'))
            details = order._sab_ntg_locked_offer()
            scope = order._sab_ntg_offer_fingerprint()
            order._sab_ntg_check_dispatch(scope, preview=True)
            prepared.append(dict(review_id=order.id, scope=scope, ntg_net=details['net']))
        return super(NtgOfferExternal, clean).create(prepared)

    def write(self, vals):
        if set(vals) - {'sent_date', 'reference'}:
            raise AccessError(_('Nur Versanddatum und Nachweis sind bearbeitbar.'))
        return super().write(vals)

    def action_record(self):
        self.ensure_one()
        self.check_access('write')
        self = self.with_context({'allowed_company_ids': [self.env.company.id], 'lang': self.env.lang})
        with self.env.cr.savepoint():
            self.env.cr.execute('SELECT id FROM sab_ntg_offer_external WHERE id = %s FOR UPDATE', [self.id])
            self.invalidate_recordset()
            reference = (self.reference or '').strip()
            if not self.sent_date or self.sent_date > fields.Date.context_today(self) or not reference:
                raise ValidationError(_('Bitte den erfolgten Versand mit Datum und Nachweis angeben.'))
            self.review_id._sab_record_ntg_external(self.scope, self.sent_date, reference)
        return {'type': 'ir.actions.act_window_close'}


class NtgOfferMail(models.TransientModel):
    _name = 'sab.purchase.ntg.offer.mail'
    _description = 'Aktualisiertes Angebot mit Nachträgen versenden'

    review_id = fields.Many2one('sale.order', string='Angebot', required=True, readonly=True, ondelete='cascade')
    recipient = fields.Char(string='An', readonly=True)
    test_mode = fields.Boolean(readonly=True)
    subject = fields.Char(string='Betreff', required=True)
    body = fields.Text(string='Nachricht', required=True)
    currency_id = fields.Many2one(related='review_id.currency_id')
    ntg_net = fields.Monetary(string='Davon Mehrmengen und neue NTG vor Nachlass', readonly=True)
    offer_net = fields.Monetary(string='Angebot netto', readonly=True)
    filename = fields.Char(readonly=True)
    pdf_file = fields.Binary(string='Angebots-PDF', attachment=False, readonly=True)
    scope = fields.Char(readonly=True)
    previous_dispatch = fields.Char(readonly=True)
    confirm_resend = fields.Boolean(string='Erneuten Versand des unveränderten Angebots bestätigen')
    queued_mail_id = fields.Many2one('mail.mail', readonly=True, copy=False, ondelete='cascade')

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        clean = self.with_context({'allowed_company_ids': [self.env.company.id], 'lang': self.env.lang})
        for vals in vals_list:
            if (set(vals) - {'review_id', 'resend'} or type(vals.get('review_id')) is not int
                    or type(vals.get('resend', False)) is not bool):
                raise AccessError(_('Angebot, Empfänger und PDF werden durch die Suite festgelegt.'))
            order = clean.env['sale.order'].browse(vals['review_id']).exists()
            if not order:
                raise ValidationError(_('Das Angebot wurde nicht gefunden.'))
            details = order._sab_ntg_locked_offer()
            history, original = order._sab_ntg_check_dispatch(
                order._sab_ntg_offer_fingerprint(), preview=True, resend=vals.get('resend', False))
            test, address = _routing(order)
            if original:
                pdf, kind = original.attachment_ids.raw, 'pdf'
            else:
                report = order._sab_offer_print_report()
                reports = clean.env['ir.actions.report'].with_context(
                    sab_offer_print_template_id=report.env.context['sab_offer_print_template_id'],
                    force_report_rendering=True)
                pdf, kind = reports._render_qweb_pdf(report.id, res_ids=order.ids)
            if kind != 'pdf' or not pdf.startswith(b'%PDF-'):
                raise ValidationError(_('Das aktualisierte Angebot konnte nicht als PDF erstellt werden.'))
            ref = order.sab_offer_reference or order.name
            prepared.append(dict(review_id=order.id, test_mode=test, recipient=address,
                subject=_('Aktualisiertes Angebot %s') % ref,
                body=_('Guten Tag,\n\nanbei erhalten Sie unser aktualisiertes Angebot %s. '
                       'Die Änderungen sind im Angebot gekennzeichnet.\n\n'
                       'Mit freundlichen Grüßen\n%s') % (ref, self.env.user.name),
                filename='Angebot-%s.pdf' % ref.replace('/', '-'),
                pdf_file=base64.b64encode(pdf), ntg_net=details['net'], offer_net=order.sab_offer_net_total,
                scope=order._sab_ntg_offer_fingerprint(),
                previous_dispatch=history, confirm_resend=False))
        return super(NtgOfferMail, clean).create(prepared)

    def write(self, vals):
        if set(vals) - {'subject', 'body', 'confirm_resend'} or self.filtered('queued_mail_id'):
            raise AccessError(_('Nur Betreff, Nachricht und Versandbestätigung sind vor dem Versand bearbeitbar.'))
        return super().write(vals)

    def action_send(self):
        self.ensure_one()
        self.check_access('write')
        self = self.with_context({'allowed_company_ids': [self.env.company.id], 'lang': self.env.lang})
        with self.env.cr.savepoint():
            self.env.cr.execute('SELECT id FROM sab_purchase_ntg_offer_mail WHERE id = %s FOR UPDATE', [self.id])
            self.invalidate_recordset()
            review = self.review_id
            review._sab_ntg_locked_offer()
            Mail = self.env['mail.mail'].sudo()
            if self.queued_mail_id or Mail.search_count([
                    ('sab_ntg_offer_id', '=', review.id), ('state', '=', 'outgoing')]):
                raise ValidationError(_('Dieses Angebot wurde bereits in den Postausgang gelegt.'))
            if self.previous_dispatch and not self.confirm_resend:
                raise ValidationError(_('Bitte den erneuten Versand ausdrücklich bestätigen.'))
            review._sab_ntg_check_dispatch(self.scope, previous_dispatch=self.previous_dispatch)
            if (_routing(review) != (self.test_mode, self.recipient)
                    or self.scope != review._sab_ntg_offer_fingerprint()):
                raise ValidationError(_('Angebot oder Empfänger geändert. Bitte „Angebot versenden“ erneut öffnen.'))
            sender = _email(self.env.user.email) or _email(self.env.company.email)
            if not sender or not self.subject.strip() or not self.body.strip() or '\n' in self.subject or '\r' in self.subject:
                raise ValidationError(_('Bitte Absenderadresse, Betreff und Nachricht prüfen.'))
            attachment = self.env['ir.attachment'].create({
                'name': self.filename, 'datas': self.pdf_file, 'mimetype': 'application/pdf',
                'res_model': 'sale.order', 'res_id': review.id})
            mail = Mail.create({
                'model': 'sale.order', 'res_id': review.id, 'subject': self.subject,
                'body_html': tools.plaintext2html(self.body), 'email_to': self.recipient, 'email_from': sender,
                'attachment_ids': [Command.set(attachment.ids)], 'auto_delete': False})
            mail._sab_bind_ntg_offer(review.id, self.env.uid, self.scope, self.test_mode, self.previous_dispatch)
            mail._prepare_outgoing_list()
            super(NtgOfferMail, self).write({'queued_mail_id': mail.id})
        return {'type': 'ir.actions.act_window_close'}


_MAIL_KEYS = {'sab_ntg_offer_id', 'sab_ntg_author_id', 'sab_ntg_scope', 'sab_ntg_envelope', 'sab_ntg_test',
              'sab_ntg_previous_dispatch'}


class MailNtgOffer(models.Model):
    _inherit = 'mail.mail'

    sab_ntg_offer_id = fields.Many2one('sale.order', readonly=True, copy=False, index=True, ondelete='restrict')
    sab_ntg_author_id = fields.Many2one('res.users', readonly=True, copy=False, ondelete='restrict')
    sab_ntg_scope = fields.Char(readonly=True, copy=False)
    sab_ntg_envelope = fields.Char(readonly=True, copy=False)
    sab_ntg_test = fields.Boolean(readonly=True, copy=False)
    sab_ntg_previous_dispatch = fields.Char(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**vals, **dict.fromkeys(_MAIL_KEYS, False)} for vals in vals_list])

    def write(self, vals):
        if _MAIL_KEYS.intersection(vals):
            raise AccessError(_('Die Zuordnung zum Nachtragsangebot ist geschützt.'))
        return super().write(vals)

    def _sab_ntg_envelope_digest(self):
        return _digest(self.id, self.mail_message_id.id, self.email_from, self.email_to, self.reply_to,
                       self.subject, self.body_html, self.attachment_ids.ids, self.attachment_ids.checksum,
                       self.attachment_ids.name)

    def _sab_bind_ntg_offer(self, review_id, uid, scope, test, previous_dispatch=False):
        self.ensure_one()
        super().write({'sab_ntg_offer_id': review_id, 'sab_ntg_author_id': uid, 'sab_ntg_scope': scope,
                       'sab_ntg_test': test, 'sab_ntg_envelope': self._sab_ntg_envelope_digest(),
                       'sab_ntg_previous_dispatch': previous_dispatch})

    def _prepare_outgoing_list(self, mail_server=False, doc_to_followers=None):
        self.ensure_one()
        order = self.sudo().sab_ntg_offer_id
        if not order:
            return super()._prepare_outgoing_list(mail_server, doc_to_followers)
        author = self.sudo().sab_ntg_author_id
        if not author.active:
            raise AccessError(_('Der Absender ist nicht mehr aktiv.'))
        review = order.with_user(author).with_context({'allowed_company_ids': [order.company_id.id]})
        review._sab_ntg_locked_offer()
        review._sab_ntg_check_dispatch(self.sab_ntg_scope, current_mail=self,
                                       previous_dispatch=self.sab_ntg_previous_dispatch)
        cr = self.env.cr
        cr.execute('SELECT id FROM mail_mail WHERE id = %s FOR UPDATE', [self.id])
        cr.execute('SELECT id FROM mail_message WHERE id = %s FOR UPDATE', [self.mail_message_id.id])
        cr.execute('SELECT id FROM ir_attachment WHERE id = ANY(%s) ORDER BY id FOR UPDATE',
                   [self.attachment_ids.ids])
        if (self.model != 'sale.order' or self.res_id != review.id or self.recipient_ids or self.email_cc
                or self.headers or self.auto_delete or len(self.attachment_ids) != 1
                or self.attachment_ids.res_model != 'sale.order' or self.attachment_ids.res_id != review.id
                or self.sab_ntg_envelope != self._sab_ntg_envelope_digest()
                or self.sab_ntg_scope not in review._sab_ntg_offer_scopes()
                or _routing(review) != (self.sab_ntg_test, self.email_to)):
            raise ValidationError(_('Angebot oder E-Mail geändert. Bitte Versand erneut vorbereiten.'))
        variants = super()._prepare_outgoing_list(mail_server, doc_to_followers)
        if (len(variants) != 1 or variants[0]['email_to_normalized'] != [self.email_to]
                or variants[0]['email_cc'] or len(variants[0]['attachments']) != 1
                or variants[0]['attachments'][0][2] != 'application/pdf'
                or variants[0]['attachments'][0][1] != self.attachment_ids.raw):
            raise ValidationError(_('Bitte Empfänger und PDF-Anhang des Angebots prüfen.'))
        return variants
