"""Pure quantity and cabinet insertion checks, not Odoo integration."""
import ast
import math
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class ValidationError(Exception):
    pass


path = Path(__file__).with_name('sab_purchase_ntg_calculation.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / path.name
nodes = [node for node in ast.parse(path.read_text(encoding='utf-8')).body
         if isinstance(node, ast.FunctionDef)]
context = {'isfinite': math.isfinite, 'fsum': math.fsum, 'ValidationError': ValidationError, '_': lambda value: value}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), context)
quantity = context['_exact_ntg_quantity']
sequence = context['_ntg_insert_sequence']


class TestPurchaseNtgCalculation(unittest.TestCase):
    def test_quantity_component_ratio(self):
        self.assertEqual(quantity(2, 2), 1)
        self.assertEqual(quantity(2, 1), 2)
        self.assertEqual(quantity(1, 8), 0.125)

    def test_inexact_quantity(self):
        with self.assertRaises(ValidationError):
            quantity(1, 3)

    def test_nonpositive_or_nonfinite(self):
        for q in (0, -1, float('inf'), float('nan')):
            with self.subTest(q=q), self.assertRaises(ValidationError):
                quantity(q, 1)
            with self.subTest(q=q), self.assertRaises(ValidationError):
                quantity(1, q)

    def test_exact_cabinet_not_first(self):
        rows = [(1, 'cabinet', 10), (2, 'item', 20), (3, 'cabinet_end', 30),
                (4, 'cabinet', 40), (5, 'item', 50), (6, 'cabinet_end', 60)]
        self.assertEqual(sequence(rows, 1), 29)
        self.assertEqual(sequence(rows, 4), 59)

    def test_multiple_additions_before_end(self):
        rows = [(1, 'cabinet', 10), (2, 'item', 29), (3, 'cabinet_end', 30)]
        self.assertEqual(sequence(rows, 1), 29)

    def test_section_closed(self):
        rows = [(1, 'cabinet', 10), (2, 'section', 20), (3, 'item', 30),
                (4, 'section_end', 40), (5, 'cabinet_end', 50)]
        self.assertEqual(sequence(rows, 1), 49)

    def test_open_section_rejected(self):
        with self.assertRaises(ValidationError):
            sequence([(1, 'cabinet', 10), (2, 'section', 20), (3, 'cabinet_end', 30)], 1)

    def test_missing_cabinet_or_end_rejected(self):
        for rows, target in [([(1, 'cabinet', 10)], 1),
                             ([(1, 'cabinet', 10), (2, 'cabinet_end', 20)], 3),
                             ([(1, 'cabinet', 10), (2, 'cabinet', 20), (3, 'cabinet_end', 30)], 1)]:
            with self.subTest(rows=rows), self.assertRaises(ValidationError):
                sequence(rows, target)

    def test_no_ordering_gap_rejected(self):
        with self.assertRaises(ValidationError):
            sequence([(1, 'cabinet', 10), (2, 'item', 20), (3, 'cabinet_end', 20)], 1)


class TestSameMaterialComponents(unittest.TestCase):
    def setUp(self):
        self.product = object()
        self.total = context['_same_material_component_quantity']

    def component(self, qty, **kw):
        return NS(**(dict(quantity=qty, quantity_per_unit=qty, position_type='normal',
                         optional=False, fixed_quantity=False, odoo_product_id=self.product,
                         unit='pcs') | kw))

    def test_sum(self):
        self.assertEqual(self.total([self.component(1), self.component(2)], self.product, 'pcs', 'quantity'), 3)

    def test_snapshot(self):
        self.assertEqual(self.total([self.component(.25), self.component(.75)], self.product, 'pcs', 'quantity_per_unit'), 1)

    def test_wrong_product(self):
        with self.assertRaises(ValidationError):
            self.total([self.component(1), self.component(2, odoo_product_id=object())], self.product, 'pcs', 'quantity')

    def test_special(self):
        for kw in [dict(optional=True), dict(fixed_quantity=True), dict(position_type='auxiliary_material'), dict(unit='m')]:
            with self.subTest(kw=kw), self.assertRaises(ValidationError):
                self.total([self.component(1, **kw)], self.product, 'pcs', 'quantity')

    def test_invalid_quantity(self):
        for qty in [0, -1, float('nan'), float('inf')]:
            with self.subTest(qty=qty), self.assertRaises(ValidationError):
                self.total([self.component(qty)], self.product, 'pcs', 'quantity')

    def test_empty(self):
        with self.assertRaises(ValidationError):
            self.total([], self.product, 'pcs', 'quantity')

    def test_overflow(self):
        with self.assertRaises(ValidationError):
            self.total([self.component(1e308), self.component(1e308)], self.product, 'pcs', 'quantity')
