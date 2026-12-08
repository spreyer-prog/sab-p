"""Private complete-order snapshot; not yet an authorization boundary."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from psycopg2.errors import LockNotAvailable

from odoo import models
from odoo.exceptions import ValidationError

from .sab_purchase_signal_aggregate import SignalDemand, aggregate_signal_demand
from .sab_purchase_signal_locking import lock_rows


def lock_order_line_membership(cr, order_ids):
    """Lock heads first, then all visible rows (including display rows)."""
    ids = tuple(order_ids)
    lock_rows(cr, 'purchase_order', ids)
    if not ids:
        return ()
    ordered = tuple(sorted(set(ids)))
    cr.execute('SELECT id, order_id FROM purchase_order_line WHERE order_id IN %s '
               'ORDER BY id FOR UPDATE NOWAIT', [ordered])
    rows = tuple(cr.fetchall())
    line_ids = [line_id for line_id, _ in rows]
    if (line_ids != sorted(set(line_ids)) or any(type(line_id) is not int or line_id <= 0
            or order_id not in ordered for line_id, order_id in rows)):
        raise ValueError('Ungültige vollständige Bestellpositionsmenge')
    return rows


def exact_reference_quantity(quantity, source_factor, target_factor):
    """Exact rational conversion; no per-line rounding before aggregation."""
    try:
        values = [Decimal(str(value)) for value in (quantity, source_factor, target_factor)]
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValueError('Ungültige Menge oder Mengeneinheit') from error
    if any(not value.is_finite() or value <= 0 for value in values):
        raise ValueError('Menge und Umrechnungsfaktoren müssen positiv sein')
    qty, source, target = map(Fraction, values)
    return qty * source / target


class PurchaseOrderSignalMembership(models.Model):
    _inherit = 'purchase.order'

    def _sab_locked_signal_groups(self):
        """Read all lines, not a caller-selected subset, under existing scope locks.

        NOT an approval gate: a repeatable-read snapshot can miss concurrent
        inserts unless every membership writer also advances a parent revision.
        No approval may be persisted or used on the strength of this alone.
        """
        self.check_access('read')
        if not self:
            return {}
        env = self.env
        env.flush_all()
        env.invalidate_all(flush=False)
        try:
            with env.cr.savepoint(flush=False):
                rows = lock_order_line_membership(env.cr, self.ids)
                lines = env['purchase.order.line'].browse([line_id for line_id, _ in rows])
                lines.check_access('read')
                lines._sab_locked_signal_scopes()
                if rows != lock_order_line_membership(env.cr, self.ids):
                    raise ValidationError('Bestellpositionen wurden geändert. Bitte erneut prüfen.')
                if any(line.order_id.id != order_id for line, (_, order_id) in zip(lines, rows)):
                    raise ValidationError('Bestellzuordnung wurde geändert. Bitte erneut prüfen.')
                demands = []
                for line in lines.filtered(lambda row: not row.display_type):
                    product = line.product_id
                    template = product.product_tmpl_id
                    demands.append(SignalDemand(
                        line.order_id.company_id.id, line.order_id.id, line.id, product.id,
                        product.uom_id.id, template.sab_purchase_signal,
                        template.sab_purchase_max_quantity,
                        exact_reference_quantity(line.product_qty, line.product_uom_id.factor,
                                                 product.uom_id.factor),
                    ))
                return aggregate_signal_demand(demands)
        except LockNotAvailable as error:
            raise ValidationError('Bestellpositionen werden gleichzeitig bearbeitet. Bitte erneut versuchen.') from error
        except ValueError as error:
            raise ValidationError(str(error)) from error
