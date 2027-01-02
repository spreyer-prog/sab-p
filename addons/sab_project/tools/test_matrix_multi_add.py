"""Isolated checks for the actual technical multi-add cost and write boundaries."""
import ast
import math
from decimal import Decimal
from pathlib import Path
import unittest
from types import SimpleNamespace


SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_add.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))


def load_helpers():
    methods = [n for n in TREE.body if isinstance(n, ast.FunctionDef)]
    ns = {'math': math, 'Decimal': Decimal}
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns


def load_cost():
    return load_helpers()['_matrix_add_amounts']


def load_writer():
    cls = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'MatrixTechnicalAdd')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'write')

    class Base:
        ids = [8, 2]
        applied = False

        def __init__(self):
            self.env = SimpleNamespace(cr=SimpleNamespace(execute=lambda *args: None))

        def check_access(self, mode):
            assert mode == 'write'

        def invalidate_recordset(self, fields):
            assert fields == ['applied', 'product_id', 'unit_purchase_price']

        def filtered(self, field):
            return self.applied

        def write(self, vals):
            return vals

    cls = ast.ClassDef(name='MatrixTechnicalAdd', bases=[ast.Name(id='Base', ctx=ast.Load())],
                       keywords=[], body=[method], decorator_list=[])
    ns = {'Base': Base, '_': lambda v: v, 'ValidationError': ValueError}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(SOURCE), 'exec'), ns)
    return ns['MatrixTechnicalAdd']()

def load_applier():
    """Run the actual action body with isolated recordset/transaction doubles."""
    from contextlib import nullcontext

    cls = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'MatrixTechnicalAdd')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'action_apply')

    class Records(list):
        def __sub__(self, other):
            return Records(x for x in self if x not in other)

        def _sab_lock_technical_boms(self):
            pass

        def invalidate_recordset(self, fields=None):
            pass

        def check_access(self, mode):
            pass

        def filtered(self, predicate):
            return Records(x for x in self if predicate(x))

        @property
        def line_ids(self):
            return Records()

    class Env:
        def __init__(self):
            self.cr = SimpleNamespace(execute=lambda *args: None, savepoint=nullcontext)
            self.created = []
            self.audit = []

        def ref(self, xmlid):
            return xmlid

        def __getitem__(self, name):
            assert name == 'sab.project.bom.line'
            return SimpleNamespace(create=self.created.extend)

    class Base:
        id = 1
        applied = False
        confirm_add = False
        quantity = 2
        unit_purchase_price = 13
        reason = 'Regression'

        def __init__(self):
            self.env = Env()
            self.available_cabinet_ids = Records(
                SimpleNamespace(id=i, sab_material_revision=1, sab_material_baseline_known=True)
                for i in (1, 3))
            self.cabinet_ids = Records(self.available_cabinet_ids)
            self.source_revisions = {'1': 1, '3': 1}
            self.project_id = False
            self.scope_company_id = 1
            self.scope_order_ids = [1]
            self.order_id = SimpleNamespace(ids=[1], company_id=1, _sab_lock_bom_order=lambda: None,
                invalidate_recordset=lambda fields: None,
                _sab_matrix_editable_cabinets=lambda: self.available_cabinet_ids)
            product = SimpleNamespace(id=42, active=True, type='consu', sab_is_montage_time=False,
                company_id=1, uom_id='uom.product_uom_unit', check_access=lambda mode: None)
            product.exists = lambda: product
            self.product_id = product

        def ensure_one(self):
            pass

        def check_access(self, mode):
            pass

        def invalidate_recordset(self):
            pass

        def write(self, vals):
            self.applied = vals['applied']

    def edit(env, selected, reason):
        env.audit.append(reason)
        return nullcontext()

    cls = ast.ClassDef(name='MatrixTechnicalAdd', bases=[ast.Name(id='Base', ctx=ast.Load())],
                       keywords=[], body=[method], decorator_list=[])
    def resolve(order, project, company):
        assert company == 1
        orders = project.orders if project else order
        editable = orders._sab_matrix_editable_cabinets()
        return orders, editable, editable

    ns = {**load_helpers(), 'Base': Base, '_': lambda v: v, 'ValidationError': ValueError,
          '_engineer': lambda env: None, '_technical_edit': edit, '_matrix_add_scope': resolve}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(SOURCE), 'exec'), ns)
    return ns['MatrixTechnicalAdd']()


class MatrixMultiAddTests(unittest.TestCase):
    def test_explicit_cabinet_count_and_decimal_cost(self):
        cost = load_cost()
        self.assertEqual(cost(2, 2, 13), (True, 26.0, 52.0))
        self.assertEqual(cost(3, 0.1, 0.2), (True, 0.02, 0.06))

    def test_unknown_price_and_empty_scope_not_reported_as_zero_cost(self):
        cost = load_cost()
        for args in ((0, 2, 13), (2, 0, 13), (2, 2, 0), (2, -1, 13),
                     (2, 2, -13), (2, float('nan'), 13), (2, 2, float('inf')),
                     (2, 1e308, 1e308)):
            with self.subTest(args=args):
                self.assertEqual(cost(*args), (False, 0.0, 0.0))

    def test_protected_scope_and_replay(self):
        wizard = load_writer()
        for field in ('order_id', 'project_id', 'scope_company_id', 'scope_order_ids',
                      'available_cabinet_ids', 'source_revisions', 'applied'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                wizard.write({field: False})
        wizard.applied = True
        with self.assertRaises(ValueError):
            wizard.write({'quantity': 4})

    def test_change_resets_confirmation_but_explicit_form_confirmation_is_kept(self):
        wizard = load_writer()
        self.assertEqual(wizard.write({'quantity': 4}), {'quantity': 4, 'confirm_add': False})
        self.assertEqual(wizard.write({'quantity': 4, 'confirm_add': True}),
                         {'quantity': 4, 'confirm_add': True})

    def test_apply_requires_explicit_scope_and_confirmation(self):
        wizard = load_applier()
        selected = wizard.cabinet_ids
        wizard.cabinet_ids = type(selected)()
        with self.assertRaisesRegex(ValueError, 'Verteiler ausdrücklich auswählen'):
            wizard.action_apply()
        wizard.cabinet_ids = selected
        with self.assertRaisesRegex(ValueError, 'Bestätigung eingeben'):
            wizard.action_apply()
        self.assertFalse(wizard.env.created)
        self.assertFalse(wizard.applied)

    def test_apply_rejects_stale_revision(self):
        wizard = load_applier()
        wizard.confirm_add = True
        wizard.source_revisions['3'] = 0
        with self.assertRaisesRegex(ValueError, 'zwischenzeitlich geändert'):
            wizard.action_apply()
        self.assertFalse(wizard.env.created)

    def test_project_membership_change_prevents_any_write(self):
        wizard = load_applier()
        wizard.project_id = SimpleNamespace(orders=wizard.order_id)
        wizard.scope_order_ids = [1, 2]
        wizard.confirm_add = True
        with self.assertRaisesRegex(ValueError, 'Projektaufträge wurden zwischenzeitlich geändert'):
            wizard.action_apply()
        self.assertFalse(wizard.env.created)
        self.assertFalse(wizard.applied)

    def test_project_scope_uses_same_guarded_write(self):
        wizard = load_applier()
        wizard.order_id.ids = [1, 2]
        wizard.project_id = SimpleNamespace(orders=wizard.order_id)
        wizard.scope_order_ids = [1, 2]
        wizard.confirm_add = True
        self.assertEqual(wizard.action_apply(), {'type': 'ir.actions.act_window_close'})
        self.assertEqual([r['bom_id'] for r in wizard.env.created], [1, 3])
        self.assertTrue(wizard.applied)

    def test_apply_creates_selected_rows_once_with_audit(self):
        wizard = load_applier()
        wizard.confirm_add = True
        self.assertEqual(wizard.action_apply(), {'type': 'ir.actions.act_window_close'})
        self.assertTrue(wizard.applied)
        self.assertEqual([(r['bom_id'], r['odoo_product_id'], r['quantity'], r['unit_purchase_price'])
                          for r in wizard.env.created], [(1, 42, 2, 13), (3, 42, 2, 13)])
        self.assertEqual(wizard.env.audit, ['Technik: Material in mehreren Verteilern ergänzt: Regression'])
        with self.assertRaisesRegex(ValueError, 'bereits ausgeführt'):
            wizard.action_apply()
        self.assertEqual(len(wizard.env.created), 2)


if __name__ == '__main__':
    unittest.main()
