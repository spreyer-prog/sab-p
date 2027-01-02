from math import isfinite

from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import email_normalize, email_split
from .sab_vendor_contact import _development, _recipient


class PurchaseOrderLineSabDeliveryOverdue(models.Model):
    _inherit = 'purchase.order.line'

    sab_delivery_overdue_days = fields.Integer(
        string='Überfällig (Tage)', compute='_compute_sab_delivery_overdue_days',
        search='_search_sab_delivery_overdue_days',
    )

    @api.depends('date_planned', 'sab_receipt_line_status', 'order_id.sab_is_suite_order',
                 'order_id.sab_order_sent_at', 'order_id.sab_order_dispatch_state')
    @api.depends_context('tz')
    def _compute_sab_delivery_overdue_days(self):
        today = fields.Date.context_today(self)
        for line in self:
            date = fields.Date.to_date(line.date_planned)
            order = line.order_id
            dispatched = not order.sab_is_suite_order or (
                order.sab_order_dispatch_state == 'sent' and order.sab_order_sent_at)
            line.sab_delivery_overdue_days = (
                max((today - date).days, 0)
                if dispatched and date and line.sab_receipt_line_status in ('open', 'partial') else 0
            )


    @api.model
    def _sab_open_overdue_domain(self):
        return [
            ('order_id.sab_is_suite_order', '=', True),
            ('order_id.state', '=', 'purchase'),
            ('order_id.sab_order_dispatch_state', '=', 'sent'),
            ('order_id.sab_order_sent_at', '!=', False),
            ('sab_receipt_line_status', 'in', ('open', 'partial')),
            ('date_planned', '<', fields.Datetime.to_datetime(fields.Date.context_today(self))),
        ]

    @api.model
    def _search_sab_delivery_overdue_days(self, operator, value):
        if operator == '>' and value == 0:
            return self._sab_open_overdue_domain()
        return NotImplemented


    def action_sab_queue_delivery_reminder(self):
        """Explicit supplier inquiry for selected, still overdue native lines."""
        self.check_access('read')
        orders = self.mapped('order_id')
        if not self or not orders:
            raise ValidationError('Bitte überfällige Artikel auswählen.')
        orders._sab_check_purchase_action_user()
        orders.check_access('write')
        if any(order.company_id != self.env.company for order in orders):
            raise AccessError('Bitte nur Bestellungen der aktiven Firma auswählen.')
        with self.env.cr.savepoint():
            orders._sab_lock_membership_heads()
            orders.invalidate_recordset()
            self.invalidate_recordset()
            if any(order.company_id != self.env.company for order in orders):
                raise AccessError('Bitte nur Bestellungen der aktiven Firma auswählen.')
            orders.check_access('write')
            current = self.search(self._sab_open_overdue_domain() + [('id', 'in', self.ids)])
            if (set(current.ids) != set(self.ids) or
                    set(current.mapped('order_id').ids) != set(orders.ids)):
                raise ValidationError('Die Auswahl enthält nicht mehr überfällige Artikel. Bitte aktualisieren.')
            for order in orders:
                lines = current.filtered(lambda line: line.order_id == order)
                address = (_recipient(self.env, order.partner_id) if _development(self.env)
                           else order.partner_id.email) or ''
                sender = self.env.user.email or order.company_id.email or ''
                if any('\n' in value or '\r' in value or len(email_split(value)) != 1
                       for value in (address, sender)):
                    raise ValidationError('Eine eindeutige Lieferanten- und Absender-E-Mail ist erforderlich.')
                address, sender = email_normalize(address), email_normalize(sender)
                if not address or not sender:
                    raise ValidationError('Eine gültige Lieferanten- und Absender-E-Mail ist erforderlich.')
                subject = 'Liefertermin-Nachfrage – Bestellung %s' % order.name
                if '\n' in subject or '\r' in subject:
                    raise ValidationError('Die Bestellnummer ist für eine E-Mail nicht eindeutig.')
                rows = []
                for line in lines:
                    if (not line.sab_ordered_supplier_article_number or
                            not line.sab_receipt_overview_uom_id or
                            not isfinite(line.sab_receipt_open_stock_qty) or
                            line.sab_receipt_open_stock_qty <= 0):
                        raise ValidationError('Artikelnummer oder offene Liefermenge ist nicht eindeutig.')
                    rows.append(Markup('<li>%s – offen: %s %s – Termin: %s</li>') % (
                        line.sab_ordered_supplier_article_number,
                        format(line.sab_receipt_open_stock_qty, '.15g'),
                        line.sab_receipt_overview_uom_id.name,
                        fields.Date.to_date(line.date_planned).isoformat()))
                body = (Markup('<p>Guten Tag,</p><p>zu unserer Bestellung %s sind folgende Positionen überfällig:</p><ul>')
                        % order.name + Markup('').join(rows) +
                        Markup('</ul><p>Bitte teilen Sie uns den neuen verbindlichen Liefertermin mit. Vielen Dank.</p>'))
                # No caller-supplied recipients, attachments or context defaults.
                # Mail creation is elevated only for this exact verified order and payload.
                mail = self.env['mail.mail'].sudo().with_context({}, allowed_company_ids=[order.company_id.id])
                if mail.search_count([('model', '=', 'purchase.order'), ('res_id', '=', order.id),
                                      ('subject', '=', subject), ('state', '=', 'outgoing')]):
                    raise ValidationError('Für diese Bestellung ist bereits eine Liefertermin-Nachfrage in der Warteschlange.')
                mail.create({'model': 'purchase.order', 'res_id': order.id,
                             'subject': subject, 'body_html': body, 'email_to': address,
                             'email_from': sender, 'author_id': self.env.user.partner_id.id,
                             'message_type': 'email', 'auto_delete': False})
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': 'Liefertermin-Nachfrage',
                           'message': 'Die Nachfrage wurde in die E-Mail-Warteschlange aufgenommen.',
                           'type': 'success', 'sticky': False}}


class PurchaseOrderSabDeliveryOverdue(models.Model):
    _inherit = 'purchase.order'

    sab_delivery_overdue_count = fields.Integer(
        string='Überfällige Artikelpositionen', compute='_compute_sab_delivery_overdue_count',
        search='_search_sab_delivery_overdue_count',
    )

    @api.depends('order_line.sab_delivery_overdue_days')
    @api.depends_context('tz')
    def _compute_sab_delivery_overdue_count(self):
        for order in self:
            order.sab_delivery_overdue_count = len(
                order.order_line.filtered(lambda line: line.sab_delivery_overdue_days > 0)
            )

    @api.model
    def _search_sab_delivery_overdue_count(self, operator, value):
        if operator == '>' and value == 0:
            return [('order_line', 'any', self.env['purchase.order.line']._sab_open_overdue_domain())]
        return NotImplemented
