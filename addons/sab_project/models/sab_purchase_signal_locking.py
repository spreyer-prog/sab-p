"""Lock and refresh native purchase-line scopes before future decisions.

This is a private, read-only (apart from row locks) building block. It is not
wired into purchasing transitions and does not authorize or persist decisions.
"""
from psycopg2.errors import LockNotAvailable

from odoo import models
from odoo.exceptions import ValidationError


_TABLES = frozenset({'purchase_order', 'purchase_order_line', 'product_product',
                     'product_template', 'uom_uom'})


def lock_rows(cr, table, ids):
    """Lock existing rows in ascending ID order; never wait for another writer."""
    if table not in _TABLES:
        raise ValueError('Unzulässige Sperrtabelle')
    ids = tuple(ids)
    if any(type(value) is not int or value <= 0 for value in ids):
        raise ValueError('Ungültiger Datensatz für Artikelfreigabe')
    ordered = tuple(sorted(set(ids)))
    if not ordered:
        return
    # The identifier is a fixed allow-listed constant, never a client value.
    cr.execute(f'SELECT id FROM {table} WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT',
               [ordered])
    if tuple(row[0] for row in cr.fetchall()) != ordered:
        raise ValueError('Datensatz für Artikelfreigabe fehlt oder wurde gelöscht')


def _unit_ids(units):
    return {unit_id for unit in units
            for unit_id, _revision in unit._sab_signal_revision_chain()}


class PurchaseOrderLineSignalLocking(models.Model):
    _inherit = 'purchase.order.line'

    def _sab_locked_signal_scopes(self):
        """Resolve a batch under transaction-held row locks, not cached values.

        Caller must use the result within this same transaction. This locks
        the selected lines, NOT a complete order's future line membership.
        Native writers can take locks in other orders; NOWAIT makes the
        resolver fail closed rather than waiting on those writers. A database
        serialization failure must propagate to Odoo's transaction retry.
        """
        self.check_access('read')
        if not self:
            return {}
        env = self.env
        env.flush_all()
        env.invalidate_all(flush=False)
        try:
            with env.cr.savepoint(flush=False):
                orders = self.mapped('order_id')
                orders.check_access('read')
                lock_rows(env.cr, 'purchase_order', orders.ids)
                lock_rows(env.cr, 'purchase_order_line', self.ids)
                env.invalidate_all(flush=False)
                self.check_access('read')
                current_orders = self.mapped('order_id')
                if current_orders - orders:
                    raise ValidationError('Bestellzuordnung wurde geändert. Bitte erneut prüfen.')
                current_orders.check_access('read')
                lines = self.filtered(lambda line: not line.display_type)
                products = lines.mapped('product_id')
                products.check_access('read')
                lock_rows(env.cr, 'product_product', products.ids)
                env.invalidate_all(flush=False)
                templates = products.mapped('product_tmpl_id')
                templates.check_access('read')
                lock_rows(env.cr, 'product_template', templates.ids)
                env.invalidate_all(flush=False)
                units = lines.mapped('product_uom_id') | products.mapped('uom_id')
                ids = _unit_ids(units)
                lock_rows(env.cr, 'uom_uom', ids)
                env.invalidate_all(flush=False)
                current_units = lines.mapped('product_uom_id') | products.mapped('uom_id')
                if _unit_ids(current_units) != ids:
                    raise ValidationError('Mengeneinheitenhierarchie wurde geändert. Bitte erneut prüfen.')
                return {line.id: line._sab_current_signal_scope() for line in self}
        except LockNotAvailable as error:
            raise ValidationError('Artikelfreigabe wird gleichzeitig bearbeitet. Bitte erneut versuchen.') from error
        except ValueError as error:
            raise ValidationError(str(error)) from error
