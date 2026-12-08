"""Private complete-order snapshot; not yet an authorization boundary."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from psycopg2.errors import LockNotAvailable

from odoo import models
from odoo.exceptions import ValidationError

from .sab_purchase_signal_aggregate import SignalDemand, aggregate_signal_demand
from .sab_purchase_signal_group_key import SignalMember, group_approval_keys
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


def signal_member_from_line(line):
    """Adapt a non-display line only after all scope locks and access checks."""
    order = line.order_id
    product = line.product_id
    template = product.product_tmpl_id
    source, target = line.product_uom_id, product.uom_id
    demand = SignalDemand(
        order.company_id.id, order.id, line.id, product.id, target.id,
        template.sab_purchase_signal, template.sab_purchase_max_quantity,
        exact_reference_quantity(line.product_qty, source.factor, target.factor),
    )
    return SignalMember(
        demand, source.id, line.product_qty, template.sab_purchase_rule_revision,
        line.sab_purchase_line_revision, order.sab_purchase_order_revision,
        order.sab_purchase_membership_revision, source._sab_signal_revision_chain(),
        target._sab_signal_revision_chain(),
    )


class PurchaseOrderSignalMembership(models.Model):
    _inherit = 'purchase.order'

    def _sab_locked_signal_groups(self):
        return self._sab_locked_signal_group_snapshot()[0]

    def _sab_locked_signal_group_keys(self):
        return self._sab_locked_signal_group_snapshot()[1]

    def _sab_locked_signal_group_snapshot(self):
        """Return aggregates and group keys from one locked server snapshot.

        Membership writers now advance a parent revision. Its coverage and
        concurrent transaction behavior still need database verification.
        NOT an approval gate; no decision is stored or accepted here.
        """
        self.check_access('read')
        if not self:
            return {}, {}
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
                members = tuple(signal_member_from_line(line)
                                for line in lines.filtered(lambda row: not row.display_type))
                return (aggregate_signal_demand(member.demand for member in members),
                        group_approval_keys(members))
        except LockNotAvailable as error:
            raise ValidationError('Bestellpositionen werden gleichzeitig bearbeitet. Bitte erneut versuchen.') from error
        except ValueError as error:
            raise ValidationError(str(error)) from error
