"""Isolated UoM revision tests; no Odoo runtime is required."""
import ast
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_uom_revision.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
nodes = [node for node in tree.body if (
    isinstance(node, ast.FunctionDef) and node.name == 'next_uom_revision'
) or (isinstance(node, ast.Assign) and any(
    isinstance(target, ast.Name) and target.id == '_SCOPE_FIELDS' for target in node.targets
))]
namespace = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
next_uom_revision = namespace['next_uom_revision']


class TestUomRevisionPolicy(unittest.TestCase):
    def test_factor_restoration(self):
        before = {'relative_uom_id': 3, 'relative_factor': 6}
        self.assertEqual(next_uom_revision(1, before, {'relative_factor': 8}), 2)
        self.assertEqual(next_uom_revision(2, {**before, 'relative_factor': 8},
                                          {'relative_factor': 6}), 3)

    def test_parent_restoration(self):
        self.assertEqual(next_uom_revision(1, {'relative_uom_id': 3}, {'relative_uom_id': 4}), 2)
        self.assertEqual(next_uom_revision(2, {'relative_uom_id': 4}, {'relative_uom_id': 3}), 3)

    def test_no_op_or_unrelated_edit(self):
        before = {'relative_uom_id': 3, 'relative_factor': 6}
        for updates in ({}, {'relative_factor': 6.0}, {'relative_uom_id': 3}, {'name': 'New'}):
            self.assertIsNone(next_uom_revision(4, before, updates))

    def test_empty_parent_and_old_revision(self):
        self.assertIsNone(next_uom_revision(1, {'relative_uom_id': False}, {'relative_uom_id': None}))
        self.assertEqual(next_uom_revision(0, {'relative_uom_id': False}, {'relative_uom_id': 3}), 2)
