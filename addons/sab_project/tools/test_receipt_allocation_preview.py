import unittest
from decimal import Decimal
from pathlib import Path
from runpy import run_path

source = run_path(str(Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_move_distribution.py'))
receipt_allocation_preview = source['receipt_allocation_preview']
format_receipt_preview = source['format_receipt_preview']


class TestReceiptPreview(unittest.TestCase):
    def test_project_stock_split(self):
        parts = [(10, [('UV1', 2), ('Lager', 5)])]
        for delivered in range(8):
            with self.subTest(delivered=delivered):
                project = min(2, delivered)
                stock = max(0, delivered - 2)
                self.assertEqual(receipt_allocation_preview(parts, delivered, 7, 1),
                                 [('UV1', project, 2-project), ('Lager', stock, 5-stock)])

    def test_grouped_native_lines_and_movements(self):
        parts = [(20, [('UV3', 3)]), (10, [('UV1', 1), ('UV2', 2)])]
        self.assertEqual(receipt_allocation_preview(parts, 4, 6, 1),
                         [('UV1', 1, 0), ('UV2', 2, 0), ('UV3', 1, 2)])

    def test_fractional_and_same_label(self):
        parts = [(10, [('UV1', .2), ('UV1', .3)])]
        self.assertEqual(receipt_allocation_preview(parts, .4, .5, .1),
                         [('UV1', Decimal('.4'), Decimal('.1'))])
        self.assertEqual(format_receipt_preview(parts, .4, .5, .1),
                         'UV1: 0.4 jetzt / 0.1 danach offen')

    def test_single_excess(self):
        self.assertEqual(receipt_allocation_preview([(10, [('UV1', 2)])], 3, 2, 1),
                         [('UV1', 3, 0)])

    def test_ambiguous_excess(self):
        for parts in ([(10, [('UV1', 2), ('Lager', 5)])],
                      [(10, [('UV1', 2)]), (20, [('Lager', 5)])]):
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                receipt_allocation_preview(parts, 8, 7, 1)

    def test_invalid_capacity_and_duplicates(self):
        for parts in ([], [(10, [('UV1', 1)])],
                      [(10, [('UV1', 1)]), (10, [('UV2', 1)])]):
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                receipt_allocation_preview(parts, 1, 2, 1)

    def test_invalid_quantity(self):
        for qty in (-1, .5, float('nan'), float('inf')):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                receipt_allocation_preview([(10, [('UV1', 2)])], qty, 2, 1)


if __name__ == '__main__':
    unittest.main()
