"""Real receipt, return and commissioning regressions across purchase units.

These tests deliberately change an editable native RFQ to a pack/roll after
the SAB-P proposal was created.  Stock and the frozen material references
continue to use the original requirement unit.
"""
from copy import deepcopy
from unittest.mock import patch

from lxml import html as lxml_html

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged

from .test_standard_commissioning_bridge import TestSabStandardCommissioningBridge


@tagged("sab_stock_uom_bridge")
class TestSabStandardStockUomBridge(TestSabStandardCommissioningBridge):
    # Reuse the genuine purchasing/warehouse user fixture without duplicating
    # its separate, already registered commissioning and assignment tests.
    test_received_material_is_commissioned_through_odoo_stock = None
    test_receipt_creates_project_assignment_list_from_done_quantity = None

    def _pack_order(self, *, unit="pcs", quantity=6, unit_price=25, pack_size=6, discount=0, ordered_quantity=None, use_reference_unit=False, include_unpriced=False):
        reference = self.env.ref({
            "pcs": "uom.product_uom_unit", "m": "uom.product_uom_meter",
        }[unit])
        self.product.write({"price_mode": "fixed", "fixed_purchase_price": unit_price})
        self.supplier_product.write({"unit": unit, "purchase_price": unit_price})
        native_product = self.product.odoo_product_id
        native_product.product_tmpl_id.write({"uom_id": reference.id, "is_storable": True})
        extra = self.env["sab.product"]
        components = [Command.create({
            "product_id": self.product.id, "quantity": quantity, "unit": unit,
        })]
        if include_unpriced:
            extra = self.env["sab.product"].create({
                "name": "SYN fehlender Artikel ohne EK",
                "manufacturer_article_number": "SYN-PROGRESS-ZERO",
                "product_type": "material", "price_mode": "fixed",
                "fixed_purchase_price": 0.0,
            })
            extra_article = self.env["sab.supplier.product"].create({
                "supplier_id": self.supplier.id, "product_id": extra.id,
                "supplier_article_number": "SYN-PROGRESS-ZERO", "unit": unit,
                "purchase_price": 0.0, "packaging_quantity": 1.0,
                "minimum_order_quantity": 1.0, "preferred": True,
            })
            components.append(Command.create({
                "product_id": extra.id, "quantity": 1.0, "unit": unit,
            }))
        item = self.env["sab.calculation.item"].create({
            "name": "UoM regression material", "quotation_text": "UoM material",
            "product_line_ids": components,
        })
        self.env["sab.offer.calculation.line"].create([
            {"order_id": self.sale_order.id, "line_type": "cabinet",
             "description": "UV-UOM", "sequence": 10},
            {"order_id": self.sale_order.id, "calculation_item_id": item.id,
             "quantity": 1, "sequence": 20},
            {"order_id": self.sale_order.id, "line_type": "cabinet_end", "sequence": 30},
        ])
        self.sale_order.action_sab_release_offer()
        self.sale_order.write({"state": "sale"})
        self.sale_order.action_generate_sab_cabinet_boms()
        cabinet = self.sale_order.sab_bom_ids.filtered(lambda bom: bom.bom_scope == "cabinet")
        self.assertEqual(len(cabinet), 1)
        # A fixed-price quotation does not choose a purchasing source.  The
        # technician selects the already existing supplier before release.
        if extra:
            cabinet.line_ids.filtered(
                lambda row: (row.odoo_product_id or row.product_id.odoo_product_id) == native_product
            ).write({"supplier_product_id": self.supplier_product.id})
            cabinet.line_ids.filtered(
                lambda row: (row.odoo_product_id or row.product_id.odoo_product_id) == extra.odoo_product_id
            ).write({"supplier_product_id": extra_article.id, "unit_purchase_price": 0.0})
        else:
            cabinet.line_ids.write({"supplier_product_id": self.supplier_product.id})
        cabinet.action_release()
        wizard = self.env["sab.procurement.package.wizard"].create({
            "order_id": self.sale_order.id, "sab_cabinet_first": True,
            "cabinet_bom_ids": [Command.set(cabinet.ids)],
        })
        package = self.env["sab.project.bom"].browse(wizard.action_create_procurement_package()["res_id"])
        package.action_release_for_purchase()
        self.assertEqual(len(package.purchase_requirement_ids), 2 if include_unpriced else 1)
        requirement = package.purchase_requirement_ids
        if extra:
            requirement = requirement.filtered(lambda row: row.odoo_product_id == native_product)
        self.assertEqual(len(requirement), 1)
        self.assertEqual(requirement.unit, unit)
        self.assertEqual(requirement.quantity, quantity)
        self.assertTrue(cabinet.sab_material_baseline_known)
        self.assertTrue(cabinet.sab_material_release_rows_known)
        self.assertAlmostEqual(cabinet.sab_material_calculated_ek, quantity * unit_price)
        self.assertAlmostEqual(cabinet.sab_material_release_ek, quantity * unit_price)
        basis = deepcopy((cabinet.sab_material_baseline, cabinet.sab_material_release_rows,
                          cabinet.sab_material_calculated_ek, cabinet.sab_material_release_ek))
        requirement._sab_prepare_order_quantities(force=True)
        action = requirement.action_create_standard_purchase_orders()
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(len(order.order_line), 1)
        purchase_uom = reference if use_reference_unit else self.env["uom.uom"].create({
            "name": "UoM regression pack/roll", "relative_uom_id": reference.id,
            "relative_factor": pack_size,
        })
        # A buyer can choose a compatible native purchase unit on the RFQ.
        # A pack price must never become the ledger's price per single item.
        order.order_line.write({
            "product_uom_id": purchase_uom.id,
            "product_qty": (quantity if ordered_quantity is None else ordered_quantity) / pack_size,
            "price_unit": unit_price * pack_size / (1 - discount / 100),
            "discount": discount,
        })
        order.button_confirm()
        if order.state == "to approve":
            order.button_approve()
        self.assertEqual(order.state, "purchase")
        order._sab_dispatch_write({"sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now()})
        return cabinet, package, requirement, order, reference, basis

    def _incoming(self, order):
        picking = order.picking_ids.filtered(lambda row: row.picking_type_id.code == "incoming"
                                             and row.state not in ("done", "cancel"))
        self.assertEqual(len(picking), 1)
        return picking

    def _receive(self, picking, quantity, reference, *, backorder=False):
        picking.write({"sab_supplier_delivery_note_number": "UOM-%s" % picking.id,
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        self.assertEqual(len(picking.move_ids), 1)
        move = picking.move_ids
        move.quantity = reference._compute_quantity(quantity, move.product_uom, round=False)
        move.picked = True
        action = picking.button_validate()
        if backorder:
            if isinstance(action, dict):
                self.assertNotEqual(action.get("res_model"), "stock.backorder.confirmation")
            self.assertTrue(picking.backorder_ids.filtered(lambda row: row.state not in ("done", "cancel")))
        self.assertEqual(picking.state, "done")
        return move

    def _assert_basis(self, cabinet, basis):
        cabinet.invalidate_recordset()
        self.assertEqual((cabinet.sab_material_baseline, cabinet.sab_material_release_rows,
                          cabinet.sab_material_calculated_ek, cabinet.sab_material_release_ek), basis)

    def _events(self, requirement, event):
        return self.env["sab.stock.movement"].search([
            ("odoo_product_id", "=", requirement.odoo_product_id.id),
            ("odoo_bridge_event", "=", event),
        ])

    def _return(self, receipt, quantity, reference):
        wizard = Form(self.env["stock.return.picking"].with_context(
            active_ids=receipt.ids, active_id=receipt.id, active_model="stock.picking",
        )).save()
        self.assertEqual(len(wizard.product_return_moves), 1)
        source_move = receipt.move_ids
        wizard.product_return_moves.write({
            "quantity": reference._compute_quantity(quantity, source_move.product_uom, round=False),
            "to_refund": True,
        })
        result = wizard.action_create_returns()
        returned = self.env["stock.picking"].browse(result["res_id"])
        move = returned.move_ids
        move.quantity = reference._compute_quantity(quantity, move.product_uom, round=False)
        move.picked = True
        returned.button_validate()
        self.assertEqual(returned.state, "done")
        return returned

    def test_confirmed_receipt_entry_overdelivery_reserves_only_project_need(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True)
        picking = self._incoming(order)
        buyer_order = order.with_user(self.procurement_user)
        wizard = self.env['sab.receipt.entry'].with_user(self.procurement_user).browse(
            buyer_order.action_sab_receipt_entry()['res_id'])
        wizard.delivery_note = 'SYN-PROJECT-EXCESS'
        self.assertEqual(len(wizard.line_ids), 1)
        wizard.line_ids.write({'delivery_qty': 8, 'confirm_overdelivery': True})
        wizard.action_book()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(order.order_line.product_qty, 6)
        self.assertEqual(order.order_line.qty_received, 8)
        self.assertFalse(order.invoice_ids)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.shortage_quantity, 0)
        events = self._events(requirement, 'receipt')
        self.assertAlmostEqual(sum(events.mapped('quantity')), 8)
        self.assertAlmostEqual(sum(events.mapped('total_value')), 200)
        assignment = picking.sab_receipt_assignment_list_ids.line_ids
        self.assertAlmostEqual(sum(assignment.mapped('quantity_received')), 8)
        self.assertAlmostEqual(sum(assignment.mapped('quantity_project')), 6)
        self.assertAlmostEqual(sum(assignment.mapped('quantity_free_stock')), 2)
        self.assertEqual(order.order_line.product_uom_id, reference)
        self._assert_basis(cabinet, basis)

    def _assert_project_purchase_progress(self, requirement, *, ordered, received, available, price):
        project = requirement.project_id
        self.assertEqual(project.sab_material_requirement_count, 1)
        self.assertAlmostEqual(project.sab_material_required_quantity, requirement.quantity)
        self.assertAlmostEqual(project.sab_material_ordered_quantity, ordered)
        self.assertAlmostEqual(project.sab_material_received_quantity, received)
        self.assertAlmostEqual(project.sab_material_reserved_quantity, available)
        self.assertFalse(requirement.sab_native_quantity_issue)
        self.assertAlmostEqual(requirement.sab_native_ordered_requirement_qty, ordered + received)
        self.assertAlmostEqual(requirement.sab_native_received_requirement_qty, received)
        self.assertEqual(requirement.sab_native_purchase_uom_id, requirement.odoo_purchase_line_id.product_uom_id)
        self.assertAlmostEqual(project.sab_material_received_value, received * price)
        self.assertAlmostEqual(project.sab_material_available_value, available * price)
        self.assertAlmostEqual(project.sab_material_procured_value, requirement.quantity * price)

    def _check_pack_receipt_entry(self, *, unit, quantity, unit_price, pack_size, first_qty, rest_entry_qty=None):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            unit=unit, quantity=quantity, unit_price=unit_price, pack_size=pack_size)
        self.assertNotEqual(order.order_line.product_uom_id, reference)
        buyer_order = order.with_user(self.procurement_user)
        Wizard = self.env['sab.receipt.entry'].with_user(self.procurement_user)
        first = Wizard.browse(buyer_order.action_sab_receipt_entry()['res_id'])
        stale = Wizard.browse(buyer_order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(first.line_ids), 1)
        self.assertEqual(first.line_ids.uom_id, reference)
        self.assertAlmostEqual(first.line_ids.ordered_qty, quantity)
        self.assertAlmostEqual(first.line_ids.received_qty, 0)
        self.assertAlmostEqual(first.line_ids.delivery_qty, quantity)
        first.delivery_note = 'SYN-PACK-ENTRY-1'
        first.line_ids.delivery_qty = first_qty
        self.assertEqual(first.booking_kind, 'partial')
        with self.assertRaisesRegex(ValidationError, 'serverseitig'), self.env.cr.savepoint():
            first.line_ids.uom_id = order.order_line.product_uom_id
        self.assertEqual(first.line_ids.uom_id, reference)
        # Keep the independent booking-time UoM corruption regression, even
        # though ordinary ORM writes now reject this before booking.
        with patch('odoo.addons.sab_project.wizard.sab_receipt_entry.assert_line_edit'):
            first.line_ids.uom_id = order.order_line.product_uom_id
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_book_partial()
        self.assertNotEqual(first.picking_id.state, 'done')
        self.assertFalse(first.picking_id.sab_supplier_delivery_note_number)
        with patch('odoo.addons.sab_project.wizard.sab_receipt_entry.assert_line_edit'):
            first.line_ids.uom_id = reference
        self.assertEqual(first.line_ids.uom_id, reference)
        first.action_book_partial()
        self.assertEqual(first.picking_id.state, 'done')
        self.assertFalse(order.invoice_ids)
        self._assert_project_purchase_progress(requirement, ordered=quantity - first_qty,
            received=first_qty, available=first_qty, price=unit_price)
        stale.delivery_note = 'SYN-PACK-ENTRY-STALE'
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale.action_book()
        second = Wizard.browse(buyer_order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(second.line_ids.uom_id, reference)
        self.assertAlmostEqual(second.line_ids.ordered_qty, quantity)
        self.assertAlmostEqual(second.line_ids.received_qty, first_qty)
        self.assertAlmostEqual(second.line_ids.open_qty, quantity - first_qty)
        self.assertAlmostEqual(second.line_ids.delivery_qty, quantity - first_qty)
        self.assertEqual(second.line_ids.status, 'partial')
        if rest_entry_qty is not None:
            second.line_ids.delivery_qty = rest_entry_qty
            self.assertEqual(second.line_ids.overdelivery_qty, 0)
            self.assertFalse(second.line_ids.confirm_overdelivery)
        self.assertEqual(second.booking_kind, 'full')
        second.delivery_note = 'SYN-PACK-ENTRY-2'
        second.action_book_full()
        self.assertEqual(second.picking_id.state, 'done')
        self.assertAlmostEqual(order.order_line.product_qty, quantity / pack_size)
        self.assertFalse(order.invoice_ids)
        self._assert_project_purchase_progress(requirement, ordered=0,
            received=quantity, available=quantity, price=unit_price)
        self._assert_basis(cabinet, basis)

    def test_receipt_entry_six_pack_uses_exact_pieces(self):
        self._check_pack_receipt_entry(unit='pcs', quantity=6, unit_price=25,
                                      pack_size=6, first_qty=2)

    def test_receipt_entry_ten_meter_roll_uses_exact_meters(self):
        self._check_pack_receipt_entry(unit='m', quantity=20, unit_price=3.5,
                                      pack_size=10, first_qty=12.5)

    def test_receipt_entry_decimal_meter_remainder_uses_full_booking(self):
        self._check_pack_receipt_entry(unit='m', quantity=20, unit_price=3.5,
                                      pack_size=10, first_qty=19.7,
                                      rest_entry_qty=0.1 + 0.2)

    def test_project_overview_rejects_inconsistent_native_material_link(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order()
        self._assert_project_purchase_progress(requirement, ordered=6, received=0,
                                               available=0, price=25)
        project = requirement.project_id
        self.assertEqual(project.sab_native_purchase_issue_count, 0)
        line = order.order_line
        # Simulate a broken reciprocal link only in the rolled-back synthetic
        # test fixture. No operational repair or historical write is performed.
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE purchase_order_line SET sab_purchase_requirement_id = NULL WHERE id = %s",
            [line.id])
        line.invalidate_recordset(['sab_purchase_requirement_id'], flush=False)
        requirement.invalidate_recordset()
        project.invalidate_recordset()
        self.assertEqual(requirement.odoo_purchase_line_id, line)
        self.assertTrue(requirement.sab_native_quantity_issue)
        self.assertEqual(project.sab_native_purchase_issue_count, 1)
        self.assertAlmostEqual(project.sab_material_ordered_quantity, 0)
        self.assertAlmostEqual(project.sab_material_received_quantity, 0)
        self.assertAlmostEqual(project.sab_material_procured_percent, 0)
        self.assertAlmostEqual(project.sab_material_required_value, 150)
        self.assertAlmostEqual(project.sab_material_missing_percent, 100)
        self.assertEqual(order.state, "purchase")
        self.assertEqual(line.product_qty, 1)
        self._assert_basis(cabinet, basis)

    def test_receipt_status_requires_reciprocal_material_identity(self):
        cabinet, package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True, include_unpriced=True)
        missing = package.purchase_requirement_ids - requirement
        self.assertEqual(len(missing), 1)
        self.assertFalse(missing.odoo_purchase_line_id)
        line = order.order_line
        for quantity, total, expected in ((2, 2, 'partial_received'), (4, 6, 'received')):
            self._receive(self._incoming(order), quantity, reference, backorder=total < 6)
            requirement.invalidate_recordset()
            self.assertEqual(requirement.stock_status, expected)
            self.assertAlmostEqual(requirement.project_reserved_quantity, total)
            self.assertFalse(requirement.sab_native_quantity_issue)
            # Corrupt only the newly generated synthetic reverse link to simulate
            # an ambiguous historic allocation. Keep native receipts untouched.
            self.env.flush_all()
            self.env.cr.execute(
                'UPDATE sab_purchase_requirement SET odoo_purchase_line_id = %s WHERE id = %s',
                [line.id, missing.id])
            self.env.invalidate_all(flush=False)
            try:
                self.assertEqual(requirement.stock_status, 'ordered')
                self.assertTrue(requirement.sab_native_quantity_issue)
                self.assertEqual(requirement.sab_native_received_requirement_qty, 0)
                self.assertAlmostEqual(requirement.project_reserved_quantity, total)
                self.assertAlmostEqual(line.qty_received, total)
            finally:
                self.env.cr.execute(
                    'UPDATE sab_purchase_requirement SET odoo_purchase_line_id = NULL WHERE id = %s',
                    [missing.id])
                self.env.invalidate_all(flush=False)
            self.assertEqual(requirement.stock_status, expected)
            self.assertFalse(requirement.sab_native_quantity_issue)
            self.assertAlmostEqual(requirement.sab_native_received_requirement_qty, total)
            self.assertFalse(order.invoice_ids)
        self._assert_basis(cabinet, basis)

    def test_project_overview_rejects_stale_native_receipt_without_done_moves(self):
        cabinet, package, requirement, order, reference, basis = self._pack_order(
            quantity=6, pack_size=1, use_reference_unit=True)
        line = order.order_line
        project = requirement.project_id
        self._assert_project_purchase_progress(requirement, ordered=6, received=0,
                                               available=0, price=25)
        self.assertEqual(line.qty_received_method, "stock_moves")
        self.assertFalse(line.move_ids.filtered(lambda move: move.state == "done"))
        self.env.flush_all()
        # Deliberately corrupt only a freshly generated synthetic test row,
        # not any booked stock movement. No operational repair is attempted.
        self.env.cr.execute(
            "UPDATE purchase_order_line SET qty_received = %s WHERE id = %s",
            [2.0, line.id])
        self.env.invalidate_all(flush=False)
        try:
            self.assertEqual(line.qty_received, 2)
            # Direct SQL bypasses the ORM's dependency scheduling for the
            # stored overview. Recompute just that synthetic record explicitly.
            line._compute_sab_receipt_overview()
            self.assertEqual(line.qty_received, 2)
            self.assertTrue(line.sab_receipt_quantity_issue)
            self.assertTrue(requirement.sab_native_quantity_issue)
            self.assertEqual(requirement.stock_status, "ordered")
            self.assertEqual(project.sab_native_purchase_issue_count, 1)
            self.assertEqual(project.sab_material_received_quantity, 0)
            self.assertEqual(project.sab_material_ordered_quantity, 0)
            self.assertIn("Mengenprüfung erforderlich", package.sab_material_summary)
            self.assertIn("Mengenprüfung erforderlich", self.sale_order.sab_material_matrix_html)
            self.assertTrue(requirement.with_user(self.procurement_user).sab_native_quantity_issue)
            self.assertFalse(order.invoice_ids)
        finally:
            self.env.cr.execute(
                "UPDATE purchase_order_line SET qty_received = 0 WHERE id = %s",
                [line.id])
            self.env.invalidate_all(flush=False)
            line._compute_sab_receipt_overview()
        self.assertFalse(line.sab_receipt_quantity_issue)
        self._assert_project_purchase_progress(requirement, ordered=6, received=0,
                                               available=0, price=25)
        self.assertFalse(requirement.with_user(self.procurement_user).sab_native_quantity_issue)
        self.assertNotIn("Mengenprüfung erforderlich", package.sab_material_summary)
        self.assertNotIn("Mengenprüfung erforderlich", self.sale_order.sab_material_matrix_html)
        self._assert_basis(cabinet, basis)

    def test_large_pack_receipt_status_does_not_close_remaining_piece(self):
        # A native commercial quantity can round 249/250 to one pack.
        # The material state must still follow actual completed stock moves.
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            quantity=250, pack_size=250)
        line = order.order_line
        self.assertEqual(line.sab_receipt_ordered_stock_qty, 250)
        self.assertEqual(line.sab_receipt_open_stock_qty, 250)
        self.assertEqual(line.sab_receipt_line_status, "open")
        first = self._incoming(order)
        self._receive(first, 249, reference, backorder=True)
        requirement.invalidate_recordset()
        self.assertEqual(requirement.state, "ordered")
        self.assertEqual(requirement.stock_status, "partial_received")
        self.assertAlmostEqual(requirement.project_reserved_quantity, 249)
        self.assertAlmostEqual(requirement.shortage_quantity, 1)
        self.assertEqual(line.sab_receipt_received_stock_qty, 249)
        self.assertEqual(line.sab_receipt_open_stock_qty, 1)
        self.assertEqual(line.sab_receipt_line_status, "partial")
        self._assert_project_purchase_progress(requirement, ordered=1, received=249,
                                               available=249, price=25)
        self.assertTrue(order.sab_receipt_has_open_qty)
        self.assertFalse(order.sab_receipt_recovery_needed)
        self.assertEqual(line.with_user(self.procurement_user)._sab_check_receipt_overview_action(), order)
        action = line.with_user(self.procurement_user).action_sab_receipt_entry()
        entry = self.env['sab.receipt.entry'].with_user(self.procurement_user).browse(action['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(entry.line_ids.open_qty, 1)
        self.assertEqual(entry.line_ids.delivery_qty, 1)
        self._receive(self._incoming(order), 1, reference)
        requirement.invalidate_recordset()
        self.assertEqual(requirement.state, "received")
        self.assertEqual(requirement.stock_status, "received")
        self.assertAlmostEqual(requirement.project_reserved_quantity, 250)
        self.assertEqual(line.sab_receipt_received_stock_qty, 250)
        self.assertEqual(line.sab_receipt_open_stock_qty, 0)
        self.assertEqual(line.sab_receipt_line_status, "full")
        self.assertFalse(order.sab_receipt_has_open_qty)
        self._return(first, 1, reference)
        requirement.invalidate_recordset()
        self.assertEqual(requirement.state, "ordered")
        self.assertEqual(requirement.stock_status, "partial_received")
        self.assertAlmostEqual(requirement.project_reserved_quantity, 249)
        self.assertAlmostEqual(requirement.shortage_quantity, 1)
        self.assertEqual(line.sab_receipt_received_stock_qty, 249)
        self.assertEqual(line.sab_receipt_open_stock_qty, 1)
        self.assertEqual(line.sab_receipt_line_status, "partial")
        self.assertTrue(order.sab_receipt_has_open_qty)
        self.assertTrue(order.sab_receipt_recovery_needed)
        self.assertFalse(order.invoice_ids)
        # Native pack counts still show a full pack although one item was returned.
        old_moves = line.move_ids
        old_history = {move.id: (move.state, move.quantity, move.product_uom_qty)
                       for move in old_moves}
        old_receipts = self._events(requirement, "receipt").ids
        old_order_qty = line.product_qty
        old_commercial_received = line.qty_received
        buyer_order = order.with_user(self.procurement_user)
        recovery = buyer_order.action_sab_recover_receipt()
        reopened = self._incoming(order)
        self.assertEqual(recovery["res_id"], reopened.id)
        move = reopened.move_ids
        self.assertEqual(len(move), 1)
        self.assertEqual(move.product_uom, reference)
        self.assertEqual(move.product_uom_qty, 1)
        self.assertEqual(move.quantity, 0)
        self.assertFalse(move.picked)
        self.assertEqual(move.purchase_line_id, line)
        self.assertEqual(move.sab_purchase_requirement_id, requirement)
        self.assertEqual(line.product_qty, old_order_qty)
        self.assertEqual(line.qty_received, old_commercial_received)
        self.assertEqual(old_history, {m.id: (m.state, m.quantity, m.product_uom_qty)
                                       for m in old_moves})
        self.assertEqual(self._events(requirement, "receipt").ids, old_receipts)
        self.assertFalse(order.invoice_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            buyer_order.action_sab_recover_receipt()
        entry = self.env["sab.receipt.entry"].with_user(self.procurement_user).browse(
            buyer_order.action_sab_receipt_entry()["res_id"])
        self.assertEqual(entry.line_ids.open_qty, 1)
        self.assertEqual(entry.line_ids.delivery_qty, 1)
        entry.delivery_note = "SYN-EXACT-RECOVERY-RETURN"
        entry.action_book_full()
        self.assertEqual(line.sab_receipt_open_stock_qty, 0)
        self.assertEqual(line.sab_receipt_received_stock_qty, 250)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 250)
        self.assertEqual(old_history, {m.id: (m.state, m.quantity, m.product_uom_qty)
                                       for m in old_moves})
        self.assertFalse(order.invoice_ids)
        self._assert_basis(cabinet, basis)

    def test_two_small_pack_receipts_reconcile_native_per_move_rounding(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            quantity=250, pack_size=250)
        self._receive(self._incoming(order), 1, reference, backorder=True)
        self._receive(self._incoming(order), 1, reference, backorder=True)
        line = order.order_line
        self.assertEqual(line.sab_receipt_received_stock_qty, 2)
        self.assertEqual(line.sab_receipt_open_stock_qty, 248)
        self.assertEqual(line.sab_receipt_line_status, "partial")
        self.assertFalse(line.sab_receipt_quantity_issue)
        action = line.with_user(self.procurement_user).action_sab_receipt_entry()
        entry = self.env['sab.receipt.entry'].with_user(self.procurement_user).browse(action['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(entry.line_ids.open_qty, 248)
        self.assertEqual(entry.line_ids.delivery_qty, 248)
        # Synthetic missing backorder: use native cancellation, never rewrite
        # any completed stock move or the native order quantity.
        self._incoming(order).action_cancel()
        self.assertTrue(order.sab_receipt_recovery_needed)
        before = line.move_ids
        ordered = line.product_qty
        order.with_user(self.procurement_user).action_sab_recover_receipt()
        recovered = self._incoming(order).move_ids
        self.assertEqual(len(recovered), 1)
        self.assertNotIn(recovered, before)
        self.assertEqual(recovered.product_uom, reference)
        self.assertEqual(recovered.product_uom_qty, 248)
        self.assertEqual(recovered.quantity, 0)
        self.assertEqual(line.product_qty, ordered)
        self._receive(self._incoming(order), 248, reference)
        self.assertEqual(line.sab_receipt_line_status, "full")
        self.assertEqual(line.sab_receipt_received_stock_qty, 250)
        self.assertFalse(order.invoice_ids)
        self._assert_basis(cabinet, basis)

    def test_partial_pack_gap_recovery_keeps_open_receipt_and_project_allocation(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            quantity=250, pack_size=250)
        self._receive(self._incoming(order), 1, reference, backorder=True)
        self._receive(self._incoming(order), 1, reference, backorder=True)
        line = order.order_line
        rest = self._incoming(order)
        existing = rest.move_ids
        self.assertEqual(len(existing), 1)
        self.assertAlmostEqual(existing.product_uom._compute_quantity(
            existing.product_uom_qty, reference, round=False), 248)
        # Synthetic defect only in the open movement; keep completed history.
        existing.write({
            'product_uom_qty': reference._compute_quantity(100, existing.product_uom, round=False),
            'quantity': 0, 'picked': False,
        })
        self.env.flush_all()
        order.invalidate_recordset()
        line.invalidate_recordset()
        old_pickings = order.picking_ids
        old_ordered = line.product_qty
        old_moves = line.move_ids
        old_history = {move.id: (move.state, move.product_uom_qty, move.quantity,
                                move.picked, move.sab_purchase_requirement_id.id)
                       for move in old_moves}
        self.assertEqual(line.sab_receipt_open_stock_qty, 248)
        self.assertTrue(line.sab_receipt_line_recovery_needed)
        self.assertTrue(order.sab_receipt_recovery_needed)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 2)
        buyer = order.with_user(self.procurement_user)
        action = buyer.action_sab_recover_receipt()
        self.assertEqual(action['res_id'], rest.id)
        self.assertEqual(order.picking_ids, old_pickings)
        repaired = rest.move_ids - existing
        self.assertEqual(len(repaired), 1)
        self.assertEqual(repaired.product_uom, reference)
        self.assertEqual(repaired.product_uom_qty, 148)
        self.assertEqual(repaired.quantity, 0)
        self.assertEqual(repaired.sab_purchase_requirement_id, requirement)
        self.assertEqual(old_history, {
            move.id: (move.state, move.product_uom_qty, move.quantity,
                      move.picked, move.sab_purchase_requirement_id.id)
            for move in old_moves})
        self.assertEqual(line.product_qty, old_ordered)
        self.assertEqual(line.sab_receipt_received_stock_qty, 2)
        self.assertFalse(order.sab_receipt_recovery_needed)
        self.assertFalse(order.invoice_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            buyer.action_sab_recover_receipt()
        action = buyer.action_sab_receipt_entry()
        entry = self.env['sab.receipt.entry'].with_user(self.procurement_user).browse(action['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(entry.line_ids.delivery_qty, 248)
        entry.delivery_note = 'SYN-PARTIAL-PACK-GAP'
        entry.action_book_full()
        self.assertEqual(line.sab_receipt_received_stock_qty, 250)
        self.assertEqual(line.sab_receipt_open_stock_qty, 0)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 250)
        self.assertFalse(order.invoice_ids)
        self._assert_basis(cabinet, basis)

    def test_project_overview_pack_partial_and_return_in_requirement_units(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(discount=20)
        self._assert_project_purchase_progress(requirement, ordered=6, received=0, available=0, price=25)
        first = self._incoming(order)
        self._receive(first, 2, reference, backorder=True)
        self._assert_project_purchase_progress(requirement, ordered=4, received=2, available=2, price=25)
        self._receive(self._incoming(order), 4, reference)
        self._assert_project_purchase_progress(requirement, ordered=0, received=6, available=6, price=25)
        self._return(first, 2, reference)
        self.assertAlmostEqual(order.order_line.qty_received, 0.67)
        self._assert_project_purchase_progress(requirement, ordered=2, received=4, available=4, price=25)
        self._assert_basis(cabinet, basis)

    def test_project_overview_meter_roll_partial_and_return(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            unit="m", quantity=20, unit_price=3.5, pack_size=10)
        self._assert_project_purchase_progress(requirement, ordered=20, received=0, available=0, price=3.5)
        first = self._incoming(order)
        self._receive(first, 12.5, reference, backorder=True)
        self._assert_project_purchase_progress(requirement, ordered=7.5, received=12.5, available=12.5, price=3.5)
        self._receive(self._incoming(order), 7.5, reference)
        self._return(first, 2.5, reference)
        self._assert_project_purchase_progress(requirement, ordered=2.5, received=17.5, available=17.5, price=3.5)
        self._assert_basis(cabinet, basis)

    def test_pack_partial_receipts_preserve_requirement_units_and_value(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(discount=20)
        self.assertAlmostEqual(order.order_line.price_unit, 187.5)
        first = self._incoming(order)
        # Even a shared operation type set to Never must preserve SAB-P demand.
        # This change is restricted to the synthetic transaction test database.
        first.picking_type_id.create_backorder = "never"
        first_move = self._receive(first, 2, reference, backorder=True)
        self.assertEqual(first.picking_type_id.create_backorder, "never")
        self.assertFalse(order.invoice_ids)
        requirement.invalidate_recordset()
        receipt_rows = self._events(requirement, "receipt")
        self.assertEqual(len(receipt_rows), 1)
        self.assertEqual(receipt_rows.unit, "pcs")
        self.assertAlmostEqual(receipt_rows.quantity, 2)
        self.assertAlmostEqual(receipt_rows.unit_cost, 25)
        self.assertAlmostEqual(receipt_rows.total_value, 50)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 2)
        self.assertAlmostEqual(requirement.shortage_quantity, 4)
        self.assertAlmostEqual(first.sab_receipt_assignment_list_ids.line_ids.quantity_received, 2)
        self.assertAlmostEqual(first.sab_receipt_assignment_list_ids.line_ids.quantity_project, 2)
        self.assertEqual(first.sab_receipt_assignment_list_ids.line_ids.uom_id, reference)
        historical_rows = receipt_rows.read(["quantity", "unit", "unit_cost", "total_value"])

        remainder = self._incoming(order)
        self.assertEqual(remainder.backorder_id, first)
        # Simulate a confirmed legacy order with inconsistent currency in this
        # isolated test transaction, not through an operational history rewrite.
        company_currency = order.company_id.currency_id
        foreign_currency = self.env.ref("base.USD")
        if foreign_currency == company_currency:
            foreign_currency = self.env.ref("base.EUR")
        foreign_currency.active = True
        order.flush_recordset(["currency_id"])
        self.env.cr.execute("UPDATE purchase_order SET currency_id = %s WHERE id = %s",
                            [foreign_currency.id, order.id])
        order.invalidate_recordset(["currency_id"], flush=False)
        try:
            self.assertEqual(order.currency_id, foreign_currency)
            # Replay of a completed receipt must not revalue that receipt.
            first._sab_bridge_done_purchase_move(first_move)
            with self.assertRaisesRegex(ValidationError, "Firmenwährung"):
                self._receive(remainder, 4, reference)
            self.assertNotEqual(remainder.state, "done")
            requirement.invalidate_recordset()
            self.assertAlmostEqual(requirement.project_reserved_quantity, 2)
            self.assertEqual(self._events(requirement, "receipt").read(
                ["quantity", "unit", "unit_cost", "total_value"]), historical_rows)
            self.assertFalse(order.invoice_ids)
        finally:
            self.env.cr.execute("UPDATE purchase_order SET currency_id = %s WHERE id = %s",
                                [company_currency.id, order.id])
            order.invalidate_recordset(["currency_id"], flush=False)
        self._receive(remainder, 4, reference)
        requirement.invalidate_recordset()
        receipt_rows = self._events(requirement, "receipt")
        self.assertEqual(len(receipt_rows), 2)
        self.assertAlmostEqual(sum(receipt_rows.mapped("quantity")), 6)
        self.assertAlmostEqual(sum(receipt_rows.mapped("total_value")), 150)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.shortage_quantity, 0)
        self.assertEqual(self.env["sab.stock.movement"].browse(historical_rows[0]["id"]).read(
            ["quantity", "unit", "unit_cost", "total_value"]), historical_rows)
        # Reconciliation of an already posted move must not duplicate stock.
        before_ids = self.env["sab.stock.movement"].search([
            ("odoo_product_id", "=", requirement.odoo_product_id.id)]).ids
        first._sab_bridge_done_purchase_move(first_move)
        self.assertEqual(self.env["sab.stock.movement"].search([
            ("odoo_product_id", "=", requirement.odoo_product_id.id)]).ids, before_ids)
        self._assert_basis(cabinet, basis)

    def test_pack_commissioning_issues_six_items_not_six_packs(self):
        cabinet, package, requirement, order, reference, basis = self._pack_order()
        self._receive(self._incoming(order), 6, reference)
        package.write({"picking_user_id": self.env.user.id})
        result = package.action_complete_picking()
        picking = self.env["stock.picking"].browse(result["domain"][0][2])
        self.assertEqual(picking.state, "done")
        self.assertAlmostEqual(picking.move_ids.product_uom._compute_quantity(
            picking.move_ids.quantity, reference, round=False), 6)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.commissioned_quantity, 6)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 0)
        self.assertAlmostEqual(requirement.shortage_quantity, 0)
        self.assertEqual(package.picking_state, "done")
        for event in ("commission_release", "commission_issue"):
            rows = self._events(requirement, event)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows.unit, "pcs")
            self.assertAlmostEqual(rows.quantity, 6)
        self.assertAlmostEqual(self._events(requirement, "commission_issue").total_value, 150)
        warehouse = order.picking_type_id.warehouse_id
        self.assertAlmostEqual(requirement.odoo_product_id.with_context(
            location=warehouse.lot_stock_id.id).qty_available, 0)
        before_ids = self._events(requirement, "commission_issue").ids
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            package.action_complete_picking()
        self.assertEqual(self._events(requirement, "commission_issue").ids, before_ids)
        self._assert_basis(cabinet, basis)

    def test_pack_return_reopens_two_items_without_commissioning(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order()
        receipt = self._incoming(order)
        self._receive(receipt, 6, reference)
        returned = self._return(receipt, 2, reference)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 4)
        self.assertAlmostEqual(requirement.shortage_quantity, 2)
        self.assertAlmostEqual(requirement.commissioned_quantity, 0)
        self.assertEqual(requirement.stock_status, "partial_received")
        release = self._events(requirement, "return_release")
        issue = self._events(requirement, "return_issue")
        self.assertEqual(len(release), 1)
        self.assertEqual(len(issue), 1)
        self.assertAlmostEqual(release.quantity, 2)
        self.assertAlmostEqual(issue.quantity, 2)
        self.assertAlmostEqual(issue.total_value, 50)
        self.assertEqual(issue.unit, "pcs")
        self.assertFalse(issue.purchase_requirement_id)
        self.assertEqual(issue.odoo_stock_move_id, returned.move_ids)
        self.assertEqual(release.purchase_requirement_id, requirement)
        # Native purchasing keeps 0.01-pack precision: returning 2/6 pack
        # leaves 0.67 pack commercially.  Physical stock remains exactly 4
        # items; converting that rounded display back must not drive the ledger.
        self.assertAlmostEqual(order.order_line.qty_received, 0.67)
        self.assertAlmostEqual(requirement.odoo_product_id.with_context(
            location=order.picking_type_id.warehouse_id.lot_stock_id.id).qty_available, 4)
        returned._sab_bridge_done_purchase_move(returned.move_ids)
        self.assertEqual(self._events(requirement, "return_issue"), issue)
        self.assertEqual(self._events(requirement, "return_release"), release)
        self._assert_basis(cabinet, basis)

    def test_replacement_receipts_restore_project_assignment_after_supplier_return(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True)
        original = self._incoming(order)
        self._receive(original, 6, reference)
        original_rows = original.sab_receipt_assignment_list_ids.line_ids
        snapshot_fields = ["quantity_received", "quantity_project", "quantity_free_stock"]
        self.assertEqual(original_rows.quantity_project, 6)
        snapshot = original_rows.read(snapshot_fields)
        self._return(original, 2, reference)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 4)
        self.assertAlmostEqual(requirement.shortage_quantity, 2)
        order.invalidate_recordset()
        self.assertTrue(order.sab_receipt_recovery_needed)
        order.with_user(self.procurement_user).action_sab_recover_receipt()
        first = self._incoming(order)
        self.assertAlmostEqual(first.move_ids.product_uom_qty, 2)
        self._receive(first, 1, reference, backorder=True)
        first_rows = first.sab_receipt_assignment_list_ids.line_ids
        self.assertAlmostEqual(first_rows.quantity_project, 1)
        self.assertAlmostEqual(first_rows.quantity_free_stock, 0)
        second = self._incoming(order)
        self._receive(second, 1, reference)
        second_rows = second.sab_receipt_assignment_list_ids.line_ids
        self.assertAlmostEqual(second_rows.quantity_project, 1)
        self.assertAlmostEqual(second_rows.quantity_free_stock, 0)
        second._sab_create_receipt_assignment_list()
        self.assertEqual(second.sab_receipt_assignment_list_ids.line_ids, second_rows)
        self.assertEqual(original_rows.read(snapshot_fields), snapshot)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.shortage_quantity, 0)
        self.assertAlmostEqual(order.order_line.qty_received, 6)
        self.assertFalse(order.invoice_ids)
        self._assert_basis(cabinet, basis)

    def test_meter_roll_preserves_fractional_receipt_return_and_commission(self):
        cabinet, package, requirement, order, reference, basis = self._pack_order(
            unit="m", quantity=20, unit_price=3.5, pack_size=10)
        first = self._incoming(order)
        self._receive(first, 12.5, reference, backorder=True)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 12.5)
        self.assertAlmostEqual(requirement.shortage_quantity, 7.5)
        self.assertAlmostEqual(self._events(requirement, "receipt").total_value, 43.75)
        self._receive(self._incoming(order), 7.5, reference)
        self._return(first, 2.5, reference)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 17.5)
        self.assertAlmostEqual(requirement.shortage_quantity, 2.5)
        issue = self._events(requirement, "return_issue")
        self.assertEqual(issue.unit, "m")
        self.assertAlmostEqual(issue.quantity, 2.5)
        self.assertAlmostEqual(issue.total_value, 8.75)
        package.write({"picking_user_id": self.env.user.id})
        result = package.action_complete_picking()
        picking = self.env["stock.picking"].browse(result["domain"][0][2])
        self.assertEqual(picking.state, "done")
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.commissioned_quantity, 17.5)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 0)
        self.assertAlmostEqual(requirement.shortage_quantity, 2.5)
        self.assertEqual(package.picking_state, "partial")
        self.assertAlmostEqual(self._events(requirement, "commission_issue").total_value, 61.25)
        self._assert_basis(cabinet, basis)

    def test_incompatible_receipt_unit_does_not_post_native_or_ledger_stock(self):
        cabinet, _package, requirement, order, _reference, basis = self._pack_order()
        picking = self._incoming(order)
        picking.write({"sab_supplier_delivery_note_number": "UOM-INVALID",
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        picking.move_ids.write({"product_uom": self.env.ref("uom.product_uom_kgm").id,
                                "product_uom_qty": 6, "quantity": 6, "picked": True})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        self.assertFalse(self._events(requirement, "receipt"))
        self.assertAlmostEqual(requirement.odoo_product_id.with_context(
            location=order.picking_type_id.warehouse_id.lot_stock_id.id).qty_available, 0)
        self._assert_basis(cabinet, basis)

    def test_foreign_receipt_product_does_not_post_native_or_ledger_stock(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order()
        picking = self._incoming(order)
        foreign_product = self.env["product.product"].create({
            "name": "Different receipt article", "type": "consu",
            "is_storable": True, "uom_id": reference.id,
        })
        picking.write({"sab_supplier_delivery_note_number": "UOM-FOREIGN-PRODUCT",
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        picking.move_ids.write({"product_id": foreign_product.id,
                                "product_uom": reference.id,
                                "product_uom_qty": 6, "quantity": 6, "picked": True})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        self.assertFalse(self.env["sab.stock.movement"].search([
            ("odoo_stock_move_id", "in", picking.move_ids.ids),
        ]))
        location = order.picking_type_id.warehouse_id.lot_stock_id.id
        self.assertAlmostEqual(foreign_product.with_context(location=location).qty_available, 0)
        self.assertAlmostEqual(requirement.odoo_product_id.with_context(location=location).qty_available, 0)
        self._assert_basis(cabinet, basis)

    def _receive_split_assignment(self, picking, reference, quantities):
        picking.write({"sab_supplier_delivery_note_number": "UOM-SPLIT-%s" % picking.id,
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        first = picking.move_ids
        first.ensure_one()
        first.product_uom_qty = reference._compute_quantity(quantities[0], first.product_uom, round=False)
        second = self.env["stock.move"].create({
            "product_id": first.product_id.id,
            "product_uom": first.product_uom.id,
            "product_uom_qty": reference._compute_quantity(quantities[1], first.product_uom, round=False),
            "location_id": first.location_id.id,
            "location_dest_id": first.location_dest_id.id,
            "picking_id": picking.id,
            "company_id": first.company_id.id,
            "purchase_line_id": first.purchase_line_id.id,
            "sab_purchase_requirement_id": first.sab_purchase_requirement_id.id,
            "sab_project_id": first.sab_project_id.id,
            "sab_procurement_bom_id": first.sab_procurement_bom_id.id,
            "sab_source_cabinet_bom_id": first.sab_source_cabinet_bom_id.id,
        })
        second._action_confirm(merge=False)
        self.assertEqual(set(picking.move_ids.ids), {first.id, second.id})
        for move, quantity in zip((first, second), quantities):
            move.quantity = reference._compute_quantity(quantity, move.product_uom, round=False)
            move.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(set(picking.move_ids.filtered(lambda move: move.state == "done").ids), {first.id, second.id})
        lines = picking.sab_receipt_assignment_list_ids.line_ids
        self.assertEqual(len(lines), 2)
        self.assertEqual(set(lines.stock_move_id.ids), {first.id, second.id})
        self.assertEqual(set(lines.uom_id.ids), {reference.id})
        return lines.sorted(key=lambda line: line.stock_move_id.id)

    def test_new_direct_receipt_requires_recorded_project_allocation(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True)
        picking = self._incoming(order)
        location = order.picking_type_id.warehouse_id.lot_stock_id.id
        product = requirement.odoo_product_id.with_context(location=location)
        before = product.qty_available
        # Simulate both a missing receipt event and an event lacking the
        # recorded project split. No caller savepoint: the booking must be
        # atomic even if a caller catches the validation exception.
        for model, method in (
            (type(picking), "_sab_bridge_done_purchase_move"),
            (type(self.env["sab.stock.movement"]), "_sab_set_receipt_allocation"),
        ):
            with self.subTest(method=method):
                with patch.object(model, method, return_value=None), self.assertRaisesRegex(
                        ValidationError, "Neue Projektlieferung ohne nachgewiesene Lagerzuordnung"):
                    self._receive(picking, 6, reference)
                self.env.invalidate_all()
                self.assertNotEqual(picking.state, "done")
                self.assertFalse(self._events(requirement, "receipt"))
                self.assertFalse(picking.sab_receipt_assignment_list_ids)
                self.assertAlmostEqual(product.qty_available, before)
                self.assertAlmostEqual(order.order_line.qty_received, 0)
                self.assertAlmostEqual(requirement.project_reserved_quantity, 0)
                self._assert_basis(cabinet, basis)
        move = self._receive(picking, 6, reference)
        rows = picking.sab_receipt_assignment_list_ids.line_ids
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.stock_move_id, move)
        self.assertAlmostEqual(rows.quantity_project, 6)
        self.assertAlmostEqual(rows.quantity_free_stock, 0)
        self.assertEqual(len(self._events(requirement, "receipt")), 1)
        self._assert_basis(cabinet, basis)

    def test_receipt_assignment_caps_multiple_moves(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=2, ordered_quantity=8)
        picking = self._incoming(order)
        lines = self._receive_split_assignment(picking, reference, (4, 4))
        self.assertEqual(lines.mapped("quantity_received"), [4, 4])
        self.assertEqual(lines.mapped("quantity_project"), [4, 2])
        self.assertEqual(lines.mapped("quantity_free_stock"), [0, 2])
        self.assertEqual(lines.purchase_requirement_id, requirement)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.shortage_quantity, 0)
        before = lines.read(["quantity_received", "quantity_project", "quantity_free_stock"])
        picking._sab_create_receipt_assignment_list()
        self.assertEqual(picking.sab_receipt_assignment_list_ids.line_ids, lines)
        self.assertEqual(lines.read(["quantity_received", "quantity_project", "quantity_free_stock"]), before)
        self._assert_basis(cabinet, basis)

    def test_receipt_assignment_caps_multiple_moves_after_partial(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=2, ordered_quantity=8)
        first = self._incoming(order)
        self._receive(first, 2, reference, backorder=True)
        old = first.sab_receipt_assignment_list_ids.line_ids
        before = old.read(["quantity_received", "quantity_project", "quantity_free_stock"])
        self.assertEqual(old.quantity_project, 2)
        picking = self._incoming(order)
        lines = self._receive_split_assignment(picking, reference, (3, 3))
        self.assertEqual(lines.mapped("quantity_received"), [3, 3])
        self.assertEqual(lines.mapped("quantity_project"), [3, 1])
        self.assertEqual(lines.mapped("quantity_free_stock"), [0, 2])
        self.assertEqual(lines.purchase_requirement_id, requirement)
        self.assertEqual(old.read(["quantity_received", "quantity_project", "quantity_free_stock"]), before)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.shortage_quantity, 0)
        self._assert_basis(cabinet, basis)


    def _assert_receipt_with_existing_reservation(self, initial):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True)
        warehouse = order.picking_type_id.warehouse_id
        self.env["stock.quant"]._update_available_quantity(
            requirement.odoo_product_id, warehouse.lot_stock_id, initial,
        )
        self.env["sab.stock.movement"].create({
            "product_id": requirement.product_id.id,
            "odoo_product_id": requirement.odoo_product_id.id,
            "movement_type": "receipt", "quantity": initial,
            "unit": requirement.unit, "unit_cost": 25,
            "note": "Synthetic preexisting free stock",
        })
        requirement._reserve_available_stock()
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, initial)
        picking = self._incoming(order)
        move = self._receive(picking, 6, reference)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.warehouse_available, initial)
        rows = picking.sab_receipt_assignment_list_ids.line_ids
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows.quantity_received, 6)
        self.assertAlmostEqual(rows.quantity_project, 6 - initial)
        self.assertAlmostEqual(rows.quantity_free_stock, initial)
        event = self._events(requirement, "receipt").filtered(
            lambda event: event.odoo_stock_move_id == move)
        self.assertEqual(len(event), 1)
        self.assertTrue(event.sab_receipt_allocation_known)
        self.assertAlmostEqual(event.sab_receipt_project_quantity, 6 - initial)
        with self.assertRaises(ValidationError):
            event.write({"sab_receipt_project_quantity": 6})
        picking._sab_create_receipt_assignment_list()
        picking._sab_bridge_done_purchase_move(move)
        self.assertEqual(picking.sab_receipt_assignment_list_ids.line_ids, rows)
        self.assertAlmostEqual(rows.quantity_project, 6 - initial)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self._assert_basis(cabinet, basis)
        return cabinet, requirement, picking, reference, basis

    def test_receipt_assignment_with_partially_reserved_opening_stock(self):
        self._assert_receipt_with_existing_reservation(2)

    def test_receipt_assignment_with_fully_reserved_opening_stock(self):
        self._assert_receipt_with_existing_reservation(6)


    def test_return_free_share_preserves_project_reservation_and_cost(self):
        cabinet, requirement, receipt, reference, basis = (
            self._assert_receipt_with_existing_reservation(6)
        )
        returned = self._return(receipt, 2, reference)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.warehouse_available, 4)
        self.assertFalse(self._events(requirement, "return_release"))
        issue = self._events(requirement, "return_issue")
        self.assertEqual(len(issue), 1)
        self.assertAlmostEqual(issue.quantity, 2)
        self.assertFalse(issue.project_id)
        self.assertFalse(issue.purchase_requirement_id)
        returned._sab_bridge_done_purchase_move(returned.move_ids)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertEqual(self._events(requirement, "return_issue"), issue)
        self.assertFalse(self._events(requirement, "return_release"))
        self._assert_basis(cabinet, basis)

    def test_successive_mixed_receipt_returns_consume_free_share_once(self):
        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, ordered_quantity=8, use_reference_unit=True)
        receipt = self._incoming(order)
        self._receive(receipt, 8, reference)
        assignment = receipt.sab_receipt_assignment_list_ids.line_ids
        self.assertAlmostEqual(assignment.quantity_project, 6)
        self.assertAlmostEqual(assignment.quantity_free_stock, 2)
        first = self._return(receipt, 1, reference)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6)
        self.assertAlmostEqual(requirement.warehouse_available, 1)
        self.assertFalse(self._events(requirement, "return_release"))
        second = self._return(receipt, 2, reference)
        requirement.invalidate_recordset()
        order.order_line.invalidate_recordset()
        self.assertAlmostEqual(order.order_line.qty_received, 5)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 5)
        self.assertAlmostEqual(requirement.warehouse_available, 0)
        self.assertAlmostEqual(requirement.shortage_quantity, 1)
        release = self._events(requirement, "return_release")
        self.assertEqual(len(release), 1)
        self.assertEqual(release.odoo_stock_move_id, second.move_ids)
        self.assertAlmostEqual(release.quantity, 1)
        issues = self._events(requirement, "return_issue")
        self.assertEqual(len(issues), 2)
        self.assertAlmostEqual(sum(issues.mapped("quantity")), 3)
        self.assertFalse(issues.project_id)
        first._sab_bridge_done_purchase_move(first.move_ids)
        requirement.invalidate_recordset()
        self.assertEqual(self._events(requirement, "return_release"), release)
        self.assertEqual(self._events(requirement, "return_issue"), issues)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 5)
        self.assertAlmostEqual(assignment.quantity_project, 6)
        self.assertAlmostEqual(assignment.quantity_free_stock, 2)
        self._assert_basis(cabinet, basis)

    def test_native_posting_boundary_excludes_completed_receipts_and_returns(self):
        from ..models.sab_stock_booking_boundary import completed_move_ids, newly_completed_moves

        cabinet, _package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True)
        first = self._incoming(order)
        before_first = completed_move_ids(first.move_ids)
        self._receive(first, 2, reference, backorder=True)
        self.assertEqual(newly_completed_moves(first.move_ids, before_first), first.move_ids)
        remainder = self._incoming(order)
        receipts = first | remainder
        before_rest = completed_move_ids(receipts.move_ids)
        self._receive(remainder, 4, reference)
        self.assertEqual(newly_completed_moves(receipts.move_ids, before_rest), remainder.move_ids)
        before_return = completed_move_ids(receipts.move_ids)
        returned = self._return(first, 1, reference)
        self.assertEqual(newly_completed_moves((receipts | returned).move_ids, before_return), returned.move_ids)
        self.assertFalse(newly_completed_moves((receipts | returned).move_ids,
                                               completed_move_ids((receipts | returned).move_ids)))
        requirement.invalidate_recordset()
        order.order_line.invalidate_recordset()
        self.assertAlmostEqual(order.order_line.qty_received, 5)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 5)
        self.assertEqual(len(self._events(requirement, "receipt")), 2)
        self.assertEqual(len(self._events(requirement, "return_issue")), 1)
        self.assertEqual(len(self._events(requirement, "return_release")), 1)
        self.assertFalse(order.invoice_ids)
        self._assert_basis(cabinet, basis)

    def test_native_move_split_and_commission_replay(self):
        cabinet, package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True)
        first = self._incoming(order)
        original = first.move_ids
        assignment_fields = ("sab_purchase_requirement_id", "sab_project_id",
                             "sab_procurement_bom_id", "sab_source_cabinet_bom_id")
        expected = {name: original[name].id for name in assignment_fields}
        self.assertTrue(all(expected.values()))
        split_values = original._prepare_move_split_vals(4)
        self.assertEqual({name: split_values.get(name) for name in assignment_fields}, expected)
        self._receive(first, 2, reference, backorder=True)
        remainder = self._incoming(order)
        self.assertEqual({name: remainder.move_ids[name].id for name in assignment_fields}, expected)
        self._receive(remainder, 4, reference)
        self.assertFalse(order.invoice_ids)
        package.write({"picking_user_id": self.env.user.id})
        result = package.action_complete_picking()
        picking = self.env["stock.picking"].browse(result["domain"][0][2])
        self.assertEqual(picking.state, "done")
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 0)
        self.assertAlmostEqual(requirement.commissioned_quantity, 6)
        release = self._events(requirement, "commission_release")
        issue = self._events(requirement, "commission_issue")
        self.assertEqual(len(release), 1)
        self.assertEqual(len(issue), 1)
        for _attempt in range(2):
            picking._sab_bridge_done_commission_move(picking.move_ids)
        self.assertEqual(self._events(requirement, "commission_release"), release)
        self.assertEqual(self._events(requirement, "commission_issue"), issue)
        requirement.invalidate_recordset()
        self.assertAlmostEqual(requirement.commissioned_quantity, 6)
        self.assertAlmostEqual(requirement.project_reserved_quantity, 0)
        self._assert_basis(cabinet, basis)

    def _two_cabinet_receipt(self):
        reference = self.env.ref("uom.product_uom_unit")
        self.product.write({"price_mode": "fixed", "fixed_purchase_price": 25})
        self.supplier_product.write({"unit": "pcs", "purchase_price": 25})
        product = self.product.odoo_product_id
        product.product_tmpl_id.write({"uom_id": reference.id, "is_storable": True})
        item = self.env["sab.calculation.item"].create({
            "name": "Synthetic shared cabinet article", "quotation_text": "Synthetic article",
            "product_line_ids": [Command.create({
                "product_id": self.product.id, "quantity": 1, "unit": "pcs",
            })],
        })
        for sequence, label, quantity in ((10, "UV1", 2), (40, "UV3", 3)):
            self.env["sab.offer.calculation.line"].create([
                {"order_id": self.sale_order.id, "line_type": "cabinet",
                 "description": label, "sequence": sequence},
                {"order_id": self.sale_order.id, "calculation_item_id": item.id,
                 "quantity": quantity, "sequence": sequence + 10},
                {"order_id": self.sale_order.id, "line_type": "cabinet_end",
                 "sequence": sequence + 20},
            ])
        self.sale_order.action_sab_release_offer()
        self.sale_order.write({"state": "sale"})
        self.sale_order.action_generate_sab_cabinet_boms()
        cabinets = self.sale_order.sab_bom_ids.filtered(lambda bom: bom.bom_scope == "cabinet")
        self.assertEqual(len(cabinets), 2)
        cabinets.line_ids.write({"supplier_product_id": self.supplier_product.id})
        for cabinet in cabinets:
            cabinet.action_release()
        wizard = self.env["sab.procurement.package.wizard"].create({
            "order_id": self.sale_order.id, "sab_cabinet_first": True,
            "cabinet_bom_ids": [Command.set(cabinets.ids)],
        })
        package = self.env["sab.project.bom"].browse(wizard.action_create_procurement_package()["res_id"])
        package.action_release_for_purchase()
        requirements = package.purchase_requirement_ids
        self.assertEqual(len(requirements), 2)
        self.assertEqual(sorted(requirements.mapped("quantity")), [2, 3])
        self.assertEqual(set(requirements.mapped("source_cabinet_bom_id").ids), set(cabinets.ids))
        requirements._sab_prepare_order_quantities(force=True)
        action = requirements.action_create_standard_purchase_orders()
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(len(order), 1)
        order.button_confirm()
        if order.state == "to approve":
            order.button_approve()
        self.assertEqual(order.state, "purchase")
        order._sab_dispatch_write({"sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now()})
        receipt = self._incoming(order)
        receipt.write({"sab_supplier_delivery_note_number": "SYN-UV-RECEIPT",
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        for move in receipt.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        self.assertFalse(order.invoice_ids)
        requirements.invalidate_recordset()
        for requirement in requirements:
            self.assertAlmostEqual(requirement.project_reserved_quantity, requirement.quantity)
        return package, requirements, product, order, cabinets

    def _warehouse_picker(self):
        return self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Lager Test", "login": "test-lager-auswahl@example.invalid",
            "group_ids": [Command.set([self.env.ref("base.group_user").id,
                                       self.env.ref("sab_project.group_sab_warehouse").id])],
        })

    def test_direct_delivery_two_cabinets_without_stock_or_time(self):
        """Print two released cabinets, then confirm delivery without faking warehouse or time entries."""
        self.env.ref("stock.group_stock_manager").write({"user_ids": [Command.link(self.env.uid)]})
        _package, reqs, product, purchase, cabinets = self._two_cabinet_receipt()
        jobs = self.env["sab.production.order"]
        for cabinet in cabinets:
            job = jobs.browse(cabinet.action_create_production_order()["res_id"])
            job.step_ids[0].action_done()
            job.step_ids[1:].action_skip()
            job.action_mark_done()
            job.action_sab_release_for_dispatch()
            jobs |= job
        self.assertEqual(jobs.mapped("sab_dispatch_state"), ["released", "released"])
        self.assertTrue(all(jobs.mapped("sab_booking_needs_material")))
        self.assertTrue(all(jobs.mapped("sab_booking_needs_time")))
        stock = product.with_context(location=purchase.picking_type_id.warehouse_id.lot_stock_id.id)
        before = (stock.qty_available, stock.free_qty)
        self.assertEqual(before[0], 5)

        def check_untouched():
            self.env.invalidate_all()
            self.assertEqual((stock.qty_available, stock.free_qty), before)
            for req in reqs:
                self.assertEqual(req.project_reserved_quantity, req.quantity)
                self.assertFalse(req.commissioned_quantity or req.sab_commission_batch_id)
            self.assertFalse(self._events(reqs[0], "commission_issue"))
            self.assertFalse(self._events(reqs[0], "commission_release"))
            self.assertFalse(self.env["sab.time.entry"].search_count([("production_order_id", "in", jobs.ids)]))
            for job in jobs:
                self.assertFalse(job._sab_finished_output_move())
            self.assertFalse(self.sale_order.invoice_ids)

        check_untouched()
        company_item_before = self.env.company.sab_direct_dispatch_product_id
        overview = self.sale_order.action_sab_create_order_cabinet_delivery()
        overview_wizard = self.env[overview["res_model"]].browse(overview["res_id"])
        overview_ids = overview_wizard.line_ids.ids
        direct_selection = overview_wizard.action_sab_open_direct_quantities()
        self.assertEqual(direct_selection["views"][0][0],
                         self.env.ref("sab_project.view_sab_direct_delivery_quantities_form").id)
        direct_wizard = self.env[direct_selection["res_model"]].browse(direct_selection["res_id"])
        self.assertNotEqual(direct_wizard, overview_wizard)
        self.assertTrue(direct_wizard.order_fixed)
        self.assertEqual(direct_wizard.line_ids.production_id, jobs)
        self.assertEqual(direct_wizard.line_ids.mapped("quantity"), [0, 0])
        self.assertEqual(overview_wizard.line_ids.ids, overview_ids)
        self.assertFalse(direct_wizard.picking_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            direct_wizard.action_sab_create_direct_delivery_draft()
        check_untouched()
        selection = jobs.action_sab_dispatch_document()
        self.assertEqual(selection["res_model"], "sab.cabinet.delivery.wizard")
        self.assertEqual(selection["views"][0][0],
                         self.env.ref("sab_project.view_sab_direct_delivery_quantities_form").id)
        wizard = self.env[selection["res_model"]].browse(selection["res_id"])
        self.assertEqual(wizard.line_ids.production_id, jobs)
        self.assertEqual(wizard.line_ids.mapped("quantity"), [1, 1])
        self.assertFalse(wizard.picking_id)
        self.assertEqual(self.env.company.sab_direct_dispatch_product_id, company_item_before)
        self.assertFalse(self.env["stock.move"].search([
            ("sab_dispatch_production_id", "in", jobs.ids)]))
        check_untouched()
        direct_wizard.line_ids.write({"quantity": 1})
        action = direct_wizard.action_sab_create_direct_delivery_draft()
        self.assertEqual((action["res_model"], action["view_mode"]), ("stock.picking", "form"))
        self.env.invalidate_all()
        self.assertTrue(self.env.company.sab_direct_dispatch_product_id)
        picking = self.env["stock.picking"].browse(action["res_id"]).ensure_one()
        self.assertTrue(picking.sab_direct_dispatch)
        self.assertEqual(picking.sab_dispatch_order_id, self.sale_order)
        self.assertEqual(picking.move_ids.product_id, self.env.company.sab_direct_dispatch_product_id)
        self.assertFalse(picking.move_ids.product_id.is_storable)
        self.assertCountEqual(
            [(move.sab_dispatch_production_id.id, move.sab_dispatch_cabinet_label, move.product_uom_qty)
             for move in picking.move_ids],
            [(job.id, job.bom_id.cabinet_line_id.description, 1) for job in jobs])
        report_action = picking.with_context(discard_logo_check=True).action_sab_print_cabinet_delivery_draft()
        self.assertEqual(report_action["type"], "ir.actions.report")
        report = self.env.ref("sab_project.action_report_sab_cabinet_delivery_draft")
        html, _format = report._render_qweb_html(report_action["report_name"], picking.ids)
        doc = lxml_html.fromstring(html)
        self.assertIn("ENTWURF", doc.text_content())
        labels = doc.xpath('//table[thead/tr/th[contains(., "Verteiler")]]/tbody/tr/td[1]//text()')
        self.assertCountEqual([label.strip() for label in labels if label.strip()], ["UV1", "UV3"])
        self.assertEqual(picking.state, "draft")
        self.assertFalse(picking.sab_dispatch_booked_at or picking.date_done or picking.move_line_ids)
        check_untouched()

        self.assertEqual(jobs.action_sab_dispatch_document()["res_id"], picking.id)
        self.assertTrue(all(jobs.mapped("sab_booking_editable")))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.action_sab_reserve_cabinets()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.action_sab_book_cabinets()
        picking.action_sab_confirm_direct_delivery()
        self.assertEqual(picking.state, "done")
        self.assertTrue(picking.date_done)
        self.assertEqual(picking.sab_dispatch_booked_at, picking.date_done)
        self.assertEqual(picking.sab_dispatch_booked_by_id, self.env.user)
        self.assertFalse(picking.sab_cabinet_report_review_reason())
        delivered = picking.move_ids
        self.assertCountEqual([(move.sab_dispatch_production_id.id, move.state, move.quantity) for move in delivered],
                              [(job.id, "done", 1) for job in jobs])
        picking.action_sab_confirm_direct_delivery()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            jobs.action_sab_direct_delivery()
        self.assertEqual(self.env["stock.picking"].search([("sab_dispatch_order_id", "=", self.sale_order.id)]),
                         picking)
        self.assertEqual(self.env["stock.move"].search([("sab_dispatch_production_id", "in", jobs.ids)]),
                         delivered)
        self.assertFalse(self.env["stock.quant"].search_count([
            ("product_id", "in", delivered.product_id.ids), ("location_id.usage", "=", "internal"),
            "|", ("quantity", "!=", 0), ("reserved_quantity", "!=", 0)]))
        check_untouched()

        returned = self.env["stock.picking"].browse(picking.action_sab_prepare_cabinet_return()["res_id"])
        self.assertTrue(returned.sab_direct_dispatch)
        self.assertEqual(returned.move_ids.origin_returned_move_id, delivered)
        returned.action_sab_book_cabinets()
        self.assertEqual(returned.state, "done")
        self.assertFalse(self.env["stock.quant"].search_count([("product_id", "in", delivered.product_id.ids)]))
        check_untouched()

    def test_dispatch_bookings_finish_two_cabinets_independently(self):
        """One shared material, one released job. No cross-cabinet or implicit postings."""
        from odoo.exceptions import AccessError
        self.env.ref("stock.group_stock_manager").write({"user_ids": [Command.link(self.env.uid)]})
        package, reqs, _product, _order, cabinets = self._two_cabinet_receipt()
        Production = self.env["sab.production.order"]
        jobs = Production
        for cabinet in cabinets:
            job = Production.browse(cabinet.action_create_production_order()["res_id"])
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                job.action_sab_dispatch_time()
            job.step_ids[0].action_done()
            job.step_ids[1:].action_skip()
            job.action_mark_done()
            jobs |= job
        first, second = jobs
        first.action_sab_release_for_dispatch()
        self.assertEqual(jobs.mapped("sab_dispatch_state"), ["released", "ready"])
        approval = first.sab_dispatch_approved_at
        self.assertEqual(first.project_id.action_view_sab_dispatch_releases()["views"][0][0],
                         self.env.ref("sab_project.view_sab_dispatch_booking_list").id)
        first_req = reqs.filtered(lambda r: r.source_cabinet_bom_id == first.bom_id)
        other_req = reqs - first_req
        picker = self._warehouse_picker()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            first.with_user(picker).action_sab_dispatch_time()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            first.with_user(picker).action_sab_dispatch_prepare_batch()
        for job in jobs:
            self.assertTrue(job.sab_booking_needs_material, job.sab_booking_note)
            self.assertTrue(job.sab_booking_needs_time)
            self.assertFalse(job.sab_booking_can_store)
            self.assertEqual(job.action_sab_dispatch_material()["res_id"], job.id)
            self.assertTrue(job.sab_dispatch_can_prepare_batch, job.sab_dispatch_material_html)
        self.assertFalse(reqs.sab_commission_batch_id)
        Batch = self.env["sab.commission.batch"]
        mixed = Batch.browse(reqs.action_sab_prepare_commission_batch()["res_id"])
        self.assertIn(mixed.name, first.sab_dispatch_material_html)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_dispatch_prepare_batch()
        mixed.action_cancel()
        batch = Batch.browse(first.action_sab_dispatch_prepare_batch()["res_id"])
        self.assertEqual(first.action_sab_dispatch_prepare_batch()["res_id"], batch.id)
        self.assertEqual(batch.line_ids.requirement_id, first_req)
        self.assertFalse(other_req.sab_commission_batch_id)
        batch.action_print()
        batch.line_ids.write({"actual_qty": 1})
        batch.action_book()
        self.env.invalidate_all()
        self.assertTrue(first.sab_booking_needs_material)
        self.assertEqual(first_req.commissioned_quantity, 1)
        self.assertFalse(other_req.commissioned_quantity)
        rest = Batch.browse(first.action_sab_dispatch_prepare_batch()["res_id"])
        self.assertEqual(rest.line_ids.pending_qty, first_req.quantity - 1)
        rest.action_print()
        rest.action_book()
        self.env.invalidate_all()
        self.assertFalse(first.sab_booking_needs_material, first.sab_booking_note)
        self.assertTrue(first.sab_booking_needs_time)
        self.assertFalse(first.sab_booking_can_store)
        self.assertTrue(second.sab_booking_needs_material)
        self.assertEqual(other_req.project_reserved_quantity, other_req.quantity)

        def open_time(job):
            action = job.action_sab_dispatch_time()
            self.assertEqual(action["target"], "new")
            return self.env[action["res_model"]].browse(action["res_id"])

        Entry = self.env["sab.time.entry"]
        new = open_time(first)
        stale = open_time(first)
        self.assertFalse(new.hours or new.entry_ids)
        values = {"user_id": self.procurement_user.id, "work_date": fields.Date.today(), "hours": 1.25}
        for step in (second.step_ids[0], first.step_ids[1]):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                new.write(dict(values, step_id=step.id, confirmed=True))
                new.action_book()
        new.write(dict(values, step_id=first.step_ids[0].id))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            new.action_book()
        new.confirmed = True
        new.action_book()
        new.action_book()
        self.assertEqual(new.result_entry_id.production_order_id, first)
        self.assertEqual(new.result_entry_id.state, "confirmed")
        self.assertEqual(Entry.search([("production_order_id", "=", first.id)]), new.result_entry_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale.write(dict(values, step_id=first.step_ids[0].id, confirmed=True))
            stale.action_book()
        draft = Entry.create(dict(values, production_step_id=second.step_ids[0].id))
        self.env.invalidate_all()
        self.assertTrue(first.sab_booking_can_store, first.sab_booking_note)
        self.assertTrue(second.sab_booking_needs_time)
        self.assertIn("Entwurf", second.sab_booking_time)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wrong = open_time(first)
            wrong.write({"draft_id": draft.id, "confirmed": True})
            wrong.action_book()
        existing = open_time(second)
        existing.write({"draft_id": draft.id, "confirmed": True})
        existing.action_book()
        self.assertEqual(existing.result_entry_id, draft)
        self.assertEqual(Entry.search([("production_order_id", "=", second.id)]), draft)
        self.assertEqual(draft.state, "confirmed")
        self.assertFalse(second._sab_finished_output_move())
        self.assertEqual(first.sab_dispatch_approved_at, approval)
        self.assertEqual(jobs.mapped("sab_dispatch_state"), ["released", "ready"])
        self.assertFalse(package.purchase_requirement_ids.filtered(lambda r: r == other_req).commissioned_quantity)
        before_storage = open_time(first)
        category = self.env["product.category"].create({
            "name": "SYN Auslieferung", "property_cost_method": "average", "property_valuation": "periodic"})
        action = first.action_sab_open_finished_output()
        output = self.env[action["res_model"]].with_context(**action["context"])
        defaults = output.default_get(["production_id", "direct_value", "direct_known", "cost_status"])
        self.assertTrue(defaults["direct_known"], defaults["cost_status"])
        self.assertTrue(output._sab_has_output_category())
        eligible = self.env["product.category"].search(output._fields["category_id"].domain)
        self.assertIn(category, eligible)
        self.assertFalse(eligible.filtered(lambda c: c.property_cost_method == "standard"))
        output.create(dict(defaults, category_id=category.id, confirmed=True, costs_confirmed=True,
                           reason="SYN Keine Zusatzkosten")).action_book()
        self.env.invalidate_all()
        # Einlagerungsbeleg und Kundenlieferung sind getrennte Nachweise.
        self.assertEqual(first.sab_finished_output_status, "Eingelagert")
        self.assertEqual(first._sab_finished_output_move().state, "done")
        self.assertEqual(first.sab_booking_output, "Erstellen")
        self.assertGreater(first.sab_dispatch_approved_quantity, 0)
        self.assertIn("0/%s geliefert" % first.sab_dispatch_approved_quantity,
                      first.sab_booking_delivery_quantities)
        self.assertIn("0 vorbereitet", first.sab_booking_delivery_quantities)
        self.assertIn("%s auswählbar" % first.sab_dispatch_approved_quantity,
                      first.sab_booking_delivery_quantities)
        self.assertFalse(first.sab_booking_editable or first.sab_booking_can_store)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            before_storage.write(dict(values, step_id=first.step_ids[0].id, confirmed=True))
            before_storage.action_book()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_dispatch_prepare_batch()
        delivery = first.action_sab_prepare_cabinet_delivery()
        self.assertEqual(self.env[delivery["res_model"]].browse(delivery["res_id"]).line_ids.product_id,
                         first._sab_finished_output_move().product_id)
        self.assertFalse(second.sab_booking_can_store)
        self.assertFalse(other_req.commissioned_quantity)

    def test_commission_batch_prints_then_books_per_project(self):
        package, requirements, product, order, cabinets = self._two_cabinet_receipt()
        other_project = self.env["project.project"].create({
            "name": "SYN Sammelkommissionierung B", "partner_id": self.customer.id,
        })
        other_order = self.env["sale.order"].create({
            "partner_id": self.customer.id, "sab_project_id": other_project.id,
            "sab_calculation_source": "schematic",
        })
        with patch.object(self, "project", other_project), patch.object(self, "sale_order", other_order):
            other_cabinet, other_package, other, _purchase = self._prepare_received_package()

        picker = self._warehouse_picker()
        selected = (requirements | other).with_user(picker)
        stock = product.with_context(location=order.picking_type_id.warehouse_id.lot_stock_id.id)
        self.assertAlmostEqual(stock.qty_available, 11)
        self.assertEqual(selected & selected._sab_open_commission_lines(), selected)
        wizard = self.env["sab.commission.select"].with_user(picker).create({
            "project_ids": [Command.set(selected.project_id.ids)],
            "cabinet_ids": [Command.set(selected.source_cabinet_bom_id.ids)],
        })
        self.assertEqual((wizard.project_count, wizard.cabinet_count, wizard.line_count), (2, 3, 3))
        action = wizard.action_prepare_selection()
        batch = self.env["sab.commission.batch"].with_user(picker).browse(action["res_id"])
        self.assertEqual(batch.state, "draft")
        self.assertEqual(len(batch.line_ids), 3)
        self.assertEqual(batch.line_ids.requirement_id, selected)
        self.assertEqual(batch.line_ids.project_id, self.project | other_project)
        self.assertEqual(batch.line_ids.cabinet_id, cabinets | other_cabinet)
        self.assertFalse(selected & selected._sab_open_commission_lines())
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            batch.action_book()

        report_action = batch.action_print()
        self.assertEqual(batch.state, "printed")
        report = self.env.ref("sab_project.action_report_sab_commission_batch").with_user(picker)
        self.assertEqual(report_action["report_name"], report.report_name)
        html, _kind = report._render_qweb_html(report.report_name, batch.ids)
        for label in (b"UV1", b"UV3", b"UV-KOM-01"):
            self.assertIn(label, html)
        first_print = lxml_html.fromstring(html.decode())
        self.assertEqual(len(first_print.xpath("//td[contains(@class,'sab_actual')]")), 3)
        self.assertFalse(first_print.xpath("//td[contains(@class,'sab_actual')]/span"))
        self.assertAlmostEqual(stock.qty_available, 11)
        self.assertFalse(any(selected.mapped("commissioned_quantity")))

        partial = batch.line_ids.filtered(lambda line: line.requirement_id == other)
        self.assertEqual(partial.planned_qty, 6)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            batch.write({"line_ids": [Command.update(partial.id, {"actual_qty": 7})]})
        batch.write({"line_ids": [Command.update(partial.id, {"actual_qty": 4})]})
        batch.action_print()
        corrected = lxml_html.fromstring(report._render_qweb_html(report.report_name, batch.ids)[0].decode())
        changed = corrected.xpath("//td[contains(@class,'sab_corrected')]/..")
        self.assertEqual(len(changed), 1)
        self.assertIn("UV-KOM-01", changed[0].xpath("ancestor::table[1]")[0].text_content())
        self.assertEqual([float(cell.text_content().strip().replace(",", "."))
                          for cell in changed[0].xpath("./td")[3:]], [6, 6, 2, 4])
        self.assertFalse(any(selected.mapped("commissioned_quantity")))
        result = batch.action_book()
        self.assertEqual(batch.state, "done")
        pickings = self.env["stock.picking"].search(result["domain"])
        self.assertEqual(len(pickings), 2)
        self.assertEqual(pickings.sab_procurement_bom_id, package | other_package)
        for picking in pickings:
            self.assertEqual(picking.state, "done")
            self.assertEqual(picking.sab_picking_user_id, picker)
            self.assertEqual(picking.sab_project_ids, picking.sab_procurement_bom_id.project_id)
        self.assertEqual(len(pickings.move_ids), 3)
        for req in selected:
            move = pickings.move_ids.filtered(lambda row: row.sab_purchase_requirement_id == req)
            self.assertEqual(len(move), 1)
            self.assertEqual(move.sab_project_id, req.project_id)
            self.assertEqual(move.sab_source_cabinet_bom_id, req.source_cabinet_bom_id)
            expected = 4 if req == other else req.quantity
            self.assertAlmostEqual(move.quantity, expected)
            self.assertAlmostEqual(req.commissioned_quantity, expected)
        self.assertEqual(package.picking_state, "done")
        self.assertEqual(other_package.picking_state, "partial")
        self.assertEqual(selected & selected._sab_open_commission_lines(), other)
        self.assertEqual(other.sab_commission_ready_qty, 2)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            batch.action_book()
        self.assertAlmostEqual(stock.qty_available, 2)

    def test_commission_batch_added_demand_after_full_receipt(self):
        package, requirements, product, first_order, cabinets = self._two_cabinet_receipt()
        self.assertEqual(package.sab_material_available_percent, 100)
        action = package.action_open_extra_line_wizard()
        wizard = self.env[action["res_model"]].browse(action["res_id"])
        wizard.write({"package_usage": "project_internal", "cabinet_id": cabinets[0].id,
                      "article_id": self.supplier_product.id, "quantity": 1,
                      "price_unit": requirements[0].unit_purchase_price,
                      "reason": "SYN Zusatzbedarf nach vollständigem Wareneingang"})
        wizard.action_add()
        extra = wizard.result_requirement_id
        self.assertEqual((extra.shortage_quantity, extra.quantity_to_order), (1, 1))
        self.assertFalse(extra.odoo_purchase_line_id)
        self.assertEqual(sum(first_order.order_line.mapped("qty_received")), 5)
        for record in (package, self.project):
            self.assertAlmostEqual(record.sab_material_available_percent, 500 / 6, places=2)
        self.assertEqual(package._sab_worklist_uncovered()[1], extra)

        order_action = extra.action_create_standard_purchase_orders()
        order = self.env["purchase.order"].browse(order_action["domain"][0][2])
        self.assertNotEqual(first_order, order)
        order.button_confirm()
        if order.state == "to approve":
            order.button_approve()
        order._sab_dispatch_write({"sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now()})
        picker = self._warehouse_picker()
        action = extra.with_user(picker).action_sab_prepare_commission_batch()
        batch = self.env["sab.commission.batch"].with_user(picker).browse(action["res_id"])
        batch.action_print()
        self.assertEqual(batch.line_ids.planned_qty, 0)
        batch.line_ids.write({"actual_qty": 1})
        with self.assertRaisesRegex(ValidationError, "SAB-P-Lager"):
            batch.action_book()

        self._receive(self._incoming(order), 1, product.uom_id)
        self.assertEqual(extra.project_reserved_quantity, 1)
        batch.action_book()
        self.assertEqual((extra.project_reserved_quantity, extra.commissioned_quantity), (0, 1))
        self.assertEqual(batch.picking_ids.move_ids.sab_source_cabinet_bom_id, cabinets[0])
        self.assertEqual(sum(requirements.mapped("project_reserved_quantity")), 5)
        for record in (package, self.project):
            self.assertEqual(record.sab_material_available_percent, 100)

    def test_commission_batch_zero_plan_uses_free_stock(self):
        package, requirements, product, order, _cabinets = self._two_cabinet_receipt()
        first, second = requirements.sorted("quantity")
        first._release_project_reservation()
        picker = self._warehouse_picker()
        action = first.with_user(picker).action_sab_prepare_commission_batch()
        batch = self.env["sab.commission.batch"].with_user(picker).browse(action["res_id"])
        line = batch.line_ids
        self.assertEqual((line.pending_qty, line.planned_qty, line.actual_qty), (2, 0, 0))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            line.write({"actual_qty": 2})
        batch.action_print()
        for invalid in (3, 1.5, -1):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                line.write({"actual_qty": invalid})
        batch.write({"line_ids": [Command.update(line.id, {"actual_qty": 2})]})
        self.assertEqual((line.planned_qty, line.remaining_qty), (0, 0))
        self.assertFalse(batch.availability_warning)
        self.assertEqual(first.project_reserved_quantity, 0)
        # Another process reserved one unit since printing. Only one more is needed.
        journal = self.env["sab.stock.movement"]
        journal.create({
            **first._movement_product_values(), "unit": first.unit, "movement_type": "reserve",
            "quantity": 1, "project_id": first.project_id.id, "purchase_requirement_id": first.id,
            "source_cabinet_bom_id": first.source_cabinet_bom_id.id,
        })
        batch.action_book()
        requirements.invalidate_recordset()
        self.assertEqual((batch.state, package.picking_state), ("done", "partial"))
        self.assertEqual((first.commissioned_quantity, first.project_reserved_quantity), (2, 0))
        self.assertEqual((second.commissioned_quantity, second.project_reserved_quantity), (0, 3))
        stock = product.with_context(location=order.picking_type_id.warehouse_id.lot_stock_id.id)
        self.assertEqual(stock.qty_available, 3)
        self.assertEqual(line.planned_qty, 0)
        self.assertEqual(batch.picking_ids.move_ids.sab_purchase_requirement_id, first)

    def test_commission_batch_zero_plan_respects_other_reservations(self):
        _package, requirements, product, _order, _cabinets = self._two_cabinet_receipt()
        requirements._release_project_reservation()
        picker = self._warehouse_picker()
        action = requirements.with_user(picker).action_sab_prepare_commission_batch()
        batch = self.env["sab.commission.batch"].with_user(picker).browse(action["res_id"])
        batch.action_print()
        for line in batch.line_ids:
            self.assertEqual(line.planned_qty, 0)
            line.write({"actual_qty": line.pending_qty})
        self.assertFalse(batch.availability_warning)
        # Odoo has five units, but another project has claimed one in SAB-P.
        other = self.env["project.project"].create({"name": "SYN Fremdreservierung"})
        journal = self.env["sab.stock.movement"]
        journal.create({
            "odoo_product_id": product.id, "unit": "pcs", "movement_type": "reserve",
            "quantity": 1, "project_id": other.id,
        })
        domain = [("odoo_product_id", "=", product.id)]
        before = journal.search(domain)
        with self.assertRaisesRegex(ValidationError, "SAB-P-Lager.*fehlt 1"):
            batch.action_book()
        self.assertEqual(batch.state, "printed")
        self.assertFalse(batch.picking_ids)
        self.assertEqual(journal.search(domain), before)
        self.assertFalse(any(requirements.mapped("commissioned_quantity")))
        batch.line_ids.filtered(lambda line: line.pending_qty == 3).write({"actual_qty": 2})
        batch.action_book()
        requirements.invalidate_recordset()
        self.assertEqual(requirements.mapped("commissioned_quantity"), [2, 2])
        self.assertEqual(requirements[0]._product_stock_totals(), (1, 1, 0))

    def test_commission_batch_checks_free_stock_across_cabinets(self):
        package, requirements, product, order, _cabinets = self._two_cabinet_receipt()
        picker = self._warehouse_picker()
        action = requirements.with_user(picker).action_sab_prepare_commission_batch()
        batch = self.env["sab.commission.batch"].with_user(picker).browse(action["res_id"])
        batch.action_print()

        # Both rows (2 and 3) fit separately, but only four units are free together.
        source = order.picking_type_id.warehouse_id.lot_stock_id
        outgoing = self.env["stock.picking"].create({
            "picking_type_id": order.picking_type_id.warehouse_id.out_type_id.id,
            "location_id": source.id, "location_dest_id": self.env.ref("stock.stock_location_customers").id,
        })
        other = self.env["stock.move"].create({
            "product_id": product.id, "product_uom_qty": 1, "product_uom": product.uom_id.id,
            "location_id": source.id, "location_dest_id": outgoing.location_dest_id.id,
            "picking_id": outgoing.id,
            "company_id": order.company_id.id,
        })
        other._action_confirm(merge=False)
        other._action_assign()
        self.assertEqual(self.env["stock.quant"]._get_available_quantity(product, source), 4)
        batch.invalidate_recordset(["availability_warning"])
        warning = batch.availability_warning
        self.assertIn(product.display_name, warning)
        self.assertIn("frei", warning)
        self.assertIn("fehlt", warning)
        self.assertIn(outgoing.name, warning)
        self.assertEqual(batch.shortage_requirement_ids, requirements)
        report = self.env.ref("sab_project.action_report_sab_commission_batch").with_user(picker)
        def reprint():
            batch.action_print()
            return lxml_html.fromstring(report._render_qweb_html(report.report_name, batch.ids)[0].decode())
        sheet = reprint()
        self.assertIn(outgoing.name, sheet.text_content())
        self.assertEqual(len(sheet.xpath("//strong[.='Bestand prüfen']")), 2)
        with self.assertRaises(ValidationError) as error, self.env.cr.savepoint():
            batch.action_book()
        self.assertEqual(str(error.exception), warning)
        self.assertEqual(batch.state, "printed")
        self.assertFalse(any(requirements.mapped("commissioned_quantity")))

        partial = batch.line_ids.filtered(lambda line: line.planned_qty == 3)
        partial.write({"actual_qty": 0})
        sheet = reprint()
        self.assertEqual(float(sheet.xpath("string(//td[contains(@class,'sab_corrected')])").replace(",", ".")), 0)
        partial.write({"actual_qty": 2})
        self.assertFalse(batch.availability_warning)
        self.assertFalse(batch.shortage_requirement_ids)
        self.assertNotIn("Bestand prüfen", reprint().text_content())
        batch.action_book()
        self.assertEqual((batch.state, package.picking_state), ("done", "partial"))
        self.assertEqual(requirements.mapped("commissioned_quantity"), [2, 2])
        self.assertEqual((other.state, other.quantity), ("assigned", 1))

    def test_cancelled_commission_batch_releases_only_selected_lines(self):
        _package, requirements, _product, _order, _cabinets = self._two_cabinet_receipt()
        picker = self._warehouse_picker()
        first, second = requirements.sorted("id").with_user(picker)
        action = first.action_sab_prepare_commission_batch()
        batch = self.env["sab.commission.batch"].with_user(picker).browse(action["res_id"])
        self.assertEqual(batch.line_ids.requirement_id, first)
        self.assertEqual(requirements & first._sab_open_commission_lines(), second)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_prepare_commission_batch()
        selection = self.env["sab.commission.select"].with_user(picker).create({})
        rest = batch.browse(selection.action_prepare_all()["res_id"])
        self.assertEqual(requirements & rest.line_ids.requirement_id, second)
        rest.action_cancel()
        batch.action_cancel()
        self.assertEqual(batch.state, "cancel")
        self.assertEqual(requirements & first._sab_open_commission_lines(), requirements)
        self.assertFalse(any(requirements.mapped("commissioned_quantity")))

    def test_warehouse_selection_only_consumes_selected_cabinet_once(self):
        package, requirements, _product, _order, _cabinets = self._two_cabinet_receipt()
        warehouse = self._warehouse_picker()
        first, second = requirements.sorted("id").with_user(warehouse)
        first.action_sab_take_commissioning()
        self.assertEqual(package.picking_user_id, warehouse)
        self.assertEqual(first.sab_commission_ready_qty, first.quantity)
        action = first.action_sab_commission_selection()
        batch = self.env["sab.commission.batch"].with_user(warehouse).browse(action["res_id"])
        batch.action_print()
        result = batch.action_book()
        picking = self.env["stock.picking"].browse(result["domain"][0][2])
        self.assertEqual(picking.sab_source_cabinet_bom_ids, first.source_cabinet_bom_id)
        self.assertEqual(package.picking_state, "partial")
        self.assertEqual(first.sab_commission_pending_qty, 0)
        self.assertEqual(second.sab_commission_pending_qty, second.quantity)
        self.assertEqual(second.sab_commission_ready_qty, second.quantity)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_sab_commission_selection()
        self.assertEqual(second.commissioned_quantity, 0)
        action = second.action_sab_commission_selection()
        batch = batch.browse(action["res_id"])
        batch.action_print()
        batch.action_book()
        self.assertEqual(package.picking_state, "done")
        self.assertEqual(second.sab_commission_pending_qty, 0)

    def test_same_article_two_cabinet_commissioning_keeps_assignment(self):
        package, requirements, product, order, cabinets = self._two_cabinet_receipt()
        package.write({"picking_user_id": self.env.user.id})
        result = package.action_complete_picking()
        picking = self.env["stock.picking"].browse(result["domain"][0][2])
        self.assertEqual(picking.state, "done")
        self.assertEqual(len(picking.move_ids), 2)
        self.assertEqual(set(picking.move_ids.mapped("sab_purchase_requirement_id").ids), set(requirements.ids))
        self.assertEqual(set(picking.sab_source_cabinet_bom_ids.ids), set(cabinets.ids))
        requirements.invalidate_recordset()
        for requirement in requirements:
            move = picking.move_ids.filtered(lambda row: row.sab_purchase_requirement_id == requirement)
            self.assertEqual(len(move), 1)
            self.assertEqual(move.sab_source_cabinet_bom_id, requirement.source_cabinet_bom_id)
            self.assertAlmostEqual(move.quantity, requirement.quantity)
            self.assertAlmostEqual(requirement.commissioned_quantity, requirement.quantity)
            self.assertAlmostEqual(requirement.project_reserved_quantity, 0)
            for event in ("commission_release", "commission_issue"):
                rows = self._events(requirement, event).filtered(lambda row: row.purchase_requirement_id == requirement)
                self.assertEqual(len(rows), 1)
                self.assertAlmostEqual(rows.quantity, requirement.quantity)
        self.assertAlmostEqual(product.with_context(location=order.picking_type_id.warehouse_id.lot_stock_id.id).qty_available, 0)

    def test_project_overview_keeps_other_order_legacy_material(self):
        _cabinet, _package, modern, _order, _reference, _basis = self._pack_order()
        legacy_order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'sab_project_id': self.project.id,
            'sab_calculation_source': 'schematic',
        })
        legacy_bom = self.env['sab.project.bom'].create({
            'name': 'Synthetischer zweiter Auftrag / GESAMT',
            'order_id': legacy_order.id,
            'project_id': self.project.id,
            'bom_scope': 'total',
            'line_ids': [Command.create({
                'sequence': 10, 'product_id': self.product.id,
                'odoo_product_id': self.product.odoo_product_id.id,
                'quantity': 2.0, 'unit': 'pcs',
                'supplier_product_id': self.supplier_product.id,
                'unit_purchase_price': 25.0,
            })],
        })
        legacy_bom.action_release()
        legacy = self.env['sab.purchase.requirement'].create({
            'bom_line_id': legacy_bom.line_ids.id,
        })
        self.project.invalidate_recordset()
        self.assertNotIn(legacy, self.project._sab_current_procurement_requirements())
        legacy_bom.action_release_for_purchase()
        self.project.invalidate_recordset()
        expected = modern | legacy
        self.assertEqual(set(self.project._sab_current_procurement_requirements().ids), set(expected.ids))
        self.assertEqual(self.project.sab_material_requirement_count, 2)
        self.assertAlmostEqual(self.project.sab_material_required_quantity, 8.0)
        self.assertAlmostEqual(self.project.sab_material_required_value, 200.0)
        action = self.project.action_view_sab_material_requirements()
        self.assertEqual(action['res_model'], 'sab.purchase.requirement')
        self.assertEqual(set(self.env['sab.purchase.requirement'].search(action['domain']).ids), set(expected.ids))

    def test_missing_zero_ek_article_prevents_project_and_package_completion(self):
        cabinet, package, requirement, order, reference, basis = self._pack_order(
            pack_size=1, use_reference_unit=True, include_unpriced=True)
        missing = package.purchase_requirement_ids - requirement
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing.quantity, 1)
        self.assertEqual(missing.unit_purchase_price, 0.0)
        self.assertFalse(missing.odoo_purchase_line_id)
        self.assertAlmostEqual(package.sab_material_available_percent, 0.0)
        self._receive(self._incoming(order), 6, reference)
        self.project.invalidate_recordset()
        package.invalidate_recordset()
        self.assertAlmostEqual(requirement.project_reserved_quantity, 6.0)
        self.assertEqual(missing.project_reserved_quantity, 0.0)
        self.assertAlmostEqual(self.project.sab_material_required_value, 150.0)
        self.assertAlmostEqual(self.project.sab_material_available_value, 150.0)
        self.assertAlmostEqual(self.project.sab_material_available_percent, 50.0)
        self.assertAlmostEqual(self.project.sab_material_missing_percent, 50.0)
        self.assertAlmostEqual(self.project.sab_material_procured_percent, 50.0)
        self.assertNotEqual(self.project.sab_procurement_state, "complete")
        self.assertAlmostEqual(package.sab_material_available_percent, 50.0)
        self.assertAlmostEqual(package.sab_material_missing_percent, 50.0)
        self._assert_basis(cabinet, basis)
