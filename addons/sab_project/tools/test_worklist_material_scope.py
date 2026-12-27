"""Synthetic regression for exact mandatory material coverage in the buying queue."""
import ast
from pathlib import Path
import unittest
from math import isfinite

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_area_workflow.py'
source = ast.parse(path.read_text(encoding='utf-8'))
helper = next(node for node in source.body if isinstance(node, ast.FunctionDef)
              and node.name == '_worklist_scope_issue_ids')
namespace = {'isfinite': isfinite}
exec(compile(ast.Module(body=[helper], type_ignores=[]), str(path), 'exec'), namespace)
issues = namespace['_worklist_scope_issue_ids']


class TestWorklistMaterialScope(unittest.TestCase):
    def test_exact_coverage(self):
        self.assertEqual(issues([(1, 2), (2, 5)], [(2, 5), (1, 2)]), set())

    def test_covered_first_line_does_not_hide_missing_second(self):
        self.assertEqual(issues([(1, 2), (2, 5)], [(1, 2)]), {2})

    def test_quantity_mismatch_and_orphan(self):
        self.assertEqual(issues([(1, 2), (2, 5)], [(1, 3), (3, 5)]), {1, 2, 3})

    def test_duplicate_demand_is_not_complete(self):
        self.assertEqual(issues([(1, 2)], [(1, 1), (1, 1)]), {1})

    def test_invalid_or_zero_quantity(self):
        for quantity in (0, -1, float('nan'), float('inf')):
            with self.subTest(quantity=quantity):
                self.assertEqual(issues([(1, 2)], [(1, quantity)]), {1})
                self.assertEqual(issues([(1, quantity)], [(1, 2)]), {1})

    def test_rounding_and_empty_scope(self):
        self.assertEqual(issues([(1, 2.001)], [(1, 2.0010000001)]), set())
        self.assertEqual(issues([], []), set())
        self.assertEqual(issues([], [(1, 2)]), {1})


if __name__ == '__main__':
    unittest.main()
