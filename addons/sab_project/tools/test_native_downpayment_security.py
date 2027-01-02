"""Isolated checks of the actual native down-payment scope, not Odoo integration."""
import ast
from contextlib import contextmanager
from contextvars import ContextVar
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).with_name('sab_offer_release_order_line_security.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / path.name
nodes = ast.parse(path.read_text(encoding='utf-8')).body
context = {'ContextVar': ContextVar, 'contextmanager': contextmanager, 'isfinite': isfinite}
exec(compile(ast.Module(body=[node for node in nodes if isinstance(node, ast.FunctionDef)
    or (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
        ('_NATIVE_DP_SCOPE', '_DP_SYNC_FIELDS') for t in node.targets))], type_ignores=[]), str(path), 'exec'), context)
scope = context['_native_dp_scope']
create_allowed = context['_native_dp_create_allowed']
sync_allowed = context['_native_dp_sync_allowed']
unlink_allowed = context['_native_dp_unlink_allowed']


class TestNativeDownpaymentSecurity(unittest.TestCase):
    def setUp(self):
        self.env = NS(cr=object(), uid=5, context={})
        self.order = NS(id=10, state='sale')
        self.vals = dict(order_id=10, is_downpayment=True, product_uom_qty=0,
                         price_unit=50, tax_ids=[], analytic_distribution={}, extra_tax_data={}, sequence=11)
        self.section = dict(order_id=10, is_downpayment=True, display_type='line_section', sequence=10)
        self.line = NS(id=20, env=self.env, is_downpayment=True, display_type=False,
                       product_id=False, product_uom_qty=0, invoice_lines=[])

    def test_native_creation_and_section_are_separate(self):
        with scope(self.env, 'create', [10]):
            self.assertTrue(create_allowed(self.env, self.order, self.vals))
            self.assertFalse(create_allowed(self.env, self.order, self.section))
        with scope(self.env, 'section', [10]):
            self.assertTrue(create_allowed(self.env, self.order, self.section))
            self.assertFalse(create_allowed(self.env, self.order, self.vals))

    def test_forged_context_cannot_create(self):
        self.env.context = {'default_is_downpayment': True, 'sab_native_downpayment_scope': True}
        self.assertFalse(create_allowed(self.env, self.order, self.vals))
        self.assertFalse(create_allowed(self.env, self.order, self.section))

    def test_no_contract_change_even_inside_scope(self):
        with scope(self.env, 'create', [10]):
            for change in ({'product_id': 3}, {'product_uom_qty': 1}, {'order_id': 11},
                           {'is_downpayment': False}, {'price_unit': float('nan')}, {'discount': 50},
                           {'display_type': 'line_note'}, {'product_template_id': 3}):
                with self.subTest(change=change):
                    self.assertFalse(create_allowed(self.env, self.order, dict(self.vals, **change)))
            self.order.state = 'draft'
            self.assertFalse(create_allowed(self.env, self.order, self.vals))

    def test_other_transaction_and_user_excluded(self):
        with scope(self.env, 'create', [10]):
            for other in (NS(cr=object(), uid=5, context={}), NS(cr=self.env.cr, uid=6, context={})):
                self.assertFalse(create_allowed(other, self.order, self.vals))
            self.assertFalse(create_allowed(self.env, NS(id=11, state='sale'), dict(self.vals, order_id=11)))

    def test_client_defaults_cannot_change_native_derived_line(self):
        with scope(self.env, 'create', [10]):
            for field in ('product_id', 'product_uom_qty', 'discount', 'price_unit', 'order_id'):
                self.env.context = {'default_' + field: 1}
                self.assertFalse(create_allowed(self.env, self.order, self.vals))

    def test_scope_is_reset_after_exception(self):
        with self.assertRaises(RuntimeError):
            with scope(self.env, 'create', [10]):
                raise RuntimeError('rollback')
        self.assertFalse(create_allowed(self.env, self.order, self.vals))

    def test_native_sync_only_exact_derived_fields(self):
        self.assertFalse(sync_allowed(self.line, {'price_unit': 60}))
        with scope(self.env, 'sync', [20]):
            self.assertTrue(sync_allowed(self.line, {'price_unit': 60, 'tax_ids': [], 'name': 'posted'}))
            for vals in ({'product_uom_qty': 1}, {'is_downpayment': False}, {'order_id': 11}, {'sequence': 8}):
                self.assertFalse(sync_allowed(self.line, vals))
            self.line.id = 21
            self.assertFalse(sync_allowed(self.line, {'price_unit': 60}))

    def test_sync_cannot_change_material_or_section(self):
        with scope(self.env, 'sync', [20]):
            for field, value in (('product_id', 4), ('product_uom_qty', 1), ('is_downpayment', False), ('display_type', 'line_section')):
                with self.subTest(field=field):
                    line = NS(**{**vars(self.line), field: value})
                    self.assertFalse(sync_allowed(line, {'price_unit': 60}))

    def test_unlink_requires_exact_orphaned_derived_line(self):
        self.assertFalse(unlink_allowed(self.line))
        with scope(self.env, 'unlink', [20]):
            self.assertTrue(unlink_allowed(self.line))
            self.line.invoice_lines = [1]
            self.assertFalse(unlink_allowed(self.line))
            self.line.invoice_lines = []
            self.line.product_id = 4
            self.assertFalse(unlink_allowed(self.line))


if __name__ == '__main__':
    unittest.main()
