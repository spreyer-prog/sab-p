"""Native regressions, synthetic offers only."""
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestSabNtgPricing(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "NTG test customer"})
        cls.project = cls.env["project.project"].create({
            "name": "NTG test project", "partner_id": cls.customer.id,
        })
        cls.item = cls.env["sab.calculation.item"].create({
            "name": "NTG test 30 minutes", "quotation_text": "NTG test",
            "legacy_time_minutes": 30, "mechanical_factor": 100,
            "wiring_factor": 0, "testing_factor": 0,
        })

    def order(self, **overrides):
        vals = {
            "partner_id": self.customer.id, "sab_project_id": self.project.id,
            "sab_calculation_source": "lv", "currency_id": self.env.ref("base.EUR").id,
            "sab_hourly_rate": 80.0, "sab_material_factor": 1.0,
            "sab_aux_material_factor": 1.15, "sab_time_factor": 1.25,
            "sab_difficulty_factor": 1.0, "sab_packaging_factor": 1.03,
            "sab_skonto_factor": 1.03, "sab_margin_factor": 1.35,
            "sab_rebate_factor": 1.125, "sab_additional_order_factor": 1.2,
            "sab_object_discount_percent": 0.0, "sab_transport_cost": 0.0,
        }
        vals.update(overrides)
        return self.env["sale.order"].create(vals)

    def line(self, order, **overrides):
        vals = {"order_id": order.id, "calculation_item_id": self.item.id,
                "quantity": 3, "lv_position": "1.1.1"}
        vals.update(overrides)
        return self.env["sab.offer.calculation.line"].create(vals)

    def test_new_ntg_manual_checkbox_preview_and_save_both_offer_types(self):
        source = self.order()
        original = self.line(source)
        self.assertEqual(original.unit_recommended_net_price, 80.56)
        source.action_sab_release_offer()
        Line = self.env["sab.offer.calculation.line"]
        self.assertTrue(Line.default_get(["sab_ntg_factor_v1"])["sab_ntg_factor_v1"])
        for offer_type in ("lv", "schematic"):
            with self.subTest(offer_type=offer_type):
                order = self.order(sab_calculation_source=offer_type)
                if offer_type == "schematic":
                    Line.create({"order_id": order.id, "line_type": "cabinet",
                                 "description": "UV1", "sequence": 10})
                    Line.create({"order_id": order.id, "line_type": "cabinet_end",
                                 "sequence": 30})
                virtual = Line.new({
                    "order_id": order.id, "line_type": "item",
                    "calculation_item_id": self.item.id, "quantity": 3,
                    "sab_ntg_factor_v1": True, "sab_position_choice": "pending",
                })
                virtual._onchange_sab_preview_calculation_item()
                for flag, expected in ((True, 96.67), (False, 80.56), (True, 96.67)):
                    virtual.is_ntg = flag
                    virtual._onchange_sab_ntg_checkbox()
                    virtual._compute_price()
                    self.assertAlmostEqual(virtual.unit_recommended_net_price, expected, places=2)
                # A newly inserted copy can bring a legacy pricing flag but
                # has no persisted origin. Its displayed VK must match create().
                copied = Line.new({
                    "order_id": order.id, "line_type": "item",
                    "calculation_item_id": self.item.id, "quantity": 3,
                    "sab_ntg_factor_v1": False, "sab_position_choice": "pending",
                    "lv_position": original.lv_position,
                })
                copied._onchange_sab_preview_calculation_item()
                for flag, expected in ((True, 96.67), (False, 80.56), (True, 96.67)):
                    copied.is_ntg = flag
                    copied._onchange_sab_ntg_checkbox()
                    copied._compute_price()
                    self.assertAlmostEqual(copied.unit_recommended_net_price, expected, places=2)
                self.assertFalse(copied.sab_ntg_factor_v1)
                self.assertFalse(copied.lv_position)
                self.assertFalse(order.sab_calculation_line_ids.filtered("is_ntg"))
                self.assertAlmostEqual(copied.recommended_net_price, 290.01, places=2)
                line = self.line(order, lv_position=False, is_ntg=True,
                                 sab_position_choice="pending", sequence=20)
                self.assertTrue(line.is_ntg)
                self.assertTrue(line.lv_position.startswith("NTG "))
                self.assertTrue(line.sab_ntg_factor_v1)
                self.assertEqual(line.unit_recommended_net_price, 96.67)
                self.assertEqual(line.recommended_net_price, 290.01)
                self.assertEqual(order.sab_recommended_net_price, 290.01)
                self.assertEqual(order.sab_offer_subtotal, 290.01)
                self.assertEqual(order.order_line.filtered(
                    "sab_generated_from_calculation").filtered(
                    lambda x: not x.display_type).price_unit, 96.67)
                self.env.flush_all()
                line.invalidate_recordset()
                self.assertEqual(line.unit_recommended_net_price, 96.67)
                self.assertEqual(original.unit_recommended_net_price, 80.56)
                self.assertEqual(original.lv_position, "1.1.1")

    def test_free_standard_ntg_preview_and_persistence_both_offer_types(self):
        # No catalogue/product identity: a free standard position is still a
        # commercial item eligible for the explicitly selected new NTG.
        source = self.order()
        original = self.line(source)
        source.action_sab_release_offer()
        Line = self.env["sab.offer.calculation.line"]
        for offer_type in ("lv", "schematic"):
            with self.subTest(offer_type=offer_type):
                order = self.order(sab_calculation_source=offer_type,
                    sab_material_factor=1, sab_aux_material_factor=1,
                    sab_time_factor=1, sab_difficulty_factor=1, sab_packaging_factor=1,
                    sab_skonto_factor=1, sab_margin_factor=1, sab_rebate_factor=1,
                    sab_additional_order_factor=1.2, sab_trade_factor_1=1.5)
                if offer_type == "schematic":
                    Line.create({"order_id": order.id, "line_type": "cabinet",
                                 "description": "UV1", "sequence": 10})
                    Line.create({"order_id": order.id, "line_type": "cabinet_end",
                                 "sequence": 90})
                values = {"order_id": order.id, "line_type": "item", "quantity": 2,
                          "description": "SYN freie Nachtragsleistung", "sequence": 20,
                          "sab_free_position": True, "sab_free_mode": "standard",
                          "sab_free_ek": 100, "sab_free_minutes": 0, "lv_position": False,
                          "sab_ntg_factor_v1": False, "sab_position_choice": "pending"}
                virtual = Line.new(values)
                virtual._onchange_sab_free_inputs()
                virtual._compute_totals()
                for flag, expected in ((True, 120), (False, 100), (True, 120)):
                    virtual.is_ntg = flag
                    virtual._onchange_sab_ntg_checkbox()
                    virtual._compute_price()
                    self.assertAlmostEqual(virtual.unit_recommended_net_price, expected, places=2)
                self.assertFalse(virtual.sab_ntg_factor_v1)
                # Same explicit request through create and write must promote
                # only this new/unresolved draft, not a numbered legacy row.
                direct = Line.create({**values, "is_ntg": True})
                self.assertTrue(direct.sab_ntg_factor_v1)
                self.assertTrue(direct.lv_position.startswith("NTG "))
                self.assertEqual(direct.unit_recommended_net_price, 120)
                pending = Line.create({**values, "sequence": 21})
                self.assertFalse(pending.sab_ntg_factor_v1)
                self.assertEqual(pending.unit_recommended_net_price, 100)
                pending.write({"is_ntg": True})
                self.assertTrue(pending.sab_ntg_factor_v1)
                self.assertTrue(pending.lv_position.startswith("NTG "))
                self.assertNotEqual(direct.lv_position, pending.lv_position)
                self.env.flush_all()
                pending.invalidate_recordset()
                self.assertEqual(pending.unit_recommended_net_price, 120)
                self.assertEqual(pending.recommended_net_price, 240)
                self.assertEqual(order.sab_offer_subtotal, 480)
                trade = Line.new({**values, "sab_free_mode": "H1", "is_ntg": True,
                                  "sab_position_choice": "new_ntg"})
                trade._onchange_sab_free_inputs()
                trade._compute_price()
                self.assertEqual(trade.unit_recommended_net_price, 150)
                self.assertEqual(original.unit_recommended_net_price, 80.56)

    def test_legacy_rounding_current_ntg_uses_factor_without_changing_old_rows(self):
        order = self.order(sab_price_rounding_version="legacy")
        old = self.line(order, lv_position="NTG 1", is_ntg=True,
                        sab_position_choice="existing", sab_ntg_factor_v1=False)
        new = self.line(order, lv_position="NTG 2", is_ntg=True,
                        sab_position_choice="existing")
        self.assertFalse(old.sab_ntg_factor_v1)
        self.assertTrue(new.sab_ntg_factor_v1)
        self.assertAlmostEqual(old.unit_recommended_net_price, 80.56, places=2)
        self.assertAlmostEqual(new.unit_recommended_net_price, 96.67, places=2)
        old_price = old.recommended_net_price
        order.write({"sab_additional_order_factor": 1.35})
        self.assertAlmostEqual(old.recommended_net_price, old_price)
        self.assertAlmostEqual(new.unit_recommended_net_price, 108.76, places=2)
        self.assertAlmostEqual(order.sab_recommended_net_price,
                               old.recommended_net_price + new.recommended_net_price, places=2)

    def test_fixed_price_and_released_factor_cannot_be_silently_changed(self):
        source = self.order()
        original = self.line(source)
        source.action_sab_release_offer()
        order = self.order()
        ntg = self.line(order, lv_position=False, sab_position_choice="new_ntg", is_ntg=True)
        self.assertEqual(ntg.unit_recommended_net_price, 96.67)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            ntg.write({"is_ntg": False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            source.with_context(sab_offer_release_write=True).write({"sab_additional_order_factor": 1.5})
        self.assertEqual(original.unit_recommended_net_price, 80.56)
        self.assertEqual(ntg.unit_recommended_net_price, 96.67)

    def test_old_pending_draft_ntg_preview_and_save_both_offer_types(self):
        source = self.order()
        original = self.line(source)
        source.action_sab_release_offer()
        Line = self.env["sab.offer.calculation.line"]
        for offer_type in ("lv", "schematic"):
            with self.subTest(offer_type=offer_type):
                order = self.order(sab_calculation_source=offer_type)
                if offer_type == "schematic":
                    Line.create({"order_id": order.id, "line_type": "cabinet",
                                 "description": "UV1", "sequence": 10})
                    Line.create({"order_id": order.id, "line_type": "cabinet_end",
                                 "sequence": 30})
                target = self.line(order, lv_position=False, is_ntg=False,
                                   sab_position_choice="pending", sab_ntg_factor_v1=False,
                                   sequence=20)
                self.assertFalse(target.lv_position)
                self.assertFalse(target.sab_project_price_bound)
                virtual = Line.new({
                    "order_id": order.id, "line_type": "item",
                    "calculation_item_id": self.item.id, "quantity": 3,
                    "sab_ntg_factor_v1": False, "sab_position_choice": "pending",
                }, origin=target)
                virtual._onchange_sab_preview_calculation_item()
                for flag, expected in ((True, 96.67), (False, 80.56), (True, 96.67)):
                    virtual.is_ntg = flag
                    virtual._onchange_sab_ntg_checkbox()
                    virtual._compute_price()
                    self.assertAlmostEqual(virtual.unit_recommended_net_price, expected, places=2)
                self.assertFalse(target.sab_ntg_factor_v1)
                target.write({"is_ntg": True, "lv_position": False,
                              "sab_position_choice": "new_ntg"})
                self.assertTrue(target.sab_ntg_factor_v1)
                self.assertTrue(target.lv_position.startswith("NTG "))
                self.assertEqual(target.unit_recommended_net_price, 96.67)
                self.assertEqual(order.sab_recommended_net_price, 290.01)
                self.assertEqual(order.sab_offer_subtotal, 290.01)
                self.assertEqual(order.order_line.filtered(
                    "sab_generated_from_calculation").filtered(
                    lambda x: not x.display_type).price_unit, 96.67)
                self.env.flush_all()
                target.invalidate_recordset()
                self.assertEqual(target.unit_recommended_net_price, 96.67)
                self.assertEqual(original.unit_recommended_net_price, 80.56)
                self.assertEqual(original.lv_position, "1.1.1")

    def test_old_pending_legacy_rounding_ntg_is_explicit_new_calculation(self):
        source = self.order(sab_price_rounding_version="legacy")
        self.line(source)
        source.action_sab_release_offer()
        order = self.order()
        target = self.line(order, lv_position=False, is_ntg=False,
                           sab_position_choice="pending", sab_ntg_factor_v1=False)
        self.assertFalse(target.lv_position)
        target.write({"sab_position_choice": "new_ntg", "lv_position": False, "is_ntg": False})
        self.assertTrue(target.sab_ntg_factor_v1)
        self.assertTrue(target.is_ntg)
        self.assertAlmostEqual(target.unit_recommended_net_price, 96.67, places=2)
        self.assertAlmostEqual(order.sab_recommended_net_price, target.recommended_net_price, places=2)

    def test_deleted_draft_ntg_number_and_price_are_not_reused(self):
        source = self.order()
        self.line(source)
        source.action_sab_release_offer()
        first = self.line(self.order(), lv_position=False, is_ntg=True,
                          sab_position_choice="new_ntg")
        self.assertEqual(first.lv_position, "NTG 1")
        self.assertTrue(first.sab_project_price_bound)
        registry = self.env["sab.project.position.price"].sudo().search([
            ("project_id", "=", self.project.id), ("position_code", "=", "NTG 1"),
        ])
        self.assertEqual(len(registry), 1)
        self.assertEqual(registry.unit_price, 96.67)
        first.unlink()
        self.assertTrue(registry.exists())
        order = self.order(sab_additional_order_factor=1.35)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.line(order, lv_position="NTG 1", is_ntg=True,
                      sab_position_choice="new_ntg")
        second = self.line(order, lv_position=False, is_ntg=True,
                           sab_position_choice="new_ntg")
        self.assertEqual(second.lv_position, "NTG 2")
        self.assertEqual(second.unit_recommended_net_price, 108.76)
        self.assertEqual(registry.unit_price, 96.67)

    def test_old_pending_manual_ntg_with_submitted_lv_code(self):
        source = self.order()
        original = self.line(source)
        source.action_sab_release_offer()
        Line = self.env["sab.offer.calculation.line"]
        for offer_type in ("lv", "schematic"):
            with self.subTest(offer_type=offer_type):
                order = self.order(sab_calculation_source=offer_type)
                if offer_type == "schematic":
                    Line.create({"order_id": order.id, "line_type": "cabinet",
                                 "description": "UV1", "sequence": 10})
                    Line.create({"order_id": order.id, "line_type": "cabinet_end",
                                 "sequence": 30})
                target = self.line(order, lv_position=False, is_ntg=False,
                                   sab_position_choice="pending", sab_ntg_factor_v1=False,
                                   sequence=20)
                self.assertFalse(target.lv_position)
                self.assertFalse(target.sab_project_price_bound)
                # A form/RPC write can carry the previous LV code together with
                # the checked flag; the position normalizer treats it as NEW.
                target.write({"is_ntg": True, "lv_position": original.lv_position,
                              "sab_position_choice": "pending"})
                self.assertTrue(target.is_ntg)
                self.assertTrue(target.lv_position.startswith("NTG "))
                self.assertTrue(target.sab_ntg_factor_v1)
                self.assertEqual(target.unit_recommended_net_price, 96.67)
                self.assertEqual(target.recommended_net_price, 290.01)
                self.assertEqual(order.sab_recommended_net_price, 290.01)
                self.assertEqual(order.sab_offer_subtotal, 290.01)
                self.assertEqual(order.order_line.filtered(
                    "sab_generated_from_calculation").filtered(
                    lambda x: not x.display_type).price_unit, 96.67)
                self.env.flush_all()
                target.invalidate_recordset()
                self.assertEqual(target.unit_recommended_net_price, 96.67)
                self.assertEqual(original.unit_recommended_net_price, 80.56)
                self.assertEqual(original.lv_position, "1.1.1")
                copied_input = self.line(order, lv_position=original.lv_position,
                                         is_ntg=True, sab_position_choice="pending",
                                         sab_ntg_factor_v1=False, sequence=21)
                self.assertTrue(copied_input.sab_ntg_factor_v1)
                self.assertTrue(copied_input.is_ntg)
                self.assertTrue(copied_input.lv_position.startswith("NTG "))
                self.assertNotEqual(copied_input.lv_position, target.lv_position)
                self.assertEqual(copied_input.unit_recommended_net_price, 96.67)
                self.assertEqual(order.sab_recommended_net_price, 580.02)
                self.assertEqual(order.sab_offer_subtotal, 580.02)
                self.assertEqual(original.unit_recommended_net_price, 80.56)

    def test_old_pending_checkbox_legacy_rounding_and_existing_ntg(self):
        source = self.order(sab_price_rounding_version="legacy")
        original = self.line(source)
        old = self.line(source, lv_position="NTG 1", is_ntg=True,
                        sab_position_choice="existing", sab_ntg_factor_v1=False)
        source.action_sab_release_offer()
        order = self.order()
        reuse = self.line(order, lv_position=False, is_ntg=False,
                          sab_position_choice="pending", sab_ntg_factor_v1=False)
        reuse.write({"is_ntg": True, "lv_position": old.lv_position,
                     "sab_position_choice": "existing"})
        self.assertFalse(reuse.sab_ntg_factor_v1)
        self.assertEqual(reuse.lv_position, "NTG 1")
        self.assertAlmostEqual(reuse.unit_recommended_net_price, 80.56, places=2)
        target = self.line(order, lv_position=False, is_ntg=False,
                           sab_position_choice="pending", sab_ntg_factor_v1=False)
        target.write({"is_ntg": True, "lv_position": original.lv_position,
                      "sab_position_choice": "pending"})
        self.assertTrue(target.sab_ntg_factor_v1)
        self.assertNotEqual(target.lv_position, old.lv_position)
        self.assertAlmostEqual(target.unit_recommended_net_price, 96.67, places=2)
        self.assertAlmostEqual(old.unit_recommended_net_price, 80.56, places=2)
        self.assertAlmostEqual(order.sab_recommended_net_price,
                               reuse.recommended_net_price + target.recommended_net_price, places=2)

    def test_purchase_ntg_reference_scope_and_wizard_navigation(self):
        from odoo.fields import Command

        material = self.env["sab.product"].create({
            "name": "SYN payment panel", "price_mode": "fixed", "fixed_purchase_price": 17,
        })
        other = self.env["sab.product"].create({
            "name": "SYN excluded replacement", "price_mode": "fixed", "fixed_purchase_price": 23,
        })
        item = self.env["sab.calculation.item"].create({
            "name": "SYN panel calculation", "quotation_text": "SYN panel calculation",
            "product_line_ids": [Command.create({
                "product_id": material.id, "quantity": 2, "unit": "pcs",
            })],
        })
        origin = self.order()
        original = self.line(origin, calculation_item_id=item.id, lv_position="1.1.1")
        origin.action_sab_release_offer()
        origin.write({"state": "sale"})
        before_price = original.unit_recommended_net_price
        foreign_project = self.env["project.project"].create({
            "name": "SYN other project", "partner_id": self.customer.id,
        })
        foreign = self.order(sab_project_id=foreign_project.id)
        self.line(foreign, calculation_item_id=item.id, lv_position="8.8.8")
        foreign.action_sab_release_offer()
        candidate = item.product_line_ids
        labels = candidate._sab_ntg_reference_labels(origin, material.odoo_product_id, "pcs")
        self.assertEqual(len(labels[item.id]), 1)
        self.assertIn("1.1.1", labels[item.id][0])
        self.assertNotIn("8.8.8", labels[item.id][0])
        self.assertFalse(candidate._sab_ntg_reference_labels(origin, other.odoo_product_id, "pcs"))
        self.assertFalse(candidate._sab_ntg_reference_labels(origin, material.odoo_product_id, "m"))
        self.assertFalse(candidate.with_context(sab_ntg_source_id=-1).sab_purchase_ntg_project_references)

        review = self.env["sale.order"].browse(origin.action_create_sab_revision()["res_id"])
        review.sudo()._sab_write_purchase_ntg_metadata({"sab_purchase_ntg_review": True})
        origin.sudo()._sab_write_purchase_ntg_metadata({"sab_purchase_ntg_open_review_id": review.id})
        Wizard = self.env["sale.advance.payment.inv"]
        for selected, expected in ((origin, review), (review, origin)):
            wizard = Wizard.create({"sale_order_ids": [Command.set(selected.ids)],
                                    "advance_payment_method": "delivered"})
            action = wizard.action_sab_check_purchase_ntg()
            self.assertEqual(action["res_model"], "sale.order")
            self.assertEqual(action["res_id"], expected.id)
            self.assertEqual(action["domain"], [("id", "in", expected.ids)])
            self.assertFalse(action["context"]["create"])
        self.assertFalse(origin.invoice_ids or review.invoice_ids)
        self.assertEqual(original.unit_recommended_net_price, before_price)
        self.assertEqual(origin.state, "sale")
        self.assertEqual(review.state, "draft")
