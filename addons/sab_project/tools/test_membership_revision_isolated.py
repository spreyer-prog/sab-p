"""Isolated membership delta tests; no Odoo or PostgreSQL runtime."""
import ast
from pathlib import Path
import unittest

path = Path(__file__).with_name('sab_purchase_signal_membership_revision.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / path.name
nodes = [node for node in ast.parse(path.read_text(encoding='utf-8')).body
         if isinstance(node, ast.FunctionDef) and node.name == 'changed_membership_orders']
namespace = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
changed = namespace['changed_membership_orders']


class TestMembershipDelta(unittest.TestCase):
    def test_batch_insert(self):
        self.assertEqual(changed({}, {1: (3, False), 2: (3, False), 3: (4, 'line_note')}), {3, 4})

    def test_batch_delete(self):
        self.assertEqual(changed({1: (3, False), 2: (3, False)}, {}), {3})

    def test_move_and_restore(self):
        first, second = {1: (3, False)}, {1: (4, False)}
        self.assertEqual(changed(first, second), {3, 4})
        self.assertEqual(changed(second, first), {3, 4})

    def test_display_change(self):
        self.assertEqual(changed({1: (3, False)}, {1: (3, 'line_note')}), {3})

    def test_no_op(self):
        first = {1: (3, False), 2: (4, 'line_note')}
        self.assertEqual(changed(first, dict(reversed(list(first.items())))), set())

    def test_replace_same_parent(self):
        self.assertEqual(changed({1: (3, False)}, {2: (3, False)}), {3})


if __name__ == '__main__':
    unittest.main(verbosity=2)
