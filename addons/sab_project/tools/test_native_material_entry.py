"""Exercise the actual catalog routing methods without an Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / 'models' / 'sab_native_stock_extra.py'
VIEW = ROOT / 'views' / 'sab_odoo_purchase_bridge_views.xml'


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


class Store:
    def __init__(self):
        self.created = []

    def create(self, values):
        self.created.append(values)
        return SimpleNamespace(id=11, _name='sab.native.stock.extra')


class NativeOrder:
    def __init__(self, suite=True, state='draft', allowed=True):
        self.id = 7
        self.sab_is_suite_order = suite
        self.state = state
        self.allowed = allowed
        self.store = Store()
        self._sab_check_order_vendor = Mock()
        self.env = {'sab.native.stock.extra': self.store}
        self.native = []
        self.access = []

    def ensure_one(self):
        return self

    def check_access(self, mode):
        self.access.append(mode)
        if not self.allowed:
            raise AccessError('write denied')

    def _sab_check_purchase_action_user(self):
        if not self.allowed:
            raise AccessError('purchasing denied')

    def action_add_from_catalog(self):
        self.native.append('catalog')
        return {'res_model': 'product.product'}

    def _update_order_line_info(self, *args, **kwargs):
        self.native.append((args, kwargs))
        return 42


class NativeLine:
    def __init__(self, order, owner=None):
        self.order_id = owner
        self.env = SimpleNamespace(context={'order_id': order.id})
        class Environment(dict):
            pass
        self.env = Environment({'purchase.order': SimpleNamespace(browse=lambda _id: order)})
        self.env.context = {'order_id': order.id}

    def __bool__(self):
        return self.order_id is not None


def candidate_class(name, base, methods):
    tree = ast.parse(MODEL.read_text(encoding='utf-8'))
    source = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    extracted = ast.parse('class Candidate(Base):\n    pass\n')
    extracted.body[0].body = [node for node in source.body if isinstance(node, ast.FunctionDef)
                              and node.name in methods]
    assert {node.name for node in extracted.body[0].body} == set(methods)
    ctx = {'Base': base, '_': lambda value: value, 'ValidationError': ValidationError}
    exec(compile(ast.fix_missing_locations(extracted), str(MODEL), 'exec'), ctx)
    return ctx['Candidate']


class TestMaterialEntry(unittest.TestCase):
    def setUp(self):
        self.Order = candidate_class('PurchaseOrderSabFreeStock', NativeOrder,
                                     ('action_sab_add_material', 'action_add_from_catalog',
                                      '_update_order_line_info'))
        self.Line = candidate_class('PurchaseOrderLineSabFreeStock', NativeLine,
                                    ('action_sab_add_material_from_list',))

    def test_native_catalog_opens_unclassified_dialog_for_suite_order(self):
        order = self.Order()
        action = order.action_add_from_catalog()
        order._sab_check_order_vendor.assert_called_once_with()
        self.assertEqual(action['res_model'], 'sab.native.stock.extra')
        self.assertEqual(action['target'], 'new')
        self.assertEqual(order.store.created, [{'order_id': 7, 'price_unit': 0.0, 'usage': False}])
        self.assertEqual(order.native, [])

    def test_inconsistent_vendor_blocks_both_material_entries(self):
        order = self.Order()
        order._sab_check_order_vendor.side_effect = ValidationError('vendor mismatch')
        for action in (order.action_add_from_catalog, self.Line(order).action_sab_add_material_from_list):
            with self.assertRaisesRegex(ValidationError, 'vendor mismatch'):
                action()
        self.assertEqual(order.store.created, [])

    def test_catalog_mutations_cannot_bypass_classification(self):
        order = self.Order()
        for quantity in (0, 3):
            with self.subTest(quantity=quantity), self.assertRaisesRegex(ValidationError, 'Materialverwendung'):
                order._update_order_line_info(9, quantity)
        self.assertEqual(order.native, [])
        self.assertEqual(order.store.created, [])

    def test_normal_purchase_catalog_remains_native(self):
        order = self.Order(suite=False)
        self.assertEqual(order.action_add_from_catalog()['res_model'], 'product.product')
        self.assertEqual(order._update_order_line_info(9, 3, section_id=4, child_field='order_line', test=True), 42)
        self.assertEqual(order.native, ['catalog', ((9, 3), {'section_id': 4, 'child_field': 'order_line', 'test': True})])

    def test_draft_and_role_checks_still_apply(self):
        for state in ('sent', 'purchase', 'cancel'):
            order = self.Order(state=state)
            with self.subTest(state=state), self.assertRaises(ValidationError):
                order.action_add_from_catalog()
            self.assertEqual(order.store.created, [])
        order = self.Order(allowed=False)
        with self.assertRaises(AccessError):
            order.action_add_from_catalog()
        with self.assertRaises(AccessError):
            order._update_order_line_info(9, 3)

    def test_list_routes_to_exact_order_and_rejects_mixed_scope(self):
        order = self.Order()
        self.assertEqual(self.Line(order).action_sab_add_material_from_list()['res_model'], 'sab.native.stock.extra')
        self.assertEqual(self.Line(order, owner=order).action_sab_add_material_from_list()['res_model'], 'sab.native.stock.extra')
        with self.assertRaises(ValidationError):
            self.Line(order, owner=self.Order()).action_sab_add_material_from_list()
        self.assertEqual(len(order.store.created), 2)

    def test_xml_routes_only_suite_draft_to_explicit_dialog(self):
        root = ET.parse(VIEW).getroot()
        for suffix in ("create[@name='add_product_control']", "button[@name='action_add_from_catalog']"):
            expr = "//field[@name='order_line']/list/control/" + suffix
            nodes = [node for node in root.iter('xpath') if node.get('expr') == expr and node.get('position') == 'attributes']
            self.assertEqual(len(nodes), 1)
            invisible = nodes[0].find("attribute[@name='invisible']")
            self.assertEqual(invisible.get('add'), 'parent.sab_is_suite_order')
            self.assertEqual(invisible.get('separator'), ' or ')
        button, = [node for node in root.iter('button') if node.get('name') == 'action_sab_add_material_from_list']
        self.assertEqual(button.get('invisible'), "not parent.sab_is_suite_order or parent.state != 'draft'")
        self.assertEqual(button.get('context'), "{'order_id': parent.id}")
        self.assertEqual(button.get('groups'), 'sab_project.group_sab_purchasing')


if __name__ == '__main__':
    unittest.main()
