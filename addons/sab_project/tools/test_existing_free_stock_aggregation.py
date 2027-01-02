import importlib.util
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest

path = Path(__file__).with_name('sab_free_stock_aggregation.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_free_stock_aggregation.py'
spec = importlib.util.spec_from_file_location('sab_existing_free_stock_aggregation', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Rows(list):
    def __init__(self, values=()):
        super().__init__(values)
        self.checks = []

    def __sub__(self, row):
        return Rows(value for value in self if value is not row)

    def filtered(self, predicate):
        rows = Rows(row for row in self if predicate(row))
        return rows[0] if len(rows) == 1 else rows

    def _sab_check_current_material_identity(self):
        self.checks.append('identity')

    def _sab_check_bound_material_line(self):
        self.checks.append('product')


class Row(SimpleNamespace):
    def __eq__(self, other):
        return self is other

    def __len__(self):
        return 1

    def ensure_one(self):
        pass

    def write(self, vals):
        self.__dict__.update(vals)
        if self.reprice:
            self.price_unit += 1
        self.price_subtotal = self.price_unit * self.product_qty

    def flush_recordset(self):
        pass

    def _sab_check_free_stock_line(self):
        pass

    def unlink(self):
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


class TestExistingFreeStockAggregation(unittest.TestCase):
    def setUp(self):
        self.order = Order(state='draft', sab_is_suite_order=True,
            picking_ids=[], invoice_ids=[], order_line=Rows(), ensure_one=lambda: None,
            invalidate_recordset=lambda names: None)
        self.sequence = 0
        self.when = datetime(2026, 12, 19, 8)

    def add(self, qty, **overrides):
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
        self.sequence += 1
        values = dict(id=self.sequence, order_id=self.order, display_type=False,
            sab_free_stock_article_id=1, sab_purchase_requirement_id=False,
            product_id=2, product_uom_id=3, date_planned=self.when,
            move_ids=[], invoice_lines=[], qty_received=0, qty_invoiced=0,
            product_qty=qty, price_unit=25, discount=0, name='SYN-A',
            tax_ids=[4], analytic_distribution=False, reprice=False,
            _fields={'tax_ids', 'analytic_distribution', 'price_subtotal'},
            env=SimpleNamespace(cr=SimpleNamespace(savepoint=savepoint)))
        values.update(overrides)
        values['price_subtotal'] = values['product_qty'] * values['price_unit']
        row = Row(**values)
        self.order.order_line.append(row)
        return row

    def test_exact_groups_keep_lowest_ids_and_project_identity(self):
        a = self.add(2)
        self.add(3)
        self.add(4)
        later = self.add(1, date_planned=self.when.replace(hour=9))
        self.add(2, date_planned=later.date_planned)
        price = self.add(1, price_unit=26)
        project = self.add(5, sab_free_stock_article_id=False, sab_purchase_requirement_id=7)
        self.assertTrue(module.consolidate_existing_free_stock_draft_lines(self.order))
        self.assertEqual(self.order.order_line, [a, later, price, project])
        self.assertEqual([row.product_qty for row in self.order.order_line], [9, 3, 1, 5])
        self.assertEqual(a.price_subtotal, 225)
        self.assertEqual(later.date_planned.hour, 9)
        self.assertEqual(project.sab_purchase_requirement_id, 7)
        self.assertEqual(self.order.order_line.checks, ['identity', 'product', 'identity', 'product'])
        self.assertFalse(module.consolidate_existing_free_stock_draft_lines(self.order))

    def test_no_merge_for_separate_commercial_terms(self):
        self.add(2)
        self.add(3, date_planned=self.when.replace(hour=9))
        self.add(3, price_unit=26)
        self.add(3, tax_ids=[5])
        self.add(3, sab_free_stock_article_id=9)
        self.add(3, analytic_distribution={'1': 100})
        self.assertFalse(module.consolidate_existing_free_stock_draft_lines(self.order))
        self.assertEqual(len(self.order.order_line), 6)
        self.assertFalse(self.order.order_line.checks)

    def test_whole_order_history_sections_and_sent_orders_unchanged(self):
        a, b = self.add(2), self.add(3)
        for field, value in [('state', 'sent'), ('state', 'purchase'), ('sab_is_suite_order', False),
                             ('picking_ids', [1]), ('invoice_ids', [1])]:
            with self.subTest(field=field, value=value):
                before = getattr(self.order, field)
                setattr(self.order, field, value)
                self.assertFalse(module.consolidate_existing_free_stock_draft_lines(self.order))
                setattr(self.order, field, before)
        other = self.add(1, sab_free_stock_article_id=False, sab_purchase_requirement_id=7)
        for field, value in [('display_type', 'line_section'), ('move_ids', [1]),
                             ('invoice_lines', [1]), ('qty_received', 1), ('qty_invoiced', 1)]:
            with self.subTest(field=field):
                before = getattr(other, field)
                setattr(other, field, value)
                self.assertFalse(module.consolidate_existing_free_stock_draft_lines(self.order))
                setattr(other, field, before)
        self.assertEqual(self.order.order_line, [a, b, other])
        self.assertEqual([row.product_qty for row in self.order.order_line], [2, 3, 1])

    def test_native_repricing_leaves_whole_group_unchanged(self):
        a, b, c = self.add(2, reprice=True), self.add(3), self.add(4)
        self.assertFalse(module.consolidate_existing_free_stock_draft_lines(self.order))
        self.assertEqual(self.order.order_line, [a, b, c])
        self.assertEqual([row.product_qty for row in self.order.order_line], [2, 3, 4])
        self.assertEqual([row.price_unit for row in self.order.order_line], [25, 25, 25])


if __name__ == '__main__':
    unittest.main()
