from lxml import etree

from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestSabWarehouseProducts(TransactionCase):
    def test_internal_stores_have_no_direct_user_permissions(self):
        # Odoo access grants are additive. Another positive ACL would also
        # expose the internal store even when our own row grants nothing.
        for model in (
            "sab.stock.ledger.gate", "sab.purchase.dispatch.binding", "sab.minimum.stock.scope.binding",
            "sab.minimum.stock.scope.revision", "sab.minimum.stock.transaction.gate",
            "sab.purchase.ntg.billing.gate", "sab.purchase.material.allocation",
        ):
            with self.subTest(model=model):
                permissions = self.env["ir.model.access"].search([("model_id.model", "=", model)])
                self.assertTrue(permissions)
                self.assertFalse(any(acl.perm_read or acl.perm_write or acl.perm_create or acl.perm_unlink
                                     for acl in permissions))

    def test_warehouse_opens_shared_product_and_edits_only_purchase_prices(self):
        warehouse = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "SYN Lager Preise", "login": "warehouse-prices@example.invalid",
            "group_ids": [Command.set([self.env.ref("base.group_user").id,
                                       self.env.ref("sab_project.group_sab_warehouse").id])],
        })
        action = self.env.ref("sab_project.action_sab_warehouse_products")
        list_view = self.env.ref("sab_project.view_sab_warehouse_products")
        form_view = self.env.ref("sab_project.view_sab_odoo_product_form")
        self.assertEqual(action.views, [(list_view.id, "list"), (form_view.id, "form")])
        product = self.env["product.template"].create({
            "name": "SYN Lagerartikel", "type": "consu", "is_storable": True,
            "sab_price_mode": "fixed", "sab_fixed_purchase_price": 5,
            "sab_space_units": 4, "sab_minimum_stock_quantity": 3,
        })
        stock = product.with_user(warehouse).with_context(sab_warehouse_product=True)
        grid = etree.fromstring(stock.get_view(view_id=list_view.id, view_type="list")["arch"].encode())
        form = etree.fromstring(stock.get_view(view_id=form_view.id, view_type="form")["arch"].encode())
        for field in ("sab_space_units", "sab_mechanical_time_minutes", "sab_wiring_time_minutes",
                      "sab_testing_time_minutes", "sab_calculated_purchase_price"):
            self.assertFalse(grid.xpath("//field[@name=$name]", name=field))
            self.assertTrue(form.xpath("//field[@name=$name]", name=field))
        for button in ("action_sab_warehouse_count", "action_sab_warehouse_movements", "action_sab_warehouse_price"):
            self.assertTrue(form.xpath("//button[@name=$name]", name=button))

        def editor(record):
            dialog = record.with_user(warehouse).action_sab_warehouse_price()
            return self.env[dialog["res_model"]].with_user(warehouse).browse(dialog["res_id"])

        fixed = editor(product)
        stale_fixed = editor(product)
        with self.assertRaises(AccessError):
            fixed.write({"template_id": product.id})
        with self.assertRaises(AccessError):
            fixed.write({"original_terms": []})
        with Form(fixed, view="sab_project.view_sab_warehouse_price") as prices:
            prices.fixed_price = 7.1234
        fixed.action_apply()
        with self.assertRaisesRegex(ValidationError, "seit dem Öffnen"):
            stale_fixed.action_apply()
        self.assertAlmostEqual(product.sab_fixed_purchase_price, 7.1234, places=4)
        self.assertEqual(product.sab_space_units, 4)
        self.assertEqual(product.sab_minimum_stock_quantity, 3)
        self.assertFalse(product.sab_stock_movement_ids)

        product.sab_price_mode = "supplier"
        article = self.env["sab.supplier.product"].create({
            "supplier_id": self.env["sab.supplier"].create({"name": "SYN Lagerlieferant"}).id,
            "odoo_product_id": product.product_variant_id.id, "supplier_article_number": "SYN-WH-01",
            "purchase_price": 8, "preferred": True,
        })
        with self.assertRaises(ValidationError):
            fixed.action_apply()
        supplier = editor(article)
        stale_supplier = editor(article)
        supplier.write({"list_price": 15, "purchase_price": 12, "discount_percent": 110})
        with self.assertRaises(ValidationError):
            supplier.action_apply()
        self.assertEqual(article.purchase_price, 8)
        with Form(supplier, view="sab_project.view_sab_warehouse_price") as prices:
            prices.discount_percent = 10
            self.assertAlmostEqual(prices.net_price, 10.8, places=4)
        self.assertEqual(article.purchase_price, 8)
        supplier.action_apply()
        stale_supplier.purchase_price = 9
        with self.assertRaisesRegex(ValidationError, "seit dem Öffnen"):
            stale_supplier.action_apply()
        self.assertEqual(article.list_price, 15)
        self.assertAlmostEqual(article.net_purchase_price, 10.8, places=4)
        self.assertEqual(article.odoo_supplierinfo_id.price, 12)
        self.assertEqual(article.odoo_supplierinfo_id.discount, 10)
        self.assertTrue(article.preferred)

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
