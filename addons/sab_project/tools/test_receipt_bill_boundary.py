"""Execute the actual guard methods with stand-ins, without an Odoo runtime."""
import ast
import unittest
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace


SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_receipt_bill_boundary.py'


class ValidationError(Exception):
    pass


class Parent:
    def __iter__(self):
        return iter(self.rows)

    def button_validate(self):
        return self.callback()

    def _action_done(self):
        return self.callback()

    def action_create_invoice(self):
        return 'invoice action'

    def create(self, vals_list):
        self.created += 1
        return [SimpleNamespace(move_type=v.get('actual_type', v.get('move_type', 'entry'))) for v in vals_list]


namespace = {'contextmanager': contextmanager, 'ContextVar': ContextVar,
             'api': SimpleNamespace(model_create_multi=lambda f: f),
             'models': SimpleNamespace(Model=Parent), 'ValidationError': ValidationError}
parsed = ast.parse(SOURCE.read_text())
body = [n for n in parsed.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
exec(compile(ast.Module(body=body, type_ignores=[]), str(SOURCE), 'exec'), namespace)
scope = namespace['_receipt_bill_scope']
active = namespace['_RECEIPT_BILL_SCOPE']
Picking = namespace['StockPickingSabReceiptBillBoundary']
Purchase = namespace['PurchaseOrderSabReceiptBillBoundary']
Account = namespace['AccountMoveSabReceiptBillBoundary']


class Cursor:
    @contextmanager
    def savepoint(self):
        yield


class TestReceiptBillBoundary(unittest.TestCase):
    def account(self, **context):
        account = Account()
        account.env = SimpleNamespace(context=context, cr=Cursor())
        account.created = 0
        return account

    def picking(self, callback, *, suite=True, state='assigned', code='incoming'):
        picking = Picking()
        picking.rows = [SimpleNamespace(sab_is_suite_receipt=suite, state=state,
                                        picking_type_id=SimpleNamespace(code=code))]
        picking.callback = callback
        return picking

    def test_both_booking_paths_block_bill_and_reset(self):
        for method in ('button_validate', '_action_done'):
            with self.subTest(method=method):
                account = self.account()
                picking = self.picking(lambda: account.create([{'move_type': 'in_invoice'}]))
                with self.assertRaises(ValidationError):
                    getattr(picking, method)()
                self.assertEqual(account.created, 0)
                self.assertFalse(active.get())
                self.assertEqual(account.create([{'move_type': 'in_invoice'}])[0].move_type, 'in_invoice')

    def test_default_and_credit_and_mixed_batches(self):
        for context, vals in (({'default_move_type': 'in_invoice'}, [{}]),
                              ({}, [{'move_type': 'in_refund'}]),
                              ({}, [{'move_type': 'entry'}, {'move_type': 'in_receipt'}])):
            with self.subTest(context=context, vals=vals), scope(True):
                account = self.account(**context)
                with self.assertRaises(ValidationError):
                    account.create(vals)
                self.assertEqual(account.created, 0)

    def test_implicit_invoice_from_inherited_create_is_rejected(self):
        with scope(True), self.assertRaises(ValidationError):
            self.account().create([{'actual_type': 'in_invoice'}])

    def test_normal_valuation_entry_allowed(self):
        with scope(True):
            self.assertEqual(self.account().create([{'move_type': 'entry'}])[0].move_type, 'entry')

    def test_nested_scope_cannot_disable_parent(self):
        with scope(True):
            for protected in (True, False):
                with scope(protected):
                    self.assertTrue(active.get())
                self.assertTrue(active.get())
        self.assertFalse(active.get())

    def test_outside_scope_and_other_transfers(self):
        for opts in ({'suite': False}, {'state': 'done'}, {'state': 'cancel'}, {'code': 'outgoing'}):
            with self.subTest(opts=opts):
                account = self.account()
                picking = self.picking(lambda: account.create([{'move_type': 'in_invoice'}]), **opts)
                self.assertEqual(picking.button_validate()[0].move_type, 'in_invoice')
        self.assertEqual(Purchase().action_create_invoice(), 'invoice action')

    def test_invoice_action_cannot_run_inside_receipt(self):
        picking = self.picking(Purchase().action_create_invoice)
        with self.assertRaises(ValidationError):
            picking.button_validate()
        self.assertEqual(Purchase().action_create_invoice(), 'invoice action')

    def test_scope_reset_after_unrelated_error(self):
        with self.assertRaises(RuntimeError):
            with scope(True):
                raise RuntimeError('test')
        self.assertFalse(active.get())


if __name__ == '__main__':
    unittest.main()
