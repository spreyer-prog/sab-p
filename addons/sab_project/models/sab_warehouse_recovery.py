"""Recover unbooked delivery demand without granting write access to purchasing."""
from psycopg2.errors import LockNotAvailable

from odoo import _, api, models
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_signal_locking import lock_rows


class WarehouseReceiptRecovery(models.Model):
    _inherit = "purchase.order.line"

    @api.model
    def _sab_check_warehouse_recovery_user(self):
        if not (self.env.is_superuser() or self.env.user.has_group("base.group_system")
                or self.env.user.has_group("sab_project.group_sab_warehouse")):
            raise AccessError(_("Nur das Lager darf fehlende Restwareneingänge anlegen."))

    @api.model
    def action_sab_warehouse_recovery_list(self):
        self._sab_check_warehouse_recovery_user()
        # Limit the more expensive per-line stock-unit check to known gaps.
        domain = [
            ("company_id", "=", self.env.company.id),
            ("order_id.sab_is_suite_order", "=", True),
            ("order_id.state", "=", "purchase"),
            ("order_id.sab_order_dispatch_state", "=", "sent"),
            ("order_id.sab_order_sent_at", "!=", False),
            ("order_id.sab_receipt_recovery_needed", "=", True),
            ("sab_receipt_line_status", "in", ("open", "partial")),
        ]
        lines = self.search(domain).filtered("sab_receipt_line_recovery_needed")
        return {
            "type": "ir.actions.act_window",
            "name": _("Fehlende Restwareneingänge"),
            "res_model": self._name,
            "view_mode": "list",
            "views": [(self.env.ref("sab_project.view_sab_warehouse_recovery_list").id, "list")],
            "search_view_id": [self.env.ref("sab_project.view_sab_warehouse_recovery_search").id,
                               _("Fehlende Restwareneingänge")],
            "domain": domain + [("id", "in", lines.ids)],
            "context": {"create": False, "edit": False, "delete": False},
        }

    def action_sab_warehouse_recover_receipt(self):
        self.ensure_one()
        self._sab_check_warehouse_recovery_user()
        line = self.with_context({"allowed_company_ids": [self.env.company.id]})
        line.check_access("read")
        order = line.order_id
        order._sab_check_receipt_access()
        if not order.sab_is_suite_order or order.company_id != line.env.company:
            raise ValidationError(_("Nur SAB-P-Eingänge der aktiven Firma sind zulässig."))
        try:
            with line.env.cr.savepoint():
                lock_rows(line.env.cr, "purchase_order", order.ids)
                lock_rows(line.env.cr, "purchase_order_line", line.ids)
                line.env.invalidate_all()
                line.check_access("read")
                order._sab_check_receipt_access()
                if (line.order_id != order or not order.sab_is_suite_order
                        or order.company_id != line.env.company
                        or not order.sab_receipt_recovery_needed
                        or not line.sab_receipt_line_recovery_needed):
                    raise ValidationError(_("Für diese Position fehlt kein Restwareneingang."))

                # The existing locked routine repairs the entire order and checks
                # invoice history. Require access to the full stock scope first.
                scoped = order.sudo()
                for records in (scoped.order_line, scoped.order_line.move_ids,
                                scoped.order_line.move_ids.move_line_ids, scoped.picking_ids):
                    line.env[records._name].browse(records.ids).check_access("read")
                for model in ("stock.picking", "stock.move", "stock.move.line"):
                    line.env[model].check_access("create")
                # No caller-supplied values, order mutation or elevated client action.
                result = scoped.action_sab_recover_receipt()
                receipt = line.env["stock.picking"].browse(result["res_id"])
                receipt.check_access("read")
                receipt.check_access("write")
                receipt.move_ids.check_access("write")
                if (receipt.company_id != line.env.company or receipt.return_id
                        or receipt.picking_type_id.code != "incoming"
                        or receipt.state in ("cancel", "done")
                        or receipt.move_ids.purchase_line_id.order_id != order
                        or line not in receipt.move_ids.purchase_line_id):
                    raise ValidationError(_("Der Restwareneingang ist nicht eindeutig zugeordnet."))
                return line._sab_receipt_overview_picking_action(receipt)
        except (LockNotAvailable, ValueError) as error:
            raise ValidationError(_("Die Bestellung wurde gleichzeitig geändert. Bitte neu laden.")) from error
