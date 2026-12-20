"""Isolated checks for the actual technical multi-add cost and write boundaries."""
import ast
import math
from decimal import Decimal
from pathlib import Path
import unittest
from types import SimpleNamespace


SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_add.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))


def load_cost():
    method = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == '_matrix_add_amounts')
    ns = {'math': math, 'Decimal': Decimal}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE), 'exec'), ns)
    return ns[method.name]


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
            assert fields == ['applied']

        def filtered(self, field):
            return self.applied

        def write(self, vals):
            return vals

    cls = ast.ClassDef(name='MatrixTechnicalAdd', bases=[ast.Name(id='Base', ctx=ast.Load())],
                       keywords=[], body=[method], decorator_list=[])
    ns = {'Base': Base, '_': lambda v: v, 'ValidationError': ValueError}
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
        for field in ('order_id', 'available_cabinet_ids', 'source_revisions', 'applied'):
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


if __name__ == '__main__':
    unittest.main()
