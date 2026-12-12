"""Protect native SAB-P order state transitions without trusting RPC context."""
from contextlib import contextmanager
from contextvars import ContextVar

from odoo import api, models
from odoo.exceptions import AccessError


_STATE_SCOPE = ContextVar('sab_native_purchase_state_scope', default=None)
_MARKER = 'sab_is_suite_order'


@contextmanager
def _sab_native_state_scope(orders, target):
    """Only the validated server action may authorize its own state write."""
    token = _STATE_SCOPE.set((orders.env.cr, orders.env.uid, frozenset(orders.ids), target))
    try:
        yield
    finally:
        _STATE_SCOPE.reset(token)


def _state_allowed(orders, order_id, target):
    scope = _STATE_SCOPE.get()
    return bool(scope and scope[0] is orders.env.cr and scope[1] == orders.env.uid
                and order_id in scope[2] and scope[3] == target)


class PurchaseOrderSabStateGuard(models.Model):
    _inherit = 'purchase.order'

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get([_MARKER, 'state'])
        if any(vals.get(_MARKER, defaults.get(_MARKER))
               and vals.get('state', defaults.get('state', 'draft')) != 'draft'
               for vals in vals_list):
            raise AccessError('SAB-P-Bestellungen müssen als Entwurf angelegt werden.')
        return super().create(vals_list)

    def write(self, vals):
        if not self or not {_MARKER, 'state'}.intersection(vals):
            return super().write(vals)
        self.check_access('write')
        for order in self:
            suite = order.sab_is_suite_order
            new_suite = bool(vals.get(_MARKER, suite))
            target = vals.get('state', order.state)
            if suite and not new_suite:
                raise AccessError('Die SAB-P-Kennzeichnung darf nicht entfernt werden.')
            if not suite and new_suite and (order.state != 'draft' or target != 'draft'):
                raise AccessError('Nur ein Entwurf kann als SAB-P-Bestellung gekennzeichnet werden.')
            if not (suite or new_suite) or target == order.state:
                continue
            # Native RFQ/print flows may still mark drafts as sent. The actual
            # send path is a separate gate; no other state transition is public.
            if order.state == 'draft' and target == 'sent':
                continue
            if not _state_allowed(self, order.id, target):
                raise AccessError('Bitte die vorgesehene SAB-P-Bestellaktion verwenden.')
        return super().write(vals)
