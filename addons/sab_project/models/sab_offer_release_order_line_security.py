from contextlib import contextmanager
from contextvars import ContextVar
from math import isfinite

from odoo import api, models, _
from odoo.exceptions import ValidationError


_NATIVE_DP_SCOPE = ContextVar('sab_native_downpayment_scope', default=None)
_DP_SYNC_FIELDS = frozenset({'name', 'price_unit', 'tax_ids'})


@contextmanager
def _native_dp_scope(env, operation, ids):
    token = _NATIVE_DP_SCOPE.set((env.cr, env.uid, operation, frozenset(ids)))
    try:
        yield
    finally:
        _NATIVE_DP_SCOPE.reset(token)


def _dp_scope_contains(env, operation, record_id):
    scope = _NATIVE_DP_SCOPE.get()
    return bool(scope and scope[0] is env.cr and scope[1] == env.uid
                and scope[2] == operation and record_id in scope[3])


def _is_released_sab_order(order):
    return bool(order.sab_project_id and order.sab_offer_release_state == 'released')


def _native_dp_create_allowed(env, order, vals):
    # Odoo 19 creates a marked section and productless, zero-quantity
    # accounting lines. Never permit a new contracted material/service line.
    if (order.state not in ('sale', 'done') or vals.get('order_id') != order.id
            or vals.get('is_downpayment') is not True or vals.get('product_id')
            or vals.get('product_template_id') or vals.get('product_uom_qty', 0) != 0):
        return False
    # Native wizard context can contain defaults; none may supply a hidden
    # product, quantity, discount or other protected sale-line values.
    if any('default_' + key in env.context for key in (
            'product_id', 'product_template_id', 'product_uom_qty', 'product_uom_id',
            'discount', 'price_unit', 'display_type', 'is_downpayment', 'order_id')):
        return False
    if vals.get('display_type') == 'line_section':
        return (_dp_scope_contains(env, 'section', order.id)
                and set(vals) <= {'order_id', 'display_type', 'is_downpayment', 'sequence'})
    if vals.get('display_type'):
        return False
    return (_dp_scope_contains(env, 'create', order.id)
            and isfinite(vals.get('price_unit', 0))
            and set(vals) <= {'order_id', 'is_downpayment', 'product_uom_qty', 'price_unit',
                              'tax_ids', 'analytic_distribution', 'extra_tax_data', 'sequence'})


def _is_native_dp_line(line):
    return bool(line.is_downpayment and not line.display_type and not line.product_id
                and line.product_uom_qty == 0)


def _native_dp_sync_allowed(line, vals):
    return (_is_native_dp_line(line) and _dp_scope_contains(line.env, 'sync', line.id)
            and set(vals) <= _DP_SYNC_FIELDS)


def _native_dp_unlink_allowed(line):
    return (_is_native_dp_line(line) and _dp_scope_contains(line.env, 'unlink', line.id)
            and not line.invoice_lines)


class SaleOrderOfferReleaseServerSecurity(models.Model):
    _inherit = "sale.order"

    def _sab_offer_reuse_assert_editable(self):
        result = super()._sab_offer_reuse_assert_editable()
        for order in self:
            if order.sab_offer_release_state == "released":
                raise ValidationError(
                    _(
                        "Das Angebot ist zum Verschicken freigegeben und "
                        "festgeschrieben. Positionen können nur über eine neue "
                        "Revision ergänzt werden."
                    )
                )
        return result

    def sab_offer_reuse_payload(self):
        self.ensure_one()
        payload = super().sab_offer_reuse_payload()
        payload["editable"] = bool(
            payload.get("editable")
            and self.sab_offer_release_state != "released"
        )
        return payload

    def _sab_check_native_dp_order(self):
        self.ensure_one()
        self.check_access('write')
        self._sab_require_purchase_ntg_review_complete()
        if self.state not in ('sale', 'done'):
            raise ValidationError(_('Abschlagsrechnungen benötigen einen verbindlichen Auftrag.'))

    def _create_down_payment_section_line_if_needed(self):
        self.ensure_one()
        if not _is_released_sab_order(self):
            return super()._create_down_payment_section_line_if_needed()
        self._sab_check_native_dp_order()
        with _native_dp_scope(self.env, 'section', self.ids):
            return super()._create_down_payment_section_line_if_needed()

    def _create_down_payment_lines_from_base_lines(self, down_payment_base_lines):
        self.ensure_one()
        if not _is_released_sab_order(self):
            return super()._create_down_payment_lines_from_base_lines(down_payment_base_lines)
        self._sab_check_native_dp_order()
        with _native_dp_scope(self.env, 'create', self.ids):
            return super()._create_down_payment_lines_from_base_lines(down_payment_base_lines)


class SaleOrderLineOfferReleaseSecurity(models.Model):
    _inherit = "sale.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        native_rows = []
        # Resolve the same order default as the native ORM. An RPC context
        # flag is not an authorization to mutate a released contract.
        if any('order_id' not in vals for vals in vals_list):
            default_order_id = self.default_get(['order_id']).get('order_id')
            if default_order_id:
                vals_list = [dict(vals, order_id=default_order_id)
                             if 'order_id' not in vals else vals for vals in vals_list]
        for index, vals in enumerate(vals_list):
            order_id = vals.get('order_id')
            if not order_id:
                continue
            order = self.env['sale.order'].browse(order_id)
            if _is_released_sab_order(order):
                if not _native_dp_create_allowed(self.env, order, vals):
                    raise ValidationError(_(
                        "Zu einem zum Verschicken freigegebenen Angebot dürfen "
                        "keine Auftragspositionen mehr ergänzt werden. Bitte eine "
                        "neue Revision anlegen."
                    ))
                native_rows.append((index, order.id, vals.get('display_type')))
        if not native_rows:
            return super().create(vals_list)
        with self.env.cr.savepoint():
            lines = super().create(vals_list)
            for index, order_id, display_type in native_rows:
                line = lines[index]
                if (line.order_id.id != order_id or not line.is_downpayment or line.product_id
                        or line.product_uom_qty != 0 or bool(line.discount)
                        or (line.display_type or False) != (display_type or False)):
                    raise ValidationError(_('Ungültige native Abschlagsposition; der Vertragsstand bleibt unverändert.'))
        return lines

    def write(self, vals):
        commercial_fields = {
            "product_id",
            "product_template_id",
            "name",
            "display_type",
            "sequence",
            "product_uom_qty",
            "product_uom",
            "product_uom_id",
            "price_unit",
            "discount",
            "tax_ids",
            "is_downpayment",
            "order_id",
            "sab_generated_from_calculation",
            "sab_calculation_source_line_id",
            "sab_generated_freight",
        }
        if commercial_fields.intersection(vals):
            if vals.get('order_id') and _is_released_sab_order(self.env['sale.order'].browse(vals['order_id'])):
                raise ValidationError(_('Die kaufmännischen Positionen eines zum Verschicken freigegebenen Angebots sind festgeschrieben.'))
            if any(_is_released_sab_order(line.order_id) and not _native_dp_sync_allowed(line, vals)
                   for line in self):
                raise ValidationError(
                    _(
                        "Die kaufmännischen Positionen eines zum Verschicken "
                        "freigegebenen Angebots sind festgeschrieben. Bitte eine neue "
                        "Revision anlegen."
                    )
                )
        return super().write(vals)

    def unlink(self):
        if any(_is_released_sab_order(line.order_id) and not _native_dp_unlink_allowed(line)
               for line in self):
            raise ValidationError(
                _(
                    "Auftragspositionen eines zum Verschicken freigegebenen "
                    "Angebots dürfen nicht gelöscht werden. Bitte eine neue "
                    "Revision anlegen."
                )
            )
        # Native account.move.unlink has already removed the invoice links.
        # Only the exact scoped, now orphaned, derived rows may need elevated
        # unlink rights: accounting users have no sale.order.line unlink ACL.
        scoped = self.filtered(lambda line: _is_released_sab_order(line.order_id)
                               and _native_dp_unlink_allowed(line))
        if not scoped:
            return super().unlink()
        with self.env.cr.savepoint():
            remaining = self - scoped
            if remaining:
                super(SaleOrderLineOfferReleaseSecurity, remaining).unlink()
            derived = scoped.sudo()
            # Recheck with full visibility, not record-rule-filtered links.
            if any(not _is_released_sab_order(line.order_id) or not _native_dp_unlink_allowed(line)
                   for line in derived):
                raise ValidationError(_('Native Abschlagsposition ist nicht eindeutig verwaist.'))
            return super(SaleOrderLineOfferReleaseSecurity, derived).unlink()


class AccountMoveNativeDownPaymentSecurity(models.Model):
    _inherit = 'account.move'

    def _sab_native_dp_lines(self, *, draft_only=False):
        # Read exact linked identities only; native operations keep their
        # own access checks and original environment. No privileged writes.
        moves = self.sudo().filtered(lambda move: move.move_type in ('out_invoice', 'out_refund')
                                    and (not draft_only or (move.state == 'draft' and not move.posted_before)))
        lines = moves.line_ids.sale_line_ids.filtered(
            lambda line: _is_released_sab_order(line.order_id) and _is_native_dp_line(line))
        if draft_only:
            lines = lines.filtered(lambda line: line.invoice_lines and line.invoice_lines <= moves.line_ids)
        return lines

    def action_post(self):
        with _native_dp_scope(self.env, 'sync', self._sab_native_dp_lines().ids):
            return super().action_post()

    def button_draft(self):
        with _native_dp_scope(self.env, 'sync', self._sab_native_dp_lines().ids):
            return super().button_draft()

    def button_cancel(self):
        with _native_dp_scope(self.env, 'sync', self._sab_native_dp_lines().ids):
            return super().button_cancel()

    def unlink(self):
        self.check_access('unlink')
        with self.env.cr.savepoint():
            with _native_dp_scope(self.env, 'unlink', self._sab_native_dp_lines(draft_only=True).ids):
                return super().unlink()
