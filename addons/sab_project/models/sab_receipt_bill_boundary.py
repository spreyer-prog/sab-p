"""Vendor invoices are a separate operation, never a side effect of receipt."""
from contextlib import contextmanager
from contextvars import ContextVar

from odoo import api, models
from odoo.exceptions import ValidationError

from .sab_odoo_receipt_security_fix import _has_suite_supplier_move


# A server-owned, call-local scope, not an RPC context flag. Nested native
# validation and elevated accounting calls must retain it; always reset it.
_RECEIPT_BILL_SCOPE = ContextVar('sab_receipt_bill_scope', default=False)
_VENDOR_TYPES = frozenset(('in_invoice', 'in_refund', 'in_receipt'))
_MESSAGE = 'Eingangsrechnungen und Gutschriften bitte separat im Rechnungsbereich erstellen, nicht aus dem Wareneingang.'


@contextmanager
def _receipt_bill_scope(protected):
    if not protected:
        yield
        return
    token = _RECEIPT_BILL_SCOPE.set(True)
    try:
        yield
    finally:
        _RECEIPT_BILL_SCOPE.reset(token)


@contextmanager
def _receipt_booking_scope(picking):
    """Roll back the whole protected native/SAB booking if a caller catches an error."""
    if not picking._sab_requires_receipt_bill_boundary():
        yield
        return
    with _receipt_bill_scope(True), picking.env.cr.savepoint():
        yield


class StockPickingSabReceiptBillBoundary(models.Model):
    _inherit = 'stock.picking'

    def _sab_requires_receipt_bill_boundary(self):
        return any(p.state not in ('done', 'cancel') and (
            (p.sab_is_suite_receipt and p.picking_type_id.code == 'incoming')
            or _has_suite_supplier_move(p)) for p in self)

    def button_validate(self):
        with _receipt_booking_scope(self):
            return super().button_validate()

    def _action_done(self):
        # Native follow-up actions can enter the final booking without the
        # form button. Stock valuation journal entries are not vendor bills.
        with _receipt_booking_scope(self):
            return super()._action_done()


class PurchaseOrderSabReceiptBillBoundary(models.Model):
    _inherit = 'purchase.order'

    def action_create_invoice(self):
        if _RECEIPT_BILL_SCOPE.get():
            raise ValidationError(_MESSAGE)
        return super().action_create_invoice()


class AccountMoveSabReceiptBillBoundary(models.Model):
    _inherit = 'account.move'

    @api.model_create_multi
    def create(self, vals_list):
        if not _RECEIPT_BILL_SCOPE.get():
            return super().create(vals_list)
        # Block the usual creation paths before running any accounting logic.
        default_type = self.env.context.get('default_move_type', 'entry')
        if any(vals.get('move_type', default_type) in _VENDOR_TYPES for vals in vals_list):
            raise ValidationError(_MESSAGE)
        # Also check values supplied by ORM defaults or another inheritance.
        # A savepoint rolls back the complete batch if it contains a bill.
        with self.env.cr.savepoint():
            moves = super().create(vals_list)
            if any(move.move_type in _VENDOR_TYPES for move in moves):
                raise ValidationError(_MESSAGE)
            return moves
