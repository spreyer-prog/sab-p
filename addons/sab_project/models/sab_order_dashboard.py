"""Operational order status based on SAB-P's existing stock-unit checks."""
from odoo import _, api, fields, models


class PurchaseOrderDashboard(models.Model):
    _inherit = "purchase.order"

    sab_dashboard_closed = fields.Boolean(
        string="Erledigt", compute="_compute_sab_order_dashboard", store=True,
    )
    sab_dashboard_open_lines = fields.Integer(
        string="Offene Positionen", compute="_compute_sab_order_dashboard", store=True,
    )
    sab_dashboard_partial = fields.Boolean(
        string="Teillieferung erfolgt", compute="_compute_sab_order_dashboard", store=True,
    )
    sab_dashboard_order_status = fields.Char(
        string="Bestell- und Lieferstatus", compute="_compute_sab_dashboard_order_status",
    )
    sab_dashboard_material_refs = fields.Char(
        string="MA-Nr.", compute="_compute_sab_dashboard_material_refs",
    )

    @api.depends("state", "sab_is_suite_order", "receipt_status", "sab_receipt_has_open_qty",
                 "sab_receipt_has_quantity_issue", "order_line.sab_receipt_line_status")
    def _compute_sab_order_dashboard(self):
        for order in self:
            confirmed = order.sab_is_suite_order and order.state == "purchase"
            statuses = order.order_line.mapped("sab_receipt_line_status") if confirmed else []
            remaining = sum(s in ("open", "partial") for s in statuses)
            order.sab_dashboard_open_lines = remaining
            order.sab_dashboard_partial = bool(
                remaining and any(s in ("partial", "full", "over") for s in statuses)
            )
            # A cancelled backorder can make Odoo report 'full' with stock still missing.
            order.sab_dashboard_closed = order.state == "cancel" or (
                confirmed and order.receipt_status == "full" and not remaining
                and not order.sab_receipt_has_open_qty and not order.sab_receipt_has_quantity_issue
                and "issue" not in statuses
            )

    def _sab_dashboard_status(self):
        self.ensure_one()
        if self.state == "cancel":
            return _("Storniert")
        if self.state == "draft":
            return _("Entwurf")
        if self.state == "sent":
            return _("Anfrage – keine Bestellung")
        if self.state != "purchase":
            return _("Freigabe offen")
        if self.sab_receipt_has_quantity_issue:
            return _("Liefermengen prüfen")
        if self.sab_dashboard_closed:
            return _("Vollständig geliefert")
        if self.sab_dashboard_partial:
            return _("Teillieferung erfolgt")
        if self.sab_order_dispatch_state == "pending":
            return _("Versand ausstehend")
        if self.sab_order_dispatch_state == "failed":
            return _("Versand fehlgeschlagen")
        if self.sab_order_dispatch_state == "sent" and self.sab_order_sent_at:
            return _("Bestellt, noch nicht geliefert")
        return _("Freigegeben – Versand nicht bestätigt")

    @api.depends("state", "sab_order_sent_at", "sab_order_dispatch_state",
                 "sab_receipt_has_quantity_issue", "sab_dashboard_partial", "sab_dashboard_closed")
    def _compute_sab_dashboard_order_status(self):
        for order in self:
            order.sab_dashboard_order_status = order._sab_dashboard_status()

    @api.depends("sab_procurement_bom_ids.procurement_reference",
                 "sab_procurement_bom_ids.state", "sab_procurement_bom_ids.purchase_release_state")
    @api.depends_context("uid")
    def _compute_sab_dashboard_material_refs(self):
        for order in self:
            packages = order.sab_procurement_bom_ids.filtered(
                lambda bom: bom.state == "released" and bom.purchase_release_state == "released"
            )
            order.sab_dashboard_material_refs = ", ".join(sorted(
                {bom.procurement_reference for bom in packages if bom.procurement_reference}
            )) or False

    def action_sab_dashboard_open_lines(self):
        action = self.action_sab_receipt_overview()
        action["domain"] = [*action["domain"], ("sab_receipt_line_status", "in", ("open", "partial"))]
        action["name"] = _("Offene Positionen – %s") % self.name
        return action
