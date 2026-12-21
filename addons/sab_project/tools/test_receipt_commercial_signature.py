import unittest
from datetime import datetime
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS

path = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_commercial_signature.py'
if not path.exists():
    path = Path(__file__).with_name('sab_receipt_commercial_signature.py')
signature = run_path(str(path))['receipt_commercial_signature']


def ref(n):
    return NS(id=n)


def source():
    order = NS(company_id=ref(1), partner_id=ref(2), currency_id=ref(3),
               sab_supplier_id=ref(4), picking_type_id=ref(5), dest_address_id=False)
    requirement = NS(id=6, supplier_product_id=ref(7), project_id=ref(8),
                     bom_id=ref(9), source_cabinet_bom_id=ref(10))
    allocation = NS(id=11, allocation_key='requirement:6', requirement_id=requirement,
                    stock_article_id=False, product_id=ref(12), uom_id=ref(13),
                    quantity=2, initial_uom_id=ref(13), initial_quantity=2)
    line = NS(order_id=order, sab_purchase_requirement_id=requirement,
              sab_free_stock_article_id=False, name='SYN Artikel', price_unit=12.34,
              discount=10, date_planned=datetime(2026, 12, 21),
              qty_received_method='stock_moves', sab_material_allocation_tracked=True,
              _fields={'tax_ids'}, tax_ids=NS(ids=[3, 5]),
              _sab_allocation_rows=lambda: [allocation])
    return line, allocation


class TestReceiptCommercialSignature(unittest.TestCase):
    def test_commercial_edits_invalidate_dialog(self):
        for key, value in [('price_unit', 13), ('discount', 11), ('name', 'SYN neu'),
                           ('date_planned', datetime(2026, 12, 22)),
                           ('tax_ids', NS(ids=[3, 6])), ('qty_received_method', 'manual')]:
            with self.subTest(key=key):
                line, _ = source()
                before = signature(line)
                setattr(line, key, value)
                self.assertNotEqual(before, signature(line))

    def test_material_identity_and_quantities_invalidate_dialog(self):
        for key, value in [('quantity', 3), ('initial_quantity', 3),
                           ('uom_id', ref(99)), ('allocation_key', 'stock:7')]:
            with self.subTest(key=key):
                line, allocation = source()
                before = signature(line)
                setattr(allocation, key, value)
                self.assertNotEqual(before, signature(line))
        line, _ = source()
        before = signature(line)
        line.sab_purchase_requirement_id.source_cabinet_bom_id = ref(99)
        self.assertNotEqual(before, signature(line))
        before = signature(line)
        line.sab_purchase_requirement_id.supplier_product_id = ref(98)
        self.assertNotEqual(before, signature(line))

    def test_header_and_source_type_invalidate_dialog(self):
        line, _ = source()
        before = signature(line)
        line.order_id.partner_id = ref(99)
        self.assertNotEqual(before, signature(line))
        before = signature(line)
        line.sab_purchase_requirement_id = False
        line.sab_free_stock_article_id = ref(7)
        self.assertNotEqual(before, signature(line))

    def test_deterministic_and_opaque(self):
        line, _ = source()
        before = signature(line)
        self.assertEqual(len(before), 64)
        self.assertNotIn('12.34', before)
        line.tax_ids.ids.reverse()
        self.assertEqual(before, signature(line))
        self.assertEqual(before, signature(source()[0]))

    def test_nonfinite_amount_rejected(self):
        line, _ = source()
        line.price_unit = float('nan')
        with self.assertRaises(ValueError):
            signature(line)


if __name__ == '__main__':
    unittest.main()
