"""Synthetic free quotation rows and non-stock placeholder components."""
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase


class TestSabFreeOfferPosition(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        customer = cls.env["res.partner"].create({"name": "Test Freie Position"})
        project = cls.env["project.project"].create({
            "name": "Test Sonderarbeiten", "partner_id": customer.id,
        })
        cls.Line = cls.env["sab.offer.calculation.line"]
        cls.order = cls.env["sale.order"].create({
            "partner_id": customer.id, "sab_project_id": project.id,
            "sab_calculation_source": "schematic", "sale_order_template_id": False,
            "sab_material_factor": 1.25, "sab_hourly_rate": 80, "sab_time_factor": 1.25,
            "sab_difficulty_factor": 1, "sab_packaging_factor": 1, "sab_skonto_factor": 1,
            "sab_margin_factor": 1.10, "sab_rebate_factor": 1, "sab_additional_order_factor": 1.20,
            **{f"sab_trade_factor_{i}": 1 + i / 20 for i in range(1, 7)},
        })

    def _free(self, **overrides):
        return self.Line.create({
            "order_id": self.order.id, "line_type": "item", "sequence": 20,
            "sab_free_position": True, "description": "Sonderarbeit", "quantity": 3,
            "sab_free_ek": 40, "sab_free_minutes": 30, "sab_free_space": 2.5,
            "sab_free_mode": "standard", **overrides,
        })

    def _assert_prices(self, line, unit):
        total = self.order.currency_id.round(unit * line.quantity)
        self.assertAlmostEqual(line.unit_recommended_net_price, unit)
        self.assertAlmostEqual(line.recommended_net_price, total)
        self.assertAlmostEqual(self.order.sab_recommended_net_price, total)
        self.assertAlmostEqual(self.order.sab_offer_subtotal, total)
        sale_line = self.order.order_line.filtered(lambda row: row.sab_calculation_source_line_id == line)
        self.assertEqual(len(sale_line), 1)
        self.assertIn(line.description, sale_line.name)
        self.assertAlmostEqual(sale_line.price_unit, unit)
        self.assertAlmostEqual(sale_line.product_uom_qty, line.quantity)

    def test_standard_cabinet_edit_and_revision(self):
        catalog = self.env["sab.calculation.item"]
        count = catalog.search_count([])
        cabinet = self.Line.create({"order_id": self.order.id, "line_type": "cabinet",
                                    "sequence": 10, "description": "UV Test"})
        line = self._free()
        self.Line.create({"order_id": self.order.id, "line_type": "cabinet_end", "sequence": 30})
        self.assertEqual(line.parent_cabinet_id, cabinet)
        self.assertFalse(line.calculation_item_id or line.odoo_product_id or line.component_snapshot_ids)
        self.assertEqual((line.unit_material_purchase, line.unit_total_minutes, line.unit_space_units),
                         (40, 30, 2.5))
        self.assertEqual((line.material_purchase_total, line.total_time_minutes, cabinet.space_units),
                         (120, 90, 7.5))
        self._assert_prices(line, 110)  # (40 × 1.25 + 0.5 × 80 × 1.25) × 1.10
        line.write({"sab_free_ek": 80, "sab_free_minutes": 15, "sab_free_space": 1,
                    "quantity": 2, "description": "Geänderte Sonderarbeit"})
        self.env.flush_all()
        line.invalidate_recordset()
        self._assert_prices(line, 137.50)
        self.assertEqual((line.total_time_minutes, cabinet.space_units, cabinet.cabinet_total), (30, 2, 275))
        self.order.action_sab_release_offer()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            line.write({"sab_free_ek": 1})
        revision = self.env["sale.order"].browse(self.order.action_create_sab_revision()["res_id"])
        copied = revision.sab_calculation_line_ids.filtered("sab_free_position")
        self.assertEqual(len(copied), 1)
        self.assertEqual((copied.sab_free_ek, copied.sab_free_minutes, copied.sab_free_space), (80, 15, 1))
        self.assertEqual(copied.description, "Geänderte Sonderarbeit")
        self.assertEqual(copied.unit_recommended_net_price, 137.50)
        self.assertEqual(catalog.search_count([]), count)

    def test_trade_uses_only_selected_factor_even_for_ntg(self):
        self.order.sab_calculation_source = "lv"
        line = self._free(sab_free_mode="H1", lv_position="NTG 1", is_ntg=True)
        self.assertTrue(line.is_ntg)
        for i in range(1, 7):
            with self.subTest(mode=i):
                line.sab_free_mode = f"H{i}"
                self._assert_prices(line, 40 + 2 * i)
        self.order.sab_trade_factor_6 = 1.50
        self._assert_prices(line, 60)
        self.order.sab_hourly_rate = 120
        self._assert_prices(line, 60)
        self.assertEqual((line.total_time_minutes, line.space_units), (90, 7.5))

    def test_free_inputs_cannot_mix_with_catalog_or_invalid_values(self):
        item = self.env["sab.calculation.item"].create({
            "name": "Test Katalogposition", "quotation_text": "Test Katalogposition",
        })
        product = self.env["product.product"].create({"name": "Test Lagerartikel"})
        for values in ({"description": " "}, {"quantity": 0}, {"sab_free_ek": -1},
                       {"sab_free_minutes": -1}, {"sab_free_space": -1},
                       {"odoo_product_id": product.id}, {"calculation_item_id": item.id}):
            with self.subTest(values=values), self.assertRaises(ValidationError), self.env.cr.savepoint():
                self._free(**values)

    @staticmethod
    def _placeholder(**values):
        return {"sab_placeholder": True, "sab_placeholder_text": "SYN Sonderanteil",
                "quantity": 2, "sab_placeholder_ek": 20, "sab_placeholder_factor": "H2", **values}

    def test_inactive_item_placeholder_validation_and_product_switch(self):
        item = self.env["sab.calculation.item"].create({
            "name": "SYN Entwurf", "quotation_text": "SYN Entwurf", "status": "inactive",
        })
        product = self.env["product.product"].create({"name": "SYN Bauteil", "standard_price": 5})
        components = self.env["sab.calculation.item.line"]
        row = components.create({"calculation_item_id": item.id, "odoo_product_id": product.id})
        row.write(self._placeholder())
        self.assertFalse(row.odoo_product_id or row.product_id or row.selected_supplier_product_id)
        self.assertEqual((row.unit_purchase_price, row.purchase_total), (20, 40))
        self.assertEqual((item.purchase_total, item.sab_placeholder_purchase_total), (40, 40))
        for invalid in ({"sab_placeholder_text": "  "}, {"quantity": 0}, {"sab_placeholder_ek": -1},
                        {"sab_placeholder_factor": False}, {"optional": True}, {"fixed_quantity": True},
                        {"odoo_product_id": product.id}, {"sab_placeholder": False}):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError), self.env.cr.savepoint():
                row.write(invalid)
        row.write({"sab_placeholder": False, "odoo_product_id": product.id})
        self.assertFalse(row.sab_placeholder_text or row.sab_placeholder_ek or row.sab_placeholder_factor)
        self.assertEqual(row.odoo_product_id, product)
        self.assertEqual(item.sab_placeholder_purchase_total, 0)

    def test_placeholder_only_ntg_rounds_each_unit_once(self):
        self.order.sab_calculation_source = "lv"
        component = self._placeholder(quantity=3, sab_placeholder_ek=7.83, sab_placeholder_factor="H3")
        item = self.env["sab.calculation.item"].create({
            "name": "SYN Pauschale", "quotation_text": "SYN Pauschale",
            "product_line_ids": [Command.create(component)],
        })
        line = self.Line.create({"order_id": self.order.id, "calculation_item_id": item.id,
                                 "quantity": 2, "lv_position": "NTG 1", "is_ntg": True})
        self.assertTrue(line.is_ntg)
        self.assertFalse(line.component_snapshot_ids)
        self._assert_prices(line, 27)  # 3 × round(7.83 × 1.15), no extra NTG surcharge

    def test_placeholder_component_factors_snapshot_and_physical_bom(self):
        material = self.env["sab.product"].create({
            "name": "SYN Material", "price_mode": "fixed", "fixed_purchase_price": 20,
        })
        item = self.env["sab.calculation.item"].create({
            "name": "SYN Mischartikel", "quotation_text": "SYN Mischartikel",
            "product_line_ids": [
                Command.create({"product_id": material.id, "quantity": 2}),
                Command.create(self._placeholder()),
                Command.create(self._placeholder(sab_placeholder_text="SYN Montagezubehör",
                                                 quantity=1, sab_placeholder_ek=10, sab_placeholder_factor="H6")),
            ],
        })
        self.Line.create({"order_id": self.order.id, "line_type": "cabinet", "sequence": 10, "description": "UV1"})
        line = self.Line.create({"order_id": self.order.id, "calculation_item_id": item.id, "quantity": 3, "sequence": 20})
        self.Line.create({"order_id": self.order.id, "line_type": "cabinet_end", "sequence": 30})
        self.assertEqual((line.unit_material_purchase, line.material_purchase_total), (90, 270))
        self.assertEqual(len(line.component_snapshot_ids), 1)
        self.assertEqual({entry["factor"] for entry in line.sab_placeholder_snapshot}, {"H2", "H6"})
        self._assert_prices(line, 112)  # 40 × 1.25 × 1.10 + 2 × 20 × H2 + 10 × H6
        item.product_line_ids.filtered("sab_placeholder").write({"sab_placeholder_ek": 99})
        self.order.sab_trade_factor_6 = 1.50
        self._assert_prices(line, 114)
        self.order.action_sab_release_offer()
        self.order.write({"state": "sale"})
        self.order.action_generate_sab_cabinet_boms()
        physical = self.order.sab_matrix_cabinet_ids.line_ids
        self.assertEqual(len(physical), 1)
        self.assertEqual(physical.odoo_product_id, material.odoo_product_id)
        self.assertEqual((physical.quantity, physical.purchase_total), (6, 120))
