"""Private complete-order snapshot; not yet an authorization boundary."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from psycopg2.errors import LockNotAvailable

from odoo import models
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_dispatch_document import dispatch_document_digest_from_order
from .sab_purchase_signal_aggregate import SignalDemand, aggregate_signal_demand
from .sab_purchase_signal_group_key import SignalMember, dispatch_signal_digest, group_approval_keys
from .sab_purchase_signal_group_storage import group_approval_digests, missing_group_approvals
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

    def _sab_locked_dispatch_signal_snapshot(self):
        """Return current group keys and signal digest for exactly one order.

        Both come from the same complete locked membership. This is not a
        permission to send; current approvals and actual document content
        must still be checked in the same transaction before delivery.
        """
        _, keys, digest = self._sab_locked_signal_group_snapshot(dispatch=True)
        return keys, digest

    def _sab_locked_dispatch_document_snapshot(self):
        """Return keys and both digests from the same locked order/lines.

        Internal value snapshot only; not a permission to send. Related
        master data, actual attachments and approval records are not bound.
        """
        _, keys, signal, document = self._sab_locked_signal_group_snapshot(
            dispatch=True, document=True)
        return keys, signal, document

    def _sab_locked_signal_group_snapshot(self, *, dispatch=False, document=False):
        """Return aggregates and group keys from one locked server snapshot.

        Membership writers now advance a parent revision. Its coverage and
        concurrent transaction behavior still need database verification.
        NOT an approval gate; no decision is stored or accepted here.
        """
        if document and not dispatch:
            raise ValueError('Document snapshot requires dispatch mode')
        if dispatch:
            self.ensure_one()
        self.check_access('read')
        if dispatch and self.company_id not in self.env.companies:
            raise AccessError('Keine Berechtigung für diese Firma.')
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
                if document:
                    env.invalidate_all(flush=False)
                    lines.check_access('read')
                if any(line.order_id.id != order_id for line, (_, order_id) in zip(lines, rows)):
                    raise ValidationError('Bestellzuordnung wurde geändert. Bitte erneut prüfen.')
                members = tuple(signal_member_from_line(line)
                                for line in lines.filtered(lambda row: not row.display_type))
                snapshot = (aggregate_signal_demand(member.demand for member in members),
                            group_approval_keys(members))
                if not dispatch:
                    return snapshot
                # The head lock also covers orders without quantity lines.
                self.check_access('read')
                if self.company_id not in env.companies:
                    raise AccessError('Keine Berechtigung für diese Firma.')
                digest = dispatch_signal_digest(
                    members, company_id=self.company_id.id, order_id=self.id,
                    order_revision=self.sab_purchase_order_revision,
                    membership_revision=self.sab_purchase_membership_revision,
                )
                if document:
                    return (*snapshot, digest, dispatch_document_digest_from_order(self, lines))
                return (*snapshot, digest)
        except LockNotAvailable as error:
            raise ValidationError('Bestellpositionen werden gleichzeitig bearbeitet. Bitte erneut versuchen.') from error
        except ValueError as error:
            raise ValidationError(str(error)) from error

    def _sab_assert_signal_group_approvals(self):
        """Private complete-order guard; caller must preserve locks until action ends."""
        self.check_access('read')
        if any(order.company_id not in self.env.companies for order in self):
            raise AccessError('Keine Berechtigung für diese Firma.')
        keys = self._sab_locked_signal_group_keys()
        self.check_access('read')
        if any(order.company_id not in self.env.companies for order in self):
            raise AccessError('Keine Berechtigung für diese Firma.')
        if not keys:
            return True
        try:
            digests = group_approval_digests(keys)
            # No caller-supplied key, audit record or context bypass is accepted.
            audit = self.env['sab.purchase.signal.group.request'].with_context({}).sudo()
            records = audit.search([('key_digest', 'in', list(digests))])
            fields = ('company_snapshot_id', 'order_snapshot_id', 'product_snapshot_id',
                      'approval_key', 'key_digest', 'required_role', 'state')
            stored = {record.key_digest: {field: record[field] for field in fields}
                      for record in records}
            missing = missing_group_approvals(keys, stored)
        except ValueError as error:
            raise ValidationError(str(error)) from error
        if missing:
            details = ', '.join(f'Bestellung #{order_id} / Artikel #{product_id}'
                                for _, order_id, product_id in missing)
            raise ValidationError('Aktuelle Artikel-Gruppenfreigabe fehlt: ' + details)
        return True
