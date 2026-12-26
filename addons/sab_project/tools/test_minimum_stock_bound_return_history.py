"""Synthetic project receipt/return journal checks; no Odoo runtime."""
import importlib.util
from fractions import Fraction as F
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_free_stock_history.py'
if not path.exists():
    path = Path(__file__).with_name('bound_reconcile.py')
spec = importlib.util.spec_from_file_location('sab_bound_return_history', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class BoundReturnHistory(unittest.TestCase):
    def setUp(self):
        self.receipts = {(10, 1): F(11), (20, 2): F(4)}
        self.splits = {(10, 1): F(6), (20, 2): F(4)}
        self.journal = [(10, 'receipt', 1, 'receipt', F(11)),
                        (None, None, 1, 'reserve', F(6)),
                        (20, 'receipt', 2, 'receipt', F(4)),
                        (None, None, 2, 'reserve', F(4))]

    def verify(self, returns, journal, reserved, on_hand, *, receipts=None, splits=None, free=None):
        return m._reconcile_reserved_receipts(
            self.receipts if receipts is None else receipts, reserved, journal, F(on_hand),
            expected_free=free, expected_bound_returns=returns,
            receipt_splits=self.splits if splits is None else splits)

    def test_free_share_return_keeps_project_reservation(self):
        self.assertEqual(self.verify({(11, 1): (10, F(2))}, self.journal + [
            (11, 'return_issue', None, 'issue', F(2))], {1: F(6), 2: F(4)}, 13), F(3))

    def test_project_return_releases_only_own_reservation(self):
        self.assertEqual(self.verify({(21, 2): (20, F(1))}, self.journal + [
            (21, 'return_release', 2, 'release', F(1)),
            (21, 'return_issue', None, 'issue', F(1))], {1: F(6), 2: F(3)}, 14), F(5))

    def test_repeated_returns_cross_free_project_boundary_and_replacement(self):
        returns = {(11, 1): (10, F(4)), (12, 1): (10, F(3))}
        journal = self.journal + [(11, 'return_issue', None, 'issue', F(4)),
            (12, 'return_release', 1, 'release', F(2)), (12, 'return_issue', None, 'issue', F(3)),
            (13, 'receipt', 1, 'receipt', F(7)), (None, None, 1, 'reserve', F(2))]
        self.assertEqual(self.verify(returns, journal, {1: F(6), 2: F(4)}, 15,
            receipts=self.receipts | {(13, 1): F(7)}), F(5))

    def test_full_return_and_replacement(self):
        journal = self.journal + [(11, 'return_release', 1, 'release', F(6)),
            (11, 'return_issue', None, 'issue', F(11)), (12, 'receipt', 1, 'receipt', F(11)),
            (None, None, 1, 'reserve', F(6))]
        self.assertEqual(self.verify({(11, 1): (10, F(11))}, journal, {1: F(6), 2: F(4)}, 15,
            receipts=self.receipts | {(12, 1): F(11)}), F(5))

    def test_missing_duplicate_or_wrong_release_and_issue(self):
        returns = {(21, 2): (20, F(1))}
        issue = (21, 'return_issue', None, 'issue', F(1))
        release = (21, 'return_release', 2, 'release', F(1))
        for extra in ([issue], [release], [release, release, issue], [release, issue, issue],
                      [(21, 'return_release', 1, 'release', F(1)), issue],
                      [release, (21, 'return_issue', None, 'issue', F(2))]):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.verify(returns, self.journal + extra, {1: F(6), 2: F(3)}, 14)

    def test_wrong_release_of_free_share_rejected_even_if_balance_matches(self):
        with self.assertRaises(ValueError):
            self.verify({(11, 1): (10, F(1))}, self.journal + [
                (11, 'return_release', 1, 'release', F(1)),
                (11, 'return_issue', None, 'issue', F(1))], {1: F(5), 2: F(4)}, 14)

    def test_release_must_belong_to_correct_return_event(self):
        # Totals alone match, but the first return is entirely free stock.
        returns = {(11, 1): (10, F(4)), (12, 1): (10, F(3))}
        with self.assertRaises(ValueError):
            self.verify(returns, self.journal + [
                (11, 'return_release', 1, 'release', F(2)),
                (11, 'return_issue', None, 'issue', F(4)),
                (12, 'return_issue', None, 'issue', F(3))], {1: F(4), 2: F(4)}, 8)

    def test_missing_split_foreign_origin_and_overreturn(self):
        for returns, splits in (({(21, 2): (20, F(1))}, {}),
                                ({(21, 2): (10, F(1))}, self.splits),
                                ({(21, 2): (20, F(5))}, self.splits),
                                ({(21, 2): (20, F(1)), (21, 1): (10, F(1))}, self.splits)):
            with self.subTest(returns=returns, splits=splits), self.assertRaises(ValueError):
                self.verify(returns, self.journal, {1: F(6), 2: F(4)}, 15, splits=splits)

    def test_project_and_explicit_free_return_are_distinct(self):
        free = {(30, 'receipt', 'receipt'): F(3), (31, 'return_issue', 'issue'): F(1)}
        journal = self.journal + [(30, 'receipt', None, 'receipt', F(3)),
            (31, 'return_issue', None, 'issue', F(1)), (11, 'return_issue', None, 'issue', F(1))]
        self.assertEqual(self.verify({(11, 1): (10, F(1))}, journal,
            {1: F(6), 2: F(4)}, 16, free=free), F(6))

    def test_no_return_unchanged(self):
        self.assertEqual(m._reconcile_reserved_receipts(self.receipts, {1: F(6), 2: F(4)},
            self.journal, F(15)), F(5))


if __name__ == '__main__':
    unittest.main()
