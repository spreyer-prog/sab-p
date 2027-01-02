"""Isolated pooled coverage tests; no Odoo runtime."""
import importlib
from fractions import Fraction as F
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

package = ModuleType('_sab_pooled_coverage_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_pooled_coverage')


class TestPooledCoverage(unittest.TestCase):
    def setUp(self):
        self.scope = (1, 2, 3, 4)
        self.physical = NS(per_requirement=((10, F(7), F(3), F(4)), (11, F(5), F(0), F(5))),
                           native_free=F(6), unreserved_need=F(9), pooled_deficit=F(3), remaining_free=F(0))
        self.receipt = m.Supply(self.scope, 20, 30, 40, 10, F(2))
        self.draft = m.Supply(self.scope, 21, 31, None, None, F(2))

    def plan(self, confirmed=(), drafts=()):
        return m.project_pooled_coverage(self.scope, self.physical, F(5), confirmed, drafts)

    def test_free_pool_consumed_once_and_draft_separate(self):
        row = self.plan([self.receipt], [self.draft])
        self.assertEqual(row.physical_deficit, 3)
        self.assertEqual(row.confirmed, (1, 0, 5, 0))
        self.assertEqual(row.conditional, (0, 1, 4, 0))
        self.assertEqual(self.plan([self.receipt]).confirmed, row.confirmed)

    def test_dedicated_excess_does_not_cover_other_projects_or_minimum(self):
        self.physical.native_free = F(0)
        self.physical.pooled_deficit = F(9)
        row = self.plan([self.receipt._replace(quantity=F(10))])
        self.assertEqual(row.confirmed, (5, 0, 5, 6))

    def test_multiple_backorders_and_fractional_supply(self):
        row = self.plan([self.receipt, self.receipt._replace(move_id=41, quantity=F(3, 2))])
        self.assertEqual(row.confirmed, (0, F(1, 2), F(9, 2), 0))

    def test_unbound_supply_and_physical_surplus(self):
        self.physical.native_free = F(10)
        self.physical.pooled_deficit = F(0)
        self.physical.remaining_free = F(1)
        row = self.plan([self.receipt._replace(requirement_id=None)])
        self.assertEqual(row.confirmed, (0, 3, 2, 0))

    def test_duplicate_or_cross_state_evidence(self):
        for receipts, drafts in (([self.receipt] * 2, []), ([], [self.draft] * 2),
                                 ([self.receipt], [self.draft._replace(line_id=30)]),
                                 ([self.receipt], [self.draft._replace(order_id=20)]),
                                 ([self.receipt], [self.draft._replace(requirement_id=10)])):
            with self.subTest(receipts=receipts, drafts=drafts), self.assertRaises(ValueError):
                self.plan(receipts, drafts)

    def test_unknown_owner_scope_and_invalid_quantity(self):
        for row in (self.receipt._replace(requirement_id=99), self.receipt._replace(scope=(1, 9, 3, 4)),
                    self.receipt._replace(quantity=F(-1)), self.receipt._replace(quantity=True),
                    self.receipt._replace(move_id=None)):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.plan([row])

    def test_inconsistent_physical_snapshot_rejected(self):
        self.physical.pooled_deficit = F(2)
        with self.assertRaises(ValueError):
            self.plan()

    def test_reader_composes_private_adapters(self):
        line = NS(id=30, exists=Mock(), ensure_one=Mock(), check_access=Mock(), sab_purchase_requirement_id=False)
        line.exists.return_value = line
        env = {'purchase.order.line': NS(browse=Mock(return_value=line))}
        warehouse = NS(id=2, company_id=NS(id=1), env=env)
        product = NS(id=3, uom_id=NS(id=4), product_tmpl_id=NS(check_access=Mock(), sab_minimum_stock_quantity=5))
        receipt = NS(incoming=NS(scope=self.scope, source_id=40, remaining=F(2)), order_id=20, line_id=30)
        rfq = NS(scope=self.scope, order_id=21, line_id=31, requirement_id=None, quantity=F(2))
        modules = {}
        for name, attrs in {
            'sab_minimum_stock_demand_set': {'read_discovered_physical_deficit': Mock(return_value=self.physical)},
            'sab_minimum_stock_native_receipts': {'read_confirmed_native_receipt_evidence': Mock(return_value=[receipt])},
            'sab_minimum_stock_native_rfqs': {'read_native_rfq_commitments': Mock(return_value=[rfq])},
            'sab_minimum_stock_plan': {'Scope': lambda *ids: ids, '_quantity': F},
        }.items():
            mod = ModuleType(package.__name__ + '.' + name)
            for key, value in attrs.items():
                setattr(mod, key, value)
            modules[mod.__name__] = mod
        with patch.dict(sys.modules, modules):
            self.assertEqual(m.read_discovered_pooled_coverage(warehouse, product).conditional, (0, 1, 4, 0))
            line.check_access.assert_called_once_with('read')
            line.sab_purchase_requirement_id = NS(check_access=Mock(), odoo_purchase_line_id=NS(id=99))
            with self.assertRaises(ValueError):
                m.read_discovered_pooled_coverage(warehouse, product)


if __name__ == '__main__':
    unittest.main(verbosity=2)
