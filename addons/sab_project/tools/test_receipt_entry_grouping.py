import importlib.util
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS

root = Path(__file__).resolve().parents[1] / 'wizard'
package = ModuleType('_receipt_group_test')
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
path = root / 'sab_receipt_entry_grouping.py'
if not path.exists():
    path = root / 'grouping.py'
spec = importlib.util.spec_from_file_location(package.__name__ + '.grouping', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def row(ident, ordered=4, received=0, **changes):
    uom = NS(id=1, rounding=1)
    article = NS(id=11)
    line = NS(id=ident, order_id=NS(id=1), product_id=NS(id=2), product_uom_id=uom,
              name='SYN Artikel', price_unit=20, discount=0, date_planned=datetime(2026, 12, 19),
              sab_purchase_requirement_id=NS(supplier_product_id=article), sab_free_stock_article_id=False,
              _fields={'tax_ids'}, tax_ids=NS(ids=[3]))
    line.__dict__.update(changes)
    opened = max(ordered-received, 0)
    return (line, bool(opened), opened, uom, ordered, received)


class TestReceiptGrouping(unittest.TestCase):
    def test_partial_and_full(self):
        rows = [row(3, 6), row(2, 4)]
        groups = module.receipt_groups(rows)
        self.assertEqual(len(groups), 1)
        group = groups[0]
        self.assertEqual((group.leader.id, group.member_ids, group.ordered, group.received, group.opened), (2,[2,3],10,0,10))
        self.assertEqual(module.distribute_group_deliveries(rows, groups, {2:7}), {2:4,3:3})
        self.assertEqual(module.distribute_group_deliveries(rows, groups, {2:10}), {2:4,3:6})

    def test_closed_member_remains_in_totals(self):
        rows = [row(2,4,4), row(3,6,3)]
        groups = module.receipt_groups(rows)
        group = groups[0]
        self.assertEqual((group.leader.id, group.open_count, group.member_ids, group.ordered, group.received, group.opened), (3,1,[2,3],10,7,3))
        self.assertEqual(module.distribute_group_deliveries(rows, groups, {3:3}), {2:0,3:3})

    def test_all_closed_invisible(self):
        self.assertEqual(module.receipt_groups([row(1,4,4),row(2,4,4)]), [])

    def test_distinct_terms_not_grouped(self):
        for changes in ({'price_unit':21}, {'discount':1}, {'name':'different'},
                        {'product_uom_id':NS(id=2)}, {'tax_ids':NS(ids=[4])},
                        {'date_planned':datetime(2026,12,20)}, {'product_id':NS(id=8)},
                        {'sab_purchase_requirement_id':NS(supplier_product_id=NS(id=12))}):
            with self.subTest(changes=changes):
                self.assertEqual(len(module.receipt_groups([row(1),row(2,**changes)])),2)

    def test_explicit_mixed_usage_and_unknown_source(self):
        stock = row(2, sab_purchase_requirement_id=False, sab_free_stock_article_id=NS(id=11))
        unknown = row(3, sab_purchase_requirement_id=False)
        groups = module.receipt_groups([row(1),stock,unknown])
        self.assertEqual([group.member_ids for group in groups], [[1,2], [3]])

    def test_overdelivery_requires_individual_view(self):
        rows = [row(1),row(2)]
        groups = module.receipt_groups(rows)
        with self.assertRaisesRegex(ValueError,'Überlieferung'):
            module.distribute_group_deliveries(rows,groups,{1:9})
        separate = module.receipt_groups(rows, False)
        self.assertEqual(module.distribute_group_deliveries(rows,separate,{1:5,2:4}),{1:5,2:4})

    def test_prior_overdelivery_does_not_net_against_open_member(self):
        groups = module.receipt_groups([row(1,4,5),row(2,4,0)])
        self.assertEqual((groups[0].member_ids, groups[0].opened),([2],4))

    def test_duplicate_or_forged_ids_rejected(self):
        with self.assertRaises(ValueError):
            module.receipt_groups([row(1),row(1)])
        rows = [row(1),row(2)]
        groups = module.receipt_groups(rows)
        for quantities in ({2:4},{1:4,2:4},{}):
            with self.assertRaises(ValueError):
                module.distribute_group_deliveries(rows,groups,quantities)


if __name__ == '__main__':
    unittest.main()
