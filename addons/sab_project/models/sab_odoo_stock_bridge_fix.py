from math import isfinite

from odoo import models, _
from odoo.exceptions import ValidationError


class StockPickingSabReturnBridgeFix(models.Model):
    _inherit = "stock.picking"

    def _sab_return_receipt_project_share(self, origin, requirement):
        """A tracked receipt must retain its original project/free split."""
        line = origin.purchase_line_id
        tracked = bool(line and line.sab_material_allocation_tracked)
        received = self._sab_move_quantity_in_requirement_uom(origin, requirement)
        project = self._sab_receipt_project_assignment(
            origin, requirement, received, require_known=tracked)
        return received, project

    def _sab_return_is_tracked(self, move, requirement):
        origin = move.origin_returned_move_id
        return any(line and line.sab_material_allocation_tracked for line in (
            move.purchase_line_id, requirement.odoo_purchase_line_id,
            origin.purchase_line_id if origin else False,
        ))

    def _sab_check_return_events(self, move, requirement, quantity, events):
        """Validate the existing ledger, never repair or recompute a release."""
        issues = events.filtered(lambda row: row.odoo_bridge_event == "return_issue")
        releases = events.filtered(lambda row: row.odoo_bridge_event == "return_release")
        tolerance = 0.000500001  # ledger quantities are stored with three decimals
        if (len(issues) != 1 or len(releases) > 1
                or move.sab_purchase_requirement_id != requirement
                or not isfinite(quantity) or quantity <= 0
                or any(row.odoo_product_id != move.product_id or row.unit != requirement.unit
                       or not isfinite(row.quantity) or row.quantity <= 0 for row in events)
                or issues.movement_type != "issue" or issues.purchase_requirement_id
                or abs(issues.quantity - quantity) > tolerance
                or (releases and (releases.movement_type != "release"
                                  or releases.purchase_requirement_id != requirement
                                  or releases.quantity > issues.quantity + tolerance))
                or (self._sab_return_is_tracked(move, requirement)
                    and (issues.project_id or (releases and releases.project_id != requirement.project_id)))):
            raise ValidationError(_("Die bisherige Retourenzuordnung ist nicht eindeutig. Bitte zuerst die Lagerhistorie prüfen."))
        return issues.quantity, releases.quantity if releases else 0.0

    def _sab_return_project_quantity(self, move, requirement, quantity):
        """Use the original receipt split; never release project stock for its free share."""
        reserved = max(requirement.project_reserved_quantity or 0.0, 0.0)
        origin = move.origin_returned_move_id
        if self._sab_return_is_tracked(move, requirement):
            if (not origin or origin.sab_purchase_requirement_id != requirement
                    or not origin.purchase_line_id
                    or not origin.purchase_line_id.sab_material_allocation_tracked
                    or origin.purchase_line_id != requirement.odoo_purchase_line_id
                    or (move.purchase_line_id and move.purchase_line_id != origin.purchase_line_id)):
                raise ValidationError(_("Retourenzuordnung nicht eindeutig. Bitte ursprünglichen Wareneingang und Materialzuordnung prüfen."))
        if not origin or not origin.sab_purchase_requirement_id:
            # Legacy returns without a verified receipt split retain the old behavior.
            return min(quantity, reserved)
        if origin.sab_purchase_requirement_id != requirement:
            raise ValidationError(_("Die Retoure gehört zu einer anderen Materialposition als der ursprüngliche Wareneingang."))
        received, project = self._sab_return_receipt_project_share(origin, requirement)
        if project is None:
            return min(quantity, reserved)

        Movement = self.env["sab.stock.movement"].sudo()
        previous = self.env["stock.move"].sudo().search([
            ("origin_returned_move_id", "=", origin.id),
            ("state", "=", "done"),
            ("id", "!=", move.id),
        ]).filtered(lambda row: row.location_dest_id.usage == "supplier" or row._is_purchase_return())
        free_returned = project_returned = 0.0
        tolerance = 0.000500001  # ledger quantities are stored with three decimals
        for prior in previous:
            events = Movement.search([
                ("odoo_stock_move_id", "=", prior.id),
                ("odoo_bridge_event", "in", ["return_issue", "return_release"]),
            ])
            if not events and prior.picking_id == move.picking_id:
                # Native Odoo marks all moves done before mirroring each one.
                continue
            issued, released = self._sab_check_return_events(
                prior, requirement, self._sab_move_quantity_in_requirement_uom(prior, requirement), events)
            project_returned += released
            free_returned += max(issued - released, 0.0)

        free_remaining = received - project - free_returned
        project_remaining = project - project_returned
        if (free_remaining < -tolerance or project_remaining < -tolerance
                or quantity > max(free_remaining, 0.0) + max(project_remaining, 0.0) + tolerance):
            raise ValidationError(_("Die Retoure überschreitet die nachgewiesene verbleibende Wareneingangszuordnung."))
        # For a mixed receipt, return its unassigned share first. The ledger's
        # existing issue validation still requires actual free stock; never
        # silently release another project's reservation to satisfy a return.
        release = max(quantity - max(free_remaining, 0.0), 0.0)
        if release > reserved + tolerance:
            raise ValidationError(_("Die Projektmenge der Retoure ist nicht mehr reserviert. Bitte die Materialverwendung zuerst klären."))
        return min(release, reserved, max(project_remaining, 0.0))

    def _sab_bridge_done_purchase_move(self, move):
        requirement = move.sab_purchase_requirement_id
        is_supplier_return = bool(
            requirement
            and move.quantity > 0
            and (
                move.location_dest_id.usage == "supplier"
                or move._is_purchase_return()
            )
        )
        if not is_supplier_return:
            return super()._sab_bridge_done_purchase_move(move)

        quantity = self._sab_move_quantity_in_requirement_uom(
            move,
            requirement,
        )
        if quantity <= 0:
            return

        # Both the receipt bridge and the native-return finalizer can call this
        # method. An existing issue is the terminal event, even when no release
        # was required at posting time. Never recompute that release on retry.
        Movement = self.env["sab.stock.movement"].sudo()
        events = Movement.search([
            ("odoo_stock_move_id", "=", move.id),
            ("odoo_bridge_event", "in", ["return_issue", "return_release"]),
        ])
        if events:
            self._sab_check_return_events(move, requirement, quantity, events)
            return

        requirement.invalidate_recordset(
            ["project_reserved_quantity", "commissioned_quantity"]
        )
        release_quantity = self._sab_return_project_quantity(move, requirement, quantity)
        if release_quantity > 0:
            self._sab_create_bridge_movement(
                move=move,
                requirement=requirement,
                event="return_release",
                movement_type="release",
                quantity=release_quantity,
                note=(
                    "Projektreservierung wegen Lieferantenrücksendung "
                    f"freigegeben: {move.picking_id.name}"
                ),
            )

        # Supplier returns are inventory outflows, not project consumption.
        # The originating move and the release retain project traceability.
        Movement.create(
            {
                "product_id": requirement.product_id.id or False,
                "odoo_product_id": move.product_id.id,
                "movement_type": "issue",
                "quantity": quantity,
                "unit": requirement.unit,
                "project_id": False,
                "purchase_requirement_id": False,
                "odoo_stock_move_id": move.id,
                "odoo_bridge_event": "return_issue",
                "note": (
                    "Lieferantenrücksendung aus Odoo: "
                    f"{move.picking_id.name}"
                ),
            }
        )
        requirement.invalidate_recordset()
