"""Monotonic order membership metadata; no approval or business transition."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_signal_locking import lock_rows


_REVISION = 'sab_purchase_membership_revision'
_MEMBERSHIP_FIELDS = frozenset({'order_id', 'display_type'})


def changed_membership_orders(before, after):
    """Both source and destination, once per changed parent per operation."""
    changed = set()
    for line_id in before.keys() | after.keys():
        old, new = before.get(line_id), after.get(line_id)
        if old != new:
            changed.update(row[0] for row in (old, new) if row and row[0])
    return changed


class PurchaseOrderMembershipRevision(models.Model):
    _inherit = 'purchase.order'

    sab_purchase_membership_revision = fields.Integer(
        string='Artikel-Ampel Positionsbestand-Revision', default=1,
        required=True, readonly=True, copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**vals, _REVISION: 1} for vals in vals_list])

    def write(self, vals):
        if _REVISION in vals:
            raise AccessError('Die Bestellmitgliedschaftsrevision wird ausschließlich systemseitig vergeben.')
        return super().write(vals)

    def _sab_lock_membership_heads(self):
        self.check_access('read')
        lock_rows(self.env.cr, 'purchase_order', self.ids)

    def _sab_advance_membership_revision(self):
        if not self:
            return
        self._sab_lock_membership_heads()
        self.flush_recordset([_REVISION])
        # Atomic parent row version change, not just a row lock. Under repeatable
        # read this forces a stale concurrent resolver to retry. Only called for
        # actual changes through successful native ORM line operations.
        self.env.cr.execute(
            'UPDATE purchase_order SET sab_purchase_membership_revision = '
            'GREATEST(COALESCE(sab_purchase_membership_revision, 1), 1) + 1 '
            'WHERE id IN %s RETURNING id', [tuple(sorted(self.ids))],
        )
        if set(row[0] for row in self.env.cr.fetchall()) != set(self.ids):
            raise ValidationError('Bestellung wurde gleichzeitig verändert.')
        self.invalidate_recordset([_REVISION], flush=False)
        self.modified([_REVISION])


class PurchaseOrderLineMembershipRevision(models.Model):
    _inherit = 'purchase.order.line'

    def _sab_membership_snapshot(self):
        self.flush_recordset(sorted(_MEMBERSHIP_FIELDS))
        return {line.id: (line.order_id.id, line.display_type or False) for line in self}

    def _sab_lock_membership_change(self, target=False):
        before = self._sab_membership_snapshot()
        ids = {row[0] for row in before.values() if row[0]}
        if target:
            ids.add(target)
        self.env['purchase.order'].browse(sorted(ids))._sab_lock_membership_heads()
        lock_rows(self.env.cr, 'purchase_order_line', self.ids)
        self.invalidate_recordset(sorted(_MEMBERSHIP_FIELDS), flush=False)
        refreshed = self._sab_membership_snapshot()
        if refreshed != before:
            raise ValidationError('Bestellzuordnung wurde gleichzeitig verändert. Bitte erneut versuchen.')
        return refreshed

    def _sab_advance_changed_membership(self, before, after):
        ids = changed_membership_orders(before, after)
        self.env['purchase.order'].browse(sorted(ids))._sab_advance_membership_revision()

    @api.model_create_multi
    def create(self, vals_list):
        default = (self.default_get(['order_id']).get('order_id')
                   if any('order_id' not in vals for vals in vals_list) else False)
        ids = {vals.get('order_id', default) for vals in vals_list} - {False, None}
        self.env['purchase.order'].browse(sorted(ids))._sab_lock_membership_heads()
        lines = super().create(vals_list)
        lines._sab_advance_changed_membership({}, lines._sab_membership_snapshot())
        return lines

    def write(self, vals):
        if not self or not _MEMBERSHIP_FIELDS.intersection(vals):
            return super().write(vals)
        self.check_access('write')
        before = self._sab_lock_membership_change(vals.get('order_id'))
        result = super().write(vals)
        self._sab_advance_changed_membership(before, self._sab_membership_snapshot())
        return result

    def unlink(self):
        if not self:
            return super().unlink()
        self.check_access('unlink')
        before = self._sab_lock_membership_change()
        result = super().unlink()
        self._sab_advance_changed_membership(before, {})
        return result
