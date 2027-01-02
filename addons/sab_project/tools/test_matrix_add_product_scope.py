"""Run actual multi-add preview, onchange and write code without an Odoo runtime."""
import ast
import math
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_add.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))


class Product(SimpleNamespace):
    def exists(self):
        return self

    def with_company(self, company):
        assert company == 1
        return self


def product(id, price, **vals):
    return Product(**dict(dict(id=id, active=True, type='consu', company_id=False,
        sab_is_montage_time=False, uom_id='uom.product_uom_unit', standard_price=price), **vals))


class WizardBase:
    ids = [1]
    applied = False
    quantity = 2
    cabinet_ids = [1, 2]

    def __init__(self):
        self.product_id = product(1, 17)
        self.unit_purchase_price = 23
        self.confirm_add = True
        self.order_id = SimpleNamespace(company_id=1)
        self.scope_company_id = False
        self.products = {p.id: p for p in (self.product_id, product(2, 13,
            uom_id='uom.product_uom_meter'), product(3, 0), product(4, 23),
            product(5, 6, type='service'), product(6, 8, company_id=2),
            product(7, 9, uom_id='unsupported'), product(8, float('nan')),
            product(9, 8, active=False), product(10, 8, sab_is_montage_time=True))}
        self.env = SimpleNamespace(cr=SimpleNamespace(execute=lambda *args: None), ref=lambda xmlid: xmlid)

    def __iter__(self):
        return iter([self])

    def check_access(self, mode):
        assert mode == 'write'

    def invalidate_recordset(self, fields):
        pass

    def ensure_one(self):
        pass

    def filtered(self, field):
        assert field == 'applied'
        return self.applied

    def write(self, vals):
        return vals


class Env(SimpleNamespace):
    def __getitem__(self, model):
        assert model == 'product.product'
        return SimpleNamespace(browse=lambda id: self.wizard.products[id] if id else EmptyProduct())


class EmptyProduct:
    def __bool__(self):
        return False

    def exists(self):
        return self


def wizard():
    cls = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'MatrixTechnicalAdd')
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in
               ('write', '_compute_preview', '_onchange_material_product')]
    for node in methods:
        node.decorator_list = []
    helpers = [n for n in TREE.body if isinstance(n, ast.FunctionDef)]
    new_cls = ast.ClassDef(name='MatrixTechnicalAdd', bases=[ast.Name(id='WizardBase', ctx=ast.Load())],
                           keywords=[], body=methods, decorator_list=[])
    ns = {'math': math, 'Decimal': Decimal, 'WizardBase': WizardBase,
          '_': lambda v: v, 'ValidationError': ValueError}
    exec(compile(ast.fix_missing_locations(ast.Module(body=helpers + [new_cls], type_ignores=[])),
                 str(SOURCE), 'exec'), ns)
    result = ns['MatrixTechnicalAdd']()
    result.env = Env(**vars(result.env), wizard=result)
    return result


class ProductScopeTests(unittest.TestCase):
    def test_rpc_product_change_never_reuses_old_reviewed_price(self):
        w = wizard()
        self.assertEqual(w.write({'product_id': 2, 'confirm_add': True}),
                         {'product_id': 2, 'unit_purchase_price': 13, 'confirm_add': False})

    def test_unchanged_numeric_suggestion_can_keep_explicit_confirmation(self):
        w = wizard()
        self.assertEqual(w.write({'product_id': 4, 'confirm_add': True}),
                         {'product_id': 4, 'unit_purchase_price': 23, 'confirm_add': True})
        self.assertFalse(w.write({'product_id': 4})['confirm_add'])

    def test_explicit_new_price_and_unchanged_product_remain_editable(self):
        w = wizard()
        self.assertEqual(w.write({'product_id': 2, 'unit_purchase_price': 15, 'confirm_add': True}),
                         {'product_id': 2, 'unit_purchase_price': 15, 'confirm_add': True})
        self.assertEqual(w.write({'product_id': 1}), {'product_id': 1, 'confirm_add': False})

    def test_unknown_or_invalid_new_product_clears_old_price(self):
        w = wizard()
        for id in (False, 3, 5, 6, 7, 8, 9, 10):
            with self.subTest(id=id):
                self.assertEqual(w.write({'product_id': id, 'confirm_add': True}),
                                 {'product_id': id, 'unit_purchase_price': 0, 'confirm_add': False})

    def test_onchange_suggestion_and_preview_are_current(self):
        w = wizard()
        w.product_id = w.products[2]
        w._onchange_material_product()
        self.assertEqual(w.unit_purchase_price, 13)
        self.assertFalse(w.confirm_add)
        w._compute_preview()
        self.assertTrue(w.material_add_allowed and w.preview_known)
        self.assertEqual((w.preview_each, w.preview_total), (26, 52))

    def test_preview_not_known_for_ineligible_product_even_with_positive_manual_price(self):
        w = wizard()
        for id in (5, 6, 7, 9, 10):
            with self.subTest(id=id):
                w.product_id = w.products[id]
                w._compute_preview()
                self.assertFalse(w.material_add_allowed or w.preview_known)
                self.assertEqual((w.preview_each, w.preview_total), (0, 0))

    def test_project_preview_uses_captured_company_without_order(self):
        w = wizard()
        w.order_id = SimpleNamespace(company_id=False)
        w.scope_company_id = 1
        w.product_id = w.products[2]
        w._onchange_material_product()
        w._compute_preview()
        self.assertEqual((w.unit_purchase_price, w.preview_each, w.preview_total), (13, 26, 52))

    def test_unknown_cost_not_mistaken_for_free_material(self):
        w = wizard()
        w.product_id = w.products[3]
        w._onchange_material_product()
        w._compute_preview()
        self.assertTrue(w.material_add_allowed)
        self.assertFalse(w.preview_known)
        self.assertEqual(w.unit_purchase_price, 0)
        w.unit_purchase_price = 11
        w._compute_preview()
        self.assertTrue(w.preview_known)
        self.assertEqual(w.preview_total, 44)


if __name__ == '__main__':
    unittest.main()
