from odoo import api, fields, models


class PurchaseOrderLineSabDeliveryOverdue(models.Model):
    _inherit = 'purchase.order.line'

    sab_delivery_overdue_days = fields.Integer(
        string='Überfällig (Tage)', compute='_compute_sab_delivery_overdue_days',
        search='_search_sab_delivery_overdue_days',
    )

    @api.depends('date_planned', 'sab_receipt_line_status')
    @api.depends_context('tz')
    def _compute_sab_delivery_overdue_days(self):
        today = fields.Date.context_today(self)
        for line in self:
            date = fields.Date.to_date(line.date_planned)
            line.sab_delivery_overdue_days = (
                max((today - date).days, 0)
                if date and line.sab_receipt_line_status in ('open', 'partial') else 0
            )


    @api.model
    def _sab_open_overdue_domain(self):
        return [
            ('order_id.sab_is_suite_order', '=', True),
            ('order_id.state', '=', 'purchase'),
            ('sab_receipt_line_status', 'in', ('open', 'partial')),
            ('date_planned', '<', fields.Datetime.to_datetime(fields.Date.context_today(self))),
        ]

    @api.model
    def _search_sab_delivery_overdue_days(self, operator, value):
        if operator == '>' and value == 0:
            return self._sab_open_overdue_domain()
        return NotImplemented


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
