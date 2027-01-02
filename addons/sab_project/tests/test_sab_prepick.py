"""Synthetic inventory, no supplier communication."""
from odoo.fields import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase

from . import test_sab_purchase_cost_review as fixtures


class TestSabPrepick(TransactionCase):
    _package = fixtures.TestSabPurchaseCostReview._package

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Kostenprüfung Kunde'})
        cls.project = cls.env['project.project'].create({
            'name': 'Kostenprüfung Projekt', 'partner_id': cls.customer.id,
        })
        def material(name, price):
            product = cls.env['sab.product'].create({
                'name': name, 'price_mode': 'fixed', 'fixed_purchase_price': price})
            supplier = cls.env['sab.supplier'].create({'name': 'Lieferant ' + name})
            article = cls.env['sab.supplier.product'].create({
                'supplier_id': supplier.id, 'product_id': product.id,
                'supplier_article_number': 'REV-' + name, 'purchase_price': price})
            return product, article

        cls.product, cls.current_supplier = material('A', 10)
        cls.other_product, cls.other_supplier = material('B', 17)
        cls.item = cls.env['sab.calculation.item'].create({
            'name': 'Kostenprüfung', 'quotation_text': 'Kostenprüfung',
            'product_line_ids': [Command.create({
                'product_id': cls.product.id, 'quantity': 2, 'unit': 'pcs',
            })],
        })

    def _demand(self, physical, buyer=None):
        product = self.product.odoo_product_id
        product.is_storable = True
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        if physical:
            self.env["stock.quant"]._update_available_quantity(product, warehouse.lot_stock_id, physical)
        self.env["sab.stock.movement"].create({
            "odoo_product_id": product.id, "movement_type": "receipt", "quantity": 4,
            "unit": "pcs", "unit_cost": 10,
        })
        _cabinet, package, req = self._package(quantity=6)
        (package.with_user(buyer) if buyer else package).action_sab_start_prepick()
        self.assertEqual(req.sab_prepick_target, 4)
        return package, req

    def _user(self, role):
        login = "prepick." + role + "@example.invalid"
        return self.env["res.users"].with_context(no_reset_password=True).create({
            "name": login, "login": login,
            "group_ids": [Command.set([self.env.ref("base.group_user").id,
                                       self.env.ref("sab_project.group_sab_" + role).id])],
        })

    def test_pure_buyer_and_warehouse_cover_available_stock(self):
        buyer = self._user("purchasing")
        picker = self._user("warehouse")
        self.assertFalse(buyer.has_group("sab_project.group_sab_warehouse"))
        self.assertFalse(picker.has_group("sab_project.group_sab_purchasing"))
        package, req = self._demand(4, buyer=buyer)
        with self.assertRaises(AccessError):
            req.with_user(buyer).action_sab_prepick_report()
        line = req.with_user(picker)
        line.sab_prepick_qty = 4
        line.action_sab_prepick_report()
        self.assertEqual(req.sab_prepick_user_id, picker)
        self.assertEqual(package.sab_prepick_state, "done")
        self.assertEqual((req.commissioned_quantity, req.shortage_quantity, req.quantity_to_order), (4, 2, 2))
        self.assertEqual((req.warehouse_on_hand, req.odoo_product_id.qty_available), (0, 0))
        self.assertEqual(package.with_user(buyer).action_sab_review_order_costs()["res_model"],
                         "sab.purchase.cost.review")

    def test_warehouse_recount_corrects_both_ledgers_once(self):
        package, req = self._demand(4)
        line = req.with_user(self._user("warehouse"))
        line.sab_prepick_qty = 2
        line.action_sab_prepick_report()
        with self.assertRaises(ValidationError):
            line.env["sab.stock.movement"].create({
                "odoo_product_id": line.odoo_product_id.id, "movement_type": "release",
                "project_id": line.project_id.id, "source_cabinet_bom_id": line.source_cabinet_bom_id.id,
                "quantity": 1, "unit": line.unit,
            })
        action = line.action_sab_prepick_count()
        wizard = line.env[action["res_model"]].browse(action["res_id"])
        self.assertEqual(wizard.sab_prepick_requirement_id, line)
        self.assertEqual(wizard.expected, 2)
        wizard.counted = 1
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual((package.sab_prepick_state, req.warehouse_available), ("review", 0))
        wizard.counted = 0
        wizard.action_apply()
        self.assertEqual(package.sab_prepick_state, "done")
        self.assertEqual((req.commissioned_quantity, req.shortage_quantity, req.quantity_to_order), (2, 4, 4))
        self.assertEqual((req.warehouse_on_hand, req.odoo_product_id.qty_available), (0, 0))
        with self.assertRaises(ValidationError):
            wizard.action_apply()

    def test_zero_discrepancy_no_phantom_stock(self):
        package, req = self._demand(0)
        with self.assertRaises(ValidationError):
            package.action_sab_review_order_costs()
        with self.assertRaises(ValidationError):
            req.action_create_standard_purchase_orders()
        with self.assertRaises(AccessError):
            package.write({"sab_prepick_state": "done"})
        req.sab_prepick_qty = 0.0
        req.action_sab_prepick_report()
        self.assertEqual(package.sab_prepick_state, "review")
        self.assertEqual((req.shortage_quantity, req.warehouse_available, req.commissioned_quantity), (6, 0, 0))
        with self.assertRaises(ValidationError):
            req.action_sab_prepick_report()
        req.action_sab_prepick_reconcile()
        self.assertEqual(package.sab_prepick_state, "done")
        self.assertEqual((req.warehouse_on_hand, req.shortage_quantity, req.quantity_to_order), (0, 6, 6))
        self.assertFalse(req.odoo_purchase_order_id)
        self.assertEqual(package.action_sab_review_order_costs()["res_model"], "sab.purchase.cost.review")

    def test_partial_consumption_and_recount(self):
        package, req = self._demand(4)
        with self.assertRaises(ValidationError):
            req.sab_prepick_qty = 5
        req.sab_prepick_qty = 2
        req.action_sab_prepick_report()
        self.assertEqual((req.commissioned_quantity, req.shortage_quantity, req.warehouse_available), (2, 4, 0))
        with self.assertRaises(ValidationError):
            req.action_sab_prepick_reconcile()
        req.action_sab_prepick_found()
        req.action_sab_prepick_report()
        self.assertEqual(package.sab_prepick_state, "done")
        self.assertEqual((req.commissioned_quantity, req.shortage_quantity, req.quantity_to_order), (4, 2, 2))
