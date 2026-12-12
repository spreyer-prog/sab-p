"""Exercise native purchasing across two projects sharing one article.

The standard cases protect supported paths. The separately tagged pending
cases express the still-open shared-top-up invariant, without claiming that
it already passes or changing any application/stock data outside test rollback.
"""
from copy import deepcopy

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged

from .test_standard_purchase_selection_and_supplier_choice import (
    TestSabStandardPurchaseSelectionAndSupplierChoice,
)


class TestSabSharedMinimumStock(TestSabStandardPurchaseSelectionAndSupplierChoice):
    # The existing selection tests retain their original class and test IDs.
    test_only_explicitly_selected_requirement_is_ordered = None
    test_multiple_suppliers_require_explicit_choice = None
    test_draft_purchase_proposal_accepts_manual_product_and_text_lines = None

    def _shared_requirements(self):
        self.product_b.write({
            "minimum_stock_quantity": 5.0,
            "price_mode": "fixed",
            "fixed_purchase_price": 20.0,
        })
        item = self.env["sab.calculation.item"].create({
            "name": "Gemeinsamer Artikel Mindestbestand",
            "quotation_text": "Gemeinsamer Artikel",
            "product_line_ids": [Command.create({
                "product_id": self.product_b.id, "quantity": 1.0, "unit": "pcs",
            })],
        })
        second_project = self.env["project.project"].create({
            "name": "Mindestbestand gemeinsamer Artikel B",
            "partner_id": self.customer.id,
        })
        records = []
        self._shared_cost_basis = {}
        for project, quantity in ((self.project, 6.0), (second_project, 4.0)):
            order = self.env["sale.order"].create({
                "partner_id": self.customer.id,
                "sab_project_id": project.id,
                "sab_calculation_source": "schematic",
                "sab_calculation_line_ids": [
                    Command.create({"line_type": "cabinet", "description": "UV-MIN", "sequence": 10}),
                    Command.create({"calculation_item_id": item.id, "quantity": quantity, "sequence": 20}),
                    Command.create({"line_type": "cabinet_end", "sequence": 30}),
                ],
            })
            order.action_sab_release_offer()
            order.state = "sale"
            order.action_generate_sab_cabinet_boms()
            cabinet = order.sab_bom_ids.filtered(lambda bom: bom.bom_scope == "cabinet")
            self.assertEqual(len(cabinet), 1)
            self.assertEqual(len(cabinet.line_ids), 1)
            cabinet.line_ids.write({
                "supplier_product_id": self.supplier_a_product_b.id,
                "unit_purchase_price": 20.0,
            })
            review = self.env["sab.bom.material.review"].browse(
                cabinet.action_review_material_costs()["res_id"])
            review.acknowledge_unknown = True
            review.action_confirm()
            wizard = self.env["sab.procurement.package.wizard"].create({
                "order_id": order.id, "sab_cabinet_first": True,
                "cabinet_bom_ids": [Command.set(cabinet.ids)],
            })
            package = self.env["sab.project.bom"].browse(
                wizard.action_create_procurement_package()["res_id"])
            purchase_review = self.env["sab.bom.material.review"].browse(
                package.action_review_purchase_costs()["res_id"])
            purchase_review.acknowledge_unknown = True
            purchase_review.action_confirm()
            requirement = package.purchase_requirement_ids
            self.assertEqual(len(requirement), 1)
            self.assertEqual(requirement.source_cabinet_bom_id, cabinet)
            self.assertEqual(requirement.quantity, quantity)
            self.assertTrue(cabinet.sab_material_baseline_known)
            self.assertTrue(cabinet.sab_material_release_rows_known)
            self._shared_cost_basis[cabinet.id] = deepcopy((
                cabinet.sab_material_baseline, cabinet.sab_material_release_rows,
                cabinet.sab_material_calculated_ek, cabinet.sab_material_release_ek,
            ))
            records.append(requirement)
        first, second = records
        requirements = first | second
        requirements.invalidate_recordset()
        requirements._sab_prepare_order_quantities(force=True)
        self.assertNotEqual(first.project_id, second.project_id)
        self.assertEqual(first.odoo_product_id, second.odoo_product_id)
        self.assertEqual(first.shortage_quantity, 6.0)
        self.assertEqual(second.shortage_quantity, 4.0)
        self.assertEqual(first.minimum_stock_quantity, 5.0)
        self.assertEqual(second.minimum_stock_quantity, 5.0)
        self.assertFalse(any(requirements.mapped("include_minimum_stock_replenishment")))
        return first, second

    def _native_order(self, selection, expected):
        action = selection.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(action["res_model"], "purchase.order")
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.state, "draft")
        lines = order.order_line.filtered(lambda line: not line.display_type)
        self.assertEqual(len(lines), len(expected))
        self.assertEqual(set(lines.mapped("sab_purchase_requirement_id").ids), set(expected.ids))
        self.assertEqual(set(order.sab_project_ids.ids), set(expected.project_id.ids))
        for line in lines:
            self.assertEqual(line.sab_purchase_requirement_id.odoo_purchase_line_id, line)
            self.assertEqual(line.product_id, self.product_b.odoo_product_id)
        for identity, baseline in self._shared_cost_basis.items():
            cabinet = self.env["sab.project.bom"].browse(identity)
            cabinet.invalidate_recordset()
            self.assertEqual((cabinet.sab_material_baseline, cabinet.sab_material_release_rows,
                              cabinet.sab_material_calculated_ek, cabinet.sab_material_release_ek), baseline)
        return order

    def _ordered_by_requirement(self, order):
        return {line.sab_purchase_requirement_id.id: line.product_qty
                for line in order.order_line if not line.display_type}

    def test_shared_product_default_only_project_shortages(self):
        first, second = self._shared_requirements()
        order = self._native_order(first | second, first | second)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 6.0, second.id: 4.0})

    def test_shared_product_single_explicit_topup_keeps_project_links(self):
        first, second = self._shared_requirements()
        first.write({"include_minimum_stock_replenishment": True})
        (first | second)._sab_prepare_order_quantities(force=True)
        order = self._native_order(first | second, first | second)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 11.0, second.id: 4.0})
        self.assertEqual(first.quantity, 6.0)
        self.assertEqual(second.quantity, 4.0)

    def test_shared_product_manual_and_zero_selection_no_duplicate(self):
        first, second = self._shared_requirements()
        first.write({"quantity_to_order": 3.0})
        second.write({"quantity_to_order": 0.0})
        selection = first | second
        order = self._native_order(selection, first)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 3.0})
        self.assertFalse(second.odoo_purchase_line_id)
        self.assertEqual(second.quantity_to_order, 0.0)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            selection.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(self.env["purchase.order.line"].search_count([
            ("sab_purchase_requirement_id", "=", first.id),
        ]), 1)

    def test_shared_manual_topup_not_repeated_or_changed(self):
        first, second = self._shared_requirements()
        first.write({"include_minimum_stock_replenishment": True, "quantity_to_order": 11.0})
        self.assertTrue(first.quantity_to_order_manual)
        second.write({"include_minimum_stock_replenishment": True})
        order = self._native_order(first | second, first | second)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 11.0, second.id: 4.0})
        self.assertTrue(first.quantity_to_order_manual)
        self.assertEqual(first.quantity_to_order, 11.0)

    def test_shared_confirmed_unreceived_topup_not_repeated(self):
        first, second = self._shared_requirements()
        first.write({"include_minimum_stock_replenishment": True})
        order_a = self._native_order(first, first)
        order_a.button_confirm()
        if order_a.state == "to approve":
            order_a.button_approve()
        self.assertEqual(order_a.state, "purchase")
        self.assertEqual(order_a.order_line.qty_received, 0.0)
        second.invalidate_recordset()
        second.write({"include_minimum_stock_replenishment": True})
        second._sab_prepare_order_quantities(force=True)
        order_b = self._native_order(second, second)
        self.assertEqual(self._ordered_by_requirement(order_a), {first.id: 11.0})
        self.assertEqual(self._ordered_by_requirement(order_b), {second.id: 4.0})

    def test_shared_cancelled_draft_does_not_cover_minimum(self):
        first, second = self._shared_requirements()
        first.write({"include_minimum_stock_replenishment": True})
        order_a = self._native_order(first, first)
        order_a.button_cancel()
        self.assertEqual(order_a.state, "cancel")
        second.invalidate_recordset()
        second.write({"include_minimum_stock_replenishment": True})
        second._sab_prepare_order_quantities(force=True)
        order_b = self._native_order(second, second)
        self.assertEqual(self._ordered_by_requirement(order_b), {second.id: 9.0})

    def test_shared_history_requires_reconciliation_manual_selection_works(self):
        first, second = self._shared_requirements()
        self.env["sab.stock.movement"].create({
            "product_id": self.product_b.id,
            "odoo_product_id": self.product_b.odoo_product_id.id,
            "movement_type": "receipt", "quantity": 1.0, "unit": "pcs", "unit_cost": 20.0,
            "note": "Synthetischer nicht abgeglichener Lagerzugang",
        })
        first.invalidate_recordset()
        first.write({"include_minimum_stock_replenishment": True})
        with self.assertRaisesRegex(ValidationError, "Lagerhistorie"), self.env.cr.savepoint():
            first.action_create_standard_purchase_orders_from_selection()
        self.assertFalse(first.odoo_purchase_line_id)
        first.write({"quantity_to_order": 6.0})
        order = self._native_order(first, first)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 6.0})
        self.assertFalse(second.odoo_purchase_line_id)


    def _finish_ordinary_receipt(self, picking, quantity):
        picking.move_ids.ensure_one()
        picking.move_ids.quantity = quantity
        picking.move_ids.picked = True
        action = picking.button_validate()
        if isinstance(action, dict) and action.get("res_model") == "stock.backorder.confirmation":
            Form(self.env["stock.backorder.confirmation"].with_context(
                action["context"],
            )).save().process()
        self.assertEqual(picking.state, "done")

    def test_shared_unbound_full_return_requires_real_replacement(self):
        first, second = self._shared_requirements()
        warehouse = self.env["stock.warehouse"].search([
            ("company_id", "=", self.env.company.id),
        ])
        warehouse.ensure_one()
        product = first.odoo_product_id
        order = self.env["purchase.order"].create({
            "partner_id": self.supplier_a.partner_id.id,
            "company_id": self.env.company.id,
            "picking_type_id": warehouse.in_type_id.id,
            "order_line": [Command.create({
                "name": product.name, "product_id": product.id,
                "product_qty": 5.0, "product_uom_id": product.uom_id.id,
                "date_planned": fields.Datetime.now(), "price_unit": 20.0,
                "tax_ids": [Command.clear()],
            })],
        })
        order.button_confirm()
        if order.state == "to approve":
            order.button_approve()
        self.assertEqual(order.state, "purchase")
        self.assertFalse(order.sab_is_suite_order)
        line = order.order_line
        self.assertFalse(line.sab_purchase_requirement_id)
        receipt = order.picking_ids
        receipt.ensure_one()
        self._finish_ordinary_receipt(receipt, 5.0)
        wizard = Form(self.env["stock.return.picking"].with_context(
            active_model="stock.picking", active_id=receipt.id,
            active_ids=receipt.ids,
        )).save()
        wizard.product_return_moves.ensure_one()
        wizard.product_return_moves.write({"quantity": 5.0, "to_refund": True})
        returned = self.env["stock.picking"].browse(wizard.action_create_returns()["res_id"])
        self._finish_ordinary_receipt(returned, 5.0)
        self.assertEqual(line.qty_received, 0.0)

        selection = first | second
        selection.write({"include_minimum_stock_replenishment": True})
        selection._sab_prepare_order_quantities(force=True)
        with self.assertRaisesRegex(ValidationError, "Bestell-/Wareneingangshistorie"), self.env.cr.savepoint():
            selection.action_create_standard_purchase_orders_from_selection()
        self.assertFalse(any(selection.mapped("odoo_purchase_line_id")))
        # Explicit fixture action; the planner must never fabricate a replacement.
        line._create_or_update_picking()
        open_moves = line.move_ids.filtered(lambda move: move.state not in ("done", "cancel"))
        self.assertEqual(sum(open_moves.mapped("product_uom_qty")), 5.0)
        new_order = self._native_order(selection, selection)
        self.assertEqual(self._ordered_by_requirement(new_order), {first.id: 6.0, second.id: 4.0})
        self.assertEqual(line.product_qty, 5.0)
        self.assertEqual(line.qty_received, 0.0)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(returned.state, "done")


    def test_shared_bound_partial_receipt_keeps_open_topup_once(self):
        first, second = self._shared_requirements()
        first.write({"include_minimum_stock_replenishment": True})
        order_a = self._native_order(first, first)
        self.assertEqual(self._ordered_by_requirement(order_a), {first.id: 11.0})
        order_a.button_confirm()
        if order_a.state == "to approve":
            order_a.button_approve()
        self.assertEqual(order_a.state, "purchase")
        receipt = order_a.picking_ids
        receipt.ensure_one()
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-MIN-PARTIAL",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        self._finish_ordinary_receipt(receipt, 3.0)
        first.invalidate_recordset()
        second.invalidate_recordset()
        self.assertEqual(order_a.order_line.qty_received, 3.0)
        self.assertEqual(first.project_reserved_quantity, 3.0)
        self.assertEqual(first.shortage_quantity, 3.0)
        self.assertEqual(second.project_reserved_quantity, 0.0)
        self.assertEqual(first.warehouse_available, 0.0)
        self.assertEqual(sum(order_a.order_line.move_ids.filtered(
            lambda move: move.state not in ("done", "cancel")).mapped("product_uom_qty")), 8.0)
        second.write({"include_minimum_stock_replenishment": True})
        second._sab_prepare_order_quantities(force=True)
        self.assertEqual(second.quantity_to_order, 9.0)
        # An unmatched old ledger row must not become purchasing authority.
        with self.assertRaisesRegex(ValidationError, "Lagerhistorie"), self.env.cr.savepoint():
            self.env["sab.stock.movement"].create({
                "product_id": self.product_b.id,
                "odoo_product_id": first.odoo_product_id.id,
                "movement_type": "receipt", "quantity": 1.0,
                "unit": "pcs", "unit_cost": 20.0,
                "note": "Unmatched synthetic receipt",
            })
            second.action_create_standard_purchase_orders_from_selection()
        self.assertFalse(second.odoo_purchase_line_id)
        order_b = self._native_order(second, second)
        self.assertEqual(self._ordered_by_requirement(order_b), {second.id: 4.0})
        self.assertEqual(self._ordered_by_requirement(order_a), {first.id: 11.0})
        self.assertEqual(order_a.order_line.qty_received, 3.0)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(receipt.move_ids.quantity, 3.0)
        self.assertFalse(order_a.invoice_ids)
        self.assertFalse(order_b.invoice_ids)


@tagged("-standard", "sab_minimum_stock_pending")
class TestSabSharedMinimumStockPending(TestSabSharedMinimumStock):
    """Strict desired invariants; run separately as an explicit defect probe."""
    test_shared_product_default_only_project_shortages = None
    test_shared_product_single_explicit_topup_keeps_project_links = None
    test_shared_product_manual_and_zero_selection_no_duplicate = None
    test_shared_manual_topup_not_repeated_or_changed = None
    test_shared_confirmed_unreceived_topup_not_repeated = None
    test_shared_cancelled_draft_does_not_cover_minimum = None
    test_shared_history_requires_reconciliation_manual_selection_works = None
    test_shared_unbound_full_return_requires_real_replacement = None
    test_shared_bound_partial_receipt_keeps_open_topup_once = None

    def test_pending_shared_topup_batch(self):
        first, second = self._shared_requirements()
        selection = first | second
        selection.write({"include_minimum_stock_replenishment": True})
        selection._sab_prepare_order_quantities(force=True)
        order = self._native_order(selection, selection)
        total = sum(self._ordered_by_requirement(order).values())
        self.assertEqual(total, 15.0, "SAB_SHARED_TOPUP_BATCH: expected 15, observed %s" % total)

    def test_pending_shared_topup_sequential_rfq(self):
        first, second = self._shared_requirements()
        first.write({"include_minimum_stock_replenishment": True})
        order_a = self._native_order(first, first)
        self.assertEqual(self._ordered_by_requirement(order_a), {first.id: 11.0})
        second.invalidate_recordset()
        second.write({"include_minimum_stock_replenishment": True})
        second._sab_prepare_order_quantities(force=True)
        order_b = self._native_order(second, second)
        self.assertNotEqual(order_a, order_b)
        total = sum(self._ordered_by_requirement(order_a).values()) + sum(self._ordered_by_requirement(order_b).values())
        self.assertEqual(total, 15.0, "SAB_SHARED_TOPUP_SEQUENTIAL: expected 15, observed %s" % total)
