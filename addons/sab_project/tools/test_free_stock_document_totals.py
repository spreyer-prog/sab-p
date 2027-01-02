"""Exercise final native-order monetary checks with synthetic ORM doubles."""
import importlib.util
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest

path = Path(__file__).with_name('sab_free_stock_aggregation.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_free_stock_aggregation.py'
spec = importlib.util.spec_from_file_location('sab_free_stock_document_totals', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Rows(list):
    def __sub__(self, row):
        return Rows(item for item in self if item is not row)

    def filtered(self, predicate):
        rows = Rows(item for item in self if predicate(item))
        return rows[0] if len(rows) == 1 else rows

    def _sab_check_current_material_identity(self):
        pass

    def _sab_check_bound_material_line(self):
        pass


class Order:
    def __init__(self, identity):
        self.id = identity
        self.state = 'draft'
        self.sab_is_suite_order = True
        self.company_id, self.partner_id, self.currency_id = 1, 2, 3
        self.picking_type_id, self.dest_address_id, self.sab_supplier_id = 4, False, 5
        self.picking_ids, self.invoice_ids = [], []
        self.order_line = Rows()
        self.tax_after_merge = 0.0

    def ensure_one(self):
        pass

    def flush_recordset(self, fields):
        pass

    def invalidate_recordset(self, fields):
        pass

    @property
    def amount_untaxed(self):
        return sum(row.price_subtotal for row in self.order_line)

    @property
    def amount_tax(self):
        return sum(row.price_tax for row in self.order_line) + (
            self.tax_after_merge if len(self.order_line) == 1 else 0.0)

    @property
    def amount_total(self):
        return self.amount_untaxed + self.amount_tax


class Row:
    def __init__(self, identity, order, qty, env):
        self.id, self.order_id, self.env = identity, order, env
        self.product_qty, self.price_unit, self.discount = qty, 25.0, 0.0
        self.name = 'SYN-A'
        self.date_planned = datetime(2026, 12, 19, 8)
        self.sab_free_stock_article_id, self.product_id, self.product_uom_id = 1, 2, 3
        self.sab_purchase_requirement_id = self.display_type = False
        self.move_ids, self.invoice_lines = [], []
        self.qty_received = self.qty_invoiced = 0
        self.tax_ids = (4,)
        self._fields = {'tax_ids', 'price_subtotal', 'price_tax', 'price_total'}
        self.reprice_survivor = False
        self.order_id.order_line.append(self)

    def __len__(self):
        return 1

    def ensure_one(self):
        pass

    def flush_recordset(self):
        pass

    def _sab_check_free_stock_line(self):
        pass

    @property
    def price_subtotal(self):
        return self.product_qty * self.price_unit

    @property
    def price_tax(self):
        return self.price_subtotal * .19

    @property
    def price_total(self):
        return self.price_subtotal + self.price_tax

    def write(self, vals):
        self.__dict__.update(vals)

    def unlink(self):
        self.order_id.order_line.remove(self)
        if self.reprice_survivor:
            self.order_id.order_line[0].price_unit += 1


class TestFreeStockDocumentTotals(unittest.TestCase):
    def setUp(self):
        self.order, self.other = Order(1), Order(2)
        self.env = SimpleNamespace(uid=42, cr=SimpleNamespace(savepoint=self.savepoint))
        self.a = Row(1, self.order, 2, self.env)
        self.b = Row(2, self.order, 3, self.env)

    @contextmanager
    def savepoint(self):
        members = [(order, list(order.order_line)) for order in (self.order, self.other)]
        data = [(row, dict(row.__dict__)) for _, rows in members for row in rows]
        try:
            yield
        except Exception:
            for row, values in data:
                row.__dict__.clear()
                row.__dict__.update(values)
            for order, rows in members:
                order.order_line[:] = rows
            raise

    def assert_original(self):
        self.assertEqual(self.order.order_line, [self.a, self.b])
        self.assertEqual((self.a.product_qty, self.b.product_qty), (2, 3))
        self.assertEqual((self.a.price_unit, self.b.price_unit), (25, 25))

    def test_native_header_amounts_unchanged_on_success(self):
        before = (self.order.amount_untaxed, self.order.amount_tax, self.order.amount_total)
        self.assertIs(module.consolidate_new_free_stock_line(self.b), self.a)
        self.assertEqual(self.order.order_line, [self.a])
        self.assertEqual(self.a.product_qty, 5)
        self.assertEqual(before, (self.order.amount_untaxed, self.order.amount_tax, self.order.amount_total))

    def test_header_tax_rounding_change_rolls_back_whole_group(self):
        self.order.tax_after_merge = .01
        self.assertIs(module.consolidate_new_free_stock_line(self.b), self.b)
        self.assert_original()

    def test_post_unlink_native_reprice_rolls_back_whole_group(self):
        self.b.reprice_survivor = True
        self.assertIs(module.consolidate_new_free_stock_line(self.b), self.b)
        self.assert_original()

    def test_existing_group_uses_final_header_check(self):
        self.order.tax_after_merge = -.01
        self.assertFalse(module.consolidate_existing_free_stock_draft_lines(self.order))
        self.assert_original()

    def test_header_history_prevents_aggregation(self):
        for field in ('picking_ids', 'invoice_ids'):
            with self.subTest(field=field):
                setattr(self.order, field, [1])
                self.assertIs(module.consolidate_new_free_stock_line(self.b), self.b)
                self.assert_original()
                setattr(self.order, field, [])

    def test_unrelated_project_line_history_prevents_aggregation(self):
        project = Row(3, self.order, 1, self.env)
        project.sab_free_stock_article_id = False
        project.sab_purchase_requirement_id = 5
        for field in ('move_ids', 'invoice_lines', 'qty_received', 'qty_invoiced'):
            with self.subTest(field=field):
                original = getattr(project, field)
                setattr(project, field, 1)
                self.assertIs(module.consolidate_new_free_stock_line(self.b), self.b)
                self.assertEqual(self.order.order_line, [self.a, self.b, project])
                self.assertEqual(self.a.product_qty, 2)
                setattr(project, field, original)

    def test_header_history_prevents_relocation_before_write(self):
        source = Row(3, self.other, 4, self.env)
        for order in (self.order, self.other):
            for field in ('picking_ids', 'invoice_ids'):
                with self.subTest(order=order.id, field=field):
                    setattr(order, field, [1])
                    with self.assertRaises(ValueError):
                        module.relocate_free_stock_draft_line(source, self.order)
                    self.assertIs(source.order_id, self.other)
                    self.assert_original()
                    setattr(order, field, [])

    def test_combined_totals_reject_different_tax_and_nonfinite_values(self):
        Row(3, self.other, 4, self.env)
        totals = module.order_commercial_totals([self.order, self.other])
        self.assertAlmostEqual(totals[0], 225)
        self.assertAlmostEqual(totals[1], 42.75)
        self.assertAlmostEqual(totals[2], 267.75)
        self.assertTrue(module.same_commercial_totals(totals, totals))
        self.assertFalse(module.same_commercial_totals(totals, (225, 42.74, 267.74)))
        self.assertFalse(module.same_commercial_totals((225, float('inf'), float('inf')), (225, float('inf'), float('inf'))))


if __name__ == '__main__':
    unittest.main()
