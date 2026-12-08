"""Private persistence for article requests; not yet a purchase transition gate."""
from hashlib import sha256

from psycopg2.errors import LockNotAvailable

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_signal_storage import authorize_decision, prepare_request
from .sab_purchase_signal_notification import notification_plan


class PurchaseSignalRequest(models.Model):
    _name = 'sab.purchase.signal.request'
    _description = 'Artikel-Ampel Freigabeantrag'
    _order = 'id desc'
    _rec_name = 'reason'

    # Snapshot identifiers intentionally have no foreign keys to business
    # records: deleting a draft must neither erase nor be blocked by its audit.
    company_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    order_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    line_snapshot_id = fields.Integer(required=True, readonly=True, index=True)
    product_snapshot_id = fields.Integer(required=True, readonly=True)
    order_label = fields.Char(readonly=True)
    product_label = fields.Char(readonly=True)
    quantity_label = fields.Char(readonly=True)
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
    notification_count = fields.Integer(string='E-Mail-Aufträge bei Antragstellung', readonly=True)
    notification_status = fields.Selection([
        ('not_recorded', 'Nicht erfasst (Altantrag)'), ('queued', 'E-Mail-Aufträge angelegt'),
        ('incomplete', 'Empfänger fehlen – Rollen/E-Mail prüfen'),
    ], string='Benachrichtigung bei Antragstellung', readonly=True, default='not_recorded')

    _unique_scope = models.Constraint('UNIQUE(key_digest)', 'Für diesen Artikelstand existiert bereits ein Antrag.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Artikelanträge werden ausschließlich systemseitig angelegt.')

    def write(self, vals):
        raise AccessError('Artikelanträge können nicht direkt geändert werden.')

    @api.ondelete(at_uninstall=False)
    def _unlink_signal_audit(self):
        raise AccessError('Artikelanträge dürfen nicht gelöscht werden.')

    @api.model
    def _sab_open_signal_line(self, line_id, access):
        if type(line_id) is not int or line_id <= 0:
            raise ValidationError('Ungültige Bestellposition.')
        line = self.env['purchase.order.line'].browse(line_id).exists()
        if not line:
            raise ValidationError('Bestellposition ist nicht mehr vorhanden.')
        line.check_access(access)
        key = line._sab_locked_signal_scopes()[line.id]
        line.check_access(access)
        order = line.order_id
        order.check_access('read')
        if order.company_id not in self.env.companies:
            raise AccessError('Keine Berechtigung für diese Firma.')
        if order.state not in ('draft', 'sent', 'to approve') or key is None:
            raise ValidationError('Keine offene freigabepflichtige Bestellposition.')
        return key

    @api.model
    def _sab_create_signal_request(self, line_id, reason, expected_order_id=None):
        if not self.env.user.has_group('sab_project.group_sab_purchasing'):
            raise AccessError('Nur der Einkauf darf Artikelanträge stellen.')
        key = self._sab_open_signal_line(line_id, 'write')
        if expected_order_id is not None and key[1] != expected_order_id:
            raise ValidationError('Die Position gehört nicht zur ausgewählten Bestellung.')
        try:
            values = prepare_request(key, reason)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        digest = sha256(values['approval_key'].encode('utf-8')).hexdigest()
        store = self.with_context({}).sudo()
        if store.search_count([('key_digest', '=', digest)]):
            raise ValidationError('Für diesen Artikelstand existiert bereits ein Antrag.')
        line = self.env['purchase.order.line'].browse(line_id)
        values.update(order_label=line.order_id.name, product_label=line.product_id.display_name,
                      quantity_label=f'{key[8]:f} {line.product_uom_id.name}')
        values.update(company_snapshot_id=key[0], order_snapshot_id=key[1],
                      line_snapshot_id=key[2], product_snapshot_id=key[3], key_digest=digest,
                      requested_by_uid=self.env.uid, requested_at=fields.Datetime.now(),
                      decided_by_uid=0, decided_at=False)
        plan, notification_status = self._sab_signal_notification_plan(key[0], values['required_role'])
        values.update(notification_count=len(plan), notification_status=notification_status)
        record = super(PurchaseSignalRequest, store).create(values)
        record._sab_queue_signal_notifications(plan)
        return record.with_env(self.env)

    @api.model
    def _sab_signal_notification_plan(self, company_id, required_role):
        users = self.env['res.users'].with_context({}).sudo().search([
            ('active', '=', True), ('share', '=', False), ('company_ids', 'in', [company_id]),
        ])
        candidates = [
            (user.partner_id.id,
             user.has_group('sab_project.group_sab_purchasing_manager'),
             user.has_group('sab_project.group_sab_management'),
             bool(user.partner_id.email))
            for user in users
        ]
        plan = notification_plan(required_role, candidates)
        complete = 'decision' in plan.values() and (
            required_role != 'management' or any(manager and has_email
                for _partner_id, manager, _director, has_email in candidates)
        )
        return plan, 'queued' if complete else 'incomplete'

    def _sab_queue_signal_notifications(self, plan):
        self.ensure_one()
        # Queue only; the transaction (including the audit) must commit first.
        # Do not place article, reason, price or vendor data in the email.
        queue = self.env['mail.mail'].with_context({}).sudo()
        for partner_id, purpose in sorted(plan.items()):
            subject = f'SAB-P Artikelfreigabe #{self.id}: ' + (
                'Entscheidung erforderlich' if purpose == 'decision' else 'Zur Information'
            )
            queue.create({
                'subject': subject,
                'body_html': '<p>Bitte prüfen Sie den Antrag in SAB-P unter Lager / Artikel-Ampelfreigaben.</p>',
                'recipient_ids': [(6, 0, [partner_id])],
                'auto_delete': False,
            })

    def _sab_decide_signal_request(self, decision):
        self.ensure_one()
        roles = {role for role, group in (
            ('purchasing_manager', 'sab_project.group_sab_purchasing_manager'),
            ('management', 'sab_project.group_sab_management'),
        ) if self.env.user.has_group(group)}
        if not roles:
            raise AccessError('Keine Berechtigung für Artikelfreigaben.')
        record = self.with_context({}).sudo().exists()
        if not record:
            raise ValidationError('Artikelantrag ist nicht mehr vorhanden.')
        key = self._sab_open_signal_line(record.line_snapshot_id, 'read')
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute('SELECT id FROM sab_purchase_signal_request WHERE id = %s FOR UPDATE NOWAIT',
                                    [record.id])
                if not self.env.cr.fetchone():
                    raise ValidationError('Artikelantrag ist nicht mehr vorhanden.')
                record.invalidate_recordset(flush=False)
                state = authorize_decision(key, record.approval_key, record.state, decision, roles)
                return super(PurchaseSignalRequest, record).write({
                    'state': state, 'decided_by_uid': self.env.uid, 'decided_at': fields.Datetime.now(),
                })
        except LockNotAvailable as error:
            raise ValidationError('Artikelantrag wird gleichzeitig bearbeitet.') from error
        except PermissionError as error:
            raise AccessError(str(error)) from error
        except ValueError as error:
            raise ValidationError(str(error)) from error
