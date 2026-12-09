"""Private bridge for an already prepared native purchase mail list."""
from odoo import models
from odoo.exceptions import ValidationError

from .sab_purchase_dispatch_envelope import dispatch_prepared_digest


class MailMailSabPreparedDispatch(models.Model):
    _inherit = 'mail.mail'

    def _sab_capture_prepared_purchase_dispatch(self, variants, build_sender):
        """Capture an open SAB-P order's prepared mail and locked value snapshot.

        Not a send authorization. No mail creation, re-rendering, write or
        implicit call to _prepare_outgoing_list (which can create tokens).
        A future trusted caller must hold the mail/attachment locks and pass
        the actual list and sender from the native _send invocation.
        """
        self.ensure_one()
        self.check_access('read')
        if self.model != 'purchase.order' or not self.res_id:
            raise ValidationError('Keine Einkaufsbestellung zur Versandaufnahme.')
        order = self.env['purchase.order'].browse(self.res_id).exists()
        if not order:
            raise ValidationError('Bestellung zur Versandaufnahme fehlt.')
        order.check_access('read')
        order._sab_check_purchase_action_user()
        if not order._sab_open_dispatch_orders():
            raise ValidationError('Keine offene SAB-P-Bestellung zur Versandaufnahme.')
        keys, signal, document = order._sab_locked_dispatch_document_snapshot()
        digest = dispatch_prepared_digest(
            order_id=order.id, signal_digest=signal, document_digest=document,
            mail_id=self.id, message_record_id=self.mail_message_id.id,
            build_sender=build_sender, variants=variants,
        )
        return keys, signal, document, digest
