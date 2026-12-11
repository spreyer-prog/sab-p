from odoo import fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_state_guard import _sab_native_state_scope


class PurchaseOrderSabMandatoryApproval(models.Model):
    _inherit = "purchase.order"

    def _sab_check_nonempty_purchase(self):
        for order in self:
            if not any(not line.display_type and line.product_id and line.product_qty > 0
                       for line in order.order_line):
                raise ValidationError(
                    "Eine SAB-P-Bestellung benötigt mindestens einen Artikel mit positiver Bestellmenge."
                )

    def button_confirm(self):
        sab_orders = self.filtered(
            lambda order: order.sab_is_suite_order
            and order.state in ("draft", "sent")
        )
        regular_orders = self - sab_orders

        # Check the whole SAB-P batch before supplier updates or state changes.
        if sab_orders:
            sab_orders.check_access("write")
            sab_orders._sab_check_purchase_action_user()
            sab_orders._sab_assert_signal_group_approvals()
            sab_orders._sab_check_nonempty_purchase()

        for order in sab_orders:
            error_message = order._confirmation_error_message()
            if error_message:
                raise ValidationError(error_message)
            order.order_line._validate_analytic_distribution()
        for order in sab_orders:
            order._add_supplier_to_product()
            with _sab_native_state_scope(order, "to approve"):
                order.write({"state": "to approve"})
            order.message_post(
                body=(
                    "Die SAB-P-Bestellung wurde zur verbindlichen "
                    "Bestellfreigabe vorgelegt."
                )
            )

        result = True
        if regular_orders:
            result = super(
                PurchaseOrderSabMandatoryApproval,
                regular_orders,
            ).button_confirm()
        return result

    def button_approve(self, force=False):
        protected_orders = self.filtered("sab_is_suite_order")
        if protected_orders and not (
            self.env.is_superuser()
            or self.env.user.has_group("base.group_system")
            or self.env.user.has_group(
                "sab_project.group_sab_purchase_approver"
            )
        ):
            raise AccessError(
                "SAB-P-Bestellungen dürfen nur durch einen im Mitarbeiterprofil "
                "hinterlegten Bestellfreigeber oder einen Systemadministrator "
                "bestätigt werden."
            )
        if protected_orders:
            protected_orders.check_access("write")
            protected_orders.flush_recordset(["state"])
            protected_orders._sab_lock_membership_heads()
            protected_orders.invalidate_recordset(["state"], flush=False)
        pending_orders = protected_orders.filtered(
            lambda order: order.state in ("draft", "sent", "to approve")
        )
        if pending_orders:
            pending_orders._sab_assert_signal_group_approvals()
            pending_orders._sab_check_nonempty_purchase()
            # Direct approval must run the same preflight as confirmation.
            # Validate the entire batch before supplier updates or approval.
            for order in pending_orders:
                error_message = order._confirmation_error_message()
                if error_message:
                    raise ValidationError(error_message)
                order.order_line._validate_analytic_distribution()
            for order in pending_orders.filtered(
                lambda record: record.state in ("draft", "sent")
            ):
                order._add_supplier_to_product()
        # Do not approve already processed SAB-P orders again, even if a
        # stale form or a repeated RPC invokes the action.
        eligible_orders = (self - protected_orders) | pending_orders
        if not eligible_orders:
            return True
        with _sab_native_state_scope(pending_orders, "purchase"):
            result = super(
                PurchaseOrderSabMandatoryApproval, eligible_orders
            ).button_approve(force=force)
        for order in pending_orders.filtered(
            lambda record: record.state == "purchase"
        ):
            order.message_post(
                body=(
                    "Bestellung freigegeben durch "
                    f"{self.env.user.display_name} am "
                    f"{fields.Datetime.to_string(fields.Datetime.now())}."
                )
            )
        return result

    def button_cancel(self):
        protected_orders = self.filtered("sab_is_suite_order")
        if protected_orders and not (
            self.env.is_superuser()
            or self.env.user.has_group("base.group_system")
            or self.env.user.has_group("sab_project.group_sab_purchasing")
        ):
            raise AccessError(
                "SAB-P-Bestellungen dürfen nur durch den Einkauf oder einen "
                "Systemadministrator storniert werden."
            )
        with _sab_native_state_scope(protected_orders, "cancel"):
            return super().button_cancel()

    def button_draft(self):
        if self.filtered("sab_is_suite_order"):
            raise ValidationError(
                "Eine stornierte SAB-P-Bestellung darf nicht wieder in den "
                "Entwurf gesetzt werden. Erzeugen Sie aus dem erneut offenen "
                "Materialbedarf einen neuen Bestellvorschlag."
            )
        return super().button_draft()
