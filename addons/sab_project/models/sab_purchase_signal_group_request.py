"""Private group audit persistence; public UI in a separate extension, no purchase gate yet."""
from psycopg2.errors import LockNotAvailable

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_signal_group_storage import authorize_group_decision, prepare_group_request
from .sab_purchase_signal_group_labels import group_quantity_labels


class PurchaseSignalGroupRequest(models.Model):
    _name = 'sab.purchase.signal.group.request'
    _description = 'Artikel-Ampel Gruppenfreigabeantrag'
    _order = 'id desc'
    _rec_name = 'reason'

    company_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    order_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    product_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    order_label = fields.Char(readonly=True)
    product_label = fields.Char(readonly=True)
    quantity_label = fields.Char(string='Gesamtmenge', readonly=True)
    maximum_label = fields.Char(string='Gelbe Höchstmenge', readonly=True)
    notification_count = fields.Integer(string='E-Mail-Aufträge bei Antragstellung', readonly=True)
    notification_status = fields.Selection([
        ('not_recorded', 'Nicht erfasst (Altantrag)'), ('queued', 'E-Mail-Aufträge angelegt'),
        ('incomplete', 'Empfänger fehlen – Rollen/E-Mail prüfen'),
    ], string='Benachrichtigung bei Antragstellung', readonly=True, default='not_recorded')
    approval_key = fields.Text(required=True, readonly=True, copy=False)
    key_digest = fields.Char(required=True, readonly=True, copy=False)
    required_role = fields.Selection([
        ('purchasing_manager', 'Einkaufsleitung'), ('management', 'Geschäftsführung'),
    ], required=True, readonly=True)
    reason = fields.Text(required=True, readonly=True)
    state = fields.Selection([
        ('pending', 'Offen'), ('approved', 'Freigegeben'), ('denied', 'Abgelehnt'),
    ], required=True, readonly=True, default='pending')
    requested_by_uid = fields.Integer(required=True, readonly=True)
    requested_at = fields.Datetime(required=True, readonly=True)
    decided_by_uid = fields.Integer(readonly=True)
    decided_at = fields.Datetime(readonly=True)
    _unique_scope = models.Constraint('UNIQUE(key_digest)', 'Für diesen Gruppenstand existiert bereits ein Antrag.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Gruppenanträge werden ausschließlich systemseitig angelegt.')

    def write(self, vals):
        raise AccessError('Gruppenanträge können nicht direkt geändert werden.')

    @api.ondelete(at_uninstall=False)
    def _unlink_signal_group_audit(self):
        raise AccessError('Gruppenanträge dürfen nicht gelöscht werden.')

    @api.model
    def _sab_open_signal_group(self, order_id, product_id, access):
        if any(type(value) is not int or value <= 0 for value in (order_id, product_id)):
            raise ValidationError('Ungültige Artikelgruppe.')
        order = self.env['purchase.order'].browse(order_id).exists()
        if not order:
            raise ValidationError('Bestellung ist nicht mehr vorhanden.')
        order.check_access(access)
        keys = order._sab_locked_signal_group_keys()
        order.check_access(access)
        if order.company_id not in self.env.companies:
            raise AccessError('Keine Berechtigung für diese Firma.')
        if order.state not in ('draft', 'sent', 'to approve'):
            raise ValidationError('Keine offene Bestellung.')
        return keys, (order.company_id.id, order.id, product_id)

    @api.model
    def _sab_create_group_request(self, order_id, product_id, reason):
        if not self.env.user.has_group('sab_project.group_sab_purchasing'):
            raise AccessError('Nur der Einkauf darf Gruppenanträge stellen.')
        keys, identity = self._sab_open_signal_group(order_id, product_id, 'write')
        try:
            values = prepare_group_request(keys, identity, reason)
            product = self.env['product.product'].browse(product_id)
            values.update(group_quantity_labels(values['approval_key'], product.uom_id.name))
        except ValueError as error:
            raise ValidationError(str(error)) from error
        store = self.with_context({}).sudo()
        if store.search_count([('key_digest', '=', values['key_digest'])]):
            raise ValidationError('Für diesen Gruppenstand existiert bereits ein Antrag.')
        values.update(order_label=self.env['purchase.order'].browse(order_id).name,
                      product_label=product.display_name)
        values.update(company_snapshot_id=identity[0], order_snapshot_id=identity[1],
                      product_snapshot_id=identity[2], requested_by_uid=self.env.uid,
                      requested_at=fields.Datetime.now(), decided_by_uid=0, decided_at=False)
        plan, notification_status = self.env['sab.purchase.signal.request']._sab_signal_notification_plan(
            identity[0], values['required_role'])
        values.update(notification_count=len(plan), notification_status=notification_status)
        record = super(PurchaseSignalGroupRequest, store).create(values)
        record._sab_queue_group_notifications(plan)
        return record.id

    def _sab_queue_group_notifications(self, plan):
        self.ensure_one()
        queue = self.env['mail.mail'].with_context({}).sudo()
        for partner_id, purpose in sorted(plan.items()):
            subject = f'SAB-P Artikel-Gruppenfreigabe #{self.id}: ' + (
                'Entscheidung erforderlich' if purpose == 'decision' else 'Zur Information'
            )
            queue.create({
                'subject': subject,
                'body_html': '<p>Bitte prüfen Sie den Antrag in SAB-P unter Einkauf / Lager – Artikel-Gruppenfreigaben.</p>',
                'recipient_ids': [(6, 0, [partner_id])],
                'auto_delete': False,
            })

    @api.model
    def _sab_decide_group_request(self, request_id, decision):
        roles = {role for role, group in (
            ('purchasing_manager', 'sab_project.group_sab_purchasing_manager'),
            ('management', 'sab_project.group_sab_management'),
        ) if self.env.user.has_group(group)}
        if not roles:
            raise AccessError('Keine Berechtigung für Artikelfreigaben.')
        if type(request_id) is not int or request_id <= 0:
            raise ValidationError('Ungültiger Gruppenantrag.')
        record = self.with_context({}).sudo().browse(request_id).exists()
        if not record:
            raise ValidationError('Gruppenantrag ist nicht mehr vorhanden.')
        if record.company_snapshot_id not in self.env.companies.ids:
            raise AccessError('Keine Berechtigung für diese Firma.')
        keys, identity = self._sab_open_signal_group(record.order_snapshot_id, record.product_snapshot_id, 'read')
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute('SELECT id FROM sab_purchase_signal_group_request WHERE id = %s FOR UPDATE NOWAIT',
                                    [record.id])
                if not self.env.cr.fetchone():
                    raise ValidationError('Gruppenantrag ist nicht mehr vorhanden.')
                record.invalidate_recordset(flush=False)
                if identity != (record.company_snapshot_id, record.order_snapshot_id, record.product_snapshot_id):
                    raise ValidationError('Gruppenantrag gehört nicht zur aktuellen Artikelgruppe.')
                stored = {field: record[field] for field in ('approval_key', 'key_digest', 'required_role', 'state')}
                state = authorize_group_decision(keys, identity, stored, decision, roles)
                return super(PurchaseSignalGroupRequest, record).write({
                    'state': state, 'decided_by_uid': self.env.uid, 'decided_at': fields.Datetime.now(),
                })
        except LockNotAvailable as error:
            raise ValidationError('Gruppenantrag wird gleichzeitig bearbeitet.') from error
        except PermissionError as error:
            raise AccessError(str(error)) from error
        except ValueError as error:
            raise ValidationError(str(error)) from error
