"""Isolated checks of the actual manual NTG helper functions (no Odoo registry)."""
import ast
import json
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).with_name('sab_purchase_ntg_manual.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_manual.py'


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


context = {'isfinite': isfinite, '_': lambda text: text,
           'ValidationError': ValidationError, 'AccessError': AccessError,
           'Command': NS(create=lambda values: (0, 0, values))}
parsed = ast.parse(path.read_text(encoding='utf-8'))
exec(compile(ast.Module(body=[node for node in parsed.body if isinstance(node, ast.FunctionDef)],
                        type_ignores=[]), str(path), 'exec'), context)


calc_path = path.with_name('sab_purchase_ntg_calculation.py')
quantity_node = next(node for node in ast.parse(calc_path.read_text(encoding='utf-8')).body
                     if isinstance(node, ast.FunctionDef) and node.name == '_exact_ntg_quantity')
exec(compile(ast.Module(body=[quantity_node], type_ignores=[]), str(calc_path), 'exec'), context)


class TestManualNtg(unittest.TestCase):
    def setUp(self):
        self.product = NS(id=5)
        self.source = NS(id=7, odoo_product_id=self.product, product_id=False,
                         sab_purchase_ntg_revision_id=NS(id=10), bom_id=NS(id=11),
                         source_cabinet_bom_id=NS(id=12), source_cabinet_line_id=NS(id=13),
                         supplier_product_id=NS(id=14), quantity=2, unit='pcs',
                         unit_purchase_price=13, optional=False, sab_material_removed=False,
                         sab_extra_material_usage='ntg', note='SYN')

    def test_explicit_zero_and_positive_minutes(self):
        check = context['_manual_values']
        self.assertEqual(check(' SYN ', 0, True), ('SYN', 0))
        self.assertEqual(check('SYN', 18.5, True), ('SYN', 18.5))

    def test_invalid_manual_input(self):
        check = context['_manual_values']
        for args in [('', 5, True), (' ', 5, True), ('SYN', 0, False),
                     ('SYN', -1, True), ('SYN', float('nan'), True), ('SYN', float('inf'), True)]:
            with self.subTest(args=args), self.assertRaises(ValidationError):
                check(*args)

    def test_exact_single_material_and_manual_time(self):
        values = context['_manual_item_values'](self.source, 'SYN', 19)
        self.assertEqual(values['additional_time_minutes'], 19)
        self.assertEqual([values[key] for key in ('mechanical_factor', 'wiring_factor', 'testing_factor')], [0, 0, 0])
        self.assertEqual(values['product_line_ids'], [(0, 0, {'position_type': 'normal',
            'odoo_product_id': 5, 'quantity': 1.0, 'unit': 'pcs', 'fixed_quantity': False, 'optional': False})])
        self.assertEqual(values['quotation_text'], 'SYN')
        self.assertEqual(values['standard_odoo_product_id'], 5)
        self.assertIn('7', values['notes'])

    def test_legacy_product_resolves_to_native_identity(self):
        self.source.odoo_product_id = False
        self.source.product_id = NS(odoo_product_id=self.product)
        self.assertEqual(context['_manual_item_values'](self.source, 'SYN', 0)['standard_odoo_product_id'], 5)
        self.assertEqual(context['_manual_snapshot'](self.source)[5], 5)

    def test_snapshot_json_roundtrip_and_drift(self):
        snapshot = context['_manual_snapshot']
        before = json.loads(json.dumps(snapshot(self.source)))
        self.assertEqual(snapshot(self.source), before)
        for field, value in [('quantity', 3), ('unit_purchase_price', 14), ('unit', 'm'),
                             ('supplier_product_id', NS(id=99)), ('source_cabinet_line_id', NS(id=98)),
                             ('sab_purchase_ntg_revision_id', NS(id=97)), ('note', 'changed'),
                             ('sab_material_removed', True), ('optional', True)]:
            with self.subTest(field=field):
                old = getattr(self.source, field)
                setattr(self.source, field, value)
                self.assertNotEqual(snapshot(self.source), before)
                setattr(self.source, field, old)
        self.assertEqual(snapshot(self.source), before)

    def test_price_preview(self):
        revision = NS(id=7, currency_id=NS(compare_amounts=lambda a, b:
            (round(a, 2) > round(b, 2)) - (round(a, 2) < round(b, 2))))
        class Line:
            vals = None
            @classmethod
            def new(cls, vals):
                cls.vals = vals
                return NS(unit_recommended_net_price=42.15, recommended_net_price=84.30)
        preview = context['_manual_preview_values']
        self.assertEqual(preview(Line, revision, self.source, 18.5), (13, 2, 42.15, 84.30))
        self.assertEqual(Line.vals['unit_total_minutes'], 18.5)
        self.assertEqual(Line.vals['odoo_product_id'], 5)
        self.assertEqual(Line.vals['unit_material_purchase'], 13)
        self.assertTrue(Line.vals['is_ntg'] and Line.vals['sab_ntg_factor_v1'])
        self.assertFalse(Line.vals['lv_position'])
        preview(Line, revision, self.source, 0)
        self.assertEqual(Line.vals['unit_total_minutes'], 0)
        for minutes in (-1, float('inf'), float('nan')):
            with self.subTest(minutes=minutes), self.assertRaises(ValidationError):
                preview(Line, revision, self.source, minutes)
        for unit, total in ((0, 0), (.001, .002), (1, float('inf')), (float('nan'), 1)):
            Line.new = classmethod(lambda cls, vals: NS(unit_recommended_net_price=unit, recommended_net_price=total))
            with self.subTest(unit=unit, total=total), self.assertRaises(ValidationError):
                preview(Line, revision, self.source, 0)

    def test_role_gate(self):
        check = context['_check_manual_user']
        for group in ('base.group_system', 'sales_team.group_sale_salesman'):
            check(NS(is_superuser=lambda: False, user=NS(has_group=lambda name: name == group)))
        check(NS(is_superuser=lambda: True, user=NS(has_group=lambda name: False)))
        with self.assertRaises(AccessError):
            check(NS(is_superuser=lambda: False, user=NS(has_group=lambda name: False)))

    def test_wizard_protects_source_result_and_reuses_candidate(self):
        cls = next(node for node in parsed.body if isinstance(node, ast.ClassDef) and node.name == 'PurchaseNtgManual')
        methods = {node.name: ast.unparse(node) for node in cls.body if isinstance(node, ast.FunctionDef)}
        for name in ('create', 'write'):
            self.assertIn('source_snapshot', methods[name])
            self.assertIn('result_line_id', methods[name])
        action = methods['action_apply']
        self.assertLess(action.index('_manual_snapshot'), action.index("['sab.calculation.item'].create"))
        self.assertLess(action.index('if existing'), action.index("['sab.calculation.item'].create"))
        self.assertIn('action_sab_select_purchase_ntg_candidate', action)
        self.assertIn('savepoint()', action)


if __name__ == '__main__':
    unittest.main()
