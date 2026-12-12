"""Isolated rule-revision calculation; not an Odoo ORM test."""
import ast
from pathlib import Path
import unittest


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_revision.py'
if not path.exists():
    path = Path(__file__).with_name('sab_purchase_signal_revision.py')
tree = ast.parse(path.read_text(encoding='utf-8'))
nodes = [node for node in tree.body if (
    isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == '_RULE_FIELDS'
                                         for target in node.targets)) or (
    isinstance(node, ast.FunctionDef) and node.name == 'next_revision')]
namespace = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
next_revision = namespace['next_revision']


class TestSignalRevisionPolicy(unittest.TestCase):
    before = {'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 10,
              'uom_id': 1, 'company_id': False}

    def test_no_op_or_unrelated_edit(self):
        for updates in ({}, {'name': 'new'}, dict(self.before)):
            self.assertIsNone(next_revision(3, self.before, updates))

    def test_each_rule_change_increments_once(self):
        for updates in ({'sab_purchase_signal': 'red'}, {'sab_purchase_max_quantity': 11},
                        {'uom_id': 2}, {'company_id': 3}, {'uom_id': 2, 'company_id': 3}):
            self.assertEqual(next_revision(3, self.before, updates), 4)

    def test_restoring_values_does_not_restore_revision(self):
        revision = next_revision(1, self.before, {'sab_purchase_max_quantity': 11})
        self.assertEqual(next_revision(revision, {**self.before, 'sab_purchase_max_quantity': 11},
                                       {'sab_purchase_max_quantity': 10}), 3)


if __name__ == '__main__':
    unittest.main()
