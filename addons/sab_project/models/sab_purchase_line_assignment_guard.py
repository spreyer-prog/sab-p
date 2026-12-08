"""Prevent moving SAB-P material outside the protected native order flow."""
from odoo import api, models
from odoo.exceptions import AccessError


_REQUIREMENT = 'sab_purchase_requirement_id'
_MARKER = 'sab_is_suite_order'
_FIELDS = ('order_id', _REQUIREMENT)


def _assert_assignment(source_suite, target_suite, requirement_id):
    if not target_suite and (source_suite or requirement_id):
        raise AccessError('SAB-P-Materialpositionen dürfen nur einer SAB-P-Bestellung zugeordnet werden.')


def _refresh_markers(orders):
    orders.flush_recordset([_MARKER])
    orders.invalidate_recordset([_MARKER], flush=False)


class PurchaseOrderLineSabAssignmentGuard(models.Model):
    _inherit = 'purchase.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(list(_FIELDS))
        prepared = [{**{name: defaults[name] for name in _FIELDS if name in defaults},
                     **vals} for vals in vals_list]
        orders = self.env['purchase.order'].browse(sorted({
            vals['order_id'] for vals in prepared if vals.get('order_id')
        }))
        orders._sab_lock_membership_heads()
        _refresh_markers(orders)
        markers = {order.id: order.sab_is_suite_order for order in orders}
        for vals in prepared:
            _assert_assignment(False, markers.get(vals.get('order_id'), False),
                               vals.get(_REQUIREMENT))
        # Forward effective defaults explicitly, including the requirement, so
        # the existing bridge sees the same link as this check.
        return super().create(prepared)

    def write(self, vals):
        if not self or not set(_FIELDS).intersection(vals):
            return super().write(vals)
        self.check_access('write')
        # Reuse the same ordered parent/line locks as membership revision.
        self._sab_lock_membership_change(vals.get('order_id'))
        self.flush_recordset([_REQUIREMENT])
        self.invalidate_recordset([_REQUIREMENT], flush=False)
        orders = self.mapped('order_id')
        if vals.get('order_id'):
            orders |= self.env['purchase.order'].browse(vals['order_id'])
        _refresh_markers(orders)
        markers = {order.id: order.sab_is_suite_order for order in orders}
        for line in self:
            source = line.order_id.id
            target = vals.get('order_id', source)
            requirement = vals.get(_REQUIREMENT, line.sab_purchase_requirement_id.id)
            _assert_assignment(markers.get(source, False), markers.get(target, False), requirement)
        return super().write(vals)
