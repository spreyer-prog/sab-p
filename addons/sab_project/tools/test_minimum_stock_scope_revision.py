import ast
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
import unittest

source = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_scope_binding.py'
nodes = [n for n in ast.parse(source.read_text()).body
         if (isinstance(n, ast.FunctionDef) and n.name in ('binding_values', 'revision_values'))
         or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_SCOPE_SNAPSHOT_FIELDS' for t in n.targets))]
namespace = {'Fraction': Fraction}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), namespace)
binding_values = namespace['binding_values']
revision_values = namespace['revision_values']


class TestScopeRevision(unittest.TestCase):
    def candidate(self, **changes):
        return SimpleNamespace(**dict(dict(scope=(1, 2, 3, 4), requirement_id=5,
                                          incoming_type_id=6, required=Fraction(49, 8)), **changes))

    def setUp(self):
        self.previous = binding_values(self.candidate(), 7, 8)

    def revise(self, candidate=None, location=7, current=0, expected=0, reason='Lagerwechsel', binding=9):
        return revision_values(self.previous, candidate or self.candidate(), location, 10,
                               binding, current, expected, reason)

    def test_change_and_return_preserve_original(self):
        initial = self.previous.copy()
        changed = self.revise(self.candidate(scope=(1, 12, 3, 4), incoming_type_id=16), location=17)
        self.assertEqual(changed['revision_no'], 1)
        self.assertEqual(changed['binding_snapshot_id'], 9)
        self.assertEqual(changed['captured_by_uid'], 10)
        self.assertEqual(changed['warehouse_snapshot_id'], 12)
        self.assertEqual(self.previous, initial)
        self.previous = changed
        restored = self.revise(current=1, expected=1)
        self.assertEqual(restored['revision_no'], 2)
        self.assertEqual(restored['warehouse_snapshot_id'], 2)

    def test_product_and_quantity_changes(self):
        result = self.revise(self.candidate(scope=(1, 2, 13, 4), required=Fraction(1, 3)), reason=' Artikelwechsel ')
        self.assertEqual((result['product_snapshot_id'], result['required_snapshot'], result['reason']), (13, '1/3', 'Artikelwechsel'))

    def test_unchanged_or_stale_rejected(self):
        with self.assertRaises(ValueError):
            self.revise()
        for expected in (-1, 1, True, '0', None):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                self.revise(location=17, expected=expected)

    def test_invalid_reason_or_binding(self):
        for reason in ('', '  ', 'a'*1001, None):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                self.revise(location=17, reason=reason)
        for binding in (0, True, '9'):
            with self.subTest(binding=binding), self.assertRaises(ValueError):
                self.revise(location=17, binding=binding)

    def test_cross_company_and_requirement_rejected(self):
        for candidate in (self.candidate(scope=(11, 2, 3, 4)), self.candidate(requirement_id=15)):
            with self.assertRaises(ValueError):
                self.revise(candidate)


if __name__ == '__main__':
    unittest.main(verbosity=2)
