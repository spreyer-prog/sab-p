"""Synthetic native commission release/issue reconciliation, no Odoo runtime."""
import importlib.util
from fractions import Fraction as F
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_free_stock_history.py'
spec = importlib.util.spec_from_file_location('sab_commission_history', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class CommissionHistory(unittest.TestCase):
    def setUp(self):
        self.receipts = {(10, 1): F(11)}
        self.rows = [(10, 'receipt', 1, 'receipt', F(11)),
                     (None, None, 1, 'reserve', F(6))]

    def verify(self, rows, reserved, stock, expected):
        return m._reconcile_reserved_receipts(self.receipts, reserved, self.rows + rows, F(stock),
                                              expected_commissions=expected)

    def test_completed_commission_preserves_free_minimum(self):
        self.assertEqual(self.verify([(20, 'commission_release', 1, 'release', F(6)),
                                      (20, 'commission_issue', 1, 'issue', F(6))],
                                     {1: F(0)}, 5, {(20, 1): F(6)}), F(5))

    def test_two_partial_commissions(self):
        self.assertEqual(self.verify([(20, 'commission_release', 1, 'release', F(2)),
                                      (20, 'commission_issue', 1, 'issue', F(2)),
                                      (21, 'commission_release', 1, 'release', F(3)),
                                      (21, 'commission_issue', 1, 'issue', F(3))],
                                     {1: F(1)}, 6, {(20, 1): F(2), (21, 1): F(3)}), F(5))

    def test_mixed_return_and_commission(self):
        journal = self.rows + [(20, 'commission_release', 1, 'release', F(3)),
            (20, 'commission_issue', 1, 'issue', F(3)), (11, 'return_issue', None, 'issue', F(2))]
        self.assertEqual(m._reconcile_reserved_receipts(self.receipts, {1: F(3)}, journal, F(6),
            expected_bound_returns={(11, 1): (10, F(2))}, receipt_splits={(10, 1): F(6)},
            expected_commissions={(20, 1): F(3)}), F(3))

    def test_incomplete_duplicate_wrong_quantity_and_wrong_owner(self):
        release = (20, 'commission_release', 1, 'release', F(2))
        issue = (20, 'commission_issue', 1, 'issue', F(2))
        for rows in ([release], [issue], [issue, release], [release, release, issue],
                     [release, issue, issue], [release, (20, 'commission_issue', 1, 'issue', F(1))],
                     [release, (20, 'commission_issue', 2, 'issue', F(2))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.verify(rows, {1: F(4), 2: F(0)}, 9, {(20, 1): F(2)})

    def test_unknown_move_and_overissue_rejected(self):
        for expected, qty in (({}, 2), ({(20, 1): F(7)}, 7), ({(20, 2): F(2)}, 2),
                              ({(10, 1): F(2)}, 2), ({(20, 1): F(2), (20, 2): F(2)}, 2)):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                self.verify([(20, 'commission_release', 1, 'release', F(qty)),
                             (20, 'commission_issue', 1, 'issue', F(qty))],
                            {1: F(4), 2: F(0)}, 9, expected)

    def test_native_quant_must_match(self):
        with self.assertRaises(ValueError):
            self.verify([(20, 'commission_release', 1, 'release', F(6)),
                         (20, 'commission_issue', 1, 'issue', F(6))],
                        {1: F(0)}, 11, {(20, 1): F(6)})


if __name__ == '__main__':
    unittest.main()
