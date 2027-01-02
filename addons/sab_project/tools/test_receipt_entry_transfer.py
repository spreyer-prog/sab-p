import importlib.util
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS

root = Path(__file__).resolve().parents[1] / 'wizard'
package = ModuleType('_receipt_transfer_test')
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
module = importlib.import_module(package.__name__ + '.sab_receipt_entry_transfer')
grouping = importlib.import_module(package.__name__ + '.sab_receipt_entry_grouping')


def row(ident, ordered, received=0, step=1):
    uom = NS(id=1, rounding=step)
    line = NS(id=ident, order_id=NS(id=1), product_id=NS(id=2), product_uom_id=uom,
              name='SYN Artikel', price_unit=20, discount=0, date_planned=datetime(2026, 12, 19),
              sab_purchase_requirement_id=NS(supplier_product_id=NS(id=11)),
              sab_free_stock_article_id=False, _fields={'tax_ids'}, tax_ids=NS(ids=[3]))
    opened = max(ordered-received, 0)
    return (line, bool(opened), opened, uom, ordered, received)


class TestReceiptTransfer(unittest.TestCase):
    def transfer(self, rows, states, old=True, new=False):
        return module.transfer_group_entries(rows, grouping.receipt_groups(rows, old),
                                             grouping.receipt_groups(rows, new), states)

    def test_partial_roundtrip(self):
        rows = [row(3, 4), row(2, 6)]
        split = self.transfer(rows, {2: (7, False, 0)})
        self.assertEqual(split, {2: (6, False, 0), 3: (1, False, 0)})
        self.assertEqual(self.transfer(rows, split, False, True), {2: (7, False, 0)})

    def test_manual_allocation_cannot_change(self):
        rows = [row(1, 6), row(2, 4)]
        with self.assertRaisesRegex(ValueError, 'Mengenzuordnung'):
            self.transfer(rows, {1: (1, False, 0), 2: (3, False, 0)}, False, True)

    def test_skip_and_restore_buffer_roundtrip(self):
        rows = [row(1, 6), row(2, 4)]
        split = self.transfer(rows, {1: (0, True, 7)})
        self.assertEqual(split, {1: (0, True, 6), 2: (0, True, 1)})
        self.assertEqual(self.transfer(rows, split, False, True), {1: (0, True, 7)})

    def test_mixed_skip_cannot_hide_undo(self):
        rows = [row(1, 6), row(2, 4)]
        with self.assertRaisesRegex(ValueError, 'zurückgestellte'):
            self.transfer(rows, {1: (0, True, 2), 2: (0, False, 0)}, False, True)

    def test_closed_member_is_not_recreated(self):
        rows = [row(1, 6, 6), row(2, 4, 1)]
        self.assertEqual(self.transfer(rows, {2: (2, False, 0)}), {2: (2, False, 0)})

    def test_zero_allowed_for_edit_not_booking(self):
        rows = [row(1, 6), row(2, 4)]
        self.assertEqual(self.transfer(rows, {1: (0, False, 0)}),
                         {1: (0, False, 0), 2: (0, False, 0)})

    def test_ambiguous_excess_rejected_both_directions(self):
        rows = [row(1, 6), row(2, 4)]
        with self.assertRaisesRegex(ValueError, 'Überlieferung'):
            self.transfer(rows, {1: (11, False, 0)})
        with self.assertRaisesRegex(ValueError, 'Überlieferung'):
            self.transfer(rows, {1: (7, False, 0), 2: (4, False, 0)}, False, True)

    def test_fractional_grid_roundtrip(self):
        rows = [row(1, 0.6, step=0.1), row(2, 0.4, step=0.1)]
        split = self.transfer(rows, {1: (0.7, False, 0)})
        self.assertEqual(split, {1: (0.6, False, 0), 2: (0.1, False, 0)})
        self.assertEqual(self.transfer(rows, split, False, True), {1: (0.7, False, 0)})

    def test_invalid_states(self):
        rows = [row(1, 6), row(2, 4)]
        for states in ({}, {1: (1, True, 7)}, {1: (1, False, 7)}, {1: (-1, False, 0)},
                       {1: (float('nan'), False, 0)}, {1: (0.5, False, 0)}):
            with self.subTest(states=states), self.assertRaises(ValueError):
                self.transfer(rows, states)


if __name__ == '__main__':
    unittest.main()
