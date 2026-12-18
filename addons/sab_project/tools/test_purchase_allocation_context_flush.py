"""Exercise the actual allocation write wrapper with a simulated deferred ORM compute.

This is not an Odoo/PostgreSQL test. Odoo 19 cursor savepoint flushes use the
transaction's default environment, whereas recordset flushes retain the
recordset context. The existing native merge/receipt test is the runtime gate.
"""
import ast
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as N
import unittest


class AccessError(Exception):
    pass


class ValidationError(Exception):
    pass


class Base:
    def __init__(self, *, tracked=True, skip=True, valid=True):
        self.tracked = tracked
        self.valid = valid
        self.skip = skip
        self.pending = False
        self.order = 1
        self.date_planned = 'reviewed'
        self.quantity = self.allocation = 7
        self.events = []
        self.env = N(cr=N(savepoint=self.savepoint))

    @contextmanager
    def savepoint(self):
        before = (self.order, self.date_planned, self.quantity, self.allocation, self.pending)
        try:
            yield
            self.recompute(False)  # transaction default context
        except Exception:
            self.order, self.date_planned, self.quantity, self.allocation, self.pending = before
            raise

    def recompute(self, skip):
        if self.pending:
            if not skip:
                self.date_planned = 'recomputed'
            self.pending = False

    def flush_recordset(self):
        self.events.append('context flush')
        self.recompute(self.skip)

    def filtered(self, name):
        return self.tracked

    def check_access(self, mode):
        self.events.append('access')
        if not self.valid:
            raise AccessError('denied')

    def _sab_lock_membership_change(self, target):
        self.events.append('lock')

    def invalidate_recordset(self, fields):
        pass

    def _sab_allocation_rows(self):
        return self

    def _sab_sync_singletons(self, lines):
        self.events.append('sync')
        self.allocation = lines.quantity
        return True

    def write(self, vals):
        self.events.append('write')
        if 'order_id' in vals:
            self.order = vals['order_id']
            self.pending = True
        if 'product_qty' in vals:
            self.quantity = vals['product_qty']
        return True


def check(lines, rows):
    if lines.quantity != rows.allocation:
        raise ValidationError('invalid allocation')
    return True


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_material_allocation.py'
source = ast.parse(path.read_text(encoding='utf-8'))
cls = next(n for n in source.body if isinstance(n, ast.ClassDef)
           and n.name == 'PurchaseOrderLineSabAllocation')
write = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'write')
cls.bases = [ast.Name(id='Base', ctx=ast.Load())]
cls.body = [write]
namespace = {'Base': Base, 'AccessError': AccessError, '_': lambda s: s,
             '_MARKER': 'sab_material_allocation_tracked',
             '_IDENTITY_FIELDS': ('sab_purchase_requirement_id', 'sab_free_stock_article_id',
                                  'product_id', 'product_uom_id', 'product_qty', 'display_type'),
             '_assert_allocations': check}
exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(path), 'exec'), namespace)
Model = namespace['PurchaseOrderLineSabAllocation']


class TestAllocationContextFlush(unittest.TestCase):
    def test_relocation_retains_reviewed_delivery_date(self):
        line = Model()
        self.assertTrue(line.write({'order_id': 2}))
        self.assertEqual((line.order, line.date_planned, line.allocation), (2, 'reviewed', 7))
        self.assertEqual(line.events, ['access', 'lock', 'write', 'context flush', 'sync'])

    def test_normal_context_still_recomputes(self):
        line = Model(skip=False)
        line.write({'order_id': 2})
        self.assertEqual(line.date_planned, 'recomputed')
        self.assertEqual(line.allocation, 7)

    def test_quantity_change_synchronizes_after_flush(self):
        line = Model()
        self.assertTrue(line.write({'product_qty': 3}))
        self.assertEqual((line.quantity, line.allocation), (3, 3))
        self.assertLess(line.events.index('context flush'), line.events.index('sync'))

    def test_invalid_allocation_stops_before_native_write(self):
        line = Model()
        line.allocation = 4
        with self.assertRaises(ValidationError):
            line.write({'order_id': 2})
        self.assertEqual(line.order, 1)
        self.assertNotIn('write', line.events)

    def test_sync_failure_rolls_back_relocation(self):
        line = Model()
        def fail(lines):
            raise ValidationError('sync failed')
        line._sab_sync_singletons = fail
        with self.assertRaises(ValidationError):
            line.write({'order_id': 2})
        self.assertEqual((line.order, line.date_planned, line.allocation), (1, 'reviewed', 7))

    def test_legacy_and_marker_guard_unchanged(self):
        line = Model(tracked=False)
        line.write({'product_qty': 3})
        self.assertEqual(line.events, ['write'])
        with self.assertRaises(AccessError):
            line.write({'sab_material_allocation_tracked': True})
        denied = Model(valid=False)
        with self.assertRaises(AccessError):
            denied.write({'order_id': 2})
        self.assertNotIn('write', denied.events)


if __name__ == '__main__':
    unittest.main()
