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


class TestNtgPreview(unittest.TestCase):
    def setUp(self):
        self.item = NS(id=5)
        self.revision = NS(id=7, currency_id=NS(compare_amounts=lambda a, b:
            (round(a, 2) > round(b, 2)) - (round(a, 2) < round(b, 2))))
        class Line:
            vals = None
            @staticmethod
            def _snapshot_values(item):
                return {'unit_material_purchase': 99, 'unit_auxiliary_purchase': 0, 'unit_total_minutes': 18.5}
            @classmethod
            def new(cls, vals):
                cls.vals = vals
                return NS(unit_recommended_net_price=42.15, recommended_net_price=84.30)
        self.Line = Line
        self.preview = context['_ntg_preview_values']

    def test_exact_purchase_ek_and_new_ntg(self):
        self.assertEqual(self.preview(self.Line, self.revision, self.item, 13, 3, 2), (39, 2, 42.15, 84.30))
        self.assertEqual(self.Line.vals['unit_material_purchase'], 39)
        self.assertEqual(self.Line.vals['unit_total_minutes'], 18.5)
        self.assertEqual(self.Line.vals['order_id'], 7)
        self.assertEqual(self.Line.vals['calculation_item_id'], 5)
        self.assertTrue(self.Line.vals['is_ntg'] and self.Line.vals['sab_ntg_factor_v1'])
        self.assertFalse(self.Line.vals['lv_position'])
        self.assertEqual(self.Line.vals['sab_position_choice'], 'new_ntg')

    def test_invalid_source(self):
        for price, component, qty in [(0, 3, 2), (-1, 3, 2), (float('nan'), 3, 2), (1e308, 3, 2), (13, 3, 0)]:
            with self.subTest(price=price, component=component, qty=qty), self.assertRaises(ValidationError):
                self.preview(self.Line, self.revision, self.item, price, component, qty)
        self.assertIsNone(self.Line.vals)

    def test_invalid_catalogue(self):
        for auxiliary, time in [(1, 18.5), (0, -1), (0, float('nan'))]:
            self.Line._snapshot_values = staticmethod(lambda item: {
                'unit_material_purchase': 99, 'unit_auxiliary_purchase': auxiliary, 'unit_total_minutes': time})
            with self.subTest(auxiliary=auxiliary, time=time), self.assertRaises(ValidationError):
                self.preview(self.Line, self.revision, self.item, 13, 3, 2)
        self.assertIsNone(self.Line.vals)

    def test_invalid_vk(self):
        for vk, total in [(-1, 1), (1, float('inf')), (float('nan'), 1), (0, 0), (.001, .002)]:
            self.Line.new = classmethod(lambda cls, vals: NS(unit_recommended_net_price=vk, recommended_net_price=total))
            with self.subTest(vk=vk, total=total), self.assertRaises(ValidationError):
                self.preview(self.Line, self.revision, self.item, 13, 3, 2)


    def test_double_negative_factors(self):
        with self.assertRaises(ValidationError):
            self.preview(self.Line, self.revision, self.item, -13, -3, 2)

    def test_transferred_price_consistency(self):
        check = context['_assert_ntg_transferred_price']
        expected = (39, 2, 42.15, 84.30)
        line = NS(unit_material_purchase=39, quantity=2, unit_recommended_net_price=42.15,
                  recommended_net_price=84.30, unit_auxiliary_purchase=0,
                  currency_id=self.revision.currency_id)
        check(line, expected)
        line.unit_recommended_net_price = 42.15001
        check(line, expected)
        for field, value in [('quantity', 3), ('unit_material_purchase', 40),
                             ('unit_recommended_net_price', 43), ('recommended_net_price', 85),
                             ('unit_auxiliary_purchase', 1), ('recommended_net_price', float('nan'))]:
            with self.subTest(field=field, value=value):
                original = getattr(line, field)
                setattr(line, field, value)
                with self.assertRaises(ValidationError):
                    check(line, expected)
                setattr(line, field, original)

    def test_requirement_scope(self):
        class Req(NS):
            def __len__(self):
                return self.count
        source = NS(bom_id=1, quantity=6, unit='pcs', unit_purchase_price=13)
        req = Req(count=1, optional=False, bom_id=1, quantity=6, unit='pcs',
                  unit_purchase_price=13, odoo_product_id=2)
        check = context['_ntg_requirement_source_matches']
        self.assertTrue(check(req, source, 2))
        for field, value in [('count', 0), ('count', 2), ('optional', True), ('bom_id', 3),
                             ('quantity', 7), ('unit', 'm'), ('unit_purchase_price', 14),
                             ('odoo_product_id', 3)]:
            with self.subTest(field=field):
                original = getattr(req, field)
                setattr(req, field, value)
                self.assertFalse(check(req, source, 2))
                setattr(req, field, original)
