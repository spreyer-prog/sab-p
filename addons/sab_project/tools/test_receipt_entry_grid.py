"""Regression of actual entry functions and direct move distribution; no Odoo runtime."""
import ast
import unittest
from decimal import Decimal
from pathlib import Path
from runpy import run_path

SOURCE = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_entry.py'
distribution = run_path(str(SOURCE.with_name('sab_receipt_move_distribution.py')))
_entry_grid_quantity = distribution['_entry_grid_quantity']
_entry_move_distribution = distribution['_entry_move_distribution']
functions = [node for node in ast.parse(SOURCE.read_text()).body
             if isinstance(node, ast.FunctionDef) and node.name in (
                 '_checked_entry_quantities', '_entry_quantities_and_kind',
                 '_entry_overdelivery_quantity')]
namespace = {'_entry_grid_quantity': _entry_grid_quantity}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), 'exec'), namespace)
check = namespace['_entry_quantities_and_kind']
raw_check = namespace['_checked_entry_quantities']
excess = namespace['_entry_overdelivery_quantity']


class GridRegression(unittest.TestCase):
    def test_rounding_noise_open(self):
        self.assertEqual(check([(1, .1+.2, .1)], [(1,.3)]), ({1:.3},'full'))

    def test_rounding_noise_input(self):
        self.assertEqual(check([(1,.3,.1)],[(1,.1+.2)]),({1:.3},'full'))

    def test_rounding_noise_open_below(self):
        self.assertEqual(check([(1,.7-.4,.1)],[(1,.3)]),({1:.3},'full'))

    def test_partial_and_closed(self):
        self.assertEqual(check([(1,.1+.2,.1),(2,0,.1)],[(1,.2)]),({1:.2,2:0},'partial'))

    def test_true_excess_needs_confirmation(self):
        with self.assertRaisesRegex(ValueError,'Überlieferung'):
            check([(1,.1+.2,.1)],[(1,.4)])
        self.assertEqual(check([(1,.1+.2,.1)],[(1,.4)],confirmed_overdelivery_ids=[1]),({1:.4},'full'))

    def test_positive_invalid_zero_and_fraction_rejected(self):
        for v in (1e-12, .301, -.1, float('nan'), float('inf')):
            with self.subTest(v=v), self.assertRaises(ValueError):
                check([(1,.3,.1)],[(1,v)])

    def test_large_quantity_real_fraction_rejected(self):
        with self.assertRaises(ValueError):
            check([(1,1000000000,1)],[(1,1000000000.0001)])

    def test_invalid_open_even_closed_rows_rejected(self):
        for v in (-.1,float('nan'),.00000000001,.001):
            with self.subTest(v=v), self.assertRaises(ValueError):
                check([(1,.3,.1),(2,v,.1)],[(1,.3)])

    def test_duplicate_closed_open_rejected(self):
        with self.assertRaises(ValueError):
            check([(1,.3,.1),(1,0,.1)],[(1,.3)])

    def test_actual_distribution_matches_entry(self):
        q,k=check([(1,.1+.2,.1)],[(1,.3)])
        self.assertEqual(k,'full')
        self.assertEqual(_entry_move_distribution([(20,.2),(10,.1)],q[1],.1+.2,.1),{10:.1,20:.2})

    def test_tiny_grid_rejects_half_step(self):
        with self.assertRaises(ValueError):
            _entry_grid_quantity(1.5e-10,1e-10)
        self.assertEqual(_entry_grid_quantity(1e-10,1e-10),Decimal('1e-10'))

    def test_normal_behavior(self):
        self.assertEqual(raw_check([(10,4,1),(20,1,1),(30,0,1)],[(10,2),(20,0),(30,0)]),{10:2,20:0,30:0})
        self.assertEqual(check([(10,4,1),(20,1,1),(30,0,1)],[(10,5),(20,0)],confirmed_overdelivery_ids=[10]),({10:5,20:0,30:0},'partial'))
        with self.assertRaises(ValueError):
            check([(10,4,1),(20,1,1),(30,0,1)],[(10,0),(20,0)])

    def test_excess_display_matches_booking(self):
        self.assertEqual(excess(.1+.2,.3,.1),0)
        self.assertEqual(excess(.3,.7-.4,.1),0)
        self.assertEqual(excess(.4,.1+.2,.1),.1)
        self.assertEqual(excess(.301,.3,.1),0)


if __name__ == '__main__':
    unittest.main()
