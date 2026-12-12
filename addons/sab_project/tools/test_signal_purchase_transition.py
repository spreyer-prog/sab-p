"""Isolated execution of the actual transition methods with fake recordsets.

This proves ordering and scope only, not ORM access rules or PostgreSQL locks.
"""
import ast
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest


class AccessError(Exception):
    pass


class ValidationError(Exception):
    pass


class Recordset:
    def __init__(self, rows=(), events=None, allowed=True, blocked=False):
        self.rows = tuple(rows)
        self.events = events if events is not None else []
        self.allowed = allowed
        self.blocked = blocked
        self.env = SimpleNamespace(is_superuser=lambda: False, user=SimpleNamespace(
            has_group=lambda group: self.allowed, display_name='Freigeber'))

    def __bool__(self):
        return bool(self.rows)

    def __iter__(self):
        return iter(self.rows)

    def subset(self, rows):
        return type(self)(rows, self.events, self.allowed, self.blocked)

    def filtered(self, predicate):
        if isinstance(predicate, str):
            return self.subset(row for row in self if getattr(row, predicate))
        return self.subset(row for row in self if predicate(row))

    def __sub__(self, other):
        return self.subset(row for row in self if row not in other.rows)

    def __or__(self, other):
        unique = {row.id: row for row in (*self.rows, *other.rows)}
        return self.subset(unique.values())

    def flush_recordset(self, fields):
        self.events.append(('flush', tuple(fields)))

    def _sab_lock_membership_heads(self):
        self.events.append(('lock', tuple(row.id for row in self)))

    def invalidate_recordset(self, fields, flush=True):
        self.events.append(('refresh', tuple(fields), flush))

    def check_access(self, mode):
        self.events.append(('access', mode))

    def _sab_check_purchase_action_user(self):
        self.events.append(('role',))
        if not self.allowed:
            raise AccessError()

    def _sab_assert_signal_group_approvals(self):
        self.events.append(('guard', tuple(row.id for row in self)))
        if self.blocked:
            raise ValidationError()

    def button_confirm(self):
        self.events.append(('native_confirm', tuple(row.id for row in self)))
        return True

    def button_approve(self, force=False):
        self.events.append(('native_approve', force, tuple(row.id for row in self)))
        for row in self:
            row.state = 'purchase'
        return True


class LineSet(list):
    def __init__(self, rows, events):
        super().__init__(rows)
        self.events = events

    def _validate_analytic_distribution(self):
        self.events.append(('analytic',))


def row(identifier, suite, state, events):
    return SimpleNamespace(id=identifier, sab_is_suite_order=suite, state=state,
        _confirmation_error_message=lambda: False,
        order_line=LineSet([SimpleNamespace(display_type=False, product_id=1, product_qty=1)], events),
        _add_supplier_to_product=lambda: events.append(('supplier',)),
        write=lambda vals: events.append(('write', vals)),
        message_post=lambda **kw: events.append(('message',)))


source = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_approval.py'
# Execute the actual class, replacing only the imported Odoo dependencies.
tree = ast.parse(source.read_text(encoding='utf-8'), filename=str(source))
tree.body = [node for node in tree.body if isinstance(node, ast.ClassDef)]
namespace = {'models': SimpleNamespace(Model=Recordset), 'AccessError': AccessError,
             'ValidationError': ValidationError,
             'fields': SimpleNamespace(Datetime=SimpleNamespace(now=lambda: 1, to_string=str)),
             '_sab_native_state_scope': lambda orders, target: nullcontext()}
exec(compile(tree, str(source), 'exec'), namespace)
Order = namespace['PurchaseOrderSabMandatoryApproval']


class TestSignalPurchaseTransition(unittest.TestCase):
    def orders(self, specs, **kwargs):
        events = []
        return Order([row(i, suite, state, events) for i, suite, state in specs], events, **kwargs)

    def test_confirm_blocks_whole_batch_before_side_effects(self):
        orders = self.orders([(1, True, 'draft'), (2, False, 'draft'), (3, True, 'sent')], blocked=True)
        with self.assertRaises(ValidationError):
            orders.button_confirm()
        self.assertEqual(orders.events, [('access', 'write'), ('role',), ('guard', (1, 3))])

    def test_confirm_green_passes_and_regular_order_uses_native(self):
        orders = self.orders([(1, True, 'draft'), (2, False, 'draft')])
        self.assertTrue(orders.button_confirm())
        self.assertEqual(orders.events[:3], [('access', 'write'), ('role',), ('guard', (1,))])
        self.assertIn(('write', {'state': 'to approve'}), orders.events)
        self.assertEqual(orders.events[-1], ('native_confirm', (2,)))

    def test_approval_force_does_not_skip_guard(self):
        orders = self.orders([(1, True, 'to approve')], blocked=True)
        with self.assertRaises(ValidationError):
            orders.button_approve(force=True)
        self.assertEqual(orders.events, [('access', 'write'), ('flush', ('state',)),
            ('lock', (1,)), ('refresh', ('state',), False), ('guard', (1,))])

    def test_approval_rechecks_pending_and_calls_native(self):
        orders = self.orders([(1, True, 'to approve'), (2, False, 'draft')])
        self.assertTrue(orders.button_approve())
        self.assertEqual(orders.events, [('access', 'write'), ('flush', ('state',)),
            ('lock', (1,)), ('refresh', ('state',), False), ('guard', (1,)),
            ('analytic',), ('native_approve', False, (2, 1)), ('message',)])

    def test_regular_and_cancelled_not_regated(self):
        orders = self.orders([(1, False, 'draft'), (2, True, 'cancel')], blocked=True)
        self.assertTrue(orders.button_approve())
        self.assertEqual(orders.events, [('access', 'write'), ('flush', ('state',)),
            ('lock', (2,)), ('refresh', ('state',), False), ('native_approve', False, (1,))])
        self.assertEqual(orders.rows[1].state, 'cancel')

    def test_unauthorized_approver_never_runs_guard(self):
        orders = self.orders([(1, True, 'to approve')], allowed=False)
        with self.assertRaises(AccessError):
            orders.button_approve()
        self.assertEqual(orders.events, [])

    def test_direct_approval_preflight_and_repeat(self):
        orders = self.orders([(1, True, 'draft'), (2, True, 'sent'), (3, True, 'to approve')])
        self.assertTrue(orders.button_approve())
        self.assertEqual(orders.events, [('access', 'write'), ('flush', ('state',)),
            ('lock', (1, 2, 3)), ('refresh', ('state',), False), ('guard', (1, 2, 3)),
            ('analytic',), ('analytic',), ('analytic',), ('supplier',), ('supplier',),
            ('native_approve', False, (1, 2, 3)), ('message',), ('message',), ('message',)])
        orders.events.clear()
        self.assertTrue(orders.button_approve())
        self.assertEqual(orders.events, [('access', 'write'), ('flush', ('state',)),
            ('lock', (1, 2, 3)), ('refresh', ('state',), False)])

    def test_direct_approval_invalid_batch_before_supplier_changes(self):
        orders = self.orders([(1, True, 'draft'), (2, True, 'sent')])
        orders.rows[1]._confirmation_error_message = lambda: 'invalid'
        with self.assertRaises(ValidationError):
            orders.button_approve()
        self.assertEqual(orders.events, [('access', 'write'), ('flush', ('state',)),
            ('lock', (1, 2)), ('refresh', ('state',), False), ('guard', (1, 2)), ('analytic',)])
        self.assertEqual([row.state for row in orders], ['draft', 'sent'])


    def test_no_positive_product_line_rejected_before_side_effects(self):
        for state in ('draft', 'sent', 'to approve'):
            for lines in ([], [SimpleNamespace(display_type='line_note', product_id=False, product_qty=1)],
                          [SimpleNamespace(display_type=False, product_id=1, product_qty=0)]):
                with self.subTest(state=state, lines=lines):
                    orders = self.orders([(1, True, 'draft'), (2, True, state)])
                    orders.rows[1].order_line[:] = lines
                    with self.assertRaises(ValidationError):
                        orders.button_approve(force=True)
                    self.assertNotIn(('supplier',), orders.events)
                    self.assertNotIn(('message',), orders.events)
                    self.assertEqual([row.state for row in orders], ['draft', state])

    def test_legacy_confirmation_validates_all_before_supplier_updates(self):
        orders = self.orders([(1, True, 'draft'), (2, True, 'sent')])
        orders.rows[1]._confirmation_error_message = lambda: 'invalid'
        with self.assertRaises(ValidationError):
            orders.button_confirm()
        self.assertNotIn(('supplier',), orders.events)
        self.assertNotIn(('message',), orders.events)

    def test_legacy_confirmation_rejects_empty(self):
        orders = self.orders([(1, True, 'draft')])
        orders.rows[0].order_line.clear()
        with self.assertRaises(ValidationError):
            orders.button_confirm()
        self.assertNotIn(('supplier',), orders.events)


if __name__ == '__main__':
    unittest.main(verbosity=2)
