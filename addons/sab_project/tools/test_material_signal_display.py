"""Isolated contracts for article-signal display (not an Odoo approval test)."""
import ast
from pathlib import Path
import unittest
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]


class TestMaterialSignalDisplay(unittest.TestCase):
    def test_readonly_live_fields_follow_the_effective_product(self):
        source = (ROOT / 'models/sab_material_signal_visibility.py').read_text()
        tree = ast.parse(source)
        models = [node for node in tree.body if isinstance(node, ast.ClassDef)]
        self.assertEqual(len(models), 3)
        for model in models:
            assignments = {node.targets[0].id: node.value for node in model.body
                           if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
            for field in ('sab_purchase_signal', 'sab_purchase_max_quantity'):
                call = assignments[field]
                keywords = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
                self.assertTrue(keywords['readonly'])
                self.assertFalse(keywords.get('store', False))
                self.assertTrue(keywords['related'].endswith('.product_tmpl_id.' + field))
        self.assertIn('line.odoo_product_id or line.product_id.odoo_product_id', source)
        self.assertNotIn('def write(', source)
        self.assertNotIn('def create(', source)

    def test_extension_is_loaded(self):
        source = (ROOT / '__init__.py').read_text()
        self.assertIn('from .models import sab_material_signal_visibility', source)
        self.assertGreater(source.index('from .models import sab_material_signal_visibility'),
                           source.index('from .models import sab_bom_material_technical_audit'))

    def test_signal_is_visible_in_four_material_lists(self):
        material = etree.parse(str(ROOT / 'views/sab_bom_material_control_views.xml'))
        supplier = etree.parse(str(ROOT / 'wizard/sab_supplier_choice_wizard_views.xml'))
        lists = [
            material.xpath("//record[@id='sab_material_group_list']//list")[0],
            material.xpath("//field[@name='sab_material_group_ids']/list")[0],
            material.xpath("//xpath[@expr=\"//field[@name='line_ids']/list/field[@name='quantity']\"]")[0],
            supplier.xpath("//record[@id='view_sab_supplier_choice_wizard_form']//list")[0],
        ]
        for node in lists:
            with self.subTest(view=node.tag, line=node.sourceline):
                badges = node.xpath("./field[@name='sab_purchase_signal']")
                self.assertEqual(len(badges), 1)
                badge = badges[0]
                self.assertEqual(badge.get('widget'), 'badge')
                self.assertEqual(badge.get('readonly'), '1')
                self.assertIsNone(badge.get('optional'))
                for color, state in [('success', 'green'), ('warning', 'yellow'), ('danger', 'red')]:
                    self.assertEqual(badge.get('decoration-' + color), f"sab_purchase_signal == '{state}'")
                limit = node.xpath("./field[@name='sab_purchase_max_quantity']")
                self.assertEqual(len(limit), 1)
                self.assertEqual(limit[0].get('invisible'), "sab_purchase_signal != 'yellow'")
                self.assertEqual(limit[0].get('readonly'), '1')


if __name__ == '__main__':
    unittest.main()
