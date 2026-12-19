"""Exercise the native line guard itself with isolated ORM doubles."""
import ast
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class ValidationError(Exception):
    pass


class Base:
    def __init__(self, env, rows=()):
        self.env = env
        self.rows = rows
        self.calls = []

    def __iter__(self):
        return iter(self.rows)

    def default_get(self, names):
        return {'order_id': self.env.default_order_id}

    def create(self, vals_list):
        self.calls.append(('create', vals_list))
        return [NS(order_id=self.env.orders[vals.get('order_id', self.env.default_order_id)],
                   is_downpayment=vals.get('is_downpayment', False),
                   product_id=vals.get('product_id', False), product_uom_qty=vals.get('product_uom_qty', 0),
                   discount=0, display_type=vals.get('display_type', False)) for vals in vals_list]

    def write(self, vals):
        self.calls.append(('write', vals))
        return True

    def unlink(self):
        self.calls.append(('unlink', None))
        return True


class Env:
    def __init__(self):
        self.cr = NS(savepoint=nullcontext)
        self.uid = 7
        self.context = {}
        self.default_order_id = 1
        self.orders = {
            1: NS(id=1, sab_project_id=11, sab_offer_release_state='released', state='sale'),
            2: NS(id=2, sab_project_id=12, sab_offer_release_state='draft', state='draft'),
            3: NS(id=3, sab_project_id=False, sab_offer_release_state='draft', state='sale'),
        }

    def __getitem__(self, name):
        if name != 'sale.order':
            raise AssertionError(name)
        return NS(browse=self.orders.__getitem__)


path = Path(__file__).with_name('sab_offer_release_order_line_security.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / path.name
nodes = ast.parse(path.read_text(encoding='utf-8')).body
context = {'ContextVar': ContextVar, 'contextmanager': contextmanager, 'isfinite': isfinite,
           'models': NS(Model=Base), 'api': NS(model_create_multi=lambda f: f),
           'ValidationError': ValidationError, '_': lambda s: s}
exec(compile(ast.Module(body=[node for node in nodes if isinstance(node, ast.FunctionDef)
    or (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
        ('_NATIVE_DP_SCOPE', '_DP_SYNC_FIELDS') for t in node.targets))
    or (isinstance(node, ast.ClassDef) and node.name == 'SaleOrderLineOfferReleaseSecurity')],
    type_ignores=[]), str(path), 'exec'), context)
Guard = context['SaleOrderLineOfferReleaseSecurity']
scope = context['_native_dp_scope']


class TestNativeContractLineGuard(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.line = NS(id=20, env=self.env, order_id=self.env.orders[1], is_downpayment=False,
                       product_id=10, display_type=False, product_uom_qty=4, invoice_lines=[])
        self.guard = Guard(self.env, [self.line])

    def assert_blocked(self, call):
        with self.assertRaises(ValidationError):
            call()
        self.assertEqual(self.guard.calls, [])

    def test_rpc_context_cannot_create(self):
        self.env.context = {'sab_offer_release_write': True}
        self.assert_blocked(lambda: self.guard.create([{'order_id': 1, 'product_id': 10}]))

    def test_rpc_context_cannot_write(self):
        self.env.context = {'sab_offer_release_write': True}
        self.assert_blocked(lambda: self.guard.write({'price_unit': 999}))

    def test_rpc_context_cannot_unlink(self):
        self.env.context = {'sab_offer_release_write': True}
        self.assert_blocked(self.guard.unlink)

    def test_user_default_order_cannot_bypass(self):
        self.assert_blocked(lambda: self.guard.create([{'product_id': 10}]))

    def test_mixed_batch_rejected_before_base_create(self):
        self.assert_blocked(lambda: self.guard.create([{'order_id': 2, 'product_id': 10},
                                                      {'product_id': 10}]))

    def test_calculation_origin_cannot_be_reassigned(self):
        for vals in ({'sab_generated_from_calculation': False}, {'sab_calculation_source_line_id': 99}):
            with self.subTest(vals=vals):
                self.assert_blocked(lambda: self.guard.write(vals))

    def test_explicit_draft_or_native_order_remains_editable(self):
        self.env.context = {'sab_offer_release_write': True}
        for order_id in (2, 3):
            with self.subTest(order_id=order_id):
                self.line.order_id = self.env.orders[order_id]
                self.guard.create([{'order_id': order_id, 'product_id': 10}])
                self.assertTrue(self.guard.write({'price_unit': 99}))
                self.assertTrue(self.guard.unlink())

    def test_default_draft_order_remains_editable(self):
        self.env.default_order_id = 2
        self.assertEqual(self.guard.create([{'product_id': 10}])[0].order_id.id, 2)

    def test_native_advance_creation_sync_and_orphan_cleanup(self):
        vals = {'order_id': 1, 'is_downpayment': True, 'product_uom_qty': 0, 'price_unit': 50}
        with scope(self.env, 'create', [1]):
            self.assertTrue(self.guard.create([vals])[0].is_downpayment)
        self.line.is_downpayment = True
        self.line.product_id = False
        self.line.product_uom_qty = 0
        with scope(self.env, 'sync', [20]):
            self.assertTrue(self.guard.write({'price_unit': 60}))
            with self.assertRaises(ValidationError):
                self.guard.write({'sab_calculation_source_line_id': 99})
        with scope(self.env, 'unlink', [20]):
            self.assertTrue(self.guard.unlink())
            self.line.invoice_lines = [1]
            with self.assertRaises(ValidationError):
                self.guard.unlink()


if __name__ == '__main__':
    unittest.main()
