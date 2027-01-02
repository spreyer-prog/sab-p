"""Isolated historical purchase receipt tests; no Odoo runtime."""
import importlib.util
from fractions import Fraction as F
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('bound_receipt_history', Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_bound_receipt_history.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestBoundReceiptHistory(unittest.TestCase):
    scope = (1, 2, 3, 4)

    def row(self, identity, kind, qty, origin=None):
        return m.HistoryMove(self.scope, 10, identity, kind, F(qty), origin)

    def plan(self, received, rows, ordered=10):
        return m.reconcile_bound_receipts(self.scope, 10, F(ordered), F(received), rows)

    def test_partial_receipt_multiple_backorders(self):
        rows = [self.row(1, 'receipt', 4), self.row(2, 'incoming', 2), self.row(3, 'incoming', 4)]
        self.assertEqual(self.plan(4, rows), (4, 0, 4, 6, 0, 0))

    def test_cancelled_backorder_is_not_supply(self):
        rows = [self.row(1, 'receipt', 4), self.row(2, 'cancel', 6)]
        self.assertEqual(self.plan(4, rows), (4, 0, 4, 0, 6, 0))

    def test_return_without_replacement(self):
        rows = [self.row(2, 'return', 3, 1), self.row(1, 'receipt', 10)]
        self.assertEqual(self.plan(7, rows), (10, 3, 7, 0, 3, 0))

    def test_return_with_actual_replacement(self):
        rows = [self.row(1, 'receipt', 10), self.row(2, 'return', 3, 1), self.row(3, 'incoming', 3)]
        self.assertEqual(self.plan(7, rows), (10, 3, 7, 3, 0, 0))

    def test_completed_receipt_is_not_future_supply(self):
        self.assertEqual(self.plan(10, [self.row(1, 'receipt', 10)]), (10, 0, 10, 0, 0, 0))

    def test_overdelivery_and_exact_fraction(self):
        rows = [self.row(1, 'receipt', F(21, 2))]
        self.assertEqual(self.plan(F(21, 2), rows), (F(21, 2), 0, F(21, 2), 0, 0, F(1, 2)))

    def test_multiple_returns_cannot_exceed_receipt(self):
        rows = [self.row(1, 'receipt', 4), self.row(2, 'return', 3, 1), self.row(3, 'return', 2, 1)]
        with self.assertRaises(ValueError):
            self.plan(0, rows)

    def test_duplicate_move_or_missing_return_origin(self):
        for rows in ([self.row(1, 'receipt', 4), self.row(1, 'incoming', 6)],
                     [self.row(2, 'return', 1, 99)],
                     [self.row(1, 'receipt', 4), self.row(2, 'return', 1, 1), self.row(3, 'return', 1, 2)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.plan(4, rows)

    def test_reported_receipt_mismatch(self):
        rows = [self.row(1, 'receipt', 10), self.row(2, 'return', 3, 1)]
        with self.assertRaises(ValueError):
            self.plan(10, rows)

    def test_scope_units_and_line_mismatch(self):
        row = self.row(1, 'receipt', 4)
        for bad in (row._replace(scope=(1, 8, 3, 4)), row._replace(scope=(1, 2, 3, 9)), row._replace(line_id=11), row._replace(line_id=True), row._replace(quantity=4), row._replace(quantity=F(-1)), row._replace(kind='issue'), row._replace(origin_id=9)):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                self.plan(4, [bad])


if __name__ == '__main__':
    unittest.main(verbosity=2)
