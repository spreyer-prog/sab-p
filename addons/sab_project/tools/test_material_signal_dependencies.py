"""Static regressions for reverse dependency paths; not an Odoo runtime test."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / 'models/sab_material_signal_visibility.py'
CONTROL = ROOT / 'models/sab_bom_material_control.py'


def class_fields(source, name):
    cls = next(node for node in ast.parse(source).body
               if isinstance(node, ast.ClassDef) and node.name == name)
    return {node.targets[0].id: node.value for node in cls.body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}


class TestMaterialSignalDependencies(unittest.TestCase):
    def test_line_paths_include_native_and_fallback(self):
        fields = class_fields(MODEL.read_text(), 'MaterialSignalBomLine')
        for name in ('sab_purchase_signal', 'sab_purchase_max_quantity'):
            options = {kw.arg: ast.literal_eval(kw.value) for kw in fields[name].keywords}
            self.assertEqual(set(options['depends']), {
                'sab_signal_product_id', 'odoo_product_id.product_tmpl_id.' + name,
                'product_id.odoo_product_id.product_tmpl_id.' + name,
            })
            self.assertFalse(options.get('store', False))
            self.assertTrue(options['readonly'])

    def test_group_paths_follow_both_source_relations(self):
        fields = class_fields(MODEL.read_text(), 'MaterialSignalGroup')
        for name in ('sab_purchase_signal', 'sab_purchase_max_quantity'):
            options = {kw.arg: ast.literal_eval(kw.value) for kw in fields[name].keywords}
            self.assertEqual(set(options['depends']), {
                'odoo_product_id', 'line_ids.odoo_product_id.product_tmpl_id.' + name,
                'line_ids.product_id.odoo_product_id.product_tmpl_id.' + name,
            })
            self.assertFalse(options.get('store', False))
            self.assertTrue(options['readonly'])

    def test_group_compute_tracks_legacy_product_remapping(self):
        tree = ast.parse(CONTROL.read_text())
        group = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                     and node.name == 'MaterialGroup')
        method = next(node for node in group.body if isinstance(node, ast.FunctionDef)
                      and node.name == '_compute_values')
        depends = next(node for node in method.decorator_list if isinstance(node, ast.Call)
                       and isinstance(node.func, ast.Attribute) and node.func.attr == 'depends')
        self.assertIn('line_ids.product_id.odoo_product_id',
                      {ast.literal_eval(arg) for arg in depends.args})


if __name__ == '__main__':
    unittest.main()
