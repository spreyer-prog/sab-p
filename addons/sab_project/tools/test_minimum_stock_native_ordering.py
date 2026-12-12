"""Isolated checks of the actual native order planning function (no ORM)."""
import importlib
from fractions import Fraction
from pathlib import Path
import sys
from types import ModuleType
import unittest

package = ModuleType('_sab_native_ordering_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_native_ordering')


class TestNativeSharedTopup(unittest.TestCase):
    scope = m.Scope(1, 2, 3, 4)

    def plan(self, selected, prior=(), needs=None, minimum=5):
        return m.allocate_shared_topup(self.scope, minimum, needs or {1: 6, 2: 4}, prior, selected)

    def test_batch_selects_exactly_one_owner_independent_of_order(self):
        rows = [(1, 11, True), (2, 9, True)]
        self.assertEqual(self.plan(rows), {1: 11, 2: 4})
        self.assertEqual(self.plan(list(reversed(rows))), {1: 11, 2: 4})

    def test_sequential_rfq_existing_dedicated_topup_not_repeated(self):
        self.assertEqual(self.plan([(1, 11, True)]), {1: 11})
        self.assertEqual(self.plan([(2, 9, True)], [(50, 1, 11)]), {2: 4})
        self.assertEqual(self.plan([(2, 9, True)], [(50, 1, 8)]), {2: 7})

    def test_existing_under_ordered_requirement_is_not_free_supply(self):
        self.assertEqual(self.plan([(2, 9, True)], [(50, 1, 3)]), {2: 9})

    def test_general_supply_only_counts_after_uncovered_project_demand(self):
        self.assertEqual(self.plan([(2, 9, True)], [(50, None, 6)]), {2: 9})
        self.assertEqual(self.plan([(2, 9, True)], [(50, None, 8)]), {2: 7})

    def test_manual_quantity_not_returned_for_mutation(self):
        self.assertEqual(self.plan([(1, 9, False), (2, 9, True)]), {2: 6})
        self.assertEqual(self.plan([(1, 11, False), (2, 9, True)]), {2: 4})
        self.assertEqual(self.plan([(1, 3, False)]), {})

    def test_distinct_prior_lines_and_selected_requirements_are_not_reused(self):
        for prior, selected in (
            ([(50, 1, 11), (50, None, 5)], [(2, 9, True)]),
            ([(50, 1, 11), (51, 1, 5)], [(2, 9, True)]),
            ([(50, 1, 11)], [(1, 11, True)]),
            ([], [(1, 11, True), (1, 11, True)]),
            ([(50, 99, 11)], [(2, 9, True)]),
        ):
            with self.subTest(prior=prior, selected=selected), self.assertRaises(ValueError):
                self.plan(selected, prior)

    def test_never_increase_visible_proposal(self):
        with self.assertRaisesRegex(ValueError, 'erhöht'):
            self.plan([(2, 4, True)])

    def test_fractional_topup_exact_no_packaging_rounding(self):
        self.assertEqual(self.plan([(2, '0.75', True)], [(50, 1, '0.6')],
                                   needs={1: '0.5', 2: '0.25'}, minimum='0.5'),
                         {2: Fraction(13, 20)})

    def test_invalid_quantity_or_flag_fails_closed(self):
        for value in (-1, True, 'NaN', 'Infinity', 0):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.plan([(2, value, True)])
        with self.assertRaises(ValueError):
            self.plan([(2, 9, 1)])

    def test_zero_minimum_keeps_only_need(self):
        self.assertEqual(self.plan([(1, 11, True), (2, 9, True)], minimum=0), {1: 6, 2: 4})


if __name__ == '__main__':
    unittest.main(verbosity=2)
