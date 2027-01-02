"""Exercise persisted source selection and native move preparation without Odoo."""
import ast
import math
from pathlib import Path
from types import SimpleNamespace as N
import unittest


class ValidationError(Exception):
    pass


class Source(N):
    def __bool__(self):
        return bool(self.id)

    def with_env(self, env):
        return Source(**dict(vars(self), env=env))


class Rows(list):
    @property
    def requirement_id(self):
        return self[0].requirement_id or Source(id=False)


class Base:
    def __init__(self, *, tracked=True, suite=True, free=False):
        self.id = 1
        self.env = object()
        self.sab_material_allocation_tracked = tracked
        self.order_id = N(sab_is_suite_order=suite)
        self.sab_purchase_requirement_id = False if free else Source(
            id=2, project_id=N(id=3), bom_id=N(id=4), source_cabinet_bom_id=N(id=5))
        self.sab_free_stock_article_id = N(id=6) if free else False
        self.product_id = N(id=7)
        self.product_uom_id = N(id=8)
        self.product_qty = 9
        self.display_type = False
        self.calls = []
        self.rows = Rows()
        if tracked and suite:
            self.rows.append(N(purchase_line_id=self, requirement_id=self.sab_purchase_requirement_id,
                               stock_article_id=self.sab_free_stock_article_id,
                               allocation_key='stock:6' if free else 'requirement:2',
                               product_id=self.product_id, uom_id=self.product_uom_id, quantity=9))

    def __iter__(self):
        yield self

    def ensure_one(self):
        pass

    def check_access(self, mode):
        self.calls.append(mode)

    def _sab_allocation_rows(self):
        self.calls.append('rows')
        return self.rows

    def _prepare_stock_move_vals(self, picking, price_unit, product_uom_qty, product_uom):
        self.calls.append('native')
        return {'product_uom_qty': product_uom_qty, 'price_unit': price_unit}


def load_model():
    root = Path(__file__).resolve().parents[1] / 'models'
    ns = {'Base': Base, 'ValidationError': ValidationError, '_': lambda message: message,
          'isfinite': math.isfinite, 'isclose': math.isclose}
    for filename, cls_name, method, base in (
            ('sab_purchase_material_allocation.py', 'PurchaseOrderLineSabAllocation',
             '_sab_requirement_for_new_stock_move', 'Base'),
            ('sab_odoo_stock_bridge.py', 'PurchaseOrderLineSabStockAssignment',
             '_prepare_stock_move_vals', 'PurchaseOrderLineSabAllocation')):
        tree = ast.parse((root / filename).read_text(encoding='utf-8'))
        nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef)
                 and n.name in ('_allocation_values', '_assert_allocations'))
                 or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name)
                     and t.id == '_ERROR' for t in n.targets))]
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name)
        cls.bases = [ast.Name(id=base, ctx=ast.Load())]
        cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == method]
        if not cls.body:
            cls.body = [ast.Pass()]
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes + [cls], type_ignores=[])),
                     filename, 'exec'), ns)
    return ns['PurchaseOrderLineSabStockAssignment']


class PersistedStockSourceTest(unittest.TestCase):
    def setUp(self):
        self.model = load_model()

    def prepare(self, line):
        return line._prepare_stock_move_vals(None, 20, 2, None)

    def test_project_source_and_native_partial_quantity(self):
        line = self.model()
        self.assertEqual(self.prepare(line), {
            'product_uom_qty': 2, 'price_unit': 20, 'sab_purchase_requirement_id': 2,
            'sab_project_id': 3, 'sab_procurement_bom_id': 4, 'sab_source_cabinet_bom_id': 5})
        self.assertEqual(line.calls, ['read', 'rows', 'native'])
        self.assertIs(line._sab_requirement_for_new_stock_move().env, line.env)

    def test_corrupt_rows_fail_before_native(self):
        for field, value in (('quantity', 8), ('uom_id', N(id=99)), ('product_id', N(id=99)),
                             ('requirement_id', N(id=99)), ('allocation_key', 'stock:2')):
            line = self.model()
            setattr(line.rows[0], field, value)
            with self.subTest(field=field), self.assertRaises(ValidationError):
                self.prepare(line)
            self.assertNotIn('native', line.calls)
        for mode in ('missing', 'duplicate', 'untracked'):
            line = self.model()
            if mode == 'missing':
                line.rows.clear()
            elif mode == 'duplicate':
                line.rows.append(line.rows[0])
            else:
                line.sab_material_allocation_tracked = False
            with self.subTest(mode=mode), self.assertRaises(ValidationError):
                self.prepare(line)
            self.assertNotIn('native', line.calls)

    def test_free_stock_no_project_or_implicit_fallback(self):
        line = self.model(free=True)
        self.assertEqual(self.prepare(line), {'product_uom_qty': 2, 'price_unit': 20})
        self.assertFalse(line._sab_requirement_for_new_stock_move())
        line.rows.clear()
        with self.assertRaises(ValidationError):
            self.prepare(line)

    def test_legacy_and_ordinary_unchanged(self):
        line = self.model(tracked=False)
        self.assertEqual(self.prepare(line)['sab_purchase_requirement_id'], 2)
        ordinary = self.model(tracked=False, suite=False, free=True)
        self.assertEqual(self.prepare(ordinary), {'product_uom_qty': 2, 'price_unit': 20})
        self.assertEqual(ordinary.calls, ['native'])


if __name__ == '__main__':
    unittest.main()
