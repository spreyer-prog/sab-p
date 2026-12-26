import importlib.util
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest

path = Path(__file__).with_name('sab_free_stock_aggregation.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_free_stock_aggregation.py'
spec = importlib.util.spec_from_file_location('sab_free_stock_aggregation', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Rows(list):
    def __sub__(self, row):
        return Rows(value for value in self if value is not row)
    def filtered(self, predicate):
        result = Rows(row for row in self if predicate(row))
        return result[0] if len(result) == 1 else result


class Row(SimpleNamespace):
    def __len__(self):
        return 1
    def ensure_one(self):
        pass
    def write(self, values):
        self.__dict__.update(values)
        if self.change_price:
            self.price_unit += 1
    def flush_recordset(self):
        pass
    def _sab_check_free_stock_line(self):
        pass
    def unlink(self):
        if getattr(self, "fail_unlink", False):
            raise ValueError("synthetic unlink failure")
        self.order_id.order_line.remove(self)


class Order(SimpleNamespace):
    def flush_recordset(self, fields):
        pass

    @property
    def amount_untaxed(self):
        return sum(row.product_qty * row.price_unit * (1 - row.discount / 100)
                   for row in self.order_line)

    amount_tax = 0.0

    @property
    def amount_total(self):
        return self.amount_untaxed + self.amount_tax


class TestFreeStockAggregation(unittest.TestCase):
    def setUp(self):
        self.order = Order(state='draft', order_line=Rows(), picking_ids=[], invoice_ids=[])
        self.old = self.add(2, datetime(2026, 12, 16, 8))
        self.new = self.add(3, datetime(2026, 12, 16, 10))

    def add(self, qty, planned, **overrides):
        @contextmanager
        def savepoint():
            originals = [(row, dict(row.__dict__)) for row in self.order.order_line]
            try:
                yield
            except Exception:
                for row, values in originals:
                    row.__dict__.update(values)
                self.order.order_line[:] = [row for row, _ in originals]
                raise
        values = dict(id=len(self.order.order_line) + 1, order_id=self.order, display_type=False, sab_free_stock_article_id=1,
                      sab_purchase_requirement_id=False, product_id=2, product_uom_id=3,
                      date_planned=planned, move_ids=[], invoice_lines=[], qty_received=0,
                      qty_invoiced=0, product_qty=qty, price_unit=25, discount=0,
                      name='SYN-A', tax_ids=[4], analytic_distribution=False, change_price=False,
                      _fields={'tax_ids', 'analytic_distribution'},
                      env=SimpleNamespace(cr=SimpleNamespace(savepoint=savepoint)))
        values.update(overrides)
        row = Row(**values)
        self.order.order_line.append(row)
        return row

    def test_same_terms_merge_and_preserve_date(self):
        result = module.consolidate_new_free_stock_line(self.new)
        self.assertIs(result, self.old)
        self.assertEqual(self.old.product_qty, 5)
        self.assertEqual(self.old.date_planned, datetime(2026, 12, 16, 8))
        self.assertEqual(len(self.order.order_line), 1)

    def test_conflicting_terms_or_usage_remain_separate(self):
        for field, value in [('price_unit', 26), ('discount', 1), ('tax_ids', [5]),
                             ('name', 'other'), ('product_uom_id', 4), ('product_id', 8),
                             ('sab_free_stock_article_id', 8), ('sab_purchase_requirement_id', 9),
                             ('date_planned', datetime(2026, 12, 17, 8)), ('move_ids', [1]),
                             ('invoice_lines', [1]), ('qty_received', 1), ('qty_invoiced', 1),
                             ('analytic_distribution', {'1': 100})]:
            with self.subTest(field=field):
                original = getattr(self.old, field)
                setattr(self.old, field, value)
                self.assertIs(module.consolidate_new_free_stock_line(self.new), self.new)
                self.assertEqual(self.old.product_qty, 2)
                self.assertEqual(len(self.order.order_line), 2)
                setattr(self.old, field, original)

    def test_ambiguous_prior_rows_not_merged(self):
        self.add(1, datetime(2026, 12, 16, 9))
        self.assertIs(module.consolidate_new_free_stock_line(self.new), self.new)
        self.assertEqual(len(self.order.order_line), 3)

    def test_explicit_relocation_merges_all_exact_compatible_rows(self):
        self.new.date_planned = self.old.date_planned
        duplicate = self.add(4, self.old.date_planned)
        different_time = self.add(1, datetime(2026, 12, 16, 9))
        different_price = self.add(1, self.old.date_planned, price_unit=26)
        result = module.consolidate_new_free_stock_line(self.new, same_timestamp=True)
        self.assertIs(result, self.old)
        self.assertEqual(self.old.product_qty, 9)
        self.assertEqual(self.old.date_planned, datetime(2026, 12, 16, 8))
        self.assertEqual([row.id for row in self.order.order_line],
                         [self.old.id, different_time.id, different_price.id])
        self.assertEqual((different_time.product_qty, different_price.product_qty), (1, 1))

    def test_explicit_relocation_rolls_back_all_rows_on_unlink_failure(self):
        self.new.date_planned = self.old.date_planned
        self.add(4, self.old.date_planned)
        self.new.fail_unlink = True
        with self.assertRaisesRegex(ValueError, 'synthetic unlink failure'):
            module.consolidate_new_free_stock_line(self.new, same_timestamp=True)
        self.assertEqual([row.product_qty for row in self.order.order_line], [2, 3, 4])
        self.assertEqual(len(self.order.order_line), 3)

    def test_explicit_relocation_preserves_group_on_price_change(self):
        self.new.date_planned = self.old.date_planned
        self.add(4, self.old.date_planned)
        self.old.change_price = True
        self.assertIs(module.consolidate_new_free_stock_line(self.new, same_timestamp=True), self.new)
        self.assertEqual([row.product_qty for row in self.order.order_line], [2, 3, 4])
        self.assertEqual(self.old.price_unit, 25)

    def test_explicit_relocation_preserves_group_on_monetary_rounding_difference(self):
        self.new.date_planned = self.old.date_planned
        third = self.add(4, self.old.date_planned)
        for row in (self.old, self.new, third):
            row._fields.add('price_subtotal')
            row.price_subtotal = 0.01
        self.assertIs(module.consolidate_new_free_stock_line(self.new, same_timestamp=True), self.new)
        self.assertEqual([row.product_qty for row in self.order.order_line], [2, 3, 4])

    def test_recomputed_price_rolls_back_merge(self):
        self.old.change_price = True
        self.assertIs(module.consolidate_new_free_stock_line(self.new), self.new)
        self.assertEqual((self.old.product_qty, self.old.price_unit), (2, 25))
        self.assertEqual(len(self.order.order_line), 2)

    def test_rounding_difference_rolls_back(self):
        for row in (self.old, self.new):
            row._fields.add('price_subtotal')
            row.price_subtotal = 0.01
        # A simulated native recompute returns 0.01 instead of the prior 0.02.
        self.assertIs(module.consolidate_new_free_stock_line(self.new), self.new)
        self.assertEqual(self.old.product_qty, 2)
        self.assertEqual(len(self.order.order_line), 2)

    def test_sections_and_confirmed_orders_not_changed(self):
        self.order.state = 'purchase'
        self.assertIs(module.consolidate_new_free_stock_line(self.new), self.new)
        self.order.state = 'draft'
        self.add(1, datetime(2026, 12, 16), display_type='line_section')
        self.assertIs(module.consolidate_new_free_stock_line(self.new), self.new)
        self.assertEqual(self.old.product_qty, 2)


if __name__ == '__main__':
    unittest.main()
