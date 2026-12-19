"""Exercise the actual header guard methods with isolated ORM doubles."""
import ast
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class ValidationError(Exception):
    pass


class Base:
    def __init__(self, env, rows=()):
        self.env = env
        self.rows = list(rows)
        self.calls = []

    def __iter__(self):
        return iter(self.rows)

    @property
    def ids(self):
        return [row.id for row in self]

    def ensure_one(self):
        if len(self.rows) != 1:
            raise AssertionError('singleton required')

    def __getattr__(self, name):
        self.ensure_one()
        return getattr(self.rows[0], name)

    def create(self, vals_list):
        self.calls.append(('create', vals_list))
        return vals_list

    def write(self, vals):
        self.calls.append(('write', vals))
        for row in self:
            for key, value in vals.items():
                setattr(row, key, value)
        return True


path = Path(__file__).with_name('sale_order.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / path.name
nodes = ast.parse(path.read_text(encoding='utf-8')).body
methods = {'create', 'write', '_sab_released_offer_protected_fields', '_sab_check_offer_header_write'}
selected = []
for node in nodes:
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
            ('_OFFER_RELEASE_DEFAULTS', '_OFFER_RELEASE_SCOPE') for t in node.targets):
        selected.append(node)
    elif isinstance(node, ast.FunctionDef) and node.name in (
            '_new_offer_release_values', '_check_offer_release_metadata_write', '_store_offer_release'):
        selected.append(node)
    elif isinstance(node, ast.ClassDef) and node.name == 'SaleOrder':
        node.body = [m for m in node.body if isinstance(m, ast.FunctionDef) and m.name in methods]
        selected.append(node)
ctx = {'ContextVar': ContextVar, 'models': NS(Model=Base),
       'api': NS(model_create_multi=lambda f: f, model=lambda f: f),
       'fields': NS(Datetime=NS(now=lambda: '2026-12-19 08:00:00')),
       'ValidationError': ValidationError, '_': lambda s: s}
exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), 'exec'), ctx)
Guard = ctx['SaleOrder']
store = ctx['_store_offer_release']
scope = ctx['_OFFER_RELEASE_SCOPE']


def row(ident=1, released=False, state='draft'):
    return NS(id=ident, state=state, sab_project_id=NS(id=20),
              sab_offer_release_state='released' if released else 'draft',
              sab_offer_released_at=False, sab_offer_released_by_id=False,
              sab_offer_reference='A-TEST', name='A-TEST', sab_additional_order_factor=1.2)


class OfferHeaderReleaseGuardTest(unittest.TestCase):
    def setUp(self):
        self.env = NS(cr=object(), uid=7, user=NS(id=7), context={})

    def test_create_always_initializes_draft(self):
        model = Guard(self.env)
        actual = model.create([{'partner_id': 2}, {'partner_id': 3, 'sab_offer_release_state': 'draft'}])
        for values in actual:
            self.assertEqual(values['sab_offer_release_state'], 'draft')
            self.assertFalse(values['sab_offer_released_at'])
            self.assertFalse(values['sab_offer_released_by_id'])

    def test_create_rejects_explicit_forgery(self):
        for values in ({'sab_offer_release_state': 'released'}, {'sab_offer_released_by_id': 7},
                       {'sab_offer_released_at': '2026-12-19'}):
            model = Guard(self.env)
            with self.assertRaises(ValidationError):
                model.create([values])
            self.assertFalse(model.calls)

    def test_create_rejects_context_forgery_even_with_explicit_draft(self):
        for key, value in (('sab_offer_release_state', 'released'),
                           ('sab_offer_released_at', '2026-12-19'), ('sab_offer_released_by_id', 7)):
            self.env.context = {'default_' + key: value, 'sab_offer_release_write': True}
            model = Guard(self.env)
            with self.assertRaises(ValidationError):
                model.create([{'sab_offer_release_state': 'draft'}])
            self.assertFalse(model.calls)

    def test_direct_release_and_rollback_of_release_forbidden(self):
        self.env.context = {'sab_offer_release_write': True}
        for target in (row(), row(released=True)):
            model = Guard(self.env, [target])
            for vals in ({'sab_offer_release_state': 'released'}, {'sab_offer_release_state': 'draft'},
                         {'sab_offer_released_at': False}, {'sab_offer_released_by_id': 9}):
                with self.assertRaises(ValidationError):
                    model.write(vals)
            self.assertFalse(model.calls)

    def test_protected_header_fields_cannot_borrow_legacy_context(self):
        self.env.context = {'sab_offer_release_write': True}
        model = Guard(self.env, [row(released=True)])
        for field in model._sab_released_offer_protected_fields():
            with self.subTest(field=field), self.assertRaises(ValidationError):
                model.write({field: 2})
        self.assertFalse(model.calls)

    def test_mixed_recordset_is_rejected_before_base_write(self):
        model = Guard(self.env, [row(1), row(2, released=True)])
        with self.assertRaises(ValidationError):
            model.write({'sab_material_factor': 4.0})
        self.assertFalse(model.calls)

    def test_draft_changes_and_native_state_transition_still_work(self):
        draft = Guard(self.env, [row()])
        self.assertTrue(draft.write({'sab_material_factor': 1.4}))
        released = Guard(self.env, [row(released=True)])
        self.assertTrue(released.write({'state': 'sale', 'client_order_ref': 'TEST-1'}))
        self.assertEqual(released.state, 'sale')

    def test_private_release_is_exact_and_scope_is_reset(self):
        model = Guard(self.env, [row()])
        self.assertTrue(store(model))
        self.assertEqual(model.sab_offer_release_state, 'released')
        self.assertEqual(model.sab_offer_released_by_id, 7)
        self.assertIsNone(scope.get())
        with self.assertRaises(ValidationError):
            store(model)

    def test_release_scope_cannot_be_borrowed_by_other_order_user_or_cursor(self):
        values = {'sab_offer_release_state': 'released', 'sab_offer_released_at': 'DATE',
                  'sab_offer_released_by_id': 7}
        token = scope.set((self.env.cr, self.env.uid, (1,), dict(values)))
        try:
            for model in (Guard(self.env, [row(2)]),
                          Guard(NS(cr=self.env.cr, uid=8, context={}), [row()]),
                          Guard(NS(cr=object(), uid=7, context={}), [row()])):
                with self.assertRaises(ValidationError):
                    model.write(values)
                self.assertFalse(model.calls)
            with self.assertRaises(ValidationError):
                Guard(self.env, [row()]).write(dict(values, sab_material_factor=5))
        finally:
            scope.reset(token)

    def test_scope_is_reset_after_native_write_failure(self):
        class Failing(Guard):
            def write(self, vals):
                self._sab_check_offer_header_write(vals)
                raise RuntimeError('native failure')
        with self.assertRaises(RuntimeError):
            store(Failing(self.env, [row()]))
        self.assertIsNone(scope.get())

    def test_non_offer_cannot_use_release_storage(self):
        target = row()
        target.sab_project_id = False
        model = Guard(self.env, [target])
        with self.assertRaises(ValidationError):
            store(model)
        self.assertFalse(model.calls)


if __name__ == '__main__':
    unittest.main()
