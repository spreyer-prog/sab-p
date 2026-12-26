from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase

from . import test_standard_receipt_security as receipts


class TestSabWarehouseRecovery(TransactionCase):
    def test_warehouse_recovers_only_dispatched_missing_remainder(self):
        def user(login, group):
            return self.env["res.users"].with_context(no_reset_password=True).create({
                "name": login, "login": login + "@example.invalid",
                "group_ids": [Command.set([self.env.ref("base.group_user").id, self.env.ref(group).id])],
            })

        self.purchasing_user = user("recovery-buyer", "sab_project.group_sab_purchasing")
        self.approver_user = user("recovery-approval", "sab_project.group_sab_purchase_approver")
        warehouse = user("recovery-warehouse", "sab_project.group_sab_warehouse")
        self.vendor = self.env["res.partner"].create({"name": "Restlieferung", "supplier_rank": 1})
        self.product = self.env["product.product"].create({
            "name": "Restlieferung TEST", "type": "consu", "is_storable": True, "purchase_method": "receive",
        })
        receipt = receipts.TestSabStandardReceiptSecurity._create_receipt(self)
        order = receipt.move_ids.purchase_line_id.order_id
        line = order.order_line.with_user(warehouse)
        receipt.write({"sab_supplier_delivery_note_number": "TEST-REST-WE",
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        receipt.move_ids.quantity = 1.0
        receipt.with_user(warehouse).button_validate()
        backorder = order.picking_ids - receipt
        backorder.action_cancel()
        self.assertTrue(order.sab_receipt_recovery_needed)
        before = order.picking_ids
        order_count = self.env["purchase.order"].search_count([])

        def listed():
            action = self.env.ref("sab_project.action_sab_warehouse_recovery").with_user(warehouse).run()
            self.assertEqual(action["view_mode"], "list")
            return line in line.search(action["domain"])

        with self.assertRaises(AccessError):
            order.with_user(warehouse).check_access("write")
        with self.assertRaises(AccessError):
            line.with_user(self.purchasing_user).action_sab_warehouse_recover_receipt()
        with self.assertRaises(AccessError):
            line.with_user(self.purchasing_user).action_sab_warehouse_recovery_list()
        for state in ("failed", "sent"):
            order._sab_dispatch_write({"sab_order_dispatch_state": state, "sab_order_sent_at": False})
            self.assertFalse(listed())
            with self.assertRaises(ValidationError):
                line.action_sab_warehouse_recover_receipt()
        self.assertEqual(order.picking_ids, before)
        order._sab_dispatch_write({"sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now()})
        self.assertTrue(listed())
        action = line.action_sab_warehouse_recover_receipt()
        recovered = order.picking_ids - before
        self.assertEqual(action["res_model"], "stock.picking")
        self.assertEqual(action["res_id"], recovered.id)
        self.assertEqual(recovered.move_ids.product_uom_qty, 1.0)
        self.assertEqual(recovered.move_ids.quantity, 0.0)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(backorder.state, "cancel")
        self.assertEqual(line.product_qty, 2.0)
        self.assertEqual(line.qty_received, 1.0)
        self.assertFalse(listed())
        with self.assertRaises(ValidationError):
            line.action_sab_warehouse_recover_receipt()
        self.assertEqual(self.env["purchase.order"].search_count([]), order_count)
        self.assertEqual(order.picking_ids, before | recovered)
