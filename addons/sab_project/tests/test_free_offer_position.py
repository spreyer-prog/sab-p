"""Synthetic quotation rows that do not refer to an article master."""
from odoo.exceptions import ValidationError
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
