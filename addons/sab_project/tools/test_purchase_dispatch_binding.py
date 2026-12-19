"""Isolated candidate storage checks, not Odoo ORM or database tests."""
import ast
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


PATH = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_dispatch_binding.py'
TREE = ast.parse(PATH.read_text(encoding='utf-8'))


class FakeModel:
    def create(self, values):
        self.inserted = values
        return SimpleNamespace(id=81)


class FakeFields:
    class Datetime:
        @staticmethod
        def now():
            return 'test-time'

        def __init__(self, **kwargs):
            pass

    Integer = Char = lambda self, **kwargs: None


api = SimpleNamespace(model=lambda fn: fn, model_create_multi=lambda fn: fn,
                      ondelete=lambda **kwargs: lambda fn: fn)
ns = dict(re=re, api=api, fields=FakeFields(),
          models=SimpleNamespace(Model=FakeModel, Constraint=lambda *args: None),
          AccessError=PermissionError, ValidationError=ValueError)
exec(compile(ast.Module(body=[node for node in TREE.body
                             if isinstance(node, (ast.FunctionDef, ast.ClassDef))],
                        type_ignores=[]), str(PATH), 'exec'), ns)
Binding = ns['PurchaseDispatchBinding']
values = ns['candidate_values']


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.store = Binding()
        self.company = SimpleNamespace(id=3)
        self.order = Mock(id=7, company_id=self.company)
        self.order.exists.return_value = self.order
        self.order._sab_open_dispatch_orders.return_value = self.order
        class Env(dict):
            pass
        self.env = Env({'purchase.order': Mock()})
        self.env.uid = 42
        self.env.companies = [self.company]
        self.env['purchase.order'].browse.return_value = self.order
        self.store.env = self.env
        self.store.with_context = Mock(return_value=SimpleNamespace(sudo=lambda: self.store))
        self.store.search_count = Mock(return_value=0)
        self.mail = Mock(id=11, env=self.env, model='purchase.order', res_id=7,
                         mail_message_id=SimpleNamespace(id=12))
        self.mail._name = 'mail.mail'
        self.mail._sab_capture_prepared_purchase_dispatch.return_value = ((), 'a'*64, 'b'*64, 'c'*64)

    def capture(self):
        return self.store._sab_record_prepared_candidate(self.mail, ['native'], 'sender')

    def test_strict_ids_and_digests(self):
        args = [3, 7, 11, 12, 42, 'a'*64, 'b'*64, 'c'*64]
        self.assertEqual(values(*args)['mail_snapshot_id'], 11)
        for i in range(len(args)):
            for bad in ([True, 0, -1, '1'] if i < 5 else [False, 'a'*63, 'G'*64, 'A'*64]):
                modified = args[:]
                modified[i] = bad
                with self.subTest(i=i, bad=bad), self.assertRaises(ValueError):
                    values(*modified)

    def test_capture_checks_current_approval_and_records_only_snapshot(self):
        self.assertEqual(self.capture(), 81)
        self.order._sab_check_purchase_action_user.assert_called_once_with()
        self.order._sab_check_open_order_dispatch.assert_called_once_with()
        self.mail._sab_capture_prepared_purchase_dispatch.assert_called_once_with(['native'], 'sender')
        self.assertEqual(self.store.inserted, dict(values(3, 7, 11, 12, 42, 'a'*64, 'b'*64, 'c'*64),
                                                  captured_at='test-time'))
        self.store.with_context.assert_called_once_with({})
        self.order.write.assert_not_called()
        self.mail.write.assert_not_called()

    def test_public_mutation_is_denied(self):
        for call in (lambda: self.store.create([{}]), lambda: self.store.write({}),
                     self.store._unlink_dispatch_binding):
            with self.assertRaises(PermissionError):
                call()
        self.assertFalse(hasattr(self.store, 'inserted'))

    def test_denied_approval_does_not_capture(self):
        self.order._sab_check_open_order_dispatch.side_effect = ValueError('blocked')
        with self.assertRaises(ValueError):
            self.capture()
        self.mail._sab_capture_prepared_purchase_dispatch.assert_not_called()
        self.store.with_context.assert_not_called()

    def test_foreign_company_is_rejected(self):
        self.env.companies = []
        with self.assertRaises(PermissionError):
            self.capture()
        self.order._sab_check_open_order_dispatch.assert_not_called()
        self.store.with_context.assert_not_called()

    def test_non_purchase_closed_and_mismatched_environment(self):
        self.mail.model = 'sale.order'
        with self.assertRaises(ValueError):
            self.capture()
        self.mail.model = 'purchase.order'
        self.order._sab_open_dispatch_orders.return_value = False
        with self.assertRaises(ValueError):
            self.capture()
        self.mail.env = None
        with self.assertRaises(ValueError):
            self.capture()
        self.store.with_context.assert_not_called()

    def test_duplicate_mail_cannot_be_rebound(self):
        self.store.search_count.return_value = 1
        with self.assertRaises(ValueError):
            self.capture()
        self.assertFalse(hasattr(self.store, 'inserted'))

    def test_company_rechecked_after_snapshot(self):
        def changed(*args):
            self.env.companies = []
            return (), 'a'*64, 'b'*64, 'c'*64
        self.mail._sab_capture_prepared_purchase_dispatch.side_effect = changed
        with self.assertRaises(PermissionError):
            self.capture()
        self.store.with_context.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)
