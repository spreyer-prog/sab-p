import ast
import unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path
from runpy import run_path


SOURCE = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_entry.py'
if not SOURCE.exists():
    SOURCE = Path(__file__).with_name('sab_receipt_entry.py')
node = next(n for n in ast.parse(SOURCE.read_text()).body
            if isinstance(n, ast.FunctionDef) and n.name == '_checked_entry_quantities')
namespace = {'Decimal': Decimal, 'InvalidOperation': InvalidOperation,
             '_entry_grid_quantity': run_path(str(SOURCE.with_name('sab_receipt_move_distribution.py')))['_entry_grid_quantity']}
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
    namespace = {'_WriteParent': _WriteParent, 'ValidationError': ValueError,
                 'assert_line_edit': run_path(str(SOURCE.with_name('sab_receipt_entry_guard.py')))['assert_line_edit']}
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

    def test_allocation_change_rejected(self):
        for field in ('purchase_line_id', 'wizard_id', 'open_qty', 'status'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.line.write({field: 2})
            self.assertTrue(self.line.values['confirm_overdelivery'])

    def test_unrelated_write_preserves(self):
        self.line.write({'previous_delivery_qty': 0})
        self.assertTrue(self.line.values['confirm_overdelivery'])

    def test_confirmation_only(self):
        self.line.values['confirm_overdelivery'] = False
        self.line.write({'confirm_overdelivery': True})
        self.assertTrue(self.line.values['confirm_overdelivery'])



class _SkipParent:
    def ensure_one(self):
        pass

    def check_access(self, mode):
        if not self.allowed:
            raise PermissionError()

    def write(self, vals):
        self.__dict__.update(vals)
        return True


def _skip_classes():
    tree = ast.parse(SOURCE.read_text())
    result = {}
    for class_name, names in (
        ('SabReceiptEntryLine', {'action_skip_delivery', 'action_restore_delivery'}),
        ('SabReceiptEntry', {'_sab_delivery_entries', '_sab_skipped_native_members',
                             '_sab_normalized_skip_history'}),
    ):
        node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
        node.body = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in names]
        node.bases = [ast.Name(id='_SkipParent', ctx=ast.Load())]
        ns = {'_SkipParent': _SkipParent, 'ValidationError': ValueError,
              'normalize_skip_history': run_path(str(SOURCE.with_name('sab_receipt_skip_history.py')))['normalize_skip_history']}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(SOURCE), 'exec'), ns)
        result[class_name] = ns[class_name]
    return result


class TestReceiptSkip(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        classes = _skip_classes()
        self.wizard = classes['SabReceiptEntry']()
        self.wizard.skip_history = []
        self.wizard._sab_lock_current_entry = lambda: None
        self.wizard._sab_reopen = lambda: {'res_id': 9}
        self.wizard._sab_set_skip_history = lambda history: setattr(self.wizard, 'skip_history', history)
        self.line = classes['SabReceiptEntryLine']()
        self.line.__dict__.update(id=7, allowed=True, is_open=True, is_skipped=False,
                                  delivery_qty=2.5, previous_delivery_qty=0,
                                  confirm_overdelivery=True,
                                  purchase_line_id=SimpleNamespace(id=1),
                                  allocation_parts=[[1, [['UV1 [1]', 4]]]],
                                  wizard_id=self.wizard)
        self.wizard.line_ids = [self.line]

    def test_skip(self):
        self.assertEqual(self.line.action_skip_delivery(), {'res_id': 9})
        self.assertTrue(self.line.is_skipped)
        self.assertEqual(self.line.wizard_id.skip_history, [[1]])
        self.assertEqual(self.wizard._sab_delivery_entries(), [(1, 0)])
        self.assertFalse(self.line.confirm_overdelivery)

    def test_idempotent_restore(self):
        self.line.action_skip_delivery()
        self.line.action_skip_delivery()
        self.assertEqual(self.wizard.skip_history, [[1]])
        self.line.action_restore_delivery()
        self.line.action_restore_delivery()
        self.assertEqual(self.line.delivery_qty, 2.5)
        self.assertFalse(self.line.is_skipped)
        self.assertFalse(self.line.confirm_overdelivery)
        self.assertEqual(self.line.wizard_id.skip_history, [])

    def test_closed(self):
        self.line.is_open = False
        for fn in (self.line.action_skip_delivery, self.line.action_restore_delivery):
            with self.assertRaises(ValueError):
                fn()

    def test_permission(self):
        self.line.allowed = False
        with self.assertRaises(PermissionError):
            self.line.action_skip_delivery()

    def test_manipulation(self):
        self.line.is_skipped = True
        with self.assertRaises(ValueError):
            self.wizard._sab_delivery_entries()

    def test_independent_native_batches_and_direct_restore(self):
        from types import SimpleNamespace
        second = type(self.line)()
        second.__dict__.update(id=8, allowed=True, is_open=True, is_skipped=False,
                               delivery_qty=1, previous_delivery_qty=0,
                               confirm_overdelivery=False,
                               purchase_line_id=SimpleNamespace(id=2),
                               allocation_parts=[[2, [['Lager [2]', 3]]]],
                               wizard_id=self.wizard)
        self.wizard.line_ids.append(second)
        self.line.action_skip_delivery()
        second.action_skip_delivery()
        self.assertEqual(self.wizard.skip_history, [[1], [2]])
        self.line.action_restore_delivery()
        self.assertEqual(self.wizard.skip_history, [[2]])
        self.assertEqual(self.line.delivery_qty, 2.5)
        self.assertTrue(second.is_skipped)
        self.assertEqual(second.delivery_qty, 0)
        second.action_restore_delivery()
        self.assertEqual(second.delivery_qty, 1)
        self.assertEqual(self.wizard.skip_history, [])
