"""Isolated discovery contract tests; ORM doubles, not Odoo integration."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_demand_set.py'
if not path.exists():
    path = Path(__file__).with_name('sab_minimum_stock_demand_set.py')
spec = importlib.util.spec_from_file_location('demand_set', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestDemandSet(unittest.TestCase):
    def setUp(self):
        self.env = Mock()
        self.env.is_superuser.return_value = False
        self.env.user.has_group.return_value = True
        self.env.companies.ids = [1]
        company = Mock(id=1)
        self.warehouse = Mock(id=2, env=self.env, company_id=company)
        self.product = Mock(id=3, env=self.env, company_id=False, uom_id=NS(id=4))
        self.model, self.bindings, self.revisions = Mock(), Mock(), Mock()
        # Use a small mapping environment rather than mocking __getitem__.
        class Env(dict):
            pass
        env = Env({'sab.purchase.requirement': self.model,
                   'sab.minimum.stock.scope.binding': self.bindings,
                   'sab.minimum.stock.scope.revision': self.revisions})
        env.is_superuser = self.env.is_superuser
        env.user, env.companies = self.env.user, self.env.companies
        self.warehouse.env = self.product.env = env
        self.model.with_context.return_value = self.model
        self.model.sudo.return_value = self.model
        self.model.search.return_value = type('Rows', (), {'ids': [10, 11], '__len__': lambda self: 2})()
        self.model.search_count.return_value = 2
        self.records = {i: Mock(id=i) for i in (10, 11)}
        self.model.browse.side_effect = self.records.__getitem__
        self.bindings.with_context.return_value.sudo.return_value.search.side_effect = [NS(id=20), NS(id=21)]
        self.revisions.with_context.return_value.sudo.return_value.search.side_effect = [NS(revision_no=2), False]
        self.current = Mock(side_effect=lambda req, rev: NS(candidate=NS(scope=NS(
            company_id=1, warehouse_id=2 if req.id == 10 else 9, product_id=3, uom_id=4))))

    def collect(self):
        return m.collect_scope_requirements(self.warehouse, self.product,
            access_error=PermissionError, validation_error=ValueError, read_current=self.current)

    def test_discovers_all_and_validates_other_warehouse(self):
        self.assertEqual(self.collect(), ((self.records[10], 2),))
        self.assertEqual(self.current.call_count, 2)
        domain = self.model.search.call_args.args[0]
        self.assertIn(('state', 'in', ('open', 'ordered')), domain)
        self.assertIn(('optional', '=', False), domain)
        self.model.search_count.assert_called_once_with(domain)

    def test_hidden_requirement_blocks_before_evidence(self):
        self.model.search_count.return_value = 3
        with self.assertRaises(PermissionError):
            self.collect()
        self.current.assert_not_called()
        self.model.browse.assert_not_called()

    def test_missing_binding_blocks(self):
        self.bindings.with_context.return_value.sudo.return_value.search.side_effect = [False]
        with self.assertRaises(ValueError):
            self.collect()
        self.current.assert_not_called()

    def test_stale_other_warehouse_blocks(self):
        first = self.current.side_effect(self.records[10], 2)
        self.current.side_effect = [first, ValueError('stale')]
        with self.assertRaises(ValueError):
            self.collect()

    def test_wrong_role_blocks_before_search(self):
        self.warehouse.env.user.has_group.return_value = False
        with self.assertRaises(PermissionError):
            self.collect()
        self.model.search.assert_not_called()

    def test_wrong_unit_blocks(self):
        self.current.side_effect = None
        self.current.return_value = NS(candidate=NS(scope=NS(
            company_id=1, warehouse_id=2, product_id=3, uom_id=5)))
        with self.assertRaises(ValueError):
            self.collect()


if __name__ == '__main__':
    unittest.main(verbosity=2)
