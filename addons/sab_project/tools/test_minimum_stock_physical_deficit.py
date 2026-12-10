"""Isolated arithmetic and adapter composition tests, not ORM integration."""
import importlib
from fractions import Fraction as F
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
import sys
import unittest
from unittest.mock import Mock, patch

package = ModuleType('_sab_physical_deficit_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_physical_deficit')


class TestPhysicalDeficit(unittest.TestCase):
    def setUp(self):
        self.quant = NS(on_hand=F(10), native_reserved=F(4), native_free=F(6), scope=(1, 2, 3, 4))
        self.match = NS(matched_requirements=((10, F(3)),), unrelated=F(1), differences=())
        self.audit = NS(row_count=0, balances=(), unowned_ids=())
        self.demands = [(10, F(7)), (11, F(5))]

    def plan(self):
        return m.reconcile_physical_deficit(self.quant, self.match, self.audit, self.demands)

    def test_native_reservations_not_double_counted_and_free_pool_used_once(self):
        result = self.plan()
        self.assertEqual(result.per_requirement, ((10, 7, 3, 4), (11, 5, 0, 5)))
        self.assertEqual(result[1:], (6, 9, 3, 0))
        self.demands.reverse()
        self.assertEqual(self.plan(), result)

    def test_exact_fractions_and_surplus(self):
        self.demands = [(10, F(13, 4)), (11, F(1, 3))]
        self.assertEqual(self.plan()[1:], (6, F(7, 12), 0, F(65, 12)))

    def test_zero_balance_legacy_history_is_not_clearance(self):
        for audit in (NS(row_count=2, balances=(((10, 'pcs'), F(0)),), unowned_ids=()),
                      NS(row_count=1, balances=(), unowned_ids=(7,))):
            self.audit = audit
            with self.assertRaises(ValueError):
                self.plan()

    def test_mismatch_and_unaccounted_native_reservation(self):
        self.match.differences = ((1, F(4), F(3)),)
        with self.assertRaises(ValueError):
            self.plan()
        self.match.differences = ()
        self.match.unrelated = F(0)
        with self.assertRaises(ValueError):
            self.plan()

    def test_unknown_duplicate_and_excessive_native_reservation(self):
        for rows in (((99, F(3)),), ((10, F(1)), (10, F(2))), ((11, F(6)),)):
            self.match.matched_requirements = rows
            with self.assertRaises(ValueError):
                self.plan()

    def test_negative_or_inconsistent_stock_not_clamped(self):
        for free in (F(-1), F(7)):
            self.quant.native_free = free
            with self.assertRaises(ValueError):
                self.plan()

    def test_duplicate_empty_and_invalid_demands(self):
        for rows in ([], [(10, F(7)), (10, F(5))], [(10, F(0))], [(True, F(7))], [(10, 7)]):
            self.demands = rows
            with self.assertRaises(ValueError):
                self.plan()

    def test_adapter_uses_explicit_scope_and_expected_revision(self):
        env = object()
        warehouse, product = NS(env=env), NS(env=env)
        requirement = NS(env=env)
        current = NS(candidate=NS(scope=self.quant.scope, requirement_id=10, required=F(7)))
        adapters = {
            'sab_minimum_stock_native_quants': ('read_native_quant_evidence', self.quant),
            'sab_minimum_stock_reservation_audit': ('read_legacy_reservation_audit', self.audit),
            'sab_minimum_stock_reservation_match': ('read_native_reservation_match', self.match),
            'sab_minimum_stock_scope_current': ('read_current_requirement_scope', current),
        }
        modules, calls = {}, {}
        for name, (method, result) in adapters.items():
            mod = ModuleType(package.__name__ + '.' + name)
            calls[name] = Mock(return_value=result)
            setattr(mod, method, calls[name])
            modules[mod.__name__] = mod
        with patch.dict(sys.modules, modules):
            result = m.read_scoped_physical_deficit(warehouse, product, [(requirement, 2)])
            self.assertEqual(result[1:], (6, 4, 0, 2))
            calls['sab_minimum_stock_scope_current'].assert_called_once_with(requirement, 2)
            calls['sab_minimum_stock_native_quants'].assert_called_once_with(warehouse, product)
            calls['sab_minimum_stock_reservation_match'].assert_called_once_with(warehouse, product)
            calls['sab_minimum_stock_reservation_audit'].assert_called_once_with(product)
            current.candidate.scope = (1, 9, 3, 4)
            with self.assertRaises(ValueError):
                m.read_scoped_physical_deficit(warehouse, product, [(requirement, 2)])
            with self.assertRaises(ValueError):
                m.read_scoped_physical_deficit(warehouse, product, [(NS(env=object()), 2)])
            self.assertEqual(calls['sab_minimum_stock_reservation_match'].call_count, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
