"""Prevent moving SAB-P material outside the protected native order flow."""
from odoo import api, models
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable


_REQUIREMENT = 'sab_purchase_requirement_id'
_MARKER = 'sab_is_suite_order'
_FIELDS = ('order_id', _REQUIREMENT)


def _assert_assignment(source_suite, target_suite, requirement_id):
    if not target_suite and (source_suite or requirement_id):
        raise AccessError('SAB-P-Materialpositionen dürfen nur einer SAB-P-Bestellung zugeordnet werden.')


def _refresh_markers(orders):
    orders.flush_recordset([_MARKER])
    orders.invalidate_recordset([_MARKER], flush=False)


def _lock_requirement_identities(requirements):
    """Lock the shared demand, not merely the independent RFQ headers."""
    requirements.check_access('read')
    ids = tuple(sorted(set(requirements.ids)))
    if not ids:
        return
    cr = requirements.env.cr
    try:
        # The normal material action already holds these rows. NOWAIT also
        # protects direct native creation without reversing its lock order.
        with cr.savepoint(flush=False):
            cr.execute('SELECT id FROM sab_purchase_requirement WHERE id IN %s '
                       'ORDER BY id FOR UPDATE NOWAIT', [ids])
            if tuple(row[0] for row in cr.fetchall()) != ids:
                raise ValidationError('Materialposition wurde gelöscht. Bitte Auswahl neu laden.')
    except LockNotAvailable as error:
        raise ValidationError('Materialposition wird gleichzeitig bestellt oder bearbeitet. '
                              'Bitte Auswahl neu laden.') from error
    requirements.invalidate_recordset(['odoo_purchase_line_id'])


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
        # The inverse link on the requirement is written only after the base
        # batch create. It cannot detect two rows for the same requirement in
        # one call. Also check the native forward links: a missing/stale
        # inverse must never permit a second active order for the same need.
        requirement_ids = [vals[_REQUIREMENT] for vals in prepared if vals.get(_REQUIREMENT)]
        if requirement_ids:
            if len(requirement_ids) != len(set(requirement_ids)):
                raise ValidationError('Eine Materialposition darf in einem Bestellvorgang nur einmal angelegt werden.')
            requirements = self.env['sab.purchase.requirement'].browse(requirement_ids)
            _lock_requirement_identities(requirements)
            # Count only the requested identities, not arbitrary business data.
            # No records from other companies are returned to the caller.
            if (self.env['sab.purchase.material.allocation'].sudo().search_count([
                ('requirement_id', 'in', requirement_ids),
                ('purchase_line_id.order_id.state', '!=', 'cancel'),
            ], limit=1) or self.sudo().search_count([
                (_REQUIREMENT, 'in', requirement_ids),
                ('order_id.state', '!=', 'cancel'),
            ], limit=1)):
                raise ValidationError('Mindestens eine Materialposition ist bereits in einer aktiven Odoo-Bestellposition enthalten.')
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
            # The bridge maintains the inverse link only on create/unlink.
            # Reassigning an existing line would orphan or duplicate a need.
            if _REQUIREMENT in vals and (requirement or False) != (line.sab_purchase_requirement_id.id or False):
                raise AccessError('Die Materialzuordnung einer bestehenden Bestellposition darf nicht direkt geändert werden.')
        return super().write(vals)
