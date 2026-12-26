"""Isolated execution of the actual guard's create/write overrides."""
import ast
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock


class AccessError(Exception):
    pass


class ValidationError(Exception):
    pass


class LockNotAvailable(Exception):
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
        self.requirements = Mock()
        self.cursor = Mock()
        self.cursor.savepoint.return_value = nullcontext()
        def browse(ids):
            record = self.requirements.browse.return_value
            record.ids = ids
            record.env.cr = self.cursor
            self.cursor.fetchall.return_value = [(i,) for i in sorted(ids)]
            return record
        self.requirements.browse.side_effect = browse
        self.env = {'purchase.order': Orders(), 'sab.purchase.requirement': self.requirements}
        self.allocation_count = Mock(return_value=0)
        self.env['sab.purchase.material.allocation'] = NS(sudo=lambda: NS(search_count=self.allocation_count))
        self.count = Mock(return_value=0)
        self.sudo = Mock(return_value=NS(search_count=self.count))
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
             and node.module.startswith(('odoo', 'psycopg2')))]
ns = {'api': NS(model_create_multi=lambda f: f), 'models': NS(Model=Lines), 'AccessError': AccessError,
      'ValidationError': ValidationError, 'LockNotAvailable': LockNotAvailable}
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

    def test_duplicate_requirement_in_batch_rejected_even_across_orders(self):
        model = Guard()
        with self.assertRaises(ValidationError):
            model.create([{'order_id': 1, 'sab_purchase_requirement_id': 9},
                          {'order_id': 3, 'sab_purchase_requirement_id': 9}])
        self.assertFalse(model.calls)
        model.sudo.assert_not_called()

    def test_duplicate_effective_context_default_rejected(self):
        model = Guard(defaults={'order_id': 1, 'sab_purchase_requirement_id': 9})
        with self.assertRaises(ValidationError):
            model.create([{}, {}])
        self.assertFalse(model.calls)

    def test_forward_link_blocks_without_relying_on_inverse(self):
        model = Guard()
        model.count.return_value = 1
        with self.assertRaises(ValidationError):
            model.create([{'order_id': 1, 'sab_purchase_requirement_id': 9}])
        self.assertFalse(model.calls)
        model.requirements.browse.assert_called_once_with([9])
        model.requirements.browse.return_value.check_access.assert_called_once_with('read')
        model.count.assert_called_once_with([
            ('sab_purchase_requirement_id', 'in', [9]), ('order_id.state', '!=', 'cancel'),
        ], limit=1)

    def test_hidden_requirement_is_not_looked_up_with_elevation(self):
        model = Guard()
        model.requirements.browse.return_value.check_access.side_effect = AccessError('hidden')
        with self.assertRaises(AccessError):
            model.create([{'order_id': 1, 'sab_purchase_requirement_id': 9}])
        model.sudo.assert_not_called()
        self.assertFalse(model.calls)

    def test_secondary_allocation_blocks_even_without_an_inverse(self):
        model = Guard()
        model.allocation_count.return_value = 1
        with self.assertRaisesRegex(ValidationError, 'aktiven'):
            model.create([{'order_id': 3, 'sab_purchase_requirement_id': 9}])
        model.allocation_count.assert_called_once_with([
            ('requirement_id', 'in', [9]), ('purchase_line_id.order_id.state', '!=', 'cancel'),
        ], limit=1)
        self.assertFalse(model.calls)

    def test_distinct_requirements_and_unbound_lines_are_allowed(self):
        model = Guard()
        values = [{'order_id': 1, 'sab_purchase_requirement_id': 9},
                  {'order_id': 3, 'sab_purchase_requirement_id': 10},
                  {'order_id': 1}, {'order_id': 1, 'sab_purchase_requirement_id': False}]
        self.assertEqual(model.create(values), values)
        model.count.assert_called_once_with([
            ('sab_purchase_requirement_id', 'in', [9, 10]), ('order_id.state', '!=', 'cancel'),
        ], limit=1)
        unbound = Guard()
        self.assertEqual(unbound.create([{'order_id': 1}, {'order_id': 2}]),
                         [{'order_id': 1}, {'order_id': 2}])
        unbound.sudo.assert_not_called()


    def test_existing_requirement_cannot_be_removed_replaced_or_attached(self):
        for original, new in ((9, False), (9, 10), (False, 9)):
            with self.subTest(original=original, new=new):
                model = Guard([line(1, original)])
                with self.assertRaises(AccessError):
                    model.write({'sab_purchase_requirement_id': new})
                self.assertNotIn('write', [call[0] for call in model.calls])

    def test_mixed_write_cannot_change_any_requirement(self):
        model = Guard([line(1, 9), line(1, 10)])
        with self.assertRaises(AccessError):
            model.write({'sab_purchase_requirement_id': 9})
        self.assertNotIn('write', [call[0] for call in model.calls])

    def test_merge_cannot_change_requirement_but_same_identity_is_allowed(self):
        model = Guard([line(1, 9)])
        with self.assertRaises(AccessError):
            model.write({'order_id': 3, 'sab_purchase_requirement_id': 10})
        self.assertTrue(model.write({'order_id': 3, 'sab_purchase_requirement_id': 9}))
        self.assertTrue(Guard([line(1)]).write({'sab_purchase_requirement_id': False}))

if __name__ == '__main__':
    unittest.main(verbosity=2)
