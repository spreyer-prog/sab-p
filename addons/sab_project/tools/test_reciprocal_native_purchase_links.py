"""Isolated test of the actual preflight allocation-identity invariant."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as N


class ValidationError(Exception):
    pass


source = Path(__file__).resolve().parents[1] / 'models' / 'sab_native_purchase_material_validation.py'
node, = [node for node in ast.parse(source.read_text(encoding='utf-8')).body
         if isinstance(node, ast.FunctionDef) and node.name == '_assert_reciprocal_purchase_links']
namespace = {'ValidationError': ValidationError, '_': lambda message: message}
exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), namespace)
check = namespace['_assert_reciprocal_purchase_links']


class ReciprocalPurchaseLinkTests(unittest.TestCase):
    def setUp(self):
        self.first = N(id=11)
        self.second = N(id=12)
        self.bound = N(id=21, sab_purchase_requirement_id=self.first)
        self.other = N(id=22, sab_purchase_requirement_id=self.second)
        self.manual = N(id=23, sab_purchase_requirement_id=False)
        self.first.odoo_purchase_line_id = self.bound
        self.second.odoo_purchase_line_id = self.other

    def test_correct_distinct_requirements_and_manual(self):
        check([self.bound, self.other, self.manual], [self.first, self.second], [self.bound, self.other])

    def test_missing_inverse(self):
        with self.assertRaises(ValidationError):
            check([self.bound], [], [self.bound])

    def test_wrong_inverse(self):
        self.first.odoo_purchase_line_id = self.other
        with self.assertRaises(ValidationError):
            check([self.bound, self.other], [self.first, self.second], [self.bound, self.other])

    def test_second_inverse_on_bound_line(self):
        self.second.odoo_purchase_line_id = self.bound
        with self.assertRaises(ValidationError):
            check([self.bound], [self.first, self.second], [self.bound])

    def test_unbound_manual_with_inverse(self):
        self.first.odoo_purchase_line_id = self.manual
        with self.assertRaises(ValidationError):
            check([self.manual], [self.first], [])

    def test_duplicate_active_forward_across_orders(self):
        duplicate = N(id=24, sab_purchase_requirement_id=self.first)
        with self.assertRaises(ValidationError):
            check([self.bound], [self.first], [self.bound, duplicate])

    def test_missing_active_forward(self):
        with self.assertRaises(ValidationError):
            check([self.bound], [self.first], [])

    def test_empty_batch(self):
        check([], [], [])

    def test_correct_line_not_blocked_by_unrelated_active_line(self):
        check([self.bound], [self.first], [self.bound, self.other])


if __name__ == '__main__':
    unittest.main()
