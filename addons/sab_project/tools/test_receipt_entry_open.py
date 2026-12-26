import ast
import unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path
from runpy import run_path


SOURCE = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_entry.py'
functions = [n for n in ast.parse(SOURCE.read_text()).body
             if isinstance(n, ast.FunctionDef)
             and n.name in ('_checked_entry_quantities', '_entry_quantities_and_kind')]
namespace = {'Decimal': Decimal, 'InvalidOperation': InvalidOperation,
             '_entry_grid_quantity': run_path(str(SOURCE.with_name('sab_receipt_move_distribution.py')))['_entry_grid_quantity']}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), 'exec'), namespace)
check = namespace['_entry_quantities_and_kind']


class TestOpenReceiptEntry(unittest.TestCase):
    def setUp(self):
        self.rows = [(10, 4, 1), (20, 1, 1), (30, 0, 1)]

    def test_complete_excludes_closed(self):
        self.assertEqual(check(self.rows, [(10, 4), (20, 1)]),
                         ({10: 4, 20: 1, 30: 0}, 'full'))

    def test_partial(self):
        self.assertEqual(check(self.rows, [(10, 2), (20, 0)]),
                         ({10: 2, 20: 0, 30: 0}, 'partial'))

    def test_confirmed_excess_does_not_cover_another_line(self):
        self.assertEqual(check(self.rows, [(10, 5), (20, 0)],
                               confirmed_overdelivery_ids=[10]),
                         ({10: 5, 20: 0, 30: 0}, 'partial'))

    def test_closed_missing_duplicate_and_zero_are_rejected(self):
        for entries in ([(10, 4), (20, 1), (30, 0)], [(10, 4), (30, 1)],
                        [(10, 4)], [(10, 1), (10, 2)], [(10, 0), (20, 0)]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                check(self.rows, entries)

    def test_invalid_or_unconfirmed_quantities(self):
        for qty in (-1, 4.5, 5, float('nan'), float('inf')):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                check(self.rows, [(10, qty), (20, 1)])

    def test_fractional_full_and_partial(self):
        self.assertEqual(check([(10, 1.25, 0.01)], [(10, 1.25)])[1], 'full')
        self.assertEqual(check([(10, 1.25, 0.01)], [(10, 1.24)])[1], 'partial')

    def test_closed_confirmation_rejected(self):
        with self.assertRaises(ValueError):
            check(self.rows, [(10, 4), (20, 1)], confirmed_overdelivery_ids=[30])


if __name__ == '__main__':
    unittest.main()
