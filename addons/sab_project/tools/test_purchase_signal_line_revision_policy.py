"""Isolated calculation test; not an Odoo runtime test."""
import ast
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_line_revision.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
nodes = [node for node in tree.body if (
    isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in (
        '_SCOPE_FIELDS', '_RELATIONAL_FIELDS') for target in node.targets)) or (
    isinstance(node, ast.FunctionDef) and node.name == 'next_line_revision')]
namespace = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
next_line_revision = namespace['next_line_revision']


class TestLineRevisionPolicy(unittest.TestCase):
    before = {'order_id': 1, 'product_id': 2, 'product_qty': 5.0,
              'product_uom_id': 3, 'display_type': False}

    def test_each_scope_field_changes_revision(self):
        for updates in ({'order_id': 2}, {'product_id': 3}, {'product_qty': 6},
                        {'product_uom_id': 4}, {'display_type': 'line_note'}):
            self.assertEqual(next_line_revision(4, self.before, updates), 5)

    def test_no_op_or_unrelated_edit(self):
        for updates in ({}, {'price_unit': 10}, dict(self.before), {'display_type': None}):
            self.assertIsNone(next_line_revision(4, self.before, updates))

    def test_restoration_increments_again(self):
        revision = next_line_revision(1, self.before, {'product_qty': 6})
        self.assertEqual(next_line_revision(revision, {**self.before, 'product_qty': 6},
                                           {'product_qty': 5}), 3)

    def test_multiple_changes_increment_only_once(self):
        self.assertEqual(next_line_revision(1, self.before, {'product_qty': 6, 'product_id': 3}), 2)
