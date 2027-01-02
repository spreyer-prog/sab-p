"""Isolated scoped replenishment tests; not an Odoo integration test."""
from decimal import localcontext
from fractions import Fraction
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models/sab_minimum_stock_plan.py'
spec = importlib.util.spec_from_file_location('sab_minimum_stock_plan', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestMinimumStockPlan(unittest.TestCase):
    scope = m.Scope(1, 2, 3, 4)

    def plan(self, demands=(), incoming=(), requested=(), free=0, minimum=5):
        s = self.scope
        return m.plan_minimum_stock([m.Balance(s, free, minimum)], demands,
                                    incoming, requested)[s]

    def test_two_requirements_share_one_budget(self):
        rows = [m.Demand(self.scope, 9, 6), m.Demand(self.scope, 2, 6)]
        p = self.plan(rows, requested=[9, 2])
        self.assertEqual((p.shortage, p.top_up, p.owner_id), (12, 5, 2))
        self.assertEqual(p.shortage + p.top_up, 17)
        self.assertEqual(p, self.plan(reversed(rows), requested=[2, 9]))

    def test_only_explicit_owner_is_eligible(self):
        rows = [m.Demand(self.scope, 1, 6), m.Demand(self.scope, 2, 6)]
        self.assertIsNone(self.plan(rows).owner_id)
        self.assertEqual(self.plan(rows, requested=[2]).owner_id, 2)

    def test_native_incoming_covers_minimum_only_after_shortages(self):
        rows = [m.Demand(self.scope, 1, 12)]
        for remaining, expected in ((5, 5), (12, 5), (14, 3), (17, 0), (20, 0)):
            with self.subTest(remaining=remaining):
                p = self.plan(rows, [m.Incoming(self.scope, 'native', 5, remaining)], [1])
                self.assertEqual(p.top_up, expected)
                self.assertEqual(p.owner_id, 1 if expected else None)

    def test_free_stock_not_subtracted_twice(self):
        p = self.plan([m.Demand(self.scope, 1, 12)], free=3)
        self.assertEqual((p.projected_free, p.top_up), (3, 2))

    def test_scope_isolation(self):
        s = self.scope
        others = [m.Scope(9, 2, 3, 4), m.Scope(1, 9, 3, 4), m.Scope(1, 2, 9, 4)]
        p = m.plan_minimum_stock([m.Balance(x, 0, 5) for x in [s] + others],
                                 [m.Demand(s, 1, 0)],
                                 [m.Incoming(x, 'native', i, 50) for i, x in enumerate(others, 1)], [1])
        self.assertEqual((p[s].top_up, p[s].owner_id), (5, 1))
        self.assertTrue(all(p[x].top_up == 0 for x in others))

    def test_partial_receipt_and_return_use_remaining_not_original_quantity(self):
        # Inputs describe outstanding physical shortage and future receipt only.
        for shortage, remaining, free, expected in ((4, 9, 0, 0), (4, 4, 0, 5), (6, 4, 0, 5), (0, 0, 5, 0)):
            with self.subTest(shortage=shortage, remaining=remaining, free=free):
                p = self.plan([m.Demand(self.scope, 1, shortage)],
                              [m.Incoming(self.scope, 'native', 1, remaining)], [1], free=free)
                self.assertEqual(p.top_up, expected)

    def test_distinct_legacy_and_native_receipts(self):
        p = self.plan(incoming=[m.Incoming(self.scope, 'legacy', 1, 2),
                                m.Incoming(self.scope, 'native', 1, 3)])
        self.assertEqual((p.incoming, p.top_up), (5, 0))

    def test_zero_minimum_never_adds_quantity(self):
        p = self.plan([m.Demand(self.scope, 1, 6)], requested=[1], minimum=0)
        self.assertEqual((p.top_up, p.owner_id), (0, None))

    def test_fractional_quantities_exact(self):
        with localcontext() as ctx:
            ctx.prec = 2
            p = self.plan([m.Demand(self.scope, 1, '0.123456789')],
                          [m.Incoming(self.scope, 'native', 1, '0.223456789')],
                          [1], free='0.1', minimum='0.3')
        self.assertEqual(p.top_up, Fraction(1, 10))

    def test_duplicate_rows_and_requests_rejected(self):
        s = self.scope
        d = m.Demand(s, 1, 6)
        r = m.Incoming(s, 'native', 1, 7)
        for args in (([d, d], [], []), ([d], [r, r], []), ([d], [], [1, 1]), ([d], [], [99])):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.plan(*args)

    def test_missing_scope_or_conflicting_unit_rejected(self):
        s = self.scope
        other = s._replace(uom_id=9)
        b = m.Balance(s, 0, 5)
        for balances in ([b, b], [b, m.Balance(other, 0, 5)]):
            with self.assertRaises(ValueError):
                m.plan_minimum_stock(balances, [], [])
        with self.assertRaises(ValueError):
            self.plan([m.Demand(other, 1, 6)])
        with self.assertRaises(ValueError):
            self.plan(incoming=[m.Incoming(other, 'native', 1, 5)])

    def test_invalid_quantities_and_identities_rejected(self):
        for value in (-1, True, None, 'NaN', 'Infinity', 'bad'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.plan(free=value)
            with self.assertRaises(ValueError):
                self.plan([m.Demand(self.scope, 1, value)])
            with self.assertRaises(ValueError):
                self.plan(incoming=[m.Incoming(self.scope, 'native', 1, value)])
        for identity in (0, -1, True, '1'):
            with self.assertRaises(ValueError):
                self.plan([m.Demand(self.scope, identity, 6)])
        with self.assertRaises(ValueError):
            self.plan(incoming=[m.Incoming(self.scope, 'unknown', 1, 5)])
        alias = self.scope._replace(company_id=True)
        with self.assertRaises(ValueError):
            self.plan([m.Demand(alias, 1, 6)])
        with self.assertRaises(ValueError):
            self.plan(incoming=[m.Incoming(alias, 'native', 1, 5)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
