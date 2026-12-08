"""Isolated execution of the actual guard's create/write overrides."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class AccessError(Exception):
    pass


class Orders:
    def __init__(self, ids=()):
        self.ids = tuple(sorted(set(ids)))

    def browse(self, ids):
        return Orders([ids] if isinstance(ids, int) else ids)

    def __iter__(self):
        return iter(NS(id=i, sab_is_suite_order=i in (1, 3)) for i in self.ids)

    def __or__(self, other):
        return Orders(self.ids + other.ids)

    def _sab_lock_membership_heads(self):
        pass

    def flush_recordset(self, fields):
        pass

    def invalidate_recordset(self, fields, flush=False):
        pass


class Lines:
    def __init__(self, rows=(), defaults=None):
        self.rows = rows
        self.defaults = defaults or {}
        self.env = {'purchase.order': Orders()}
        self.calls = []

    def __bool__(self):
        return bool(self.rows)

    def __iter__(self):
        return iter(self.rows)

    def default_get(self, fields):
        return self.defaults

    def mapped(self, field):
        return Orders(row.order_id.id for row in self.rows)

    def check_access(self, mode):
        self.calls.append(('access', mode))

    def _sab_lock_membership_change(self, target):
        self.calls.append(('lock', target))

    def flush_recordset(self, fields):
        pass

    def invalidate_recordset(self, fields, flush=False):
        pass

    def create(self, vals):
        self.calls.append(('create', vals))
        return vals

    def write(self, vals):
        self.calls.append(('write', vals))
        return True


def line(order, requirement=False):
    return NS(order_id=NS(id=order), sab_purchase_requirement_id=NS(id=requirement))


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_line_assignment_guard.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
tree.body = [node for node in tree.body if not (isinstance(node, ast.ImportFrom)
             and node.module.startswith('odoo'))]
ns = {'api': NS(model_create_multi=lambda f: f), 'models': NS(Model=Lines), 'AccessError': AccessError}
exec(compile(tree, str(path), 'exec'), ns)
Guard = ns['PurchaseOrderLineSabAssignmentGuard']


class TestAssignment(unittest.TestCase):
    def test_create_mixed_batch_rejected_before_base(self):
        model = Guard()
        with self.assertRaises(AccessError):
            model.create([{'order_id': 1, 'sab_purchase_requirement_id': 9},
                          {'order_id': 2, 'sab_purchase_requirement_id': 10}])
        self.assertFalse(model.calls)

    def test_context_defaults_cannot_bypass_and_forward_valid_link(self):
        model = Guard(defaults={'order_id': 2, 'sab_purchase_requirement_id': 9})
        with self.assertRaises(AccessError):
            model.create([{}])
        self.assertEqual(model.create([{'order_id': 1}]),
                         [{'order_id': 1, 'sab_purchase_requirement_id': 9}])
        self.assertEqual(model.create([{'sab_purchase_requirement_id': False}])[0]['order_id'], 2)

    def test_move_suite_line_even_without_requirement_is_blocked(self):
        for requirement in (False, 9):
            model = Guard([line(1, requirement)])
            with self.assertRaises(AccessError):
                model.write({'order_id': 2, 'sab_purchase_requirement_id': False})
            self.assertEqual(model.calls, [('access', 'write'), ('lock', 2)])

    def test_attach_requirement_to_regular_is_blocked(self):
        model = Guard([line(2)])
        with self.assertRaises(AccessError):
            model.write({'sab_purchase_requirement_id': 9})
        self.assertNotIn('write', [call[0] for call in model.calls])

    def test_move_suite_to_suite_and_regular_to_regular(self):
        self.assertTrue(Guard([line(1, 9)]).write({'order_id': 3}))
        self.assertTrue(Guard([line(2)]).write({'order_id': 4}))

    def test_mixed_write_rejected_and_unrelated_edits_unchanged(self):
        model = Guard([line(2), line(1)])
        with self.assertRaises(AccessError):
            model.write({'order_id': 4})
        self.assertTrue(model.write({'name': 'Beschreibung'}))
        self.assertEqual(model.calls[-1], ('write', {'name': 'Beschreibung'}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
