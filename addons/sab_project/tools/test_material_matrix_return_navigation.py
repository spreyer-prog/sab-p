"""Exercise the actual return action and XML binding, without Odoo."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from xml.etree import ElementTree as ET


class AccessError(Exception):
    pass


root = Path(__file__).resolve().parents[1]
path = root / 'models/sab_sale_order_bom_navigation.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
           and n.name == 'SaleOrderSabBomNavigation')
method = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
              and n.name == 'action_sab_matrix_open_order')
ns = {'AccessError': AccessError, '_': lambda s: s}
exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), ns)
action = ns[method.name]


class Order:
    id = 42
    display_name = 'Synthetic order'

    def __init__(self, internal=True, readable=True, singleton=True):
        self.readable = readable
        self.singleton = singleton
        self.checked = []
        self.env = NS(user=NS(has_group=lambda g: internal and g == 'base.group_user'),
                      ref=self.ref)

    def ref(self, name):
        self.checked.append(name)
        return NS(id=91)

    def ensure_one(self):
        if not self.singleton:
            raise ValueError('singleton required')

    def check_access(self, mode):
        self.checked.append(mode)
        if not self.readable:
            raise AccessError(mode)


class TestReturn(unittest.TestCase):
    def test_explicit_native_view(self):
        order = Order()
        result = action(order)
        self.assertEqual(result['views'], [(91, 'form')])
        self.assertEqual(result['res_id'], 42)
        self.assertEqual(result['res_model'], 'sale.order')
        self.assertEqual(result['target'], 'current')
        self.assertFalse(result['context']['create'])
        self.assertEqual(order.checked, ['read', 'sale.view_order_form'])

    def test_no_access(self):
        for order in (Order(internal=False), Order(readable=False)):
            with self.assertRaises(AccessError):
                action(order)
            self.assertNotIn('sale.view_order_form', order.checked)

    def test_singleton(self):
        with self.assertRaises(ValueError):
            action(Order(singleton=False))

    def test_view(self):
        view = ET.parse(root / 'views/sab_sale_order_bom_navigation_views.xml')
        record = view.find(".//record[@id='sab_sale_order_material_matrix_form']")
        nodes = record.findall(".//header/button[@name='action_sab_matrix_open_order']")
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0].attrib['type'], 'object')
        self.assertEqual(nodes[0].attrib['groups'], 'base.group_user')


if __name__ == '__main__':
    unittest.main()
