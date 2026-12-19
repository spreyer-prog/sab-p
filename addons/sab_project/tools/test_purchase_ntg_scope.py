"""Exercise the candidate source directly with synthetic records; not an Odoo runtime."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).with_name('sab_purchase_ntg_scope.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_scope.py'
ctx = run_path(str(path))
aligned = ctx['nonbilling_scope_aligned']
active = ctx['review_has_active_material']
warnings = ctx['invoice_warnings']


def scope_fixture():
    origin = NS(id=10)
    cabinet = NS(id=11, order_id=origin, bom_scope='cabinet')
    package = NS(id=12, order_id=origin, bom_scope='procurement', source_cabinet_bom_ids=[cabinet])
    values = dict(sab_material_removed=False, sab_extra_material_usage='ntg', optional=False,
                  odoo_product_id=NS(id=13), product_id=NS(odoo_product_id=False),
                  quantity=2, unit='pcs', unit_purchase_price=13)
    physical = NS(id=14, bom_id=cabinet, **values)
    row = NS(id=15, bom_id=package, source_cabinet_bom_id=cabinet,
             source_cabinet_line_id=physical, note='SYN', supplier_product_id=NS(id=16), **values)
    return NS(sab_revision_of_id=origin, sab_purchase_ntg_source_ids=[row]), row, physical


class Scope(unittest.TestCase):
    def setUp(self):
        self.review, self.row, self.physical = scope_fixture()

    def test_exact(self):
        self.assertTrue(active(self.review))
        self.assertTrue(aligned(self.review))

    def test_physical_change(self):
        for field, value in [('quantity', 3), ('unit', 'm'), ('unit_purchase_price', 14),
                             ('odoo_product_id', NS(id=99)), ('optional', True),
                             ('sab_extra_material_usage', 'internal'), ('bom_id', NS(id=99))]:
            with self.subTest(field=field):
                before = getattr(self.physical, field)
                setattr(self.physical, field, value)
                self.assertFalse(aligned(self.review))
                setattr(self.physical, field, before)
        self.assertTrue(aligned(self.review))

    def test_removed_procurement_but_physical_active(self):
        self.row.sab_material_removed = True
        self.assertTrue(active(self.review))
        self.assertFalse(aligned(self.review))

    def test_removed_physical_but_procurement_active(self):
        self.physical.sab_material_removed = True
        self.assertTrue(active(self.review))
        self.assertFalse(aligned(self.review))

    def test_both_removed(self):
        self.row.sab_material_removed = self.physical.sab_material_removed = True
        self.assertFalse(active(self.review))
        self.assertFalse(aligned(self.review))

    def test_missing_and_duplicate_physical(self):
        self.row.source_cabinet_line_id = False
        self.assertTrue(active(self.review))
        self.assertFalse(aligned(self.review))
        self.row.source_cabinet_line_id = self.physical
        self.review.sab_purchase_ntg_source_ids.append(NS(**dict(vars(self.row), id=17)))
        self.assertFalse(aligned(self.review))

    def test_wrong_order_and_package_membership(self):
        self.row.source_cabinet_bom_id.order_id = NS(id=99)
        self.assertFalse(aligned(self.review))
        self.row.source_cabinet_bom_id.order_id = self.review.sab_revision_of_id
        self.row.bom_id.source_cabinet_bom_ids = []
        self.assertFalse(aligned(self.review))

    def test_zero_reviewed_ek_and_invalid_numbers(self):
        self.row.unit_purchase_price = self.physical.unit_purchase_price = 0
        self.assertTrue(aligned(self.review))
        for value in (float('nan'), float('inf'), -1, 0):
            self.row.quantity = self.physical.quantity = value
            self.assertFalse(aligned(self.review))

    def test_invoice_warnings(self):
        original = NS(sab_purchase_ntg_review=False, sab_purchase_ntg_pending_billing=True)
        review = NS(sab_purchase_ntg_review=True, sab_purchase_ntg_pending_billing=False)
        ordinary = NS(sab_purchase_ntg_review=False, sab_purchase_ntg_pending_billing=False)
        self.assertEqual(warnings([original]), (False, True))
        self.assertEqual(warnings([review]), (True, False))
        self.assertEqual(warnings([ordinary]), (False, False))
        self.assertEqual(warnings([review, original, ordinary]), (True, True))
        self.assertEqual(warnings([]), (False, False))


if __name__ == '__main__':
    unittest.main()
