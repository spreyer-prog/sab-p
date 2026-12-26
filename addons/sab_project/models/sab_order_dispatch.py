"""One checked, order-specific PDF per native outbox entry. No SMTP in the RPC."""
from odoo import _, api, fields, models, tools, Command
from odoo.exceptions import AccessError, ValidationError
from .sab_purchase_dispatch_envelope import dispatch_prepared_digest
from .sab_vendor_contact import _missing, _recipient
from .sab_native_purchase_material_validation import _assert_bound_supplier_line


_PROTECTED = {
    "sab_order_dispatch_state", "sab_order_sent_at", "sab_order_mail_id",
    "sab_order_sender_id", "sab_order_digest",
}


class PurchaseOrderDispatch(models.Model):
    _inherit = "purchase.order"

    sab_order_dispatch_state = fields.Selection(
        [("pending", "Versand ausstehend"), ("sent", "Versendet"), ("failed", "Versand fehlgeschlagen")],
        string="Bestellversand", readonly=True, copy=False,
    )
    sab_order_sent_at = fields.Datetime(string="Versendet am", readonly=True, copy=False)
    sab_order_mail_id = fields.Many2one("mail.mail", readonly=True, copy=False, ondelete="set null")
    sab_order_sender_id = fields.Many2one("res.users", string="Versand beauftragt von", readonly=True, copy=False)
    sab_order_digest = fields.Char(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        # Also discard client-controlled default_* values.
        return super().create([{**vals, **dict.fromkeys(_PROTECTED, False)} for vals in vals_list])

    def write(self, vals):
        if _PROTECTED.intersection(vals):
            raise AccessError(_("Den Versandnachweis führt ausschließlich der Bestellversand."))
        return super().write(vals)

    def _sab_dispatch_write(self, vals):
        if not set(vals) <= _PROTECTED:
            raise AccessError(_("Ungültige Versanddaten."))
        return super(PurchaseOrderDispatch, self.sudo()).write(vals)

    def action_rfq_send(self):
        self.ensure_one()
        if not self.sab_is_suite_order:
            return super().action_rfq_send()
        if self.state not in ("draft", "sent"):
            raise AccessError(_("SAB-P-Bestellungen ausschließlich im Bestelldashboard bestellen."))
        # Native Odoo defaults to the binding PO template even on a draft.
        return super(PurchaseOrderDispatch, self.with_context(send_rfq=True)).action_rfq_send()

    def _sab_dispatch_recipient(self):
        self.ensure_one()
        partner = self.partner_id
        partner = partner.with_company(self.company_id)
        missing = _missing(partner)
        if not partner.active or missing:
            raise ValidationError(_("%s – Lieferantendaten ergänzen: %s") % (
                self.name, ", ".join(missing) or _("Kontakt nicht aktiv")))
        email = _recipient(self.env, partner)
        if self.sab_supplier_id and (not self.sab_supplier_id.active or self.sab_supplier_id.partner_id != partner):
            raise ValidationError(_("Lieferant und Rechnungspartner stimmen nicht überein."))
        return email

    def _sab_validate_dispatch(self):
        self.check_access("write")
        self._sab_check_purchase_action_user()
        if any(not o.sab_is_suite_order or o.state != "purchase" or o.company_id not in self.env.companies
               or o.sab_order_sent_at for o in self):
            raise ValidationError(_("Nur freigegebene, noch nicht versendete SAB-P-Bestellungen sind zulässig."))
        self._sab_assert_signal_group_approvals()
        self._sab_check_nonempty_purchase()
        self.order_line._sab_check_current_material_identity()
        self.order_line._sab_check_free_stock_line()
        for line in self.order_line.filtered("sab_purchase_requirement_id"):
            for requirement in line._sab_material_requirements():
                _assert_bound_supplier_line(line, requirement)
        for order in self:
            order._sab_dispatch_recipient()
            packages = order.sab_procurement_bom_ids | order.order_line._sab_material_requirements().mapped("bom_id")
            if any(bom.state != "released" or bom.purchase_release_state != "released" for bom in packages):
                raise ValidationError(_("Materialanforderung noch nicht für den Einkauf freigegeben."))

    def action_sab_order_and_send(self):
        if not self or not self.env.context.get("sab_order_dashboard"):
            raise AccessError(_("Bitte die Bestellungen im Bestelldashboard auswählen."))
        # No model, recipient, template, attachment, or default_* supplied via RPC.
        orders = self.with_context({"allowed_company_ids": self.env.companies.ids, "lang": self.env.lang})
        with orders.env.cr.savepoint():
            orders.check_access("write")
            orders._sab_lock_membership_heads()
            orders.invalidate_recordset()
            orders = orders.browse(sorted(set(orders.ids)))
            if any(not o.sab_is_suite_order or o.state not in ("draft", "sent", "to approve", "purchase")
                   or o.company_id not in orders.env.companies or o.sab_order_sent_at
                   or o.sab_order_dispatch_state in ("pending", "sent") for o in orders):
                raise ValidationError(_("Auswahl enthält eine ungültige, bereits beauftragte oder versendete Bestellung."))
            orders._sab_check_purchase_action_user()
            if any(o.acknowledged or o.sab_supplier_confirmation_state in ("matched", "accepted", "deviation")
                   or o.receipt_status in ("partial", "full") or o.sab_dashboard_partial for o in orders):
                raise ValidationError(_("Bereits bestätigte oder belieferte Bestellungen dürfen nicht erneut verschickt werden."))
            # Validate the entire selection before approval, PDF creation or queuing.
            # Opening the first incomplete supplier must never partially send a batch.
            for order in orders:
                if _missing(order.partner_id.with_company(order.company_id)):
                    return order.action_sab_vendor_contact()
                order._sab_dispatch_recipient()
            pending = orders.filtered(lambda o: o.state != "purchase")
            if pending:
                pending.button_approve()  # native, separate approval role required
            orders._sab_validate_dispatch()
            mails = orders.env["mail.mail"].sudo()
            for order in orders:
                mails |= order.with_company(order.company_id)._sab_queue_order_mail()
            mails.send_after_commit()
        return {"type": "ir.actions.client", "tag": "reload"}

    def _sab_queue_order_mail(self):
        self.ensure_one()
        recipient = self._sab_dispatch_recipient()
        sender = tools.email_normalize(self.env.user.email or self.company_id.email or "")
        if not sender:
            raise ValidationError(_("Bitte eine gültige Absenderadresse hinterlegen."))
        template = self.env.ref("purchase.email_template_edi_purchase_done")
        if template.model != "purchase.order":
            raise ValidationError(_("Ungültige Bestellvorlage."))
        values = template._generate_template([self.id], ["subject", "body_html"])[self.id]
        pdf, kind = self.env["ir.actions.report"]._render_qweb_pdf(
            "purchase.action_report_purchase_order", res_ids=[self.id])
        if kind != "pdf" or not pdf.startswith(b"%PDF-"):
            raise ValidationError(_("Die Bestellung konnte nicht als PDF erstellt werden."))
        attachment = self.env["ir.attachment"].create({
            "name": "Bestellung %s.pdf" % self.name, "raw": pdf, "mimetype": "application/pdf",
            "res_model": "purchase.order", "res_id": self.id,
        })
        mail = self.env["mail.mail"].sudo().create({
            "model": "purchase.order", "res_id": self.id, "subject": values["subject"],
            "body_html": values["body_html"], "email_to": recipient, "email_from": sender,
            "attachment_ids": [Command.set(attachment.ids)], "auto_delete": False,
        })
        variants = mail._prepare_outgoing_list()
        digest = self._sab_dispatch_digest(mail, variants)
        self._sab_dispatch_write({
            "sab_order_dispatch_state": "pending", "sab_order_mail_id": mail.id,
            "sab_order_sender_id": self.env.uid, "sab_order_digest": digest,
        })
        mail._sab_bind_order(self.id)
        return mail

    def _sab_dispatch_digest(self, mail, variants):
        self.ensure_one()
        _keys, signal, document = self._sab_locked_dispatch_document_snapshot()
        if (len(variants) != 1 or variants[0]["email_to_normalized"] != [self._sab_dispatch_recipient()]
                or variants[0]["email_cc"] or len(variants[0]["attachments"]) != 1
                or variants[0]["attachments"][0][2] != "application/pdf"):
            raise ValidationError(_("Bitte Empfänger und PDF-Anhang der Bestellung prüfen."))
        return dispatch_prepared_digest(
            order_id=self.id, signal_digest=signal, document_digest=document,
            mail_id=mail.id, message_record_id=mail.mail_message_id.id,
            build_sender=mail.email_from, variants=variants,
        )


class MailOrderDispatch(models.Model):
    _inherit = "mail.mail"

    sab_dispatch_order_id = fields.Many2one("purchase.order", readonly=True, copy=False, ondelete="restrict")

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**vals, "sab_dispatch_order_id": False} for vals in vals_list])

    def write(self, vals):
        if "sab_dispatch_order_id" in vals:
            raise AccessError(_("Unzulässige Bestellzuordnung."))
        return super().write(vals)

    def _sab_bind_order(self, order_id):
        super().write({"sab_dispatch_order_id": order_id})

    def _prepare_outgoing_list(self, mail_server=False, doc_to_followers=None):
        self.ensure_one()
        order = self.sudo().sab_dispatch_order_id
        if not order:
            return super()._prepare_outgoing_list(mail_server, doc_to_followers)
        order._sab_lock_membership_heads()
        order.invalidate_recordset()
        # This is the actual native preparation just before transport. Hold
        # the message and its one attachment alongside the locked order.
        self.env.cr.execute("SELECT id FROM mail_mail WHERE id = %s FOR UPDATE", [self.id])
        self.env.cr.execute("SELECT id FROM mail_message WHERE id = %s FOR UPDATE", [self.mail_message_id.id])
        self.env.cr.execute("SELECT id FROM ir_attachment WHERE id = ANY(%s) ORDER BY id FOR UPDATE",
                            [self.attachment_ids.ids])
        if (order.sab_order_mail_id != self or order.sab_order_dispatch_state != "pending"
                or not order.sab_order_sender_id.active or self.model != "purchase.order"
                or self.res_id != order.id or self.auto_delete):
            raise ValidationError(_("Die Bestellung ist für diesen Versand nicht mehr offen."))
        buyer = order.with_user(order.sab_order_sender_id).with_context(
            {"allowed_company_ids": [order.company_id.id]})
        buyer._sab_validate_dispatch()
        mail = self.with_company(order.company_id)
        variants = super(MailOrderDispatch, mail)._prepare_outgoing_list(mail_server, doc_to_followers)
        if buyer._sab_dispatch_digest(mail, variants) != order.sab_order_digest:
            raise ValidationError(_("Bestellung oder E-Mail wurde geändert. Bitte Versand erneut prüfen."))
        return variants

    def _postprocess_sent_message(self, success_pids, success_emails, failure_reason=False, failure_type=None):
        for mail in self.sudo().filtered("sab_dispatch_order_id"):
            order = mail.sab_dispatch_order_id
            if order.sab_order_mail_id != mail or order.sab_order_dispatch_state != "pending":
                continue
            sent = (mail.state == "sent" and not failure_type and not success_pids
                    and len(success_emails) == 1 and tools.email_normalize(success_emails[0]) == mail.email_to)
            order._sab_dispatch_write({
                "sab_order_dispatch_state": "sent" if sent else "failed",
                "sab_order_sent_at": fields.Datetime.now() if sent else False,
            })
        return super()._postprocess_sent_message(success_pids, success_emails, failure_reason, failure_type)


class MailComposeOrderDispatch(models.TransientModel):
    _inherit = "mail.compose.message"

    def _sab_purchase_dispatch_targets(self, res_ids):
        targets = super()._sab_purchase_dispatch_targets(res_ids)
        if self.model == "purchase.order" and res_ids:
            orders = self.env["purchase.order"].browse(res_ids)
            binding = self.template_id == self.env.ref("purchase.email_template_edi_purchase_done")
            if any(o.sab_is_suite_order and (binding or o.state not in ("draft", "sent")) for o in orders):
                raise AccessError(_("SAB-P-Bestellungen ausschließlich im Bestelldashboard bestellen."))
        return targets


class OrderMailTemplate(models.Model):
    _inherit = "mail.template"

    def _send_check_access(self, res_ids):
        super()._send_check_access(res_ids)
        if self.model == "purchase.order" and self == self.env.ref("purchase.email_template_edi_purchase_done"):
            if self.env["purchase.order"].browse(res_ids).filtered("sab_is_suite_order"):
                raise AccessError(_("SAB-P-Bestellungen ausschließlich im Bestelldashboard bestellen."))
