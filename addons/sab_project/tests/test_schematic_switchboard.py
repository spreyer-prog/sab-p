from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestSabSchematicSwitchboard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Kunde Schaltplan"})
        cls.project = cls.env["project.project"].create(
            {"name": "Projekt Schaltplan", "partner_id": cls.partner.id}
        )
        cls.normal_product = cls.env["sab.product"].create(
            {
                "name": "Leistungsschalter",
                "manufacturer_article_number": "LS-100",
                "price_mode": "fixed",
                "fixed_purchase_price": 100.0,
                "space_units": 2.5,
            }
        )
        cls.aux_product = cls.env["sab.product"].create(
            {
                "name": "Hilfsmaterial Verdrahtung",
                "manufacturer_article_number": "HILF-100",
                "price_mode": "fixed",
                "fixed_purchase_price": 5.0,
            }
        )
        cls.item_known = cls.env["sab.calculation.item"].create(
            {
                "name": "Abgang bekannt",
                "quotation_text": "Abgang Leistungsschalter",
                "product_line_ids": [
                    (
                        0,
                        0,
                        {
                            "position_type": "normal",
                            "product_id": cls.normal_product.id,
                            "quantity": 2.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "position_type": "auxiliary_material",
                            "product_id": cls.aux_product.id,
                            "quantity": 1.0,
                        },
                    ),
                ],
            }
        )
        cls.item_new = cls.env["sab.calculation.item"].create(
            {
                "name": "Neuer Abgang",
                "quotation_text": "Neuer Abgang",
                "product_line_ids": [
                    (
                        0,
                        0,
                        {
                            "position_type": "normal",
                            "product_id": cls.normal_product.id,
                            "quantity": 1.0,
                        },
                    )
                ],
            }
        )

    def _order(self, source="lv", project=None):
        return self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "sab_project_id": (project or self.project).id,
                "sab_calculation_source": source,
            }
        )

    def _prepare_priced_lv(self):
        order = self._order("lv")
        line = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_known.id,
                "quantity": 1.0,
            }
        )
        line.write({"lv_position": "01.01.03"})
        order.action_sab_release_offer()
        order.write({"state": "sent"})
        return order


    def test_calculation_list_has_full_width_heading_and_retains_widget(self):
        """Check the effective native view, not only the inherited XML source."""
        arch = self.env.ref("sale.view_order_form")._get_combined_arch()
        pages = arch.xpath("//page[@name='sab_calculation']")
        self.assertEqual(len(pages), 1)
        page = pages[0]
        fields = page.xpath("./field[@name='sab_calculation_line_ids']")
        self.assertEqual(len(fields), 1)
        field = fields[0]
        self.assertEqual(field.get("nolabel"), "1")
        self.assertEqual(field.get("widget"), "sab_calculation_lines")
        self.assertIn("sab_offer_release_state", field.get("readonly", ""))
        self.assertEqual(field.getprevious().tag, "separator")
        self.assertEqual(field.getprevious().get("name"), "sab_calculation_heading")
        # Other inherited views insert the LV upload and Verteiler auswerten
        # before the heading. The factor must precede the heading, not be
        # its immediate sibling in the combined view.
        factor_blocks = page.xpath("./div[field[@id='sab_ntg_factor_in_calculation']]")
        self.assertEqual(len(factor_blocks), 1)
        factor_block = factor_blocks[0]
        self.assertLess(page.index(factor_block), page.index(field.getprevious()))
        self.assertEqual(factor_block.get("invisible"), "not sab_project_id")
        self.assertEqual(len(factor_block.xpath("./field[@name='sab_additional_order_factor'][@readonly='1']")), 1)
        self.assertTrue(factor_block.xpath("./label[@for='sab_ntg_factor_in_calculation']"))
        self.assertEqual(len(page.xpath("./group/field[@name='sab_original_lv_file']")), 1)
        self.assertEqual(len(page.xpath("./button[@name='action_sab_cabinet_evaluation'][@type='object']")), 1)
        self.assertTrue(field.xpath("./list/control/create"))
        self.assertTrue(field.xpath("./list/field[@name='description']"))
        self.assertTrue(field.xpath("./list/field[@name='recommended_net_price']"))
        self.assertFalse(page.xpath("./group/field[@name='sab_calculation_line_ids']"))
        self.assertTrue(arch.xpath("//widget[@name='sab_offer_reuse_panel']"))

    def test_schematic_without_prior_lv_is_allowed_and_has_no_lv_ntg(self):
        project = self.env["project.project"].create(
            {"name": "Projekt ohne LV", "partner_id": self.partner.id}
        )
        order = self._order("schematic", project=project)
        cabinet = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "cabinet",
                "description": "UV DIREKT",
                "sequence": 10,
            }
        )
        section = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "section",
                "description": "Bauteil ohne LV",
                "lv_position": "01.01.01",
                "sequence": 20,
            }
        )
        child = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_known.id,
                "quantity": 1.0,
                "sequence": 30,
            }
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "section_end", "sequence": 40}
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "cabinet_end", "sequence": 50}
        )
        order.sab_calculation_line_ids._normalize_section_membership()

        self.assertEqual(section.parent_cabinet_id, cabinet)
        self.assertFalse(section.lv_position)
        self.assertFalse(section.is_ntg)
        self.assertFalse(child.lv_position)
        self.assertFalse(child.is_ntg)
        self.assertFalse(
            self.env["sab.project.lv.mapping"].search(
                [("project_id", "=", project.id)]
            )
        )
        order.action_sab_release_offer()
        self.assertEqual(order.sab_offer_release_state, "released")
        self.assertFalse(
            self.env["sab.project.lv.mapping"].search(
                [("project_id", "=", project.id)]
            )
        )

    def test_lv_offer_requires_position_before_release(self):
        project = self.env["project.project"].create(
            {"name": "Projekt LV Pflicht", "partner_id": self.partner.id}
        )
        order = self._order("lv", project=project)
        line = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_known.id,
                "quantity": 1.0,
            }
        )
        self.assertFalse(line.lv_position)
        with self.assertRaisesRegex(ValidationError, "LV-Nummer"):
            order.action_sab_release_offer()
        line.write({"lv_position": "02.03.04"})
        order.action_sab_release_offer()
        self.assertEqual(order.sab_offer_release_state, "released")

    def test_schematic_reuses_lv_and_new_position_becomes_ntg(self):
        self._prepare_priced_lv()
        order = self._order("schematic")
        cabinet = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "cabinet",
                "description": "QV1",
                "sequence": 10,
            }
        )
        known = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_known.id,
                "quantity": 1.0,
                "sequence": 20,
            }
        )
        new = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_new.id,
                "quantity": 1.0,
                "sequence": 30,
            }
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "cabinet_end", "sequence": 40}
        )
        order.sab_calculation_line_ids._normalize_section_membership()

        self.assertEqual(known.lv_position, "01.01.03")
        self.assertFalse(known.is_ntg)
        self.assertTrue(new.lv_position.startswith("NTG "))
        self.assertTrue(new.is_ntg)
        self.assertEqual(known.parent_cabinet_id, cabinet)
        self.assertEqual(new.parent_cabinet_id, cabinet)
        self.assertFalse(known.parent_section_id)
        self.assertFalse(new.parent_section_id)
        self.assertAlmostEqual(
            cabinet.cabinet_total,
            known.recommended_net_price + new.recommended_net_price,
        )
        self.assertAlmostEqual(
            cabinet.space_units,
            known.space_units + new.space_units,
        )

        new.write({"quantity": 3.0})
        self.assertAlmostEqual(
            cabinet.space_units,
            known.space_units + new.space_units,
        )

    def test_component_children_share_one_lv_position_and_receive_no_own_ntg(self):
        self._prepare_priced_lv()
        order = self._order("schematic")
        cabinet = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "cabinet",
                "description": "UV1",
                "sequence": 10,
            }
        )
        section = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "section",
                "description": "Bauteil 1",
                "lv_position": "01.01.02",
                "sequence": 20,
            }
        )
        known_child = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_known.id,
                "quantity": 1.0,
                "sequence": 30,
            }
        )
        new_child = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_new.id,
                "quantity": 2.0,
                "sequence": 40,
            }
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "section_end", "sequence": 50}
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "cabinet_end", "sequence": 60}
        )
        order.sab_calculation_line_ids._normalize_section_membership()

        self.assertEqual(section.parent_cabinet_id, cabinet)
        for child in known_child | new_child:
            self.assertEqual(child.parent_section_id, section)
            self.assertEqual(child.parent_cabinet_id, cabinet)
            self.assertEqual(child.lv_position, "01.01.02")
            self.assertFalse(child.is_ntg)
            self.assertTrue(child.lv_position_locked)

        self.assertFalse(
            self.env["sab.project.lv.mapping"].search(
                [
                    ("project_id", "=", self.project.id),
                    ("calculation_item_id", "=", self.item_new.id),
                ]
            )
        )

    def test_new_schematic_component_receives_one_ntg_for_whole_component(self):
        self._prepare_priced_lv()
        order = self._order("schematic")
        self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "cabinet",
                "description": "UV2",
                "sequence": 10,
            }
        )
        section = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "section",
                "description": "Neues Bauteil",
                "sequence": 20,
            }
        )
        child = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_new.id,
                "quantity": 1.0,
                "sequence": 30,
            }
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "section_end", "sequence": 40}
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "cabinet_end", "sequence": 50}
        )
        order.sab_calculation_line_ids._normalize_section_membership()

        self.assertTrue(section.lv_position.startswith("NTG "))
        self.assertTrue(section.is_ntg)
        self.assertEqual(child.lv_position, section.lv_position)
        self.assertTrue(child.is_ntg)
        self.assertFalse(
            self.env["sab.project.lv.mapping"].search(
                [
                    ("project_id", "=", self.project.id),
                    ("calculation_item_id", "=", self.item_new.id),
                ]
            )
        )

    def test_bom_only_from_schematic_and_excludes_auxiliary_material(self):
        lv_order = self._prepare_priced_lv()
        lv_order.write({"state": "sale"})
        with self.assertRaises(ValidationError):
            lv_order.action_generate_sab_bom()

        order = self._order("schematic")
        cabinet = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "line_type": "cabinet",
                "description": "UV1",
                "sequence": 10,
            }
        )
        item_line = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": order.id,
                "calculation_item_id": self.item_known.id,
                "quantity": 3.0,
                "sequence": 20,
            }
        )
        self.env["sab.offer.calculation.line"].create(
            {"order_id": order.id, "line_type": "cabinet_end", "sequence": 30}
        )
        order.sab_calculation_line_ids._normalize_section_membership()
        self.assertEqual(item_line.parent_cabinet_id, cabinet)
        self.assertEqual(len(item_line.component_snapshot_ids), 1)
        self.assertEqual(item_line.component_snapshot_ids.product_id, self.normal_product)

        order.action_sab_release_offer()
        order.write({"state": "sale"})
        action = order.action_generate_sab_bom()
        self.assertEqual(action["res_model"], "sab.project.bom")
        boms = order.sab_bom_ids
        self.assertEqual(len(boms), 2)
        cabinet_bom = boms.filtered(lambda bom: bom.bom_scope == "cabinet")
        total_bom = boms.filtered(lambda bom: bom.bom_scope == "total")
        self.assertEqual(cabinet_bom.cabinet_line_id, cabinet)
        self.assertEqual(len(cabinet_bom.line_ids), 1)
        self.assertEqual(len(total_bom.line_ids), 1)
        self.assertEqual(cabinet_bom.line_ids.product_id, self.normal_product)
        self.assertEqual(
            cabinet_bom.line_ids.odoo_product_id,
            self.normal_product.odoo_product_id,
        )
        self.assertAlmostEqual(cabinet_bom.line_ids.quantity, 6.0)
        self.assertAlmostEqual(total_bom.line_ids.quantity, 6.0)

    def _price_comparison_quote(self, source="lv", quantity=10):
        pricelist = self.env["product.pricelist"].create({
            "name": "SYN Preisvergleich", "company_id": self.env.company.id,
            "currency_id": self.env.company.currency_id.id,
        })
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id, "sab_project_id": self.project.id,
            "company_id": self.env.company.id, "pricelist_id": pricelist.id,
            "sab_calculation_source": source, "sab_object_discount_percent": 10,
            "sab_transport_cost": 40, "sab_material_factor": 1, "sab_aux_material_factor": 1,
            "sab_time_factor": 1, "sab_difficulty_factor": 1, "sab_packaging_factor": 1,
            "sab_skonto_factor": 1, "sab_margin_factor": 1, "sab_rebate_factor": 1,
        })
        self.assertEqual(order.currency_id, order.company_id.currency_id)
        Line = self.env["sab.offer.calculation.line"]
        if source == "schematic":
            Line.create({"order_id": order.id, "line_type": "cabinet",
                         "description": "SYN UV 1", "sequence": 10})
        line = Line.create({"order_id": order.id, "calculation_item_id": self.item_new.id,
                            "quantity": quantity, "sequence": 20})
        if source == "lv":
            line.lv_position = "01.01.03"
        else:
            Line.create({"order_id": order.id, "line_type": "cabinet_end", "sequence": 30})
        order.action_sab_release_offer()
        order.write({"state": "sent"})
        return order, line

    def _assert_price_increase(self, order, ek, vk, discount, uncovered):
        order.invalidate_recordset(["sab_offer_price_alert"])
        comparison = order._sab_offer_price_comparison()
        self.assertTrue(comparison["increased"])
        self.assertFalse(comparison["missing"])
        for key, amount in zip(("old_ek", "new_ek", "delta_ek", "old_vk", "new_vk",
                                "delta_vk", "discount_percent", "uncovered"),
                               (*ek, *vk, discount, uncovered)):
            self.assertAlmostEqual(comparison[key], amount, places=2, msg=key)
        for text in ("Material-EK", "VK netto", "Nachlass", "alert-danger"):
            self.assertIn(text, order.sab_offer_price_alert)
        # The comparison must leave both the frozen sales entries and the quote intact.
        self.assertEqual(order.sab_offer_net_total, vk[0])
        self.assertEqual(order.sab_object_discount_percent, 10)
        self.assertEqual(order.sab_transport_cost, 40)
        items = order.sab_calculation_line_ids.filtered(lambda line: line.line_type == "item")
        self.assertEqual(items.unit_recommended_net_price, 100)
        self.assertEqual(items.sab_project_unit_price, 100)
        sale_line = order.order_line.filtered(lambda row: row.sab_calculation_source_line_id == items)
        self.assertEqual((sale_line.price_unit, sale_line.discount), (100, 10))

    def test_offer_price_alert_supplier_discount_and_revision(self):
        supplier = self.env["sab.supplier"].create({"name": "SYN EK Lieferant"})
        article = self.env["sab.supplier.product"].create({
            "supplier_id": supplier.id, "product_id": self.normal_product.id,
            "supplier_article_number": "SYN LS", "purchase_price": 200, "discount_percent": 50,
        })
        self.normal_product.price_mode = "supplier"
        order, line = self._price_comparison_quote()
        self.assertEqual(line.component_snapshot_ids.unit_purchase_price, 100)
        self.assertFalse(order.sab_offer_price_alert)
        # 10 x 105 less 10% plus unchanged freight. Reducing the discount to 5.5%
        # would give the same total at the original 100 per unit.
        article.discount_percent = 47.5
        self.assertEqual(article.net_purchase_price, 105)
        self._assert_price_increase(order, (1000, 1050, 50), (940, 985, 45), 5.5, 0)
        revision = self.env["sale.order"].browse(order.action_create_sab_revision()["res_id"])
        self.assertEqual(revision.sab_revision_of_id, order)
        self._assert_price_increase(revision, (1000, 1050, 50), (940, 985, 45), 5.5, 0)
        self.assertEqual(line.component_snapshot_ids.unit_purchase_price, 100)
        article.discount_percent = 50
        (order | revision).invalidate_recordset(["sab_offer_price_alert"])
        self.assertFalse(order.sab_offer_price_alert)
        self.assertFalse(revision.sab_offer_price_alert)

    def test_offer_price_alert_schematic_reuses_original_lv_cost_at_new_quantity(self):
        lv, original = self._price_comparison_quote()
        self.assertFalse(lv.sab_offer_price_alert)
        self.normal_product.fixed_purchase_price = 120
        order, reused = self._price_comparison_quote("schematic", quantity=3)
        self.assertEqual(reused.lv_position, original.lv_position)
        self.assertEqual(reused.sab_project_price_source_id, original)
        self.assertEqual(reused.component_snapshot_ids.unit_purchase_price, 120)
        # The fresh component snapshot already has the higher EK. Use the original
        # LV price source but only the three units actually offered in the cabinet.
        self._assert_price_increase(order, (300, 360, 60), (310, 364, 54), 0, 24)
        self._assert_price_increase(lv, (1000, 1200, 200), (940, 1120, 180), 0, 80)
        self.assertEqual(original.component_snapshot_ids.unit_purchase_price, 100)

    def test_offer_price_alert_direct_offset_and_missing(self):
        order = self._order()
        order.write({"sab_object_discount_percent": 0, "sab_transport_cost": 0})
        first = self.normal_product.odoo_product_id
        second = self.aux_product.odoo_product_id
        # Both are direct sale items here, not auxiliary components.
        self.env["sab.offer.calculation.line"].create([
            {"order_id": order.id, "odoo_product_id": product.id, "quantity": 2, "lv_position": code}
            for product, code in ((first, "01.02.01"), (second, "01.02.02"))
        ])
        order.action_sab_release_offer()
        self.assertFalse(order.sab_offer_price_alert)
        first.sab_fixed_purchase_price = 102
        second.sab_fixed_purchase_price = 3
        self.assertEqual(order._sab_offer_price_comparison()["delta_ek"], 0)
        self.assertIn("alert-danger", order.sab_offer_price_alert)
        self.assertIn("Leistungsschalter", order.sab_offer_price_alert)
        second.sab_fixed_purchase_price = 0
        self.assertEqual(order._sab_offer_price_comparison()["missing"], 1)
        self.assertIn("keine Gesamtempfehlung", order.sab_offer_price_alert)
        self.assertNotIn("VK netto", order.sab_offer_price_alert)

    def test_offer_price_alert_header_and_cost_scope(self):
        arch = self.env.ref("sale.view_order_form")._get_combined_arch()
        field, = arch.xpath("//sheet/field[@name='sab_offer_price_alert']")
        self.assertEqual(field.get("readonly"), "1")
        self.assertTrue(field.xpath("following-sibling::div[contains(@class,'oe_title')]"))
        self.assertFalse(self.env["sale.order"]._fields["sab_offer_price_alert"].store)
        self.assertNotIn("sab_offer_price_alert", self.env["sale.order"].with_user(
            self.env.ref("base.public_user")).fields_get(["sab_offer_price_alert"]))
        order = self._order()
        order.write({"sab_material_factor": 1.25, "sab_margin_factor": 1.2,
                     "sab_packaging_factor": 1, "sab_skonto_factor": 1, "sab_rebate_factor": 1,
                     "sab_object_discount_percent": 10, "sab_transport_cost": 40})
        self.env["sab.calculation.item.line"].create({
            "calculation_item_id": self.item_known.id, "product_id": self.aux_product.id,
            "quantity": 10, "optional": True})
        line = self.env["sab.offer.calculation.line"].create({
            "order_id": order.id, "calculation_item_id": self.item_known.id,
            "quantity": 3, "lv_position": "11.01"})
        order.action_sab_release_offer()
        self.aux_product.fixed_purchase_price = 10
        self.assertFalse(order.sab_offer_price_alert)
        self.normal_product.fixed_purchase_price = 110
        data = order._sab_offer_price_comparison()
        self.assertEqual((data["old_ek"], data["new_ek"], data["delta_ek"]), (600, 660, 60))
        self.assertEqual(data["delta_vk"], 81)
        self.assertEqual(line.unit_auxiliary_purchase, 5)
        self.assertIn("alert-danger", order.sab_offer_price_alert)
        order.action_confirm()
        self.assertFalse(order.sab_offer_price_alert)

    def test_offer_price_alert_rejects_unreconciled_frozen_components(self):
        # Synthetic legacy-shaped rows: the original material EK cannot be
        # explained by the remaining snapshot. Do not repair or reprice it.
        order = self._order()
        Line = self.env["sab.offer.calculation.line"]
        incomplete = Line.create({
            "order_id": order.id, "calculation_item_id": self.item_new.id,
            "quantity": 1, "lv_position": "SYN.01",
            "unit_material_purchase": 200,
        })
        excess = Line.create({
            "order_id": order.id, "calculation_item_id": self.item_new.id,
            "quantity": 1, "lv_position": "SYN.02",
            "unit_material_purchase": 80,
        })
        self.assertEqual(incomplete.component_snapshot_ids.unit_purchase_price, 100)
        self.assertEqual(excess.component_snapshot_ids.unit_purchase_price, 100)
        self.assertEqual((incomplete.unit_material_purchase, excess.unit_material_purchase), (200, 80))
        old_net = order.sab_offer_net_total
        old_prices = (incomplete.unit_recommended_net_price, excess.unit_recommended_net_price)
        self.normal_product.fixed_purchase_price = 120
        order.invalidate_recordset(["sab_offer_price_alert"])
        data = order._sab_offer_price_comparison()
        self.assertEqual(data["missing"], 2)
        self.assertEqual((data["old_ek"], data["new_ek"], data["delta_ek"]), (0, 0, 0))
        self.assertIn("keine Gesamtempfehlung", order.sab_offer_price_alert)
        self.assertNotIn("VK netto", order.sab_offer_price_alert)
        self.assertEqual(order.sab_offer_net_total, old_net)
        self.assertEqual((incomplete.unit_material_purchase, excess.unit_material_purchase), (200, 80))
        self.assertEqual((incomplete.unit_recommended_net_price, excess.unit_recommended_net_price), old_prices)
