"""Isolated checks of the actual approval snapshot helper (no Odoo runtime)."""
import ast
import json
from math import fsum, isclose, isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).with_name('sab_purchase_ntg_approval.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_approval.py'
ctx = {'isclose': isclose, 'isfinite': isfinite, 'fsum': fsum, 'ValidationError': ValueError, '_': lambda x: x}
helper = next(n for n in ast.parse(path.with_name('sab_purchase_ntg_calculation.py').read_text(encoding='utf-8')).body
              if isinstance(n, ast.FunctionDef) and n.name == '_same_material_component_quantity')
exec(compile(ast.Module(body=[helper], type_ignores=[]), str(path), 'exec'), ctx)
node = next(n for n in ast.parse(path.read_text(encoding='utf-8')).body
            if isinstance(n, ast.FunctionDef) and n.name == '_approved_delta_row')
exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), ctx)
def row(source, line, component):
    return ctx['_approved_delta_row'](source, line, component if isinstance(component, list) else [component])


class ApprovalSnapshot(unittest.TestCase):
    def setUp(self):
        product = NS(id=5)
        origin = NS(id=7)
        cabinet = NS(id=8, cabinet_line_id=origin)
        physical = NS(id=9, bom_id=cabinet, optional=False, sab_material_removed=False,
                      sab_extra_material_usage='ntg', odoo_product_id=product, quantity=2, unit='pcs', unit_purchase_price=19)
        self.source = NS(id=10, source_cabinet_line_id=physical, source_cabinet_bom_id=cabinet,
                         odoo_product_id=product, quantity=2, unit='pcs', unit_purchase_price=19,
                         optional=False, sab_material_removed=False, sab_extra_material_usage='ntg')
        self.component = NS(odoo_product_id=product, position_type='normal', optional=False,
                            fixed_quantity=False, unit='pcs', unit_purchase_price=19, quantity_per_unit=1)
        self.line = NS(id=11, sab_purchase_ntg_material_line_id=self.source, sab_purchase_ntg_origin_line_id=False,
                       line_type='item', parent_cabinet_id=NS(sab_purchase_ntg_origin_line_id=origin),
                       parent_section_id=False, is_ntg=True, sab_ntg_factor_v1=True, lv_position='NTG 1',
                       quantity=2, unit_recommended_net_price=42.15, recommended_net_price=84.30,
                       currency_id=NS(round=lambda x: round(x, 2)), description='SYN Material', unit_total_minutes=18.5,
                       unit_material_purchase=19, unit_auxiliary_purchase=0)

    def test_exact_delta(self):
        result = row(self.source, self.line, self.component)
        self.assertEqual(result['net'], 84.30)
        self.assertEqual(result['unit_ek'], 19)
        self.assertEqual(result['material_id'], 10)
        self.assertEqual(result['cabinet_origin_id'], 7)
        self.assertEqual(json.loads(json.dumps(result)), result)

    def test_component_ratio(self):
        self.component.quantity_per_unit = 2
        self.line.quantity = 1
        self.line.unit_material_purchase = 38
        self.line.recommended_net_price = 42.15
        self.assertEqual(row(self.source, self.line, self.component)['material_quantity'], 2)

    def test_multiple_same_material_components(self):
        self.component.id = 41
        self.component.quantity_per_unit = .25
        other = NS(**vars(self.component))
        other.id = 42
        other.quantity_per_unit = .75
        self.line.unit_material_purchase = 19
        self.line.unit_auxiliary_purchase = 0
        result = row(self.source, self.line, [other, self.component])
        self.assertEqual(result['component_quantities'], [[41, .25], [42, .75]])
        self.assertEqual(result['material_quantity'], 2)
        self.assertEqual(result['net'], 84.30)
        other.unit_purchase_price = 18
        with self.assertRaises(ValueError):
            row(self.source, self.line, [self.component, other])

    def test_multiple_material_price_mismatch(self):
        self.component.id = 41
        self.component.quantity_per_unit = .25
        other = NS(**vars(self.component))
        other.id = 42
        other.quantity_per_unit = .75
        self.line.unit_material_purchase = 20
        self.line.unit_auxiliary_purchase = 0
        with self.assertRaises(ValueError):
            row(self.source, self.line, [self.component, other])

    def test_stale_procurement(self):
        self.source.quantity = 3
        with self.assertRaises(ValueError):
            row(self.source, self.line, self.component)

    def test_stale_price(self):
        self.component.unit_purchase_price = 18
        with self.assertRaises(ValueError):
            row(self.source, self.line, self.component)

    def test_wrong_cabinet(self):
        self.line.parent_cabinet_id.sab_purchase_ntg_origin_line_id = NS(id=99)
        with self.assertRaises(ValueError):
            row(self.source, self.line, self.component)

    def test_no_copied_line(self):
        self.line.sab_purchase_ntg_origin_line_id = NS(id=12)
        with self.assertRaises(ValueError):
            row(self.source, self.line, self.component)

    def test_wrong_total(self):
        self.line.recommended_net_price = 84.31
        with self.assertRaises(ValueError):
            row(self.source, self.line, self.component)

    def test_nonfinite_price(self):
        self.line.unit_recommended_net_price = float('nan')
        with self.assertRaises(ValueError):
            row(self.source, self.line, self.component)

    def test_single_material_cost_mismatch(self):
        for value in (20, float('nan'), float('inf')):
            with self.subTest(value=value):
                self.line.unit_material_purchase = value
                with self.assertRaises(ValueError):
                    row(self.source, self.line, self.component)
        self.line.unit_material_purchase = 19
        self.line.unit_auxiliary_purchase = 1
        with self.assertRaises(ValueError):
            row(self.source, self.line, self.component)

    def test_untouched_snapshot(self):
        result = row(self.source, self.line, self.component)
        self.line.description = 'new text'
        self.source.quantity = 10
        self.assertEqual(result['description'], 'SYN Material')
        self.assertEqual(result['material_quantity'], 2)


if __name__ == '__main__':
    unittest.main()
