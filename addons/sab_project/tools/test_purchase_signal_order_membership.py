"""Isolated SQL/quantity contract; not a PostgreSQL concurrency test."""
import ast
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
from pathlib import Path
import unittest

base = Path(__file__).resolve().parents[1] / 'models'
namespace = dict(Decimal=Decimal, InvalidOperation=InvalidOperation, Fraction=Fraction)
for filename, names in [('sab_purchase_signal_locking.py', {'_TABLES', 'lock_rows'}),
                        ('sab_purchase_signal_order_membership.py', {'lock_order_line_membership', 'exact_reference_quantity'}),
                        ('sab_purchase_signal_aggregate.py', {'_positive'})]:
    path = base / filename
    tree = ast.parse(path.read_text(encoding='utf-8'))
    nodes = [node for node in tree.body if (
        isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in names for target in node.targets)) or (
        isinstance(node, ast.FunctionDef) and node.name in names)]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
lock_membership = namespace['lock_order_line_membership']
convert = namespace['exact_reference_quantity']
positive = namespace['_positive']


class Cursor:
    def __init__(self, *results):
        self.results = iter(results)
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))

    def fetchall(self):
        return next(self.results)


class TestOrderMembership(unittest.TestCase):
    def test_head_before_all_lines_including_notes(self):
        cr = Cursor([(2,), (5,)], [(9, 5), (10, 2)])
        self.assertEqual(lock_membership(cr, [5, 2, 5]), ((9, 5), (10, 2)))
        self.assertEqual(cr.calls, [
            ('SELECT id FROM purchase_order WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [(2, 5)]),
            ('SELECT id, order_id FROM purchase_order_line WHERE order_id IN %s ORDER BY id FOR UPDATE NOWAIT', [(2, 5)]),
        ])

    def test_empty_and_missing_order(self):
        cr = Cursor()
        self.assertEqual(lock_membership(cr, []), ())
        self.assertEqual(cr.calls, [])
        with self.assertRaises(ValueError):
            lock_membership(Cursor([]), [2])

    def test_bad_membership_fails_closed(self):
        for rows in [[(3, 5)], [(3, 2), (3, 2)], [(4, 2), (3, 2)], [(0, 2)]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                lock_membership(Cursor([(2,)], rows), [2])

    def test_exact_conversion_and_aggregation_input(self):
        with localcontext() as context:
            context.prec = 2
            third = convert('1', '1', '3')
            self.assertEqual(third, Fraction(1, 3))
            self.assertEqual(sum(positive(third) for _ in range(3)), 1)
            self.assertGreater(convert('1.000000000000000001', 1, 1), 1)
            self.assertEqual(convert(2, 6, 1), 12)

    def test_invalid_conversion(self):
        for args in [(0, 1, 1), (1, 0, 1), (1, 1, 0), (1, 1, -1), ('NaN', 1, 1), (True, 1, 1)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                convert(*args)
        for value in (Fraction(0), Fraction(-1)):
            with self.assertRaises(ValueError):
                positive(value)


if __name__ == '__main__':
    unittest.main(verbosity=2)
