from odoo import models
from odoo.exceptions import AccessError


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

    def _sab_check_receipt_booking_role(self):
        protected_pickings = self.filtered(
            lambda picking: picking.state not in ("done", "cancel")
            and (picking.sab_is_suite_receipt or _has_suite_supplier_move(picking))
        )
        if protected_pickings and not (
            self.env.is_superuser()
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
