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

    def _shared_requirements(self, prices=(20.0, 20.0)):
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
        for (project, quantity), price in zip(((self.project, 6.0), (second_project, 4.0)), prices, strict=True):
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
                "unit_purchase_price": price,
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
        self.assertTrue(lines)
        self.assertEqual(set(expected.mapped("odoo_purchase_line_id").ids), set(lines.ids))
        linked = self.env["sab.purchase.requirement"].search([("odoo_purchase_line_id", "in", lines.ids)])
        self.assertEqual(set(linked.ids), set(expected.ids))
        self.assertEqual(set(order.sab_project_ids.ids), set(expected.project_id.ids))
        for line in lines:
            owners = linked.filtered(lambda r: r.odoo_purchase_line_id == line)
            self.assertTrue(owners)
            if len(owners) == 1:
                self.assertEqual(line.sab_purchase_requirement_id, owners)
            elif line.sab_purchase_requirement_id:
                self.assertIn(line.sab_purchase_requirement_id, owners)
            self.assertEqual(line.product_id, self.product_b.odoo_product_id)
            self.assertTrue(all(r.odoo_product_id == line.product_id for r in owners))
            self.assertFalse(any(owners.mapped("sab_native_quantity_issue")))
            self.assertAlmostEqual(line.product_qty, sum(owners.mapped("sab_native_ordered_requirement_qty")))
            for owner in owners:
                self.assertAlmostEqual(owner.sab_native_ordered_requirement_qty, owner.quantity_to_order)
        for identity, baseline in self._shared_cost_basis.items():
            cabinet = self.env["sab.project.bom"].browse(identity)
            cabinet.invalidate_recordset()
            self.assertEqual((cabinet.sab_material_baseline, cabinet.sab_material_release_rows,
                              cabinet.sab_material_calculated_ek, cabinet.sab_material_release_ek), baseline)
        return order

    def _ordered_by_requirement(self, order):
        lines = order.order_line.filtered(lambda line: not line.display_type)
        requirements = self.env["sab.purchase.requirement"].search([("odoo_purchase_line_id", "in", lines.ids)])
        self.assertFalse(any(requirements.mapped("sab_native_quantity_issue")))
        self.assertAlmostEqual(sum(lines.mapped("product_qty")), sum(requirements.mapped("sab_native_ordered_requirement_qty")))
        return {r.id: r.sab_native_ordered_requirement_qty for r in requirements}

    def test_native_rfq_origin_includes_legacy_project_without_number(self):
        first, second = self._shared_requirements()
        legacy = second.project_id
        reference = first.project_id.sab_project_reference
        self.assertTrue(reference)
        # Simulate a pre-numbering project using only the freshly generated,
        # isolated fixture. The Odoo test transaction rolls back every row.
        legacy.flush_recordset(["sab_project_reference"])
        self.env.cr.execute(
            "UPDATE project_project SET sab_project_reference = NULL WHERE id = %s",
            [legacy.id],
        )
        legacy.invalidate_recordset(["sab_project_reference", "display_name"])
        self.assertFalse(legacy.sab_project_reference)
        self.assertTrue(legacy.display_name)
        order = self._native_order(first | second, first | second)
        self.assertEqual(order.origin, ", ".join(sorted({reference, legacy.display_name})))
        self.assertEqual(set(order.sab_project_ids.ids), set((first | second).project_id.ids))
        self.assertEqual(first.odoo_purchase_order_id, order)
        self.assertEqual(second.odoo_purchase_order_id, order)

    def test_shared_product_different_reviewed_prices_stay_separate(self):
        from .native_material_allocation_assertions import assert_project_allocation_snapshot

        first, second = self._shared_requirements(prices=(20.0, 21.0))
        self.assertEqual(first.unit_purchase_price, 20.0)
        self.assertEqual(second.unit_purchase_price, 21.0)
        order = self._native_order(first | second, first | second)
        self.assertEqual(len(order.order_line.filtered(lambda row: not row.display_type)), 2)
        self.assertNotEqual(first.odoo_purchase_line_id, second.odoo_purchase_line_id)
        self.assertEqual(first.odoo_purchase_line_id.price_unit, 20.0)
        self.assertEqual(second.odoo_purchase_line_id.price_unit, 21.0)
        self.assertAlmostEqual(sum(order.order_line.mapped("price_subtotal")), 204.0)
        assert_project_allocation_snapshot(self, order.order_line.filtered(lambda row: not row.display_type),
                                           first | second, {first.id: 6.0, second.id: 4.0})
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 6.0, second.id: 4.0})

    def test_shared_product_grouped_receipt_entry_preserves_native_allocation(self):
        # Exercise the historical two-line dialog with two initially distinct
        # reviewed prices. Align the prices on the draft only after creation.
        # The independent cross-project lifecycle requires one actual PO line.
        first, second = self._shared_requirements(prices=(20.0, 21.0))
        order = self._native_order(first | second, first | second)
        lines = order.order_line.filtered(lambda line: not line.display_type).sorted('id')
        self.assertEqual(len(lines), 2)
        lines[1].write({'price_unit': lines[0].price_unit, 'date_planned': lines[0].date_planned})
        self.assertEqual(lines[0].price_unit, lines[1].price_unit)
        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        wizard_model = self.env['sab.receipt.entry']
        entry = wizard_model.browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        row = entry.line_ids
        self.assertEqual(row.member_line_ids, lines.ids)
        self.assertEqual(row.open_member_count, 2)
        self.assertEqual((row.ordered_qty, row.received_qty, row.open_qty), (10, 0, 10))
        entry.write({'delivery_note': 'SYN-GROUP-PARTIAL', 'delivery_date': '2026-12-18'})
        row.delivery_qty = 7
        individual = wizard_model.browse(entry.action_show_individual()['res_id'])
        self.assertTrue(entry.superseded)
        self.assertFalse(individual.superseded)
        # Replacing a dialog must disable its old quantities even before
        # any physical movement has been posted.
        for action in (entry.action_book_partial, entry.action_show_grouped,
                       entry.action_restore_all, entry.line_ids.action_skip_delivery):
            with self.assertRaisesRegex(ValidationError, 'bereits ersetzt'), self.env.cr.savepoint():
                action()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            entry.write({'superseded': False})
        self.assertFalse(any(lines.mapped('qty_received')))
        self.assertEqual(len(individual.line_ids), 2)
        self.assertEqual(individual.line_ids.mapped('purchase_line_id'), lines)
        expected_split = {lines[0].id: lines[0].product_qty,
                          lines[1].id: 7 - lines[0].product_qty}
        self.assertEqual({line.purchase_line_id.id: line.delivery_qty for line in individual.line_ids},
                         expected_split)
        self.assertEqual(individual.delivery_note, entry.delivery_note)
        self.assertEqual(individual.delivery_date, entry.delivery_date)
        first_row = individual.line_ids.filtered(lambda line: line.purchase_line_id == lines[0])
        first_row.delivery_qty = 0
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            individual.action_show_grouped()
        self.assertEqual(first_row.delivery_qty, 0)
        self.assertFalse(individual.superseded)
        first_row.delivery_qty = expected_split[lines[0].id]
        grouped = wizard_model.browse(individual.action_show_grouped()['res_id'])
        self.assertEqual(len(grouped.line_ids), 1)
        self.assertEqual(grouped.line_ids.delivery_qty, 7)
        self.assertEqual(grouped.delivery_note, entry.delivery_note)
        grouped.line_ids.action_skip_delivery()
        skipped = wizard_model.browse(grouped.action_show_individual()['res_id'])
        self.assertTrue(all(skipped.line_ids.mapped('is_skipped')))
        self.assertEqual({line.purchase_line_id.id: line.previous_delivery_qty for line in skipped.line_ids},
                         expected_split)
        for skipped_row in skipped.line_ids:
            skipped_row.action_restore_delivery()
        grouped = wizard_model.browse(skipped.action_show_grouped()['res_id'])
        self.assertEqual(grouped.line_ids.delivery_qty, 7)
        self.assertEqual(grouped.delivery_note, entry.delivery_note)
        self.assertEqual(grouped.delivery_date, entry.delivery_date)
        self.assertFalse(any(lines.mapped('qty_received')))
        grouped.line_ids.write({'delivery_qty': 11, 'confirm_overdelivery': True})
        self.assertEqual(grouped.booking_kind, 'invalid')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            grouped.action_book()
        grouped.line_ids.write({'delivery_qty': 7})
        self.assertEqual(grouped.booking_kind, 'partial')
        grouped.action_book_partial()
        self.assertTrue(grouped.superseded)
        self.env.invalidate_all()
        expected = {lines[0].id: lines[0].product_qty, lines[1].id: 7 - lines[0].product_qty}
        self.assertEqual({line.id: line.qty_received for line in lines}, expected)
        self.assertEqual(sum((first | second).mapped('project_reserved_quantity')), 7)
        self.assertFalse(order.invoice_ids)
        entry.delivery_note = 'SYN-GROUP-STALE'
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            entry.action_book_full()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            entry.action_show_individual()
        rest = wizard_model.browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(rest.line_ids), 1)
        self.assertEqual((rest.line_ids.ordered_qty, rest.line_ids.received_qty, rest.line_ids.open_qty),
                         (10, 7, 3))
        self.assertEqual(rest.line_ids.open_member_count, 1)
        rest.delivery_note = 'SYN-GROUP-REST'
        rest.action_book_full()
        self.env.invalidate_all()
        self.assertEqual(order.order_line.filtered(lambda line: not line.display_type), lines)
        self.assertEqual(sum(lines.mapped('qty_received')), 10)
        self.assertEqual(first.project_reserved_quantity, 6)
        self.assertEqual(second.project_reserved_quantity, 4)
        self.assertFalse(order.invoice_ids)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 6.0, second.id: 4.0})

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
        order_a._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order_a.state, "purchase")
        self.assertEqual(order_a.order_line.qty_received, 0.0)
        second.invalidate_recordset()
        second.write({"include_minimum_stock_replenishment": True})
        second._sab_prepare_order_quantities(force=True)
        allocation = order_a.order_line._sab_allocation_rows()
        self.assertEqual(len(allocation), 1)
        before_qty = second.quantity_to_order
        with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('DELETE FROM sab_purchase_material_allocation WHERE id = %s', [allocation.id])
            self.env.invalidate_all(flush=False)
            second.action_create_standard_purchase_orders_from_selection()
        self.env.invalidate_all(flush=False)
        self.assertFalse(second.odoo_purchase_line_id)
        self.assertEqual(second.quantity_to_order, before_qty)
        self.assertEqual(order_a.order_line._sab_allocation_rows(), allocation)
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
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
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
        order_a._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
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


    def _shared_first_receipt(self, first, quantity, delivered, auto):
        if auto:
            first.write({"include_minimum_stock_replenishment": True})
        else:
            first.write({"quantity_to_order": quantity})
        order = self._native_order(first, first)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: quantity})
        order.button_confirm()
        if order.state == "to approve":
            order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, "purchase")
        receipt = order.picking_ids
        receipt.ensure_one()
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-MIN-VERIFIED-FREE",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        self._finish_ordinary_receipt(receipt, delivered)
        self.env.invalidate_all()
        self.assertEqual(order.order_line.qty_received, delivered)
        return order, receipt

    def _check_shared_verified_free_case(self, ordered, delivered, expected):
        first, second = self._shared_requirements()
        order_a, receipt = self._shared_first_receipt(
            first, ordered, delivered, auto=(ordered == 11.0))
        self.assertEqual(first.state, "received" if ordered == delivered else "ordered")
        self.assertEqual(first.project_reserved_quantity, 6.0)
        self.assertEqual(first.shortage_quantity, 0.0)
        self.assertEqual(second.project_reserved_quantity, 0.0)
        self.assertEqual(second.warehouse_available, delivered - 6.0)
        second.write({"include_minimum_stock_replenishment": True})
        second._sab_prepare_order_quantities(force=True)
        order_b = self._native_order(second, second)
        self.assertEqual(self._ordered_by_requirement(order_b), {second.id: expected})
        self.assertEqual(self._ordered_by_requirement(order_a), {first.id: ordered})
        self.assertEqual(order_a.order_line.qty_received, delivered)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(receipt.move_ids.quantity, delivered)
        self.assertFalse(order_a.invoice_ids)
        self.assertFalse(order_b.invoice_ids)

    def test_shared_completed_receipt_fully_reserved(self):
        self._check_shared_verified_free_case(6.0, 6.0, 9.0)

    def test_shared_completed_receipt_with_verified_free_stock(self):
        self._check_shared_verified_free_case(11.0, 11.0, 4.0)

    def test_shared_partial_receipt_with_free_stock_and_open_surplus(self):
        self._check_shared_verified_free_case(11.0, 8.0, 4.0)

    def _check_explicit_stock_topup(self, delivered):
        first, second = self._shared_requirements()
        order_a = self._native_order(first, first)
        bound = first.odoo_purchase_line_id
        extra = self.env['sab.native.stock.extra'].browse(order_a.action_sab_add_free_stock()['res_id'])
        extra.write({'article_id': self.supplier_a_product_b.id, 'quantity': 5,
                     'price_unit': bound.price_unit})
        extra.action_add()
        free = extra.result_line_id
        free.write({'date_planned': bound.date_planned})
        self.env.flush_all()
        self.assertEqual(len(order_a.order_line), 2)
        self.assertEqual(free.sab_material_usage_state, 'stock')
        self.assertFalse(free.sab_purchase_requirement_id)
        order_a.button_approve()
        order_a._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        entry = self.env['sab.receipt.entry'].browse(order_a.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(entry.line_ids.open_qty, 11)
        entry.delivery_note = 'SYN-MIN-EXPLICIT-STOCK'
        entry.line_ids.delivery_qty = 6 + delivered
        entry.action_book()
        self.env.invalidate_all()
        self.assertEqual(bound.qty_received, 6)
        self.assertEqual(free.qty_received, delivered)
        self.assertEqual(first.project_reserved_quantity, 6)
        self.assertEqual(second.project_reserved_quantity, 0)
        self.assertEqual(second.warehouse_available, delivered)
        second.write({'include_minimum_stock_replenishment': True})
        second._sab_prepare_order_quantities(force=True)
        order_b = self._native_order(second, second)
        self.assertEqual(self._ordered_by_requirement(order_b), {second.id: 4.0})
        self.assertEqual(bound.product_qty, 6)
        self.assertEqual(free.product_qty, 5)
        self.assertEqual(free.qty_received, delivered)
        self.assertEqual(first.project_reserved_quantity, 6)
        self.assertEqual(second.warehouse_available, delivered)
        self.assertFalse(order_a.invoice_ids or order_b.invoice_ids)

    def test_shared_explicit_stock_full_receipt_counts_once(self):
        self._check_explicit_stock_topup(5.0)

    def test_shared_explicit_stock_partial_receipt_counts_once(self):
        self._check_explicit_stock_topup(1.0)

    def _check_bound_return_topup(self, returned_quantity, expected_reserved):
        first, second = self._shared_requirements()
        order, receipt = self._shared_first_receipt(first, 11.0, 11.0, auto=True)
        origin = receipt.move_ids
        origin.ensure_one()
        self.assertEqual(first.project_reserved_quantity, 6.0)
        self.assertEqual(first.warehouse_available, 5.0)
        wizard = Form(self.env['stock.return.picking'].with_context(
            active_model='stock.picking', active_id=receipt.id, active_ids=receipt.ids,
        )).save()
        wizard.product_return_moves.ensure_one()
        wizard.product_return_moves.write({'quantity': returned_quantity, 'to_refund': True})
        returned = self.env['stock.picking'].browse(wizard.action_create_returns()['res_id'])
        self.assertEqual(returned.move_ids.sab_purchase_requirement_id, first)
        returned.move_line_ids.write({'quantity': returned_quantity})
        returned.move_ids.picked = True
        returned.button_validate()
        self.assertEqual(returned.state, 'done')
        self.env.invalidate_all()
        self.assertEqual(order.order_line.qty_received, 11.0 - returned_quantity)
        self.assertEqual(first.project_reserved_quantity, expected_reserved)
        self.assertEqual(first.warehouse_available, 11.0 - returned_quantity - expected_reserved)
        self.assertEqual(second.project_reserved_quantity, 0.0)
        second.write({'include_minimum_stock_replenishment': True})
        second._sab_prepare_order_quantities(force=True)
        # Missing replacement is not future supply. No new order may be created
        # while the original confirmed order's receipt history is incomplete.
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second.action_create_standard_purchase_orders_from_selection()
        self.assertFalse(second.odoo_purchase_line_id)
        replacement = self.env['stock.picking'].browse(order.action_sab_recover_receipt()['res_id'])
        self.assertEqual(replacement.move_ids.sab_purchase_requirement_id, first)
        self.assertEqual(sum(replacement.move_ids.mapped('product_uom_qty')), returned_quantity)
        self.assertEqual(order.order_line.qty_received, 11.0 - returned_quantity)
        entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(sum(entry.line_ids.mapped('open_qty')), returned_quantity)
        entry.delivery_note = 'SYN-MIN-BOUND-RETURN-REPLACEMENT'
        entry.action_book_full()
        self.env.invalidate_all()
        self.assertEqual(first.project_reserved_quantity, 6.0)
        self.assertEqual(first.warehouse_available, 5.0)
        self.assertEqual(order.order_line.qty_received, 11.0)
        # The verified, replaced receipt history must not block a new RFQ or
        # cause the existing minimum to be ordered again.
        second._sab_prepare_order_quantities(force=True)
        new_order = self._native_order(second, second)
        self.assertEqual(self._ordered_by_requirement(new_order), {second.id: 4.0})
        self.assertEqual(order.order_line.product_qty, 11.0)
        self.assertEqual(origin.state, 'done')
        self.assertEqual(returned.state, 'done')
        self.assertFalse(order.invoice_ids or new_order.invoice_ids)

    def test_shared_bound_free_share_return_replacement_counts_once(self):
        self._check_bound_return_topup(1.0, 6.0)

    def test_shared_bound_project_share_return_replacement_counts_once(self):
        self._check_bound_return_topup(6.0, 5.0)

    def _check_shared_commissioned_stock(self, delivered, commissioned):
        first, second = self._shared_requirements()
        order, receipt = self._shared_first_receipt(first, 11.0, delivered, auto=True)
        self.assertEqual(first.project_reserved_quantity, commissioned)
        package = first.bom_id
        package.write({'picking_user_id': self.env.user.id})
        action = package.action_complete_picking()
        picking = self.env['stock.picking'].browse(action['domain'][0][2])
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.move_ids.sab_purchase_requirement_id, first)
        # Native Odoo 19 commission uses the actual company production location.
        # The next RFQ must reconcile this booked route without a legacy XML ID.
        destination = picking.location_dest_id
        self.assertEqual(destination.usage, 'production')
        self.assertTrue(not destination.company_id or destination.company_id == picking.company_id)
        self.assertEqual(picking.move_ids.location_dest_id, destination)
        self.env.invalidate_all()
        self.assertEqual(first.commissioned_quantity, commissioned)
        self.assertEqual(first.project_reserved_quantity, 0.0)
        self.assertEqual(first.shortage_quantity, 6.0 - commissioned)
        self.assertEqual(first.warehouse_available, delivered - commissioned)
        self.assertEqual(second.project_reserved_quantity, 0.0)
        self.assertEqual(second.warehouse_available, delivered - commissioned)
        location = order.picking_type_id.warehouse_id.lot_stock_id
        self.assertAlmostEqual(first.odoo_product_id.with_context(location=location.id).qty_available,
                               delivered - commissioned)
        events = self.env['sab.stock.movement'].search([
            ('purchase_requirement_id', '=', first.id),
            ('odoo_stock_move_id', 'in', picking.move_ids.ids),
        ])
        self.assertEqual(set(events.mapped('odoo_bridge_event')), {'commission_release', 'commission_issue'})
        self.assertEqual(len(events), 2)
        self.assertTrue(all(row.quantity == commissioned for row in events))
        second.write({'include_minimum_stock_replenishment': True})
        second._sab_prepare_order_quantities(force=True)
        new_order = self._native_order(second, second)
        self.assertEqual(self._ordered_by_requirement(new_order), {second.id: 4.0})
        self.assertEqual(order.order_line.qty_received, delivered)
        self.assertEqual(order.order_line.product_qty, 11.0)
        self.assertEqual(receipt.state, 'done')
        self.assertEqual(picking.state, 'done')
        self.assertFalse(order.invoice_ids or new_order.invoice_ids)

    def test_shared_full_commission_preserves_minimum_stock(self):
        self._check_shared_commissioned_stock(11.0, 6.0)

    def test_shared_partial_commission_keeps_open_topup_once(self):
        self._check_shared_commissioned_stock(3.0, 3.0)

    def test_shared_stale_minimum_only_proposal_does_not_create_zero_order(self):
        first, second = self._shared_requirements()
        order_a, receipt = self._shared_first_receipt(first, 15.0, 15.0, auto=False)
        second._reserve_available_stock()
        self.env.invalidate_all()
        self.assertEqual(second.project_reserved_quantity, 4.0)
        self.assertEqual(second.shortage_quantity, 0.0)
        self.assertEqual(second.warehouse_available, 5.0)
        second.write({"include_minimum_stock_replenishment": True})
        # Deliberately model a stale displayed minimum-only proposal, not a
        # manual quantity. The real order action must recompute under its gate.
        second.with_context(sab_prepare_order_quantity=True).write({
            "quantity_to_order": 5.0, "quantity_to_order_manual": False,
        })
        self.assertFalse(second.quantity_to_order_manual)
        self.assertEqual(second.quantity_to_order, 5.0)
        with self.assertRaisesRegex(ValidationError, "Mindestbestand ist bereits gedeckt"), self.env.cr.savepoint():
            second.action_create_standard_purchase_orders_from_selection()
        self.assertFalse(second.odoo_purchase_line_id)
        self.assertEqual(self._ordered_by_requirement(order_a), {first.id: 15.0})
        self.assertEqual(order_a.order_line.qty_received, 15.0)
        self.assertEqual(receipt.state, "done")


@tagged("-standard", "sab_minimum_stock_pending")
class TestSabSharedMinimumStockPending(TestSabSharedMinimumStock):
    """Strict desired invariants; run separately as an explicit defect probe."""
    test_shared_product_different_reviewed_prices_stay_separate = None
    test_shared_product_default_only_project_shortages = None
    test_shared_product_single_explicit_topup_keeps_project_links = None
    test_shared_product_manual_and_zero_selection_no_duplicate = None
    test_shared_manual_topup_not_repeated_or_changed = None
    test_shared_confirmed_unreceived_topup_not_repeated = None
    test_shared_cancelled_draft_does_not_cover_minimum = None
    test_shared_history_requires_reconciliation_manual_selection_works = None
    test_shared_unbound_full_return_requires_real_replacement = None
    test_shared_bound_partial_receipt_keeps_open_topup_once = None
    test_shared_completed_receipt_fully_reserved = None
    test_shared_completed_receipt_with_verified_free_stock = None
    test_shared_partial_receipt_with_free_stock_and_open_surplus = None
    test_shared_stale_minimum_only_proposal_does_not_create_zero_order = None
    test_shared_explicit_stock_full_receipt_counts_once = None
    test_shared_explicit_stock_partial_receipt_counts_once = None
    test_shared_bound_free_share_return_replacement_counts_once = None
    test_shared_bound_project_share_return_replacement_counts_once = None
    test_shared_full_commission_preserves_minimum_stock = None
    test_shared_partial_commission_keeps_open_topup_once = None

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

@tagged("-standard", "-sab_minimum_stock_pending", "sab_cross_project_aggregation_pending")
class TestSabCrossProjectAggregationPending(TestSabSharedMinimumStockPending):
    """Independent native probe: 2 projects + shared minimum stock, 1 commercial line."""
    test_pending_shared_topup_batch = None
    test_pending_shared_topup_sequential_rfq = None

    def test_pending_cross_project_aggregation(self):
        import logging
        from .native_material_allocation_assertions import assert_project_allocation_snapshot

        first, second = self._shared_requirements()
        requirements = first | second
        first.write({"include_minimum_stock_replenishment": True})
        requirements._sab_prepare_order_quantities(force=True)
        original = {r.id: (r.project_id.id, r.source_cabinet_bom_id.id,
                           r.unit_purchase_price, r.quantity) for r in requirements}
        order = self._native_order(requirements, requirements)
        lines = order.order_line.filtered(lambda row: not row.display_type)
        allocation_expected = {first.id: 11.0, second.id: 4.0}
        allocation_snapshot = assert_project_allocation_snapshot(self, lines, requirements, allocation_expected)

        def check_allocations():
            assert_project_allocation_snapshot(self, lines, requirements, allocation_expected,
                                               snapshot=allocation_snapshot)
        self.assertEqual(self._ordered_by_requirement(order), {first.id: 11.0, second.id: 4.0})
        self.assertAlmostEqual(sum(lines.mapped("price_subtotal")), 300.0)
        location = order.picking_type_id.warehouse_id.lot_stock_id
        product = first.odoo_product_id.with_context(location=location.id)
        baseline = product.qty_available
        order.button_confirm()
        if order.state == "to approve":
            order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, "purchase")
        check_allocations()
        self.assertEqual(order.sab_requirement_count, 2)
        self.assertFalse(order.invoice_ids)

        from odoo.tests.common import new_test_user
        warehouse = new_test_user(self.env, login="syn_cross_warehouse", groups="sab_project.group_sab_warehouse")

        def warehouse_entry():
            active = order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
            action = active.with_user(warehouse).action_sab_open_grouped_receipt()
            self.assertEqual(action["res_model"], "sab.receipt.entry")
            wizard = self.env["sab.receipt.entry"].with_user(warehouse).browse(action["res_id"])
            self.assertEqual(len(wizard.line_ids), 1)
            return wizard

        entry = warehouse_entry()
        entry.delivery_note = "SYN-CROSS-PROJECT-PARTIAL"
        remaining = 6.0
        for row in entry.line_ids.sorted(lambda row: row.purchase_line_id.id):
            row.delivery_qty = min(row.open_qty, remaining)
            remaining -= row.delivery_qty
        self.assertAlmostEqual(remaining, 0.0)
        entry.action_book_partial()
        self.env.invalidate_all()
        check_allocations()
        self.assertAlmostEqual(sum(lines.mapped("qty_received")), 6.0)
        self.assertAlmostEqual(sum(requirements.mapped("sab_native_received_requirement_qty")), 6.0)
        self.assertFalse(any(requirements.mapped("sab_native_quantity_issue")))
        self.assertAlmostEqual(product.qty_available, baseline + 6.0)
        self.assertTrue(all(0 <= r.project_reserved_quantity <= r.quantity for r in requirements))
        self.assertAlmostEqual(sum(requirements.mapped("project_reserved_quantity")), 6.0)
        self.assertFalse(order.invoice_ids)

        rest = warehouse_entry()
        self.assertAlmostEqual(sum(rest.line_ids.mapped("open_qty")), 9.0)
        self.assertTrue(all(row.open_qty > 0 and row.delivery_qty == row.open_qty for row in rest.line_ids))
        rest.delivery_note = "SYN-CROSS-PROJECT-REST"
        rest.action_book_full()
        self.env.invalidate_all()
        check_allocations()
        self.assertAlmostEqual(sum(lines.mapped("qty_received")), 15.0)
        self.assertAlmostEqual(first.sab_native_received_requirement_qty, 11.0)
        self.assertAlmostEqual(second.sab_native_received_requirement_qty, 4.0)
        self.assertAlmostEqual(first.project_reserved_quantity, 6.0)
        self.assertAlmostEqual(second.project_reserved_quantity, 4.0)
        self.assertFalse(any(requirements.mapped("sab_native_quantity_issue")))
        self.assertFalse(any(requirements.mapped("shortage_quantity")))
        self.assertAlmostEqual(first.warehouse_available, 5.0)
        self.assertAlmostEqual(second.warehouse_available, 5.0)
        self.assertAlmostEqual(product.qty_available, baseline + 15.0)
        done = order.picking_ids.filtered(lambda p: p.state == "done" and p.picking_type_id.code == "incoming")
        assignments = done.sab_receipt_assignment_list_ids.line_ids
        self.assertAlmostEqual(sum(assignments.mapped("quantity_project")), 10.0)
        self.assertAlmostEqual(sum(assignments.mapped("quantity_free_stock")), 5.0)
        for req in requirements:
            allocated = assignments.filtered(lambda row: row.purchase_requirement_id == req)
            self.assertAlmostEqual(sum(allocated.mapped("quantity_project")), req.quantity)
        # Return free replenishment from the first project's commercial allocation,
        # then material reserved for the second project. Neither may affect the
        # other allocation, even after both share one purchase.order.line.
        def return_and_replace(assignment, owner, after_receipt, after_reserved, after_free, label):
            origin = assignment.stock_move_id
            self.assertEqual(origin.sab_purchase_requirement_id, owner)
            self.assertEqual(origin.state, 'done')
            receipt = origin.picking_id
            wizard = Form(self.env['stock.return.picking'].with_context(
                active_model='stock.picking', active_id=receipt.id,
                active_ids=receipt.ids,
            )).save()
            for row in wizard.product_return_moves:
                row.write({'quantity': 1.0 if row.move_id == origin else 0.0, 'to_refund': True})
            returned = self.env['stock.picking'].browse(wizard.action_create_returns()['res_id'])
            self.assertEqual(returned.move_ids.sab_purchase_requirement_id, owner)
            self.assertEqual(returned.move_ids.sab_project_id, owner.project_id)
            self.assertEqual(returned.move_ids.sab_source_cabinet_bom_id, owner.source_cabinet_bom_id)
            returned.move_line_ids.write({'quantity': 1.0})
            returned.move_ids.picked = True
            returned.button_validate()
            self.assertEqual(returned.state, 'done')
            self.env.invalidate_all()
            check_allocations()
            self.assertAlmostEqual(sum(lines.mapped('qty_received')), 14.0)
            self.assertEqual(self._ordered_by_requirement(order), {first.id: 11.0, second.id: 4.0})
            self.assertEqual({r.id: r.sab_native_received_requirement_qty for r in requirements}, after_receipt)
            self.assertEqual({r.id: r.project_reserved_quantity for r in requirements}, after_reserved)
            self.assertAlmostEqual(first.warehouse_available, after_free)
            self.assertAlmostEqual(second.warehouse_available, after_free)
            self.assertAlmostEqual(product.qty_available, baseline + 14.0)
            self.assertFalse(any(requirements.mapped('sab_native_quantity_issue')))
            self.assertFalse(order.invoice_ids)
            self.assertTrue(order.sab_receipt_recovery_needed)
            old_pickings = order.picking_ids
            replacement = self.env['stock.picking'].browse(order.action_sab_recover_receipt()['res_id'])
            self.assertEqual(order.picking_ids - old_pickings, replacement)
            self.assertEqual(replacement.move_ids.sab_purchase_requirement_id, owner)
            self.assertEqual(replacement.move_ids.sab_project_id, owner.project_id)
            self.assertEqual(replacement.move_ids.sab_source_cabinet_bom_id, owner.source_cabinet_bom_id)
            self.assertAlmostEqual(sum(replacement.move_ids.mapped('product_uom_qty')), 1.0)
            self.assertAlmostEqual(sum(replacement.move_ids.mapped('quantity')), 0.0)
            check_allocations()
            self.assertAlmostEqual(sum(lines.mapped('qty_received')), 14.0)
            self.assertAlmostEqual(product.qty_available, baseline + 14.0)
            entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
            self.assertEqual(len(entry.line_ids), 1)
            self.assertAlmostEqual(entry.line_ids.open_qty, 1.0)
            self.assertAlmostEqual(entry.line_ids.delivery_qty, 1.0)
            entry.delivery_note = label
            entry.action_book_full()
            self.env.invalidate_all()
            check_allocations()
            self.assertAlmostEqual(sum(lines.mapped('qty_received')), 15.0)
            self.assertEqual({r.id: r.sab_native_received_requirement_qty for r in requirements},
                             {first.id: 11.0, second.id: 4.0})
            self.assertEqual({r.id: r.project_reserved_quantity for r in requirements},
                             {first.id: 6.0, second.id: 4.0})
            self.assertFalse(any(requirements.mapped('sab_native_quantity_issue')))
            self.assertFalse(any(requirements.mapped('shortage_quantity')))
            self.assertAlmostEqual(first.warehouse_available, 5.0)
            self.assertAlmostEqual(second.warehouse_available, 5.0)
            self.assertAlmostEqual(product.qty_available, baseline + 15.0)
            self.assertFalse(order.sab_receipt_recovery_needed)
            self.assertFalse(order.invoice_ids)
            self.assertEqual(origin.state, 'done')
            self.assertEqual(returned.state, 'done')

        free_origin = assignments.filtered(lambda row: row.purchase_requirement_id == first
                                           and row.quantity_free_stock >= 1.0).sorted('id')[:1]
        self.assertTrue(free_origin)
        return_and_replace(free_origin, first, {first.id: 10.0, second.id: 4.0},
                           {first.id: 6.0, second.id: 4.0}, 4.0, 'SYN-CROSS-FREE-REPLACE')
        project_origin = assignments.filtered(lambda row: row.purchase_requirement_id == second
                                              and row.quantity_project >= 1.0
                                              and not row.quantity_free_stock).sorted('id')[:1]
        self.assertTrue(project_origin)
        return_and_replace(project_origin, second, {first.id: 11.0, second.id: 3.0},
                           {first.id: 6.0, second.id: 3.0}, 5.0, 'SYN-CROSS-PROJECT-REPLACE')

        self.assertEqual({r.id: (r.project_id.id, r.source_cabinet_bom_id.id,
                               r.unit_purchase_price, r.quantity) for r in requirements}, original)
        for identity, baseline in self._shared_cost_basis.items():
            cabinet = self.env["sab.project.bom"].browse(identity)
            self.assertEqual((cabinet.sab_material_baseline, cabinet.sab_material_release_rows,
                              cabinet.sab_material_calculated_ek, cabinet.sab_material_release_ek), baseline)
        self.assertFalse(order.invoice_ids)
        self.assertFalse(order.sab_receipt_recovery_needed)
        logging.getLogger(__name__).info("SAB_CROSS_PROJECT_AGGREGATION_E2E: two-project-receipt-topup verified")
        self.assertEqual(len(lines), 1, "SAB_CROSS_PROJECT_AGGREGATION: expected 1, observed %s" % len(lines))
