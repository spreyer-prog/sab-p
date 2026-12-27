"""Cabinet headings keep manual references without becoming priced LV items."""
from types import SimpleNamespace

from lxml import etree

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools.safe_eval import safe_eval


class TestSabCabinetOfferRows(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "Cabinet row customer"})
        cls.project = cls.env["project.project"].create({
            "name": "Cabinet row project", "partner_id": cls.customer.id,
        })
        cls.item = cls.env["sab.calculation.item"].create({
            "name": "Cabinet row material", "quotation_text": "Materialposition",
            "legacy_time_minutes": 30, "mechanical_factor": 100,
            "wiring_factor": 0, "testing_factor": 0,
        })
        cls.cabinet_product = cls.env["product.product"].create({
            "name": "Existing cabinet master", "sab_is_cabinet_product": True,
        })

    def _order(self):
        return self.env["sale.order"].create({
            "partner_id": self.customer.id, "sab_project_id": self.project.id,
            "sab_calculation_source": "schematic", "sale_order_template_id": False,
        })

    def _line(self, order, **values):
        return self.env["sab.offer.calculation.line"].create({
            "order_id": order.id, **values,
        })

    def _cabinet(self, order, **values):
        return self._line(order, **{
            "line_type": "cabinet", "description": "UV 1", "sequence": 10,
            "lv_position": "01.10", **values,
        })

    def _assert_no_project_position_records(self):
        domain = [("project_id", "=", self.project.id)]
        self.assertFalse(self.env["sab.project.lv.mapping"].search_count(domain))
        self.assertFalse(self.env["sab.project.position.price"].search_count(domain))

    def test_manual_cabinet_lv_survives_create_edit_and_revision(self):
        order = self._order()
        cabinet = self._cabinet(order)
        self._line(order, line_type="cabinet_end", sequence=20)
        self.assertEqual(cabinet.lv_position, "01.10")
        self.assertFalse(cabinet.lv_position_locked)

        # A browser edit supplies only changed fields, without line_type.
        cabinet.write({"lv_position": "01.20", "description": "UV Nord"})
        cabinet.invalidate_recordset(["lv_position", "description"])
        self.assertEqual(cabinet.lv_position, "01.20")
        self.assertEqual(cabinet.description, "UV Nord")

        action = order.action_create_sab_revision()
        revision = self.env["sale.order"].browse(action["res_id"])
        copied = revision.sab_calculation_line_ids.filtered(
            lambda line: line.line_type == "cabinet"
        )
        self.assertEqual(len(copied), 1)
        self.assertEqual(copied.lv_position, "01.20")
        self.assertEqual(copied.description, "UV Nord")
        copied.write({"lv_position": "01.30"})
        self.assertEqual(copied.lv_position, "01.30")
        self.assertEqual(cabinet.lv_position, "01.20")
        self._assert_no_project_position_records()

    def test_cabinet_reference_does_not_allocate_or_spread_lv_ntg(self):
        order = self._order()
        cabinet = self._cabinet(order)
        section = self._line(order, line_type="section", sequence=20,
                             description="Bauteil", lv_position="99.99")
        child = self._line(order, calculation_item_id=self.item.id, sequence=30)
        self._line(order, line_type="section_end", sequence=40)
        direct = self._line(order, calculation_item_id=self.item.id, sequence=50,
                            lv_position="88.88")
        self._line(order, line_type="cabinet_end", sequence=60)

        order.action_sab_release_offer()
        self.assertEqual(cabinet.lv_position, "01.10")
        self.assertFalse(cabinet.is_ntg)
        self.assertEqual(child.parent_section_id, section)
        self.assertEqual(child.parent_cabinet_id, cabinet)
        self.assertEqual(direct.parent_cabinet_id, cabinet)
        for line in section | child | direct:
            self.assertFalse(line.lv_position)
            self.assertFalse(line.is_ntg)
            self.assertFalse(line.sab_project_price_bound)
        self._assert_no_project_position_records()

    def test_existing_product_quantity_and_release_lock_are_preserved(self):
        order = self._order()
        cabinet = self._cabinet(
            order, quantity=3, odoo_product_id=self.cabinet_product.id,
        )
        self._line(order, calculation_item_id=self.item.id, sequence=20)
        self._line(order, line_type="cabinet_end", sequence=30)

        cabinet.write({"description": "UV Bestand", "lv_position": "02.10"})
        order.action_sab_release_offer()
        self.assertEqual(cabinet.quantity, 3)
        self.assertEqual(cabinet.odoo_product_id, self.cabinet_product)
        self.assertEqual(cabinet.line_type, "cabinet")
        self.assertEqual(cabinet.lv_position, "02.10")

        for values in ({"lv_position": "02.20"}, {"description": "Unzulässig"}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                cabinet.write(values)
        cabinet.invalidate_recordset()
        self.assertEqual(cabinet.lv_position, "02.10")
        self.assertEqual(cabinet.description, "UV Bestand")
        self.assertEqual(cabinet.quantity, 3)
        self.assertEqual(cabinet.odoo_product_id, self.cabinet_product)

    def test_cabinet_lv_remains_optional_for_first_schematic_offer(self):
        order = self._order()
        cabinet = self._cabinet(order, lv_position=False)
        self._line(order, calculation_item_id=self.item.id, sequence=20)
        self._line(order, line_type="cabinet_end", sequence=30)

        order.action_sab_release_offer()
        self.assertEqual(order.sab_offer_release_state, "released")
        self.assertFalse(cabinet.lv_position)
        self.assertFalse(cabinet.is_ntg)
        self._assert_no_project_position_records()

    def test_combined_quotation_view_exposes_only_cabinet_name_and_lv(self):
        view = self.env["sale.order"].get_view(
            view_id=self.env.ref("sale.view_order_form").id, view_type="form"
        )
        arch = etree.fromstring(view["arch"].encode())
        field = arch.xpath("//page[@name='sab_calculation']//field[@name='sab_calculation_line_ids']")[0]
        self.assertEqual(field.get("widget"), "sab_calculation_lines")
        columns = field.xpath("list/field")
        scope = {
            "parent_section_id": False, "lv_position_locked": False,
            "sab_project_price_bound": False,
            "sab_purchase_ntg_origin_line_id": False,
            "sab_purchase_ntg_material_line_id": False,
            "parent": SimpleNamespace(sab_calculation_source="schematic", state="draft",
                                      sab_offer_release_state="draft",
                                      sab_purchase_ntg_review=False),
        }
        for kind, expected in (("cabinet", {"lv_position", "description"}), ("cabinet_end", set())):
            scope["line_type"] = kind
            editable = {
                column.get("name") for column in columns
                if column.get("widget") != "handle"
                and not any(safe_eval(column.get(modifier, "False"), scope)
                            for modifier in ("column_invisible", "invisible", "readonly"))
            }
            self.assertEqual(editable, expected)
        for name in ("lv_position", "calculation_item_id", "is_ntg"):
            self.assertIsNone(field.xpath(f"list/field[@name='{name}']")[0].get("optional"))
        description = field.xpath("list/field[@name='description']")[0]
        self.assertEqual(description.get("optional"), "hide")
        self.assertTrue(safe_eval(description.get("required"), dict(scope, line_type="cabinet")))
        ntg = field.xpath("list/field[@name='is_ntg']")[0]
        self.assertEqual(ntg.get("string"), "NTG")
        self.assertEqual(ntg.get("width"), "36px")
        self.assertTrue(safe_eval(field.get("readonly"), {
            "state": "draft", "sab_offer_release_state": "released",
        }))

    def test_purchase_ntg_review_view_preserves_controlled_fields(self):
        view = self.env["sale.order"].get_view(
            view_id=self.env.ref("sale.view_order_form").id, view_type="form"
        )
        arch = etree.fromstring(view["arch"].encode())
        self.assertTrue(arch.xpath("//field[@name='sab_purchase_ntg_review']"))
        field = arch.xpath("//page[@name='sab_calculation']//field[@name='sab_calculation_line_ids']")[0]
        columns = {column.get("name"): column for column in field.xpath("list/field")}
        scope = {
            "parent_section_id": False, "line_type": "item",
            "lv_position_locked": False, "sab_project_price_bound": False,
            "sab_purchase_ntg_origin_line_id": False,
            "sab_purchase_ntg_material_line_id": False,
            "parent": SimpleNamespace(sab_calculation_source="schematic", state="draft",
                                      sab_offer_release_state="draft", sab_purchase_ntg_review=False),
        }

        def evaluate(name, modifier):
            return bool(safe_eval(columns[name].get(modifier, "False"), scope))

        links = ("sab_purchase_ntg_origin_line_id", "sab_purchase_ntg_material_line_id")
        protected = ("calculation_item_id", "odoo_product_id", "quantity", "lv_position", "is_ntg",
                     "sab_position_choice")
        for name in links:
            self.assertTrue(evaluate(name, "column_invisible"))
        for name in protected:
            self.assertFalse(evaluate(name, "readonly"))
        scope["parent"].sab_purchase_ntg_review = True
        for name in links:
            self.assertFalse(evaluate(name, "column_invisible"))
            self.assertTrue(evaluate(name, "readonly"))
        scope["sab_purchase_ntg_material_line_id"] = 123
        for name in protected:
            self.assertTrue(evaluate(name, "readonly"), f"{name}: {columns[name].get('readonly')}")
        scope.update(sab_purchase_ntg_material_line_id=False, line_type="cabinet",
                     sab_purchase_ntg_origin_line_id=12)
        self.assertTrue(evaluate("description", "readonly"))
        for name in ("odoo_product_id", "quantity"):
            self.assertTrue(evaluate(name, "readonly"))
        scope["sab_purchase_ntg_origin_line_id"] = False
        self.assertFalse(evaluate("description", "readonly"))
        scope.update(line_type="item", lv_position_locked=True)
        self.assertTrue(evaluate("lv_position", "readonly"))
        self.assertTrue(evaluate("is_ntg", "readonly"))
        scope.update(lv_position_locked=False, sab_project_price_bound=True)
        self.assertTrue(evaluate("is_ntg", "readonly"))
