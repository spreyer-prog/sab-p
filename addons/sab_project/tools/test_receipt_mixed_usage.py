"""Mixed project/free-stock entry is display aggregation, never a new stock allocation."""
import importlib
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS

root = Path(__file__).resolve().parents[1] / 'wizard'
package = ModuleType('_receipt_mixed_usage_test')
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
grouping = importlib.import_module(package.__name__ + '.sab_receipt_entry_grouping')
transfer = importlib.import_module(package.__name__ + '.sab_receipt_entry_transfer')


def row(ident, ordered, received=0, *, stock=False, **changes):
    uom = NS(id=1, rounding=1)
    article = NS(id=11)
    line = NS(id=ident, order_id=NS(id=1), product_id=NS(id=2), product_uom_id=uom,
              name='SYN Artikel', price_unit=20, discount=0, date_planned=datetime(2026, 12, 19),
              sab_purchase_requirement_id=False if stock else NS(supplier_product_id=article),
              sab_free_stock_article_id=article if stock else False,
              _fields={'tax_ids'}, tax_ids=NS(ids=[3]))
    line.__dict__.update(changes)
    opened = max(ordered - received, 0)
    return (line, bool(opened), opened, uom, ordered, received)


class TestMixedReceiptUsage(unittest.TestCase):
    def test_partial_and_full(self):
        rows = [row(1, 2), row(2, 5, stock=True)]
        groups = grouping.receipt_groups(rows)
        self.assertEqual(len(groups), 1)
        self.assertEqual((groups[0].member_ids, groups[0].ordered, groups[0].opened), ([1, 2], 7, 7))
        self.assertEqual(grouping.distribute_group_deliveries(rows, groups, {1: 3}), {1: 2, 2: 1})
        self.assertEqual(grouping.distribute_group_deliveries(rows, groups, {1: 7}), {1: 2, 2: 5})

    def test_stock_first_keeps_native_order(self):
        rows = [row(2, 2), row(1, 5, stock=True)]
        groups = grouping.receipt_groups(rows)
        self.assertEqual(grouping.distribute_group_deliveries(rows, groups, {1: 3}), {1: 3, 2: 0})

    def test_closed_project_remains_in_totals_and_return_reopens(self):
        rows = [row(1, 2, 2), row(2, 5, 1, stock=True)]
        groups = grouping.receipt_groups(rows)
        self.assertEqual(len(groups), 1)
        group = groups[0]
        self.assertEqual((group.leader.id, group.open_count, group.ordered, group.received, group.opened), (2, 1, 7, 3, 4))
        self.assertEqual(grouping.distribute_group_deliveries(rows, groups, {2: 4}), {1: 0, 2: 4})
        rows = [row(1, 2, 2), row(2, 5, 4, stock=True)]
        groups = grouping.receipt_groups(rows)
        self.assertEqual((groups[0].leader.id, groups[0].received, groups[0].opened), (2, 6, 1))

    def test_conflicting_or_unknown_usage_and_terms_stay_separate(self):
        for changes in ({'sab_purchase_requirement_id': NS(supplier_product_id=NS(id=11))},
                        {'sab_free_stock_article_id': False},
                        {'sab_free_stock_article_id': NS(id=12)}, {'price_unit': 21},
                        {'name': 'Different'}, {'date_planned': datetime(2026, 12, 20)},
                        {'order_id': NS(id=9)}, {'tax_ids': NS(ids=[8])}):
            with self.subTest(changes=changes):
                self.assertEqual(len(grouping.receipt_groups([row(1, 2), row(2, 5, stock=True, **changes)])), 2)

    def test_view_switch_preserves_project_and_stock_allocation(self):
        rows = [row(1, 2), row(2, 5, stock=True)]
        combined = grouping.receipt_groups(rows)
        separate = grouping.receipt_groups(rows, False)
        state = transfer.transfer_group_entries(rows, combined, separate, {1: (3, False, 0)})
        self.assertEqual(state, {1: (2, False, 0), 2: (1, False, 0)})
        self.assertEqual(transfer.transfer_group_entries(rows, separate, combined, state), {1: (3, False, 0)})
        with self.assertRaisesRegex(ValueError, 'Mengenzuordnung'):
            transfer.transfer_group_entries(rows, separate, combined, {1: (0, False, 0), 2: (3, False, 0)})

    def test_ambiguous_mixed_excess_needs_individual_assignment(self):
        rows = [row(1, 2), row(2, 5, stock=True)]
        with self.assertRaisesRegex(ValueError, 'Überlieferung'):
            grouping.distribute_group_deliveries(rows, grouping.receipt_groups(rows), {1: 8})
        self.assertEqual(grouping.distribute_group_deliveries(rows, grouping.receipt_groups(rows, False),
                                                               {1: 2, 2: 6}), {1: 2, 2: 6})


if __name__ == '__main__':
    unittest.main()
