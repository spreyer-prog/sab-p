"""Isolated checks for the test fixture, not a real Odoo access test."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


class AccessError(Exception):
    pass


def load_helper():
    path = Path(__file__).resolve().parents[1] / 'tests' / 'material_purchase_test_security.py'
    spec = importlib.util.spec_from_file_location('material_purchase_test_security', path)
    module = importlib.util.module_from_spec(spec)
    odoo = types.ModuleType('odoo')
    exceptions = types.ModuleType('odoo.exceptions')
    exceptions.AccessError = AccessError
    with patch.dict(sys.modules, {'odoo': odoo, 'odoo.exceptions': exceptions}):
        spec.loader.exec_module(module)
    return module


class TestMaterialPurchaseFixture(unittest.TestCase):
    def setUp(self):
        self.helper = load_helper()
        self.env = Mock()
        self.env.__getitem__ = Mock(return_value=Mock())
        self.env.ref.side_effect = lambda name: types.SimpleNamespace(id={
            'sale.model_sale_order': 1, 'sale.model_sale_order_line': 2}[name])
        self.user = types.SimpleNamespace(id=42)
        self.order = Mock()
        self.line = Mock()
        self.order.order_line = Mock()
        self.order.order_line.__getitem__ = Mock(return_value=self.line)
        for record in (self.order, self.line):
            record.with_user.return_value.check_access.side_effect = AccessError

    def test_domains_only_restrict_the_test_actor(self):
        self.helper.restrict_sales_access(self, self.user, self.order)
        rows = [c.args[0] for c in self.env.__getitem__.return_value.create.call_args_list]
        self.assertEqual([r['model_id'] for r in rows], [1, 2])
        for row in rows:
            self.assertEqual(eval(row['domain_force'], {'user': self.user}), [('id', '=', 0)])
            self.assertEqual(eval(row['domain_force'], {'user': types.SimpleNamespace(id=43)}), [])
            self.assertTrue(all(row['perm_' + op] for op in ('read', 'write', 'create', 'unlink')))
            self.assertNotIn('groups', row)  # global rules are AND-ed, not OR-ed with stock rules

    def test_fixture_checks_both_models_and_operations(self):
        self.helper.restrict_sales_access(self, self.user, self.order)
        for record in (self.order, self.line):
            self.assertEqual([c.args[0] for c in record.with_user.return_value.check_access.call_args_list],
                             ['read', 'write'])

    def test_fixture_fails_if_access_is_still_possible(self):
        self.line.with_user.return_value.check_access.side_effect = None
        with self.assertRaises(AssertionError):
            self.helper.restrict_sales_access(self, self.user, self.order)


if __name__ == '__main__':
    unittest.main()
