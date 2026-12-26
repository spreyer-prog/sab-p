"""Isolated aggregate policy tests; no ORM or production data."""
from decimal import Decimal, localcontext
from fractions import Fraction
import importlib.util
from pathlib import Path
import unittest


path = Path(__file__).resolve().parents[1] / 'models/sab_purchase_signal_aggregate.py'
spec = importlib.util.spec_from_file_location('sab_signal_aggregate', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
SignalDemand = module.SignalDemand
aggregate = module.aggregate_signal_demand


def row(line=1, quantity='6', **changes):
    values = dict(company_id=1, order_id=2, line_id=line, product_id=3,
                  reference_uom_id=4, signal='yellow', maximum='10',
                  reference_quantity=quantity)
    return SignalDemand(**{**values, **changes})


class TestSignalAggregate(unittest.TestCase):
    def test_split_below_limit_requires_approval_for_whole_group(self):
        group = aggregate([row(1), row(2)])[(1, 2, 3)]
        self.assertEqual(group.total, 12)
        self.assertEqual(group.line_ids, (1, 2))
        self.assertEqual(group.required_role, 'purchasing_manager')

    def test_inclusive_limit_and_order_independence(self):
        rows = [row(3, '4'), row(1, '6')]
        self.assertEqual(aggregate(rows), aggregate(reversed(rows)))
        self.assertIsNone(aggregate(rows)[(1, 2, 3)].required_role)

    def test_exact_sum_even_with_low_decimal_precision(self):
        with localcontext() as context:
            context.prec = 2
            rows = [row(1, '9.999999999999999999'), row(2, '0.000000000000000002')]
            group = aggregate(rows)[(1, 2, 3)]
            self.assertEqual(group.total, Fraction(Decimal('10.000000000000000001')))
            self.assertEqual(group.required_role, 'purchasing_manager')

    def test_isolation_by_order_company_and_variant(self):
        rows = [row(1), row(2, order_id=5), row(3, order_id=6, company_id=9),
                row(4, product_id=7)]
        self.assertEqual(len(aggregate(rows)), 4)
        self.assertTrue(all(group.required_role is None for group in aggregate(rows).values()))

    def test_green_red_and_empty(self):
        self.assertEqual(aggregate([]), {})
        groups = aggregate([row(1, '100', signal='green', maximum=None),
                            row(2, '0.1', signal='red', product_id=7, maximum=None)])
        self.assertIsNone(groups[(1, 2, 3)].required_role)
        self.assertEqual(groups[(1, 2, 7)].required_role, 'management')

    def test_invalid_quantity_or_limit_fails(self):
        for value in (0, -1, True, None, 'NaN', 'Infinity', 'bad'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                aggregate([row(quantity=value)])
            with self.subTest(limit=value), self.assertRaises(ValueError):
                aggregate([row(maximum=value)])

    def test_inconsistent_membership_or_rule_fails(self):
        for second in (row(1), row(2, reference_uom_id=5), row(2, maximum=11),
                       row(2, signal='red'), row(2, company_id=9),
                       row(2, signal='unknown'), row(2, product_id=False)):
            with self.subTest(second=second), self.assertRaises(ValueError):
                aggregate([row(1), second])


if __name__ == '__main__':
    unittest.main(verbosity=2)
