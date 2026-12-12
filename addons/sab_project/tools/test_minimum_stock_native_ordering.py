"""Isolated checks of the actual native order planning function (no ORM)."""
import importlib
from fractions import Fraction
from pathlib import Path
import sys
from types import ModuleType
from typing import NamedTuple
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


class History(NamedTuple):
    received: Fraction
    returned: Fraction
    net_received: Fraction
    open_incoming: Fraction
    uncovered_order: Fraction
    excess_order: Fraction


class Evidence(NamedTuple):
    scope: tuple
    history: History


class TestVerifiedOpenIncoming(unittest.TestCase):
    scope = (1, 2, 3, 4)

    def evidence(self, values, scope=None):
        return Evidence(scope or self.scope, History(*map(Fraction, values)))

    def test_wholly_open_bound_and_unbound(self):
        for bound in (False, True):
            self.assertEqual(m._verified_open_incoming(self.scope, self.evidence((0, 0, 0, 5, 0, 0)), bound), 5)

    def test_unbound_full_return_counts_only_replacement(self):
        self.assertEqual(m._verified_open_incoming(self.scope, self.evidence((5, 5, 0, 5, 0, 0)), False), 5)

    def test_unbound_full_return_without_replacement_rejected(self):
        with self.assertRaises(ValueError):
            m._verified_open_incoming(self.scope, self.evidence((5, 5, 0, 0, 5, 0)), False)

    def test_bound_history_remains_blocked(self):
        with self.assertRaises(ValueError):
            m._verified_open_incoming(self.scope, self.evidence((5, 5, 0, 5, 0, 0)), True)

    def test_positive_net_and_excess_and_wrong_scope_remain_blocked(self):
        for values in ((5, 2, 3, 2, 0, 0), (5, 5, 0, 6, 0, 1)):
            with self.assertRaises(ValueError):
                m._verified_open_incoming(self.scope, self.evidence(values), False)
        with self.assertRaises(ValueError):
            m._verified_open_incoming(self.scope, self.evidence((5, 5, 0, 5, 0, 0), (1, 9, 3, 4)), False)


class TestReservedReceiptReconciliation(unittest.TestCase):
    def test_exact_partial(self):
        m._reconcile_reserved_receipts(
            {(10, 1): Fraction(3)}, {1: Fraction(3), 2: Fraction(0)},
            [(10, 'receipt', 1, 'receipt', Fraction(3)), (None, None, 1, 'reserve', Fraction(3))],
            Fraction(3))

    def test_empty(self):
        m._reconcile_reserved_receipts({}, {1: Fraction(0)}, [], Fraction(0))

    def test_split_reservation(self):
        m._reconcile_reserved_receipts(
            {(10, 1): Fraction(3), (11, 1): Fraction(2)}, {1: Fraction(5)},
            [(10, 'receipt', 1, 'receipt', Fraction(3)), (11, 'receipt', 1, 'receipt', Fraction(2)),
             (None, None, 1, 'reserve', Fraction(2)), (None, None, 1, 'reserve', Fraction(3))],
            Fraction(5))

    def test_wrong_owner(self):
        with self.assertRaises(ValueError):
            m._reconcile_reserved_receipts(
                {(10, 1): Fraction(3)}, {1: Fraction(3), 2: Fraction(0)},
                [(10, 'receipt', 1, 'receipt', Fraction(3)), (None, None, 2, 'reserve', Fraction(3))],
                Fraction(3))

    def test_duplicates_missing_and_mismatch(self):
        good = [(10, 'receipt', 1, 'receipt', Fraction(3)), (None, None, 1, 'reserve', Fraction(3))]
        for rows, stock in (
            (good + good[:1], Fraction(3)), (good[1:], Fraction(3)),
            (good[:1], Fraction(3)), (good, Fraction(4)),
            (good + [(None, None, 1, 'release', Fraction(1))], Fraction(3)),
            (good + [(None, None, 1, 'reserve', Fraction(1))], Fraction(3)),
            (good + [(None, None, 1, 'receipt', Fraction(1))], Fraction(3)),
        ):
            with self.subTest(rows=rows, stock=stock), self.assertRaises(ValueError):
                m._reconcile_reserved_receipts({(10, 1): Fraction(3)}, {1: Fraction(3)}, rows, stock)


if __name__ == '__main__':
    unittest.main(verbosity=2)
