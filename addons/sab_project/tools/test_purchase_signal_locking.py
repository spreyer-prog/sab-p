"""Isolated SQL-contract tests; no PostgreSQL or Odoo runtime."""
import ast
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_locking.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
nodes = [node for node in tree.body if (
    isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == '_TABLES'
                                        for target in node.targets)) or (
    isinstance(node, ast.FunctionDef) and node.name == 'lock_rows')]
namespace = {}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
lock_rows = namespace['lock_rows']


class Cursor:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))

    def fetchall(self):
        return self.rows


class TestSignalLocking(unittest.TestCase):
    def test_sorted_unique_ids_and_nonblocking_lock(self):
        cr = Cursor([(2,), (5,), (9,)])
        lock_rows(cr, 'purchase_order_line', [9, 2, 5, 2])
        self.assertEqual(cr.calls, [(
            'SELECT id FROM purchase_order_line WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT',
            [(2, 5, 9)],
        )])

    def test_empty_batch_does_not_execute_sql(self):
        cr = Cursor([])
        lock_rows(cr, 'uom_uom', [])
        self.assertEqual(cr.calls, [])

    def test_invalid_identifiers_never_reach_sql(self):
        for table, ids in [('res_users', [1]), ('uom_uom; DROP TABLE uom_uom', [1]),
                           ('uom_uom', [True]), ('uom_uom', [0]),
                           ('uom_uom', [-1]), ('uom_uom', ['1'])]:
            with self.subTest(table=table, ids=ids):
                cr = Cursor([])
                with self.assertRaises(ValueError):
                    lock_rows(cr, table, ids)
                self.assertEqual(cr.calls, [])

    def test_missing_rows_fail_closed(self):
        cr = Cursor([(2,)])
        with self.assertRaises(ValueError):
            lock_rows(cr, 'product_template', [2, 5])


if __name__ == '__main__':
    unittest.main(verbosity=2)
