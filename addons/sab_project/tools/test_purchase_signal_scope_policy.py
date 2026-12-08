"""Isolated arithmetic test, no Odoo runtime."""
import ast
from decimal import Decimal, localcontext
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_scope.py'
if not path.exists():
    path = Path(__file__).with_name('sab_purchase_signal_scope.py')
tree = ast.parse(path.read_text(encoding='utf-8'))
nodes = [node for node in tree.body if (
    isinstance(node, ast.ImportFrom) and node.module == 'decimal') or (
    isinstance(node, ast.FunctionDef) and node.name == 'reference_quantity')]
namespace = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
reference_quantity = namespace['reference_quantity']


class TestSignalScopePolicy(unittest.TestCase):
    def test_packaging_conversion_and_exact_boundary(self):
        self.assertEqual(reference_quantity(2, 6, 1), Decimal('12'))
        self.assertEqual(reference_quantity(0.1, 3, 1), Decimal('0.3'))
        self.assertEqual(reference_quantity(3, 1, 6), Decimal('0.5'))

    def test_excess_is_not_rounded_away(self):
        self.assertGreater(reference_quantity(1.00001, 12, 1), Decimal('12'))
        self.assertGreater(reference_quantity(2, 1, 3) * 3, Decimal('1.99'))
        with localcontext() as context:
            context.prec = 3
            self.assertGreater(reference_quantity(1.00001, 12, 1), Decimal('12'))

    def test_recurring_quotient_is_not_rounded_down(self):
        self.assertGreater(reference_quantity(1, 1, 3), Decimal('0.' + '3' * 50))

    def test_invalid_factors_and_quantities(self):
        for args in ((0, 1, 1), (-1, 1, 1), (1, 0, 1), (1, 1, 0),
                     (1, -2, 1), (1, 1, float('inf')), (float('nan'), 1, 1),
                     (True, 1, 1), (None, 1, 1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                reference_quantity(*args)


if __name__ == '__main__':
    unittest.main(verbosity=2)
