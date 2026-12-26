from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


def _has_suite_supplier_move(picking):
    """Detect an open supplier movement even before its direct PO link is restored.

    Use elevated reads solely for this boolean gate, not to expose purchasing
    data or to authorize or mutate the transfer. Ordinary customer and internal
    moves must not acquire supplier-specific restrictions.
    """
    for move in picking.sudo().move_ids:
        if move.state in ('done', 'cancel'):
            continue
        if 'supplier' not in (move.location_id.usage, move.location_dest_id.usage):
            continue
        seen = set()
        origin = move
        while origin and origin.id not in seen:
            if origin.purchase_line_id.order_id.sab_is_suite_order:
                return True
            seen.add(origin.id)
            origin = origin.origin_returned_move_id
    return False


class StockPickingSabReceiptSecurityFix(models.Model):
    _inherit = "stock.picking"

    sab_receipt_dispatch_ready = fields.Boolean(
        string="Bestellung versendet", compute="_compute_sab_receipt_dispatch_ready",
        store=True, readonly=True, index=True,
    )

    def _sab_incoming_orders(self):
        """Only direct supplier receipts. Supplier returns keep their own checks."""
        self.ensure_one()
        if self.picking_type_id.code != "incoming" or self.return_id:
            return self.env["purchase.order"]
        moves = self.sudo().move_ids.filtered(lambda m: m.state not in ("done", "cancel")
                                             and not m.origin_returned_move_id)
        orders = moves.purchase_line_id.order_id | moves.sab_purchase_requirement_id.odoo_purchase_order_id
        return orders.filtered("sab_is_suite_order")

    @api.depends("state", "return_id", "picking_type_id.code", "move_ids.state",
                 "move_ids.origin_returned_move_id", "move_ids.purchase_line_id.order_id.sab_is_suite_order",
                 "move_ids.purchase_line_id.order_id.state",
                 "move_ids.purchase_line_id.order_id.sab_order_dispatch_state",
                 "move_ids.purchase_line_id.order_id.sab_order_sent_at",
                 "move_ids.sab_purchase_requirement_id.odoo_purchase_order_id.sab_is_suite_order",
                 "move_ids.sab_purchase_requirement_id.odoo_purchase_order_id.state",
                 "move_ids.sab_purchase_requirement_id.odoo_purchase_order_id.sab_order_dispatch_state",
                 "move_ids.sab_purchase_requirement_id.odoo_purchase_order_id.sab_order_sent_at")
    def _compute_sab_receipt_dispatch_ready(self):
        for picking in self:
            orders = picking._sab_incoming_orders()
            picking.sab_receipt_dispatch_ready = all(
                o.state == "purchase" and o.sab_order_dispatch_state == "sent" and o.sab_order_sent_at
                for o in orders)

    def _sab_check_receipt_booking_role(self):
        # The stored list flag is never proof of dispatch. Recheck all actual
        # orders at validation and at the final native stock booking boundary.
        orders = self.env["purchase.order"].sudo()
        for picking in self.filtered(lambda p: p.state not in ("done", "cancel")):
            orders |= picking._sab_incoming_orders()
        if orders:
            if not (self.env.is_superuser() or self.env.user.has_group("base.group_system")
                    or self.env.user.has_group("sab_project.group_sab_warehouse")):
                raise AccessError(_("Nur das Lager darf den SAB-P-Wareneingang buchen."))
            self.env.cr.execute("SELECT id FROM purchase_order WHERE id IN %s ORDER BY id FOR UPDATE",
                                [tuple(orders.ids)])
            orders.invalidate_recordset(["state", "sab_order_dispatch_state", "sab_order_sent_at"])
            if any(o.state != "purchase" or o.sab_order_dispatch_state != "sent" or not o.sab_order_sent_at
                   for o in orders):
                raise ValidationError(_("Wareneingang erst nach erfolgreichem Versand der Bestellung möglich."))
        protected_pickings = self.filtered(
            lambda picking: picking.state not in ("done", "cancel")
            and (picking.sab_is_suite_receipt or _has_suite_supplier_move(picking))
        )
        if protected_pickings and not (
            self.env.is_superuser()
            or self.env.user.has_group("base.group_system")
            or self.env.user.has_group("sab_project.group_sab_warehouse")
            or self.env.user.has_group("sab_project.group_sab_purchasing")
        ):
            raise AccessError(
                "SAB-P-Wareneingänge und Lieferantenrücksendungen dürfen nur "
                "durch einen im Mitarbeiterprofil freigeschalteten Lager- oder "
                "Einkaufsmitarbeiter gebucht werden."
            )

    def button_validate(self):
        self._sab_check_receipt_booking_role()
        return super().button_validate()

    def _action_done(self):
        # Native follow-up actions may enter the final booking directly.
        self._sab_check_receipt_booking_role()
        return super()._action_done()
