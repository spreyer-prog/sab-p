"""Exercise the locked snapshot adapter with ORM doubles, not a database."""
import ast
from contextlib import contextmanager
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


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_order_membership.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
           and node.name == 'PurchaseOrderSignalMembership')
methods = [node for node in cls.body if isinstance(node, ast.FunctionDef)
           and node.name in ('_sab_locked_signal_group_snapshot', '_sab_locked_dispatch_signal_snapshot')]
namespace = dict(AccessError=AccessError, ValidationError=ValidationError, LockNotAvailable=LockNotAvailable)
exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), namespace)


class Lines(list):
    def check_access(self, mode):
        assert mode == 'read'

    def _sab_locked_signal_scopes(self):
        pass

    def filtered(self, predicate):
        return Lines(row for row in self if predicate(row))


class Env:
    def __init__(self, order, lines):
        self.companies = [order.company_id]
        self.cr = NS(savepoint=self.savepoint)
        self.lines = lines
        self.inside = False

    def __getitem__(self, name):
        assert name == 'purchase.order.line'
        return NS(browse=lambda ids: Lines(row for row in self.lines if row.id in ids))

    def flush_all(self):
        pass

    def invalidate_all(self, *, flush):
        assert flush is False

    @contextmanager
    def savepoint(self, *, flush):
        assert flush is False
        self.inside = True
        try:
            yield
        finally:
            self.inside = False


class Order:
    _sab_locked_signal_group_snapshot = namespace['_sab_locked_signal_group_snapshot']
    _sab_locked_dispatch_signal_snapshot = namespace['_sab_locked_dispatch_signal_snapshot']

    def __init__(self, ids=(2,)):
        self.id, self.ids = 2, ids
        self.company_id = NS(id=1)
        self.sab_purchase_order_revision = 7
        self.sab_purchase_membership_revision = 8
        self.env = Env(self, [])

    def __bool__(self):
        return bool(self.ids)

    def ensure_one(self):
        if len(self.ids) != 1:
            raise ValueError('singleton required')

    def check_access(self, mode):
        assert mode == 'read'


class TestLockedDispatchSnapshot(unittest.TestCase):
    def setUp(self):
        self.order = Order()
        self.member = NS(demand='quantity member')
        self.order.env.lines = [NS(id=3, order_id=self.order, display_type=False),
                                NS(id=4, order_id=self.order, display_type='line_note')]
        self.rows = ((3, 2), (4, 2))
        self.lock = Mock(return_value=self.rows)
        self.adapt = Mock(return_value=self.member)
        self.aggregate = Mock(return_value={'aggregate': 1})
        self.keys = Mock(return_value={'key': 1})
        self.digest = Mock(side_effect=self.make_digest)
        namespace.update(lock_order_line_membership=self.lock, signal_member_from_line=self.adapt,
                         aggregate_signal_demand=self.aggregate, group_approval_keys=self.keys,
                         dispatch_signal_digest=self.digest)

    def make_digest(self, *args, **kwargs):
        self.assertTrue(self.order.env.inside)
        self.assertEqual(self.lock.call_count, 2)
        return 'digest'

    def test_digest_and_keys_use_same_locked_non_display_members(self):
        self.assertEqual(self.order._sab_locked_dispatch_signal_snapshot(), ({'key': 1}, 'digest'))
        self.adapt.assert_called_once_with(self.order.env.lines[0])
        self.keys.assert_called_once_with((self.member,))
        self.digest.assert_called_once_with((self.member,), company_id=1, order_id=2,
                                           order_revision=7, membership_revision=8)

    def test_empty_quantity_scope_uses_locked_header(self):
        self.order.env.lines = self.order.env.lines[1:]
        self.lock.return_value = ((4, 2),)
        self.order._sab_locked_dispatch_signal_snapshot()
        self.adapt.assert_not_called()
        self.digest.assert_called_once_with((), company_id=1, order_id=2,
                                           order_revision=7, membership_revision=8)

    def test_existing_pair_contract_does_not_compute_digest(self):
        self.assertEqual(self.order._sab_locked_signal_group_snapshot(), ({'aggregate': 1}, {'key': 1}))
        self.digest.assert_not_called()

    def test_membership_change_fails_before_digest(self):
        self.lock.side_effect = [self.rows, ((3, 2),)]
        with self.assertRaises(ValidationError):
            self.order._sab_locked_dispatch_signal_snapshot()
        self.digest.assert_not_called()

    def test_company_access_rechecked_after_locks(self):
        def lock(*args):
            self.order.env.companies = []
            return self.rows
        self.lock.side_effect = lock
        with self.assertRaises(AccessError):
            self.order._sab_locked_dispatch_signal_snapshot()
        self.digest.assert_not_called()

    def test_singleton_and_company_are_required(self):
        for ids in ((), (2, 5)):
            with self.assertRaises(ValueError):
                Order(ids)._sab_locked_dispatch_signal_snapshot()
        self.order.env.companies = []
        with self.assertRaises(AccessError):
            self.order._sab_locked_dispatch_signal_snapshot()
        self.lock.assert_not_called()

    def test_digest_failure_translated_to_validation_error(self):
        self.digest.side_effect = ValueError('invalid digest inputs')
        with self.assertRaisesRegex(ValidationError, 'invalid digest inputs'):
            self.order._sab_locked_dispatch_signal_snapshot()


if __name__ == '__main__':
    unittest.main(verbosity=2)
