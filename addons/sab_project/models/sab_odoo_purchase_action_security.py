from odoo import models
from odoo.exceptions import AccessError, ValidationError


class PurchaseOrderSabActionSecurity(models.Model):
    _inherit = "purchase.order"

    def _sab_check_purchase_action_user(self):
        protected_orders = self.filtered("sab_is_suite_order")
        if protected_orders and not (
            self.env.is_superuser()
            or self.env.user.has_group("base.group_system")
            or self.env.user.has_group("sab_project.group_sab_purchasing")
        ):
            raise AccessError(
                "Diese Aktion einer SAB-P-Bestellung darf nur durch einen im "
                "Mitarbeiterprofil freigeschalteten Einkaufsmitarbeiter "
                "ausgeführt werden."
            )
        return True

    def _sab_open_dispatch_orders(self):
        return self.filtered(
            lambda order: order.sab_is_suite_order
            and order.state in ("draft", "sent", "to approve")
        )

    def _sab_check_open_order_dispatch(self):
        """Check current approvals, not the state when a composer was opened."""
        pending = self._sab_open_dispatch_orders()
        if pending:
            pending.check_access("read")
            pending._sab_check_purchase_action_user()
            pending._sab_assert_signal_group_approvals()
            pending._sab_check_bound_purchase_sources()

    def action_rfq_send(self):
        self._sab_check_purchase_action_user()
        self._sab_check_open_order_dispatch()
        return super().action_rfq_send()

    def print_quotation(self):
        self._sab_check_purchase_action_user()
        self._sab_check_open_order_dispatch()
        return super().print_quotation()

    def action_acknowledge(self):
        self._sab_check_purchase_action_user()
        return super().action_acknowledge()

    def action_create_invoice(self):
        self._sab_check_purchase_action_user()
        return super().action_create_invoice()


class MailComposeSabPurchaseDispatch(models.TransientModel):
    _inherit = "mail.compose.message"

    def _sab_purchase_dispatch_targets(self, res_ids):
        self.ensure_one()
        if self.model != "purchase.order" or not res_ids:
            return self.env["purchase.order"]
        orders = self.env["purchase.order"].browse(res_ids)
        orders.check_access("read")
        return orders._sab_open_dispatch_orders()

    def _action_send_mail_comment(self, res_ids):
        # The core composer supplies its evaluated target ids here, including
        # domain-based targets. No trust in context flags or template IDs.
        self._sab_purchase_dispatch_targets(res_ids)._sab_check_open_order_dispatch()
        return super()._action_send_mail_comment(res_ids)

    def _action_send_mail_mass_mail(self, res_ids, auto_commit=False):
        # Mass mail can commit between batches, invalidating transaction locks.
        # Use the normal purchase composer for open SAB-P orders instead.
        if self._sab_purchase_dispatch_targets(res_ids):
            raise ValidationError(
                "Offene SAB-P-Bestellungen bitte über den normalen "
                "Bestell-E-Mail-Dialog versenden; Massenmail ist nicht zulässig."
            )
        return super()._action_send_mail_mass_mail(res_ids, auto_commit=auto_commit)
