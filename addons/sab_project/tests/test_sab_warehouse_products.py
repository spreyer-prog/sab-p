from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase


class TestSabWarehouseProducts(TransactionCase):
    def test_inventory_sets_actual_balance_and_keeps_project_reservations(self):
        def user(login, group):
            return self.env["res.users"].with_context(no_reset_password=True).create({
                "name": login, "login": login + "@example.invalid",
                "group_ids": [Command.set([self.env.ref("base.group_user").id, self.env.ref(group).id])],
            })

        warehouse = user("warehouse-count", "sab_project.group_sab_warehouse")
        buyer = user("purchasing-count", "sab_project.group_sab_purchasing")
        template = self.env["product.template"].create({
            "name": "Lagerzählung TEST", "type": "consu", "is_storable": True, "standard_price": 7.0,
        })
        product = template.product_variant_id
        with self.assertRaises(AccessError):
            template.with_user(buyer).action_sab_warehouse_count()

        def wizard():
            action = template.with_user(warehouse).action_sab_warehouse_count()
            return self.env[action["res_model"]].with_user(warehouse).browse(action["res_id"])

        first = wizard()
        first.counted = 5
        first.action_apply()
        with self.assertRaises(ValidationError):
            first.action_apply()
        movement_action = template.with_user(warehouse).action_sab_warehouse_movements()
        ledger = self.env["sab.stock.movement"].search(movement_action["domain"])
        self.assertEqual(len(ledger), 1)
        self.assertEqual(ledger.odoo_stock_move_id.state, "done")
        self.assertTrue(ledger.odoo_stock_move_id.is_inventory)
        self.assertEqual(ledger.user_id, warehouse)
        self.assertEqual(template.sab_stock_on_hand, 5)
        self.assertEqual(product.qty_available, 5)
        self.env["sab.stock.movement"].create({
            "odoo_product_id": product.id, "movement_type": "reserve", "quantity": 3, "unit": "pcs",
        })
        second = wizard()
        self.assertEqual(second.expected, 5)
        second.counted = 2
        with self.assertRaises(ValidationError):
            second.action_apply()
        self.assertEqual(product.qty_available, 5)
        second.counted = 4
        second.action_apply()
        self.assertEqual(product.qty_available, 4)
        self.assertEqual(template.sab_stock_on_hand, 4)
        self.assertEqual(template.sab_stock_reserved, 3)
        self.assertEqual(template.sab_stock_available, 1)
        wizard().action_apply()
        self.assertEqual(self.env["sab.stock.movement"].search_count(movement_action["domain"]), 3)
