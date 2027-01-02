import unittest
from pathlib import Path
from runpy import run_path

distribute = run_path(str(Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_move_distribution.py'))['_entry_move_distribution']


class DistributionTests(unittest.TestCase):
    def test_partial_spans_two_moves(self):
        self.assertEqual(distribute([(20, 4), (10, 2)], 3, 6, 1), {10: 2, 20: 1})

    def test_full(self):
        self.assertEqual(distribute([(10, 2), (20, 4)], 6, 6, 1), {10: 2, 20: 4})

    def test_zero_on_other_line(self):
        self.assertEqual(distribute([(10, 2), (20, 4)], 0, 6, 1), {10: 0, 20: 0})

    def test_remaining_second_move_zero(self):
        self.assertEqual(distribute([(10, 2), (20, 4)], 1, 6, 1), {10: 1, 20: 0})

    def test_fractional(self):
        self.assertEqual(distribute([(10, .1), (20, .2)], .3, .30000000000000004, .1), {10: .1, 20: .2})

    def test_single_excess_preserved(self):
        self.assertEqual(distribute([(10, 6)], 7, 6, 1), {10: 7})

    def test_multiple_excess_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Überlieferung'):
            distribute([(10, 2), (20, 4)], 7, 6, 1)

    def test_missing_and_duplicate(self):
        for demands in ([], [(1, 3), (1, 3)], [(1, 0), (2, 6)]):
            with self.subTest(demands=demands), self.assertRaises(ValueError):
                distribute(demands, 3, 6, 1)

    def test_unreconciled_demand(self):
        for demand in (5, 7):
            with self.subTest(demand=demand), self.assertRaisesRegex(ValueError, 'Restbewegungen'):
                distribute([(1, demand)], 3, 6, 1)

    def test_invalid_values(self):
        for raw in (-1, float('nan'), float('inf'), .3):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                distribute([(1, 6)], raw, 6, 1)
        for step in (0, -1, float('nan'), float('inf')):
            with self.subTest(step=step), self.assertRaises(ValueError):
                distribute([(1, 6)], 2, 6, step)

    def test_allocation_conservation(self):
        for delivered in range(10):
            with self.subTest(delivered=delivered):
                result = distribute([(30, 2), (10, 4), (20, 3)], delivered, 9, 1)
                self.assertEqual(sum(result.values()), delivered)
                self.assertTrue(all(result[k] <= v for k, v in [(30, 2), (10, 4), (20, 3)]))


if __name__ == '__main__':
    unittest.main()
