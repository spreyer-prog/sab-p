from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import Form

from .test_standard_purchase_bridge import TestSabStandardPurchaseBridge


class TestSabStandardPurchaseSupplierReturn(TestSabStandardPurchaseBridge):
    # Reuse the proven integrated setup/helpers without executing the six
    # purchase-bridge scenarios a second time in this dedicated regression class.
    test_total_bom_release_is_enough_for_procurement_handover = None
    test_requirement_creates_real_odoo_purchase_order = None
    test_supplier_confirmation_deviation_requires_approval = None
    test_standard_purchase_partial_receipt_creates_backorder = None
    test_three_way_mismatch_requires_current_explicit_approval = None
    test_standard_purchase_receipt_and_vendor_bill_flow = None

    def test_standard_purchase_supplier_return_reopens_requirement(self):
        _cabinet, _total, _package, requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        receipt = self._receive_full_purchase_order(
            purchase_order,
            "LS-RETURN-0001",
        )

        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertEqual(requirement.state, "received")
        self.assertEqual(requirement.stock_status, "received")
        self.assertEqual(requirement.project_reserved_quantity, 6.0)
        self.assertEqual(requirement.shortage_quantity, 0.0)

        return_form = Form(
            self.env["stock.return.picking"].with_context(
                active_ids=receipt.ids,
                active_id=receipt.id,
                active_model="stock.picking",
            )
        )
        return_wizard = return_form.save()
        self.assertEqual(len(return_wizard.product_return_moves), 1)
        return_wizard.product_return_moves.write(
            {
                "quantity": 2.0,
                "to_refund": True,
            }
        )
        # Synthetic fault injection: the originating completed receipt no
        # longer has its original requirement. The wizard must not infer it
        # from the current purchase line, and the savepoint restores the test.
        original_move = receipt.move_ids
        before_pickings = purchase_order.picking_ids
        before_events = self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', original_move.id)])
        with self.assertRaisesRegex(ValidationError, 'Retourenzuordnung'), self.env.cr.savepoint():
            original_move.write({'sab_purchase_requirement_id': False})
            return_wizard.action_create_returns()
        self.assertEqual(original_move.sab_purchase_requirement_id, requirement)
        self.assertEqual(purchase_order.picking_ids, before_pickings)
        self.assertEqual(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', original_move.id)]), before_events)

        action = return_wizard.action_create_returns()
        return_picking = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(len(return_picking.move_ids), 1)

        # An unfinished native return must never be treated as an open
        # replacement receipt, or trigger a second purchase.
        before_return = purchase_order.picking_ids
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            purchase_order.action_sab_recover_receipt()
        self.assertEqual(purchase_order.picking_ids, before_return)

        return_move = return_picking.move_ids
        self.assertEqual(return_move.sab_purchase_requirement_id, requirement)
        self.assertEqual(return_move.sab_project_id, requirement.project_id)
        self.assertEqual(return_move.sab_procurement_bom_id, requirement.bom_id)
        self.assertEqual(
            return_move.sab_source_cabinet_bom_id,
            requirement.source_cabinet_bom_id,
        )

        return_picking.move_line_ids.write({"quantity": 2.0})
        return_picking.move_ids.picked = True
        # A direct booking entry must independently enforce the original
        # allocation, even after the wizard has correctly prepared the return.
        with self.assertRaisesRegex(ValidationError, 'Retourenzuordnung'), self.env.cr.savepoint():
            return_move.write({'sab_project_id': False})
            return_picking.button_validate()
        self.assertNotEqual(return_picking.state, 'done')
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertFalse(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', return_move.id)]))
        self.assertEqual(return_move.sab_project_id, requirement.project_id)
        return_picking.button_validate()

        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(return_picking.state, "done")
        self.assertEqual(purchase_order.order_line.qty_received, 4.0)
        self.assertEqual(requirement.odoo_quantity_received, 4.0)
        self.assertEqual(requirement.state, "ordered")
        self.assertEqual(requirement.stock_status, "partial_received")
        self.assertEqual(requirement.project_reserved_quantity, 4.0)
        self.assertEqual(requirement.shortage_quantity, 2.0)

        return_release = requirement.stock_movement_ids.filtered(
            lambda movement: movement.odoo_bridge_event == "return_release"
            and movement.odoo_stock_move_id == return_move
        )
        self.assertEqual(len(return_release), 1)
        self.assertEqual(return_release.quantity, 2.0)

        # Explicit recovery after the completed, quantity-effective return.
        # It restores a native incoming movement, not a new order or a booking.
        self.assertTrue(purchase_order.sab_receipt_recovery_needed)
        before = purchase_order.picking_ids
        old_received = purchase_order.order_line.qty_received
        old_ordered = purchase_order.order_line.product_qty
        old_price = purchase_order.order_line.price_unit
        invoices = purchase_order.invoice_ids
        action = purchase_order.action_sab_recover_receipt()
        replacement = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(purchase_order.picking_ids - before, replacement)
        self.assertEqual(replacement.picking_type_id.code, "incoming")
        self.assertEqual(replacement.move_ids.product_uom_qty, 2.0)
        self.assertEqual(replacement.move_ids.quantity, 0.0)
        self.assertEqual(replacement.move_ids.sab_purchase_requirement_id, requirement)
        self.assertEqual(purchase_order.order_line.qty_received, old_received)
        self.assertEqual(purchase_order.order_line.product_qty, old_ordered)
        self.assertEqual(purchase_order.order_line.price_unit, old_price)
        self.assertEqual(purchase_order.invoice_ids, invoices)
        self.assertEqual(requirement.project_reserved_quantity, 4.0)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(receipt.move_ids.quantity, 6.0)
        self.assertEqual(return_picking.state, "done")
        self.assertEqual(return_move.quantity, 2.0)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            purchase_order.action_sab_recover_receipt()
        self.assertEqual(purchase_order.picking_ids - before, replacement)

        replacement.write({
            "sab_supplier_delivery_note_number": "LS-RETURN-REPLACEMENT",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        replacement.move_ids.quantity = 2.0
        replacement.button_validate()
        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(replacement.state, "done")
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertEqual(requirement.project_reserved_quantity, 6.0)
        self.assertEqual(requirement.shortage_quantity, 0.0)
        self.assertFalse(purchase_order.sab_receipt_recovery_needed)
        self.assertEqual(purchase_order.invoice_ids, invoices)
        self.assertEqual(return_release.quantity, 2.0)
