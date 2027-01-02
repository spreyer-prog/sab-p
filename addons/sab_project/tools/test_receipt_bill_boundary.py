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


def movement(*, ident=1, suite=False, source='internal', destination='supplier',
             state='assigned', origin=False):
    return SimpleNamespace(id=ident, state=state,
        location_id=SimpleNamespace(usage=source), location_dest_id=SimpleNamespace(usage=destination),
        purchase_line_id=SimpleNamespace(order_id=SimpleNamespace(sab_is_suite_order=suite)),
        origin_returned_move_id=origin)


namespace = {'contextmanager': contextmanager, 'ContextVar': ContextVar,
             'api': SimpleNamespace(model_create_multi=lambda f: f),
             'models': SimpleNamespace(Model=Parent), 'ValidationError': ValidationError}
role_source = SOURCE.with_name('sab_odoo_receipt_security_fix.py')
role_helper = [n for n in ast.parse(role_source.read_text()).body
               if isinstance(n, ast.FunctionDef) and n.name == '_has_suite_supplier_move']
# Allow running the original model during regression comparison.
if role_helper:
    exec(compile(ast.Module(body=role_helper, type_ignores=[]), str(role_source), 'exec'), namespace)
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

    def picking(self, callback, *, suite=True, state='assigned', code='incoming', moves=()):
        picking = Picking()
        row = SimpleNamespace(sab_is_suite_receipt=suite, state=state,
                              picking_type_id=SimpleNamespace(code=code), move_ids=moves)
        row.sudo = lambda: row
        picking.rows = [row]
        picking.callback = callback
        picking.env = SimpleNamespace(cr=Cursor())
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

    def test_supplier_return_and_replacement_block_automatic_credit(self):
        original = movement(ident=10, suite=True, source='supplier', destination='internal', state='done')
        returned = movement(ident=11, origin=original)
        replacement = movement(ident=12, origin=returned, source='supplier', destination='internal')
        for move, code in ((movement(suite=True), 'outgoing'), (returned, 'outgoing'),
                           (replacement, 'incoming')):
            for method in ('button_validate', '_action_done'):
                with self.subTest(move=move.id, code=code, method=method):
                    account = self.account()
                    picking = self.picking(lambda: account.create([{'move_type': 'in_refund'}]),
                                           suite=False, code=code, moves=(move,))
                    with self.assertRaises(ValidationError):
                        getattr(picking, method)()
                    self.assertEqual(account.created, 0)
                    self.assertFalse(active.get())
                    self.assertEqual(account.create([{'move_type': 'in_refund'}])[0].move_type, 'in_refund')

    def test_supplier_return_cannot_invoke_purchase_invoice_action(self):
        original = movement(ident=10, suite=True, state='done')
        picking = self.picking(Purchase().action_create_invoice, suite=False, code='outgoing',
                               moves=(movement(origin=original),))
        with self.assertRaises(ValidationError):
            picking._action_done()
        self.assertEqual(Purchase().action_create_invoice(), 'invoice action')

    def test_supplier_return_allows_stock_valuation_not_customer_scope(self):
        original = movement(ident=10, suite=True, state='done')
        account = self.account()
        picking = self.picking(lambda: account.create([{'move_type': 'entry'}]), suite=False,
                               code='outgoing', moves=(movement(origin=original),))
        self.assertEqual(picking._action_done()[0].move_type, 'entry')
        for move in (movement(origin=original, destination='customer'),
                     movement(origin=original, state='cancel'), movement()):
            picking = self.picking(lambda: account.create([{'move_type': 'in_refund'}]), suite=False,
                                   code='outgoing', moves=(move,))
            self.assertEqual(picking.button_validate()[0].move_type, 'in_refund')


if __name__ == '__main__':
    unittest.main()
