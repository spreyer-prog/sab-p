from collections import defaultdict

from odoo import models, _
from odoo.exceptions import ValidationError
from odoo.fields import Command

from .sab_free_stock_aggregation import (relocate_free_stock_draft_line,
                                         consolidate_existing_free_stock_draft_lines,
                                         order_has_booking_history, order_commercial_totals,
                                         same_commercial_totals)
from .sab_draft_line_relocation import relocate_nonstock_draft_lines


def _sab_merge_header_fields(order):
    # Preserve commercial terms which belong to the order, not to its lines.
    # Some delivery-condition fields depend on installed Odoo extensions.
    return tuple(name for name in (
        "partner_id", "company_id", "currency_id", "picking_type_id",
        "dest_address_id", "sab_supplier_id", "payment_term_id",
        "fiscal_position_id", "incoterm_id", "incoterm_location",
        "partner_ref", "note", "user_id", "priority",
        "receipt_reminder_email", "reminder_date_before_receipt",
    ) if name in order._fields)


def _sab_merge_group_key(order):
    key = []
    for name in _sab_merge_header_fields(order):
        value = getattr(order, name)
        key.append((name, getattr(value, "id", value) or False))
    # Sequence values are local to each document. Relocation may otherwise
    # interleave products with another RFQ's sections or notes. Keep the
    # complete structured document separate; plain compatible drafts still merge.
    if any(line.display_type for line in order.order_line):
        key.append(("structured_document_id", order.id))
    return tuple(key)


def _sab_assert_merge_group(orders):
    if len(orders) > 1 and any(order.state == "sent" for order in orders):
        raise ValidationError(_(
            "Bereits versendete Angebotsanfragen dürfen nicht zusammengeführt werden. "
            "Bitte einzeln weiterverarbeiten oder einen neuen Entwurf erstellen."
        ))


def _sab_assert_merge_group_material(orders):
    """Validate the entire group, including the target, before any relocation."""
    lines = orders.order_line
    lines._sab_check_current_material_identity()
    lines._sab_check_bound_material_line()
    if any(line.move_ids or line.invoice_lines or line.qty_received or line.qty_invoiced
           for line in lines):
        raise ValidationError(_(
            "Bestellvorschläge mit Lager- oder Rechnungshistorie dürfen nicht zusammengeführt werden."
        ))


class PurchaseOrderSabBulkAndMerge(models.Model):
    _inherit = "purchase.order"

    def action_merge(self):
        """Use the protected supplier merge from Odoo's standard RFQ action too."""
        orders = self.exists()
        if not orders:
            return super().action_merge()
        # Classify after locking the same order heads used by membership writes.
        # A normal RFQ must not become a SAB-P RFQ during the native merge.
        with self.env.cr.savepoint():
            orders._sab_lock_membership_heads()
            orders.invalidate_recordset(["sab_is_suite_order"])
            protected = orders.filtered("sab_is_suite_order")
            if not protected:
                return super().action_merge()
            if protected != orders:
                raise ValidationError(_(
                    "SAB-P-Bestellvorschläge und normale Odoo-Angebotsanfragen "
                    "bitte getrennt zusammenführen."
                ))
            return orders.action_sab_merge_selected_orders()

    def _sab_merge_by_supplier(self):
        orders = self.exists()
        if not orders:
            raise ValidationError(_("Bitte mindestens einen Bestellvorschlag auswählen."))
        orders.check_access("write")
        orders._sab_check_purchase_action_user()
        orders._sab_lock_membership_heads()
        refresh = ["state", "sab_is_suite_order", "order_line"]
        refresh += list(_sab_merge_header_fields(orders))
        orders.invalidate_recordset(refresh)
        if any(not order.sab_is_suite_order for order in orders):
            raise ValidationError(_("Es dürfen nur SAB-P-Bestellvorschläge verarbeitet werden."))
        invalid = orders.filtered(lambda order: order.state not in ("draft", "sent"))
        if invalid:
            raise ValidationError(
                _("Nur offene Bestellvorschläge bzw. Angebotsanfragen dürfen verarbeitet werden.")
            )

        grouped = defaultdict(lambda: self.env["purchase.order"])
        for order in orders:
            grouped[_sab_merge_group_key(order)] |= order

        # Validate every group before cancelling or moving any line. A sent
        # RFQ is external history, not a draft which may be cancelled/reset.
        for supplier_orders in grouped.values():
            _sab_assert_merge_group(supplier_orders)
            if len(supplier_orders) > 1:
                _sab_assert_merge_group_material(supplier_orders)
                if any(order_has_booking_history(order) for order in supplier_orders):
                    raise ValidationError(_("Bestellvorschläge mit Lager- oder Rechnungshistorie dürfen nicht zusammengeführt werden."))

        # Roll back the complete batch if any native relocation fails.
        with self.env.cr.savepoint():
            targets = self.env["purchase.order"]
            for supplier_orders in grouped.values():
                supplier_orders = supplier_orders.sorted(key=lambda order: order.id)
                target = supplier_orders[0]
                sources = supplier_orders - target
                if not sources:
                    consolidate_existing_free_stock_draft_lines(target)
                    target._sab_consolidate_material_lines()
                    targets |= target
                    continue

                before_totals = order_commercial_totals(supplier_orders)
                project_ids = set(target.sab_project_ids.ids)
                procurement_ids = set(target.sab_procurement_bom_ids.ids)
                origins = {
                    part.strip()
                    for part in (target.origin or "").split(",")
                    if part.strip()
                }

                for source in sources:
                    if _sab_merge_group_key(source) != _sab_merge_group_key(target):
                        raise ValidationError(
                            _("Bestellvorschläge mit abweichenden Liefer- oder Geschäftskonditionen dürfen nicht zusammengeführt werden.")
                        )
                    free_lines = source.order_line.filtered("sab_free_stock_article_id")
                    other_lines = source.order_line - free_lines
                    if other_lines:
                        try:
                            relocate_nonstock_draft_lines(other_lines, target)
                        except ValueError as error:
                            raise ValidationError(str(error)) from error
                    for free_line in free_lines.sorted("id"):
                        try:
                            relocate_free_stock_draft_line(free_line, target)
                        except ValueError as error:
                            raise ValidationError(str(error)) from error
                    project_ids.update(source.sab_project_ids.ids)
                    procurement_ids.update(source.sab_procurement_bom_ids.ids)
                    origins.update(
                        part.strip()
                        for part in (source.origin or "").split(",")
                        if part.strip()
                    )
                    source.invalidate_recordset(["order_line"])
                    if source.order_line:
                        raise ValidationError(_("Nicht alle Bestellpositionen wurden übertragen. Zusammenführung abgebrochen."))

                target.invalidate_recordset(["order_line"])
                consolidate_existing_free_stock_draft_lines(target)
                target._sab_consolidate_material_lines()
                _sab_assert_merge_group_material(target)
                # Cancel only emptied, history-free sources after the complete
                # target identity has been verified inside the same savepoint.
                for source in sources:
                    source.button_cancel()

                target.write(
                    {
                        "sab_project_ids": [Command.set(sorted(project_ids))],
                        "sab_procurement_bom_ids": [Command.set(sorted(procurement_ids))],
                        "origin": ", ".join(sorted(origins)),
                    }
                )
                if hasattr(target, "_sab_refresh_suite_links_from_lines"):
                    target._sab_refresh_suite_links_from_lines()
                if not same_commercial_totals(before_totals, order_commercial_totals(target)):
                    raise ValidationError(_(
                        "Beim Zusammenführen würden sich Netto-, Steuer- oder Gesamtbeträge "
                        "der Bestellung ändern. Bitte die Entwürfe einzeln weiterverarbeiten."
                    ))
                targets |= target
        return targets

    def action_sab_merge_selected_orders(self):
        targets = self._sab_merge_by_supplier()
        return {
            "type": "ir.actions.act_window",
            "name": _("Bestellvorschläge nach Lieferant"),
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("id", "in", targets.ids)],
            "context": {"create": False},
            "target": "current",
        }

    def action_sab_direct_order(self):
        """Approve selected orders, never merge or submit them first.

        The legacy entry point is retained for existing action references.
        The native approval boundary owns authorization, signal checks,
        preflight, audit and idempotent stock creation.
        """
        orders = self.exists()
        if not orders:
            raise ValidationError(_("Bitte mindestens einen Bestellvorschlag auswählen."))
        orders.check_access("write")
        orders._sab_lock_membership_heads()
        orders.invalidate_recordset(["state", "sab_is_suite_order"])
        if any(not order.sab_is_suite_order for order in orders):
            raise ValidationError(_("Es dürfen nur SAB-P-Bestellungen freigegeben werden."))
        if any(order.state not in ("draft", "sent", "to approve", "purchase")
               for order in orders):
            raise ValidationError(_("Die Auswahl enthält eine stornierte oder nicht freigabefähige Bestellung."))
        # Keep the complete recordset: native approval checks the full batch
        # before creating stock moves. Do not silently drop closed selections
        # or bypass authorization for already approved records.
        orders.button_approve()
        return {
            "type": "ir.actions.act_window",
            "name": _("Bestellungen"),
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("id", "in", orders.ids)],
            "context": {"create": False},
            "target": "current",
        }

    def action_sab_prepare_supplier_inquiries(self):
        targets = self._sab_merge_by_supplier()
        return {
            "type": "ir.actions.act_window",
            "name": _("Anfragen nach Lieferant"),
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("id", "in", targets.ids)],
            "context": {"create": False, "sab_supplier_inquiry_mode": True},
            "target": "current",
        }

    def action_sab_send_supplier_inquiry(self):
        self.ensure_one()
        if not self.sab_is_suite_order or self.state not in ("draft", "sent"):
            raise ValidationError(
                _("Eine Angebotsanfrage kann nur aus einem offenen SAB-P-Bestellvorschlag gesendet werden.")
            )
        return self.action_rfq_send()
