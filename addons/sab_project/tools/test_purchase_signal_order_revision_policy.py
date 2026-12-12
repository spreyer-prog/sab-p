"""Isolated company revision tests, not Odoo integration tests."""
import ast
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_order_revision.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
         and node.name == 'next_order_revision']
namespace = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
next_order_revision = namespace['next_order_revision']


class TestOrderRevisionPolicy(unittest.TestCase):
    def test_company_change_and_restoration(self):
        revision = next_order_revision(1, 7, {'company_id': 9})
        self.assertEqual(revision, 2)
        self.assertEqual(next_order_revision(revision, 9, {'company_id': 7}), 3)

    def test_no_op_or_unrelated_edit(self):
        for updates in ({}, {'company_id': 7}, {'partner_id': 9}):
            self.assertIsNone(next_order_revision(4, 7, updates))

    def test_old_missing_revision_never_becomes_zero(self):
        self.assertEqual(next_order_revision(0, 7, {'company_id': 9}), 2)

    def test_empty_relations_are_equivalent(self):
        self.assertIsNone(next_order_revision(1, False, {'company_id': None}))
