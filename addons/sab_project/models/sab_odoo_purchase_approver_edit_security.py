from contextvars import ContextVar

from odoo import api, models
from odoo.exceptions import AccessError

from .sab_supplier_confirmation_scope import supplier_confirmation_write_allowed


# A request context is client-controlled. Only the server-side approval call
# may open this short-lived write scope, for its own cursor, user and orders.
_APPROVAL_SCOPE = ContextVar("sab_purchase_approval_scope", default=None)


def _approval_write_allowed(orders):
    scope = _APPROVAL_SCOPE.get()
    return bool(scope and scope[0] is orders.env.cr and scope[1] == orders.env.uid
                and set(orders.ids).issubset(scope[2]))


class PurchaseOrderSabApproverEditSecurity(models.Model):
    _inherit = "purchase.order"

    def _sab_is_pure_purchase_approver(self):
        return (
            not self.env.is_superuser()
            and self.env.user.has_group(
                "sab_project.group_sab_purchase_approver"
            )
            and not self.env.user.has_group(
                "sab_project.group_sab_purchasing"
            )
        )

    @api.model_create_multi
    def create(self, vals_list):
        if self._sab_is_pure_purchase_approver():
            default = self.default_get(["sab_is_suite_order"]).get("sab_is_suite_order")
            if any(values.get("sab_is_suite_order", default) for values in vals_list):
                raise AccessError(
                    "Ein reiner Bestellfreigeber darf keine SAB-P-Bestellung "
                    "anlegen."
                )
        return super().create(vals_list)

    def write(self, vals):
        if (
            self._sab_is_pure_purchase_approver()
            and (vals.get("sab_is_suite_order")
                 or (self.filtered("sab_is_suite_order")
                     and ("sab_is_suite_order" in vals or
                          (not _approval_write_allowed(self)
                           and not supplier_confirmation_write_allowed(self, vals)))))
        ):
            raise AccessError(
                "Ein reiner Bestellfreigeber darf SAB-P-Bestellungen nicht "
                "inhaltlich verändern. Er darf sie ausschließlich freigeben "
                "oder ablehnen."
            )
        return super().write(vals)

    def unlink(self):
        if self._sab_is_pure_purchase_approver() and self.filtered("sab_is_suite_order"):
            raise AccessError("Ein reiner Bestellfreigeber darf keine SAB-P-Bestellung löschen.")
        return super().unlink()

    def button_approve(self, force=False):
        if not (self._sab_is_pure_purchase_approver() and self.filtered("sab_is_suite_order")):
            return super().button_approve(force=force)
        self.check_access("write")
        token = _APPROVAL_SCOPE.set((self.env.cr, self.env.uid, frozenset(self.ids)))
        try:
            return super().button_approve(force=force)
        finally:
            _APPROVAL_SCOPE.reset(token)


class PurchaseOrderLineSabApproverEditSecurity(models.Model):
    _inherit = "purchase.order.line"

    def _sab_is_pure_purchase_approver(self):
        return (
            not self.env.is_superuser()
            and self.env.user.has_group(
                "sab_project.group_sab_purchase_approver"
            )
            and not self.env.user.has_group(
                "sab_project.group_sab_purchasing"
            )
        )

    @api.model_create_multi
    def create(self, vals_list):
        if self._sab_is_pure_purchase_approver():
            default = self.default_get(["order_id"]).get("order_id")
            order_ids = [values.get("order_id", default) for values in vals_list
                         if values.get("order_id", default)]
            protected_orders = self.env["purchase.order"].browse(
                order_ids
            ).filtered("sab_is_suite_order")
            if protected_orders:
                raise AccessError(
                    "Ein reiner Bestellfreigeber darf keine Position zu einer "
                    "SAB-P-Bestellung ergänzen."
                )
        return super().create(vals_list)

    def write(self, vals):
        if self._sab_is_pure_purchase_approver():
            orders = self.mapped("order_id")
            if vals.get("order_id"):
                orders |= self.env["purchase.order"].browse(vals["order_id"])
            if (orders.filtered("sab_is_suite_order")
                    and not supplier_confirmation_write_allowed(self, vals)):
                raise AccessError(
                    "Ein reiner Bestellfreigeber darf Positionen einer "
                    "SAB-P-Bestellung nicht verändern."
                )
        return super().write(vals)

    def unlink(self):
        if (
            self.mapped("order_id").filtered("sab_is_suite_order")
            and self._sab_is_pure_purchase_approver()
        ):
            raise AccessError(
                "Ein reiner Bestellfreigeber darf Positionen einer "
                "SAB-P-Bestellung nicht löschen."
            )
        return super().unlink()
