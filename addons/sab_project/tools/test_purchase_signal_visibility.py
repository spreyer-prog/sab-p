"""Isolated traffic-light visibility and management-role load contracts.

This tests real module XML and Python sources, not Odoo's running database.
"""
import ast
from pathlib import Path
import unittest
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]


class TestPurchaseSignalVisibility(unittest.TestCase):
    def test_management_groups_are_loaded_before_admin_bootstrap(self):
        manifest = ast.literal_eval((ROOT / "__manifest__.py").read_text())
        data = manifest["data"]
        self.assertIn("security/sab_purchase_signal_security.xml", data)
        self.assertLess(data.index("security/sab_purchase_signal_security.xml"),
                        data.index("data/sab_system_admin_bootstrap.xml"))
        security = etree.parse(str(ROOT / "security/sab_purchase_signal_security.xml"))
        self.assertEqual(set(security.xpath("/odoo/record/@id")),
                         {"group_sab_purchasing_manager", "group_sab_management"})

    def test_system_administrator_has_both_business_roles(self):
        code = (ROOT / "models/sab_system_admin_bootstrap.py").read_text()
        tree = ast.parse(code)
        admin_method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                            and n.name == "_sab_bootstrap_system_admins")
        method = ast.unparse(admin_method)
        self.assertIn("sab_project.group_sab_purchasing_manager", method)
        self.assertIn("sab_project.group_sab_management", method)
        self.assertIn("base.group_system", method)

    def test_traffic_signal_is_visible_in_both_purchasing_views(self):
        xml = etree.parse(str(ROOT / "views/sab_odoo_purchase_bridge_views.xml"))
        views = {
            "view_sab_purchase_requirement_list_standard_purchase",
            "view_sab_purchase_requirement_form_standard_purchase",
            "view_sab_standard_purchase_order_form",
        }
        for view_id in views:
            nodes = xml.xpath("//record[@id='%s']" % view_id)
            self.assertEqual(len(nodes), 1)
            fields = nodes[0].xpath(".//field[@name='sab_purchase_signal']")
            self.assertEqual(len(fields), 1, view_id)
            self.assertEqual(fields[0].get("widget"), "badge")
            self.assertEqual(fields[0].get("decoration-danger"),
                             "sab_purchase_signal == 'red'")

    def test_purchase_line_reads_product_master_traffic_signal(self):
        model = (ROOT / "models/sab_odoo_purchase_bridge.py").read_text()
        self.assertIn('related="product_id.product_tmpl_id.sab_purchase_signal"', model)
        self.assertIn('related="odoo_product_id.product_tmpl_id.sab_purchase_signal"', model)


if __name__ == "__main__":
    unittest.main(verbosity=2)
