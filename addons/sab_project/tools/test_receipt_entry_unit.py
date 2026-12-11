import ast
import unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_entry.py'
if not SOURCE.exists():
    SOURCE = Path(__file__).with_name('sab_receipt_entry.py')
node = next(n for n in ast.parse(SOURCE.read_text()).body
            if isinstance(n, ast.FunctionDef) and n.name == '_checked_entry_quantities')
namespace = {'Decimal': Decimal, 'InvalidOperation': InvalidOperation}
exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), namespace)
check = namespace['_checked_entry_quantities']


class TestReceiptEntryQuantities(unittest.TestCase):
    def setUp(self):
        self.rows = [(10, 4, 1), (20, 1, 1), (30, 0, 1)]

    def test_partial_and_zero(self):
        self.assertEqual(check(self.rows, [(10, 2), (20, 0), (30, 0)]), {10: 2, 20: 0, 30: 0})

    def test_full(self):
        self.assertEqual(check(self.rows, [(10, 4), (20, 1), (30, 0)]), {10: 4, 20: 1, 30: 0})

    def test_all_zero(self):
        with self.assertRaises(ValueError):
            check(self.rows, [(10, 0), (20, 0), (30, 0)])

    def test_negative_or_overdelivery(self):
        for qty in (-1, 5, float('nan'), float('inf'), 0.5):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                check(self.rows, [(10, qty), (20, 1), (30, 0)])

    def test_fully_received_is_not_bookable(self):
        with self.assertRaises(ValueError):
            check(self.rows, [(10, 1), (20, 0), (30, 1)])

    def test_forged_or_missing_rows(self):
        for entries in ([(10, 1), (20, 0)], [(10, 1), (10, 0), (30, 0)],
                        [(10, 1), (20, 0), (99, 0)]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                check(self.rows, entries)

    def test_fractional_unit(self):
        self.assertEqual(check([(1, 1.25, 0.01)], [(1, 0.25)]), {1: 0.25})
        with self.assertRaises(ValueError):
            check([(1, 1.25, 0.01)], [(1, 0.251)])

    def test_explicit_overdelivery_with_open_other_line(self):
        self.assertEqual(check(self.rows, [(10, 5), (20, 0), (30, 0)],
                               confirmed_overdelivery_ids=[10]), {10: 5, 20: 0, 30: 0})

    def test_each_overdelivered_line_requires_confirmation(self):
        entries = [(10, 5), (20, 2), (30, 0)]
        for confirmed in ([], [10], [20]):
            with self.subTest(confirmed=confirmed), self.assertRaises(ValueError):
                check(self.rows, entries, confirmed_overdelivery_ids=confirmed)
        self.assertEqual(check(self.rows, entries, confirmed_overdelivery_ids=[10, 20]),
                         {10: 5, 20: 2, 30: 0})

    def test_confirmation_does_not_unlock_complete_line(self):
        with self.assertRaises(ValueError):
            check(self.rows, [(10, 1), (20, 0), (30, 1)], confirmed_overdelivery_ids=[30])

    def test_confirmation_does_not_bypass_unit_and_finite_checks(self):
        for qty in (5.5, -1, float('nan'), float('inf')):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                check(self.rows, [(10, qty), (20, 0), (30, 0)], confirmed_overdelivery_ids=[10])

    def test_unknown_confirmation_is_rejected(self):
        with self.assertRaises(ValueError):
            check(self.rows, [(10, 5), (20, 0), (30, 0)], confirmed_overdelivery_ids=[10, 99])

    def test_fractional_confirmed_overdelivery(self):
        self.assertEqual(check([(1, 1.25, 0.01)], [(1, 1.26)],
                               confirmed_overdelivery_ids=[1]), {1: 1.26})


class _WriteParent:
    def write(self, vals):
        self.values.update(vals)
        return True


def _confirmation_class():
    node = next(n for n in ast.parse(SOURCE.read_text()).body
                if isinstance(n, ast.ClassDef) and n.name == 'SabReceiptEntryLine')
    method = next(n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == 'write')
    node.body = [method]
    node.bases = [ast.Name(id='_WriteParent', ctx=ast.Load())]
    namespace = {'_WriteParent': _WriteParent}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(SOURCE), 'exec'), namespace)
    return namespace['SabReceiptEntryLine']


class TestReceiptEntryServerConfirmation(unittest.TestCase):
    def setUp(self):
        self.line = _confirmation_class()()
        self.line.values = {'delivery_qty': 3, 'confirm_overdelivery': True}

    def test_quantity_change_resets(self):
        payload = {'delivery_qty': 4}
        self.assertTrue(self.line.write(payload))
        self.assertFalse(self.line.values['confirm_overdelivery'])
        self.assertEqual(payload, {'delivery_qty': 4})

    def test_explicit_new_confirmation(self):
        self.line.write({'delivery_qty': 4, 'confirm_overdelivery': True})
        self.assertTrue(self.line.values['confirm_overdelivery'])
        self.assertEqual(self.line.values['delivery_qty'], 4)

    def test_explicit_revoke(self):
        self.line.write({'delivery_qty': 4, 'confirm_overdelivery': False})
        self.assertFalse(self.line.values['confirm_overdelivery'])

    def test_allocation_change_resets(self):
        for field in ('purchase_line_id', 'wizard_id'):
            self.line.values['confirm_overdelivery'] = True
            self.line.write({field: 2})
            self.assertFalse(self.line.values['confirm_overdelivery'])

    def test_unrelated_write_preserves(self):
        self.line.write({'status': 'open'})
        self.assertTrue(self.line.values['confirm_overdelivery'])

    def test_confirmation_only(self):
        self.line.values['confirm_overdelivery'] = False
        self.line.write({'confirm_overdelivery': True})
        self.assertTrue(self.line.values['confirm_overdelivery'])

