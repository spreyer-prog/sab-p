"""Exercise the actual ORM override with isolated recordset doubles."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


class AccessError(Exception):
    pass


class Recordset:
    def __init__(self, rows=(), env=None, defaults=None):
        self.rows = tuple(rows)
        self.env = env if env is not None else SimpleNamespace(cr=object(), uid=5, context={})
        self.defaults = defaults if defaults is not None else {'state': 'draft'}
        self.calls = []

    def __bool__(self):
        return bool(self.rows)

    def __iter__(self):
        return iter(self.rows)

    @property
    def ids(self):
        return [r.id for r in self]

    def check_access(self, mode):
        self.calls.append(('access', mode))

    def default_get(self, fields):
        return {key: self.env.context.get('default_' + key, self.defaults.get(key))
                for key in fields}

    def create(self, vals_list):
        self.calls.append(('create', vals_list))
        return vals_list

    def write(self, vals):
        self.calls.append(('write', vals))
        return True


def row(i, state='draft', suite=True):
    return SimpleNamespace(id=i, state=state, sab_is_suite_order=suite)


source = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_state_guard.py'
tree = ast.parse(source.read_text(encoding='utf-8'), filename=str(source))
tree.body = [node for node in tree.body if not (isinstance(node, ast.ImportFrom)
             and node.module and node.module.startswith('odoo'))]
ns = {'api': SimpleNamespace(model_create_multi=lambda f: f),
      'models': SimpleNamespace(Model=Recordset), 'AccessError': AccessError}
exec(compile(tree, str(source), 'exec'), ns)
Order = ns['PurchaseOrderSabStateGuard']
scope = ns['_sab_native_state_scope']


class TestPurchaseStateGuard(unittest.TestCase):
    def test_direct_and_forged_context_rejected(self):
        orders = Order([row(1)])
        orders.env.context['sab_purchase_approval_transition'] = True
        for state in ('to approve', 'purchase', 'cancel'):
            with self.assertRaises(AccessError):
                orders.write({'state': state})
        self.assertNotIn('write', [call[0] for call in orders.calls])

    def test_scope_is_bound_to_cursor_user_id_and_target(self):
        orders = Order([row(1)])
        same = Order([row(1)], orders.env)
        wrong_order = Order([row(2)], orders.env)
        wrong_user = Order([row(1)], SimpleNamespace(cr=orders.env.cr, uid=6, context={}))
        wrong_cursor = Order([row(1)])
        with scope(orders, 'to approve'):
            self.assertTrue(same.write({'state': 'to approve'}))
            for recordset in (wrong_order, wrong_user, wrong_cursor):
                with self.assertRaises(AccessError):
                    recordset.write({'state': 'to approve'})
            with self.assertRaises(AccessError):
                same.write({'state': 'purchase'})
        with self.assertRaises(AccessError):
            same.write({'state': 'to approve'})

    def test_scope_reset_after_exception(self):
        orders = Order([row(1, 'to approve')])
        with self.assertRaises(RuntimeError):
            with scope(orders, 'purchase'):
                self.assertTrue(orders.write({'state': 'purchase'}))
                raise RuntimeError('native failure')
        with self.assertRaises(AccessError):
            orders.write({'state': 'purchase'})

    def test_marker_cannot_be_removed_or_added_after_draft(self):
        for state in ('draft', 'sent', 'purchase', 'cancel'):
            orders = Order([row(1, state)])
            with self.assertRaises(AccessError):
                orders.write({'sab_is_suite_order': False})
        regular = Order([row(2, 'purchase', False)])
        with self.assertRaises(AccessError):
            regular.write({'sab_is_suite_order': True})
        draft = Order([row(3, 'draft', False)])
        with self.assertRaises(AccessError):
            draft.write({'sab_is_suite_order': True, 'state': 'purchase'})
        self.assertTrue(draft.write({'sab_is_suite_order': True}))

    def test_create_checks_effective_defaults_and_entire_batch(self):
        model = Order()
        model.env.context.update(default_sab_is_suite_order=True, default_state='purchase')
        with self.assertRaises(AccessError):
            model.create([{'partner_id': 3}])
        with self.assertRaises(AccessError):
            model.create([{'sab_is_suite_order': False}, {'sab_is_suite_order': True}])
        self.assertFalse(model.calls)
        self.assertTrue(model.create([{'state': 'draft'}]))
        self.assertTrue(model.create([{'sab_is_suite_order': False}]))

    def test_noop_history_and_standard_orders_not_regated(self):
        self.assertTrue(Order([row(1, 'purchase')]).write({'state': 'purchase'}))
        self.assertTrue(Order([row(1, 'purchase')]).write({'partner_ref': 'A'}))
        self.assertTrue(Order([row(2, 'draft', False)]).write({'state': 'purchase'}))
        self.assertTrue(Order([row(1)]).write({'state': 'sent'}))
        with self.assertRaises(AccessError):
            Order([row(1, 'purchase')]).write({'state': 'draft'})

    def test_mixed_batch_rejected_before_base_write(self):
        orders = Order([row(1, suite=False), row(2)])
        with self.assertRaises(AccessError):
            orders.write({'state': 'purchase'})
        self.assertEqual(orders.calls, [('access', 'write')])


if __name__ == '__main__':
    unittest.main(verbosity=2)
