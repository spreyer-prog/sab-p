"""Isolated checks for EK change previews; no Odoo runtime."""
import ast
from pathlib import Path
import unittest
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
class TestMaterialCostPreviewContract(unittest.TestCase):
    def test_two_deltas_are_computed(self):
        tree = ast.parse((ROOT / "models/sab_bom_material_wizards.py").read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MaterialEdit")
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_compute_preview")
        body = ast.unparse(method)
        for field in ("wizard.offer_delta_ek", "wizard.edit_delta_ek",
                      "wizard.offer_delta_percent", "wizard.edit_delta_percent"):
            self.assertIn(field, body)
    def test_visible_in_form_and_on_each_line(self):
        doc = etree.parse(str(ROOT / "views/sab_bom_material_control_views.xml"))
        form = doc.xpath("//record[@id='sab_material_edit_form']")[0]
        names = set(form.xpath(".//field/@name"))
        for field in ("base_ek", "offer_delta_ek", "offer_delta_percent",
                      "edit_delta_ek", "edit_delta_percent", "before_line_ek",
                      "after_line_ek", "line_delta_ek"):
            self.assertIn(field, names)

if __name__ == "__main__":
    unittest.main(verbosity=2)
