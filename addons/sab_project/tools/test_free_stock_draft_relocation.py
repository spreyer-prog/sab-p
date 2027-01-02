"""Exercise the real draft-relocation and consolidation helpers with ORM doubles."""
import importlib.util
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
import unittest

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


class Order:
    def __init__(self, identity):
        self.id = identity
        self.state = 'draft'
        self.sab_is_suite_order = True
        self.company_id, self.partner_id, self.currency_id = 1, 2, 3
        self.picking_type_id, self.dest_address_id, self.sab_supplier_id = 4, False, 5
        self.order_line = Rows()
        self.picking_ids, self.invoice_ids = [], []

    def ensure_one(self):
        pass


    def flush_recordset(self, fields):
        pass

    @property
    def amount_untaxed(self):
        return sum(row.price_subtotal for row in self.order_line)

    @property
    def amount_tax(self):
        return sum(row.price_tax for row in self.order_line)

    @property
    def amount_total(self):
        return self.amount_untaxed + self.amount_tax


class Row:
    def __init__(self, identity, order, quantity, env, planned, price=25):
        self.id, self.order_id, self.env = identity, order, env
        self.product_qty, self.date_planned, self.price_unit = quantity, planned, price
        self.discount, self.name = 0, 'SYN-A'
        self.sab_free_stock_article_id, self.product_id, self.product_uom_id = 6, 7, 8
        self.sab_purchase_requirement_id = self.display_type = False
        self.move_ids, self.invoice_lines = [], []
        self.qty_received = self.qty_invoiced = 0
        self._fields = {'tax_ids', 'price_subtotal', 'price_tax', 'price_total'}
        self.tax_ids = (9,)
        self.reprice_on_move = False
        self.native_recompute_on_move = False
        self.tax_change_on_move = False
        self._context = {}
        self.fail_move = False
        self.extra_scope_seen = None
        order.order_line.append(self)

    @property
    def price_subtotal(self):
        return self.product_qty * self.price_unit

    @property
    def price_tax(self):
        return self.price_subtotal * .19

    @property
    def price_total(self):
        return self.price_subtotal + self.price_tax

    def __len__(self):
        return 1

    def ensure_one(self):
        pass

    def write(self, vals):
        if 'order_id' in vals:
            if not getattr(module, 'free_stock_draft_move_allowed', lambda *_: False)(self, vals):
                raise PermissionError('direct move')
            self.extra_scope_seen = module.free_stock_draft_move_allowed(self, {**vals, 'price_unit': 1})
            target = self.env.orders[vals['order_id']]
            self.order_id.order_line.remove(self)
            self.order_id = target
            target.order_line.append(self)
            if self.native_recompute_on_move and not self._context.get('skip_uom_conversion'):
                self.date_planned += timedelta(seconds=1)
                self.price_unit += 1
            if self.tax_change_on_move:
                self.tax_ids = (10,)
            if self.reprice_on_move:
                self.price_unit += 1
            if self.fail_move:
                raise RuntimeError('native failure')
        else:
            self.__dict__.update(vals)

    def with_context(self, **context):
        self._context = context
        return self

    def flush_recordset(self):
        self._context = {}

    def _sab_check_free_stock_line(self):
        pass

    def unlink(self):
        if getattr(self, "fail_unlink", False):
            raise RuntimeError("synthetic unlink failure")
        self.order_id.order_line.remove(self)


class DraftRelocation(unittest.TestCase):
    def setUp(self):
        self.a, self.b = Order(1), Order(2)
        self.env = SimpleNamespace(uid=42, orders={1: self.a, 2: self.b})
        self.env.cr = SimpleNamespace(savepoint=self.savepoint)
        self.planned = datetime(2026, 12, 16, 8)
        self.old = Row(1, self.a, 2, self.env, self.planned)
        self.new = Row(2, self.b, 3, self.env, self.planned)

    @contextmanager
    def savepoint(self):
        orders = list(self.env.orders.values())
        members = [(order, list(order.order_line)) for order in orders]
        data = [(row, dict(row.__dict__)) for _, rows in members for row in rows]
        try:
            yield
        except Exception:
            for row, vals in data:
                row.__dict__.clear()
                row.__dict__.update(vals)
            for order, rows in members:
                order.order_line[:] = rows
            raise

    def move(self):
        return module.relocate_free_stock_draft_line(self.new, self.a)

    def test_equal_terms_relocate_and_merge(self):
        self.assertIs(self.move(), self.old)
        self.assertEqual(self.old.product_qty, 5)
        self.assertEqual(self.old.price_subtotal, 125)
        self.assertEqual(self.a.order_line, [self.old])
        self.assertFalse(self.b.order_line)
        self.assertIs(self.new.extra_scope_seen, False)
        self.assertFalse(module.free_stock_draft_move_allowed(self.new, {'order_id': 2}))

    def test_native_default_recalculation_is_not_a_new_price_request(self):
        self.new.native_recompute_on_move = True
        self.assertIs(self.move(), self.old)
        self.assertEqual(self.old.product_qty, 5)
        self.assertEqual(self.old.price_unit, 25)
        self.assertEqual(self.old.date_planned, self.planned)
        self.assertEqual(self.old.price_subtotal, 125)
        self.assertEqual(self.new._context, {})

    def test_unexpected_tax_change_still_rolls_back(self):
        self.new.tax_change_on_move = True
        with self.assertRaisesRegex(ValueError, 'Bestellkonditionen'):
            self.move()
        self.assertIs(self.new.order_id, self.b)
        self.assertEqual(self.new.tax_ids, (9,))

    def test_context_does_not_authorize_direct_move(self):
        with self.assertRaises(PermissionError):
            self.new.with_context(skip_uom_conversion=True).write({'order_id': 1})
        self.assertIs(self.new.order_id, self.b)

    def test_different_exact_delivery_time_preserved(self):
        self.new.date_planned = datetime(2026, 12, 16, 10)
        self.assertIs(self.move(), self.new)
        self.assertEqual(self.a.order_line, [self.old, self.new])
        self.assertEqual(self.new.date_planned.hour, 10)
        self.assertEqual(self.old.product_qty, 2)

    def test_different_price_preserved(self):
        self.new.price_unit = 26
        self.assertIs(self.move(), self.new)
        self.assertEqual([r.price_unit for r in self.a.order_line], [25, 26])

    def test_repricing_rolls_back_relocation(self):
        self.new.reprice_on_move = True
        with self.assertRaisesRegex(ValueError, 'Bestellkonditionen'):
            self.move()
        self.assertIs(self.new.order_id, self.b)
        self.assertEqual(self.new.price_unit, 25)
        self.assertEqual(self.a.order_line, [self.old])
        self.assertEqual(self.b.order_line, [self.new])
        self.assertFalse(module.free_stock_draft_move_allowed(self.new, {'order_id': 1}))

    def test_failed_native_write_resets_scope_and_rolls_back(self):
        self.new.fail_move = True
        with self.assertRaises(RuntimeError):
            self.move()
        self.assertIs(self.new.order_id, self.b)
        self.assertFalse(module.free_stock_draft_move_allowed(self.new, {'order_id': 1}))

    def test_direct_write_never_authorized(self):
        with self.assertRaises(PermissionError):
            self.new.write({'order_id': 1})
        self.assertIs(self.new.order_id, self.b)

    def test_different_company_supplier_route_and_state_blocked(self):
        for field, value in [('company_id', 10), ('partner_id', 10), ('sab_supplier_id', 10),
                             ('picking_type_id', 10), ('dest_address_id', 10), ('currency_id', 10),
                             ('state', 'sent'), ('sab_is_suite_order', False)]:
            with self.subTest(field=field):
                original = getattr(self.a, field)
                setattr(self.a, field, value)
                with self.assertRaises(ValueError):
                    self.move()
                setattr(self.a, field, original)
                self.assertIs(self.new.order_id, self.b)

    def test_history_and_project_assignment_blocked(self):
        for field, value in [('move_ids', [1]), ('invoice_lines', [1]), ('qty_received', 1),
                             ('qty_invoiced', 1), ('sab_purchase_requirement_id', 9)]:
            with self.subTest(field=field):
                original = getattr(self.new, field)
                setattr(self.new, field, value)
                with self.assertRaises(ValueError):
                    self.move()
                setattr(self.new, field, original)
                self.assertIs(self.new.order_id, self.b)

    def test_exact_prior_rows_merge_on_explicit_relocation(self):
        Row(3, self.a, 4, self.env, self.planned)
        self.assertIs(self.move(), self.old)
        self.assertEqual(self.a.order_line, [self.old])
        self.assertFalse(self.b.order_line)
        self.assertEqual(self.old.product_qty, 9)
        self.assertEqual(self.old.price_subtotal, 225)
        self.assertAlmostEqual(self.old.price_tax, 42.75)
        self.assertAlmostEqual(self.old.price_total, 267.75)
        self.assertEqual(self.old.date_planned, self.planned)

    def test_group_relocation_preserves_different_time_and_price(self):
        Row(3, self.a, 4, self.env, self.planned)
        later = Row(4, self.a, 1, self.env, self.planned + timedelta(hours=1))
        repriced = Row(5, self.a, 1, self.env, self.planned, price=26)
        self.assertIs(self.move(), self.old)
        self.assertEqual(self.a.order_line, [self.old, later, repriced])
        self.assertFalse(self.b.order_line)
        self.assertEqual([row.product_qty for row in self.a.order_line], [9, 1, 1])
        self.assertEqual(later.date_planned, self.planned + timedelta(hours=1))
        self.assertEqual(repriced.price_unit, 26)

    def test_ordinary_addition_still_preserves_ambiguous_group(self):
        duplicate = Row(3, self.a, 4, self.env, self.planned + timedelta(hours=1))
        added = Row(4, self.a, 3, self.env, self.planned + timedelta(hours=2))
        self.assertIs(module.consolidate_new_free_stock_line(added), added)
        self.assertEqual(self.a.order_line, [self.old, duplicate, added])
        self.assertEqual([row.product_qty for row in self.a.order_line], [2, 4, 3])

    def test_ordinary_addition_merges_one_exact_existing_group(self):
        Row(3, self.a, 4, self.env, self.planned)
        added = Row(4, self.a, 3, self.env, self.planned + timedelta(hours=1))
        different = Row(5, self.a, 1, self.env, self.planned, price=26)
        self.assertIs(module.consolidate_new_free_stock_line(added), self.old)
        self.assertEqual(self.a.order_line, [self.old, different])
        self.assertEqual(self.old.product_qty, 9)
        self.assertEqual(self.old.price_subtotal, 225)
        self.assertAlmostEqual(self.old.price_tax, 42.75)
        self.assertAlmostEqual(self.old.price_total, 267.75)
        self.assertEqual(self.old.date_planned, self.planned)
        self.assertEqual(different.price_unit, 26)

    def test_ordinary_exact_group_unlink_failure_rolls_back(self):
        duplicate = Row(3, self.a, 4, self.env, self.planned)
        added = Row(4, self.a, 3, self.env, self.planned)
        added.fail_unlink = True
        with self.assertRaisesRegex(RuntimeError, 'synthetic unlink failure'):
            module.consolidate_new_free_stock_line(added)
        self.assertEqual(self.a.order_line, [self.old, duplicate, added])
        self.assertEqual([row.product_qty for row in self.a.order_line], [2, 4, 3])

    def test_ordinary_exact_group_does_not_choose_between_reviewed_times(self):
        duplicate = Row(3, self.a, 4, self.env, self.planned)
        later = Row(4, self.a, 1, self.env, self.planned + timedelta(hours=1))
        added = Row(5, self.a, 3, self.env, self.planned)
        self.assertIs(module.consolidate_new_free_stock_line(added), added)
        self.assertEqual(self.a.order_line, [self.old, duplicate, later, added])
        self.assertEqual([row.product_qty for row in self.a.order_line], [2, 4, 1, 3])

    def test_group_unlink_failure_rolls_back_relocation_and_merge(self):
        duplicate = Row(3, self.a, 4, self.env, self.planned)
        self.new.fail_unlink = True
        with self.assertRaisesRegex(RuntimeError, 'synthetic unlink failure'):
            self.move()
        self.assertEqual(self.a.order_line, [self.old, duplicate])
        self.assertEqual(self.b.order_line, [self.new])
        self.assertIs(self.new.order_id, self.b)
        self.assertEqual([self.old.product_qty, duplicate.product_qty, self.new.product_qty], [2, 4, 3])
        self.assertFalse(module.free_stock_draft_move_allowed(self.new, {'order_id': 1}))


if __name__ == '__main__':
    unittest.main()
