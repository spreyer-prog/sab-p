"""Structural regression for the legacy supplier report; not a QWeb runtime test."""
from pathlib import Path
import unittest
from lxml import etree


REPORT = Path(__file__).resolve().parents[1] / 'report' / 'sab_purchase_order_report.xml'


class TestSupplierReportUnit(unittest.TestCase):
    def setUp(self):
        self.tree = etree.parse(str(REPORT))
        self.unit_cells = self.tree.xpath('//tbody//td[@name="sab_order_uom"]')

    def test_unit_uses_native_selection_field(self):
        self.assertEqual(len(self.unit_cells), 1)
        self.assertEqual(self.unit_cells[0].xpath('.//span/@t-field'), ['line.unit'])
        self.assertFalse(self.unit_cells[0].xpath('.//*[@t-out]'))

    def test_no_direct_field_metadata_iteration_in_template(self):
        expressions = self.tree.xpath('//@t-out | //@t-esc | //@t-value')
        self.assertFalse([expr for expr in expressions if '_fields' in expr and '.selection' in expr])

    def test_delivery_extension_anchor_and_quantity_columns_retained(self):
        self.assertEqual(len(self.tree.xpath('//thead//th[@name="sab_order_uom"]')), 1)
        self.assertEqual(len(self.unit_cells), 1)
        self.assertEqual(len(self.tree.xpath('//tbody//td/span[@t-out="line.quantity_ordered"]')), 1)
        self.assertEqual(len(self.tree.xpath('//tbody//td/span[@t-out="line.unit_purchase_price"]')), 1)
        self.assertEqual(len(self.tree.xpath('//tbody//td/span[@t-out="line.purchase_total"]')), 1)


if __name__ == '__main__':
    unittest.main()
