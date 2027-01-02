"""Isolated evidence value tests; Odoo is deliberately not loaded."""
import ast
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
import unittest

source = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_scope_binding.py'
# Execute the actual pure helper, without importing the ORM registration.
node = next(n for n in ast.parse(source.read_text()).body
            if isinstance(n, ast.FunctionDef) and n.name == 'binding_values')
namespace = {'Fraction': Fraction}
exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), namespace)
binding_values = namespace['binding_values']


class TestScopeBinding(unittest.TestCase):
    def candidate(self, **changes):
        return SimpleNamespace(**dict(dict(scope=(1, 2, 3, 4), requirement_id=5,
                                          incoming_type_id=6, required=Fraction(49, 8)), **changes))

    def test_exact_snapshot(self):
        self.assertEqual(binding_values(self.candidate(), 7, 8), {
            'company_snapshot_id': 1, 'warehouse_snapshot_id': 2,
            'product_snapshot_id': 3, 'uom_snapshot_id': 4,
            'requirement_snapshot_id': 5, 'incoming_type_snapshot_id': 6,
            'location_snapshot_id': 7, 'captured_by_uid': 8,
            'required_snapshot': '49/8',
        })

    def test_invalid_identity(self):
        for value in (0, -1, True, '2', 2.0, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                binding_values(self.candidate(requirement_id=value), 7, 8)
            with self.subTest(value=value), self.assertRaises(ValueError):
                binding_values(self.candidate(), value, 8)
            with self.subTest(value=value), self.assertRaises(ValueError):
                binding_values(self.candidate(), 7, value)

    def test_invalid_scope_or_quantity(self):
        for scope in ((1, 2, 3), (1, 2, 3, 4, 5), (1, 2, False, 4)):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                binding_values(self.candidate(scope=scope), 7, 8)
        for quantity in (Fraction(0), Fraction(-1), 6.125, '6', True):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                binding_values(self.candidate(required=quantity), 7, 8)


if __name__ == '__main__':
    unittest.main(verbosity=2)
