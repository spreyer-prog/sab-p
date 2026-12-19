"""Private append-only candidate capture; not an authorization to send."""
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


def candidate_values(company_id, order_id, mail_id, message_id, uid, signal, document, prepared):
    ids = (company_id, order_id, mail_id, message_id, uid)
    if any(type(value) is not int or value <= 0 for value in ids):
        raise ValueError('Ungültige Versandaufnahme-ID.')
    if any(not isinstance(value, str) or re.fullmatch(r'[0-9a-f]{64}', value) is None
           for value in (signal, document, prepared)):
        raise ValueError('Ungültiger Versandaufnahme-Fingerabdruck.')
    return dict(zip(('company_snapshot_id', 'order_snapshot_id', 'mail_snapshot_id',
                     'message_snapshot_id', 'captured_by_uid', 'signal_digest',
                     'document_digest', 'prepared_digest'), ids + (signal, document, prepared)))


class PurchaseDispatchBinding(models.Model):
    _name = 'sab.purchase.dispatch.binding'
    _description = 'SAB-P Versandaufnahme (keine Versandfreigabe)'
    _order = 'id desc'

    company_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    order_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    mail_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    message_snapshot_id = fields.Integer(required=True, readonly=True)
    captured_by_uid = fields.Integer(required=True, readonly=True)
    captured_at = fields.Datetime(required=True, readonly=True)
    signal_digest = fields.Char(required=True, readonly=True)
    document_digest = fields.Char(required=True, readonly=True)
    prepared_digest = fields.Char(required=True, readonly=True)
    _unique_mail = models.Constraint('UNIQUE(mail_snapshot_id)',
                                     'Für diese Mail existiert bereits eine Versandaufnahme.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Versandaufnahmen werden ausschließlich systemseitig angelegt.')

    def write(self, vals):
        raise AccessError('Versandaufnahmen können nicht geändert werden.')

    @api.ondelete(at_uninstall=False)
    def _unlink_dispatch_binding(self):
        raise AccessError('Versandaufnahmen dürfen nicht gelöscht werden.')

    @api.model
    def _sab_record_prepared_candidate(self, mail, variants, build_sender):
        """Record one candidate; no automatic call and no permission to send.

        Future caller must classify a real supplier dispatch, hold mail and
        attachment locks, and prove that the rendered document is current.
        Never pass prepared values from RPC. No foreign keys to auto-deleted
        mails or business records; the audit snapshot must survive deletion.
        """
        if mail._name != 'mail.mail' or mail.env != self.env:
            raise ValidationError('Ungültiger Versandaufnahme-Kontext.')
        mail.ensure_one()
        mail.check_access('read')
        if mail.model != 'purchase.order' or not mail.res_id:
            raise ValidationError('Keine Einkaufsbestellung zur Versandaufnahme.')
        order = self.env['purchase.order'].browse(mail.res_id).exists()
        if not order:
            raise ValidationError('Bestellung zur Versandaufnahme fehlt.')
        order.check_access('read')
        order._sab_check_purchase_action_user()
        if order.company_id not in self.env.companies:
            raise AccessError('Keine Berechtigung für diese Firma.')
        if not order._sab_open_dispatch_orders():
            raise ValidationError('Keine offene SAB-P-Bestellung zur Versandaufnahme.')
        order._sab_check_open_order_dispatch()
        _, signal, document, prepared = mail._sab_capture_prepared_purchase_dispatch(
            variants, build_sender)
        order.check_access('read')
        if order.company_id not in self.env.companies:
            raise AccessError('Keine Berechtigung für diese Firma.')
        try:
            values = candidate_values(order.company_id.id, order.id, mail.id,
                                      mail.mail_message_id.id, self.env.uid,
                                      signal, document, prepared)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        values['captured_at'] = fields.Datetime.now()
        store = self.with_context({}).sudo()
        # Do not silently overwrite or reissue a binding for the same mail.
        # SQL uniqueness also covers concurrent inserts; caller must roll back
        # on conflict. No existing mail or order record is modified.
        if store.search_count([('mail_snapshot_id', '=', mail.id)]):
            raise ValidationError('Für diese Mail existiert bereits eine Versandaufnahme.')
        return super(PurchaseDispatchBinding, store).create(values).id
