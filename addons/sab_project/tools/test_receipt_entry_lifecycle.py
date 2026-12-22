"""Isolated checks of the actual transient dialog lifecycle methods."""
import ast
import unittest
from contextlib import contextmanager
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace

SOURCE = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_entry.py'
GUARD = run_path(str(SOURCE.with_name('sab_receipt_entry_guard.py')))


class ValidationError(Exception):
    pass


class LockNotAvailable(Exception):
    pass


class Parent:
    def ensure_one(self):
        pass

    def check_access(self, mode):
        if not self.allowed:
            raise PermissionError()

    def create(self, vals_list):
        return vals_list

    def write(self, vals):
        self.__dict__.update(vals)
        return True


def load_class():
    node = next(n for n in ast.parse(SOURCE.read_text()).body
                if isinstance(n, ast.ClassDef) and n.name == 'SabReceiptEntry')
    names = {'create', 'write', '_sab_lock_current_entry', '_sab_retire_entry',
             '_sab_switch_view', 'action_show_individual', 'action_show_grouped'}
    node.body = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in names]
    for method in node.body:
        method.decorator_list = []
    node.bases = [ast.Name(id='Parent', ctx=ast.Load())]
    ns = {'Parent': Parent, 'ValidationError': ValidationError,
          'LockNotAvailable': LockNotAvailable,
          'lock_rows': lambda cr, table, ids: cr.lock(table, ids)}
    ns.update({key: GUARD[key] for key in ('assert_review_creation', 'assert_header_edit')})
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(SOURCE), 'exec'), ns)
    return ns['SabReceiptEntry']


class TestReceiptEntryLifecycle(unittest.TestCase):
    def setUp(self):
        self.entry = load_class()()
        self.calls = []
        self.entry.allowed = True
        self.entry.superseded = False
        self.entry.ids = [5]
        self.entry.line_ids = SimpleNamespace(ids=[8, 9])
        self.entry.env = SimpleNamespace(uid=1, cr=SimpleNamespace(savepoint=self.savepoint, lock=self.lock),
                                         flush_all=lambda: self.calls.append('flush'),
                                         invalidate_all=lambda **kw: self.calls.append('refresh'))
        self.entry.order_id = SimpleNamespace(_sab_open_receipt_entry=self.open)

    @contextmanager
    def savepoint(self, **kw):
        old = self.entry.superseded
        try:
            yield
        except Exception:
            self.entry.superseded = old
            raise

    def lock(self, table, ids):
        self.calls.append((table, ids))

    def open(self, combine, *, source_entry):
        self.assertIs(source_entry, self.entry)
        self.assertFalse(source_entry.superseded)
        self.calls.append(('open', combine))
        return {'res_id': 10}

    def test_switch_retires_only_after_creation(self):
        self.assertEqual(self.entry.action_show_individual(), {'res_id': 10})
        self.assertTrue(self.entry.superseded)
        self.assertLess(self.calls.index(('sab_receipt_entry', [5])), self.calls.index(('open', False)))
        self.assertLess(self.calls.index(('sab_receipt_entry_line', [8, 9])), self.calls.index(('open', False)))

    def test_second_switch_rejected(self):
        self.entry.action_show_individual()
        with self.assertRaisesRegex(ValidationError, 'bereits ersetzt'):
            self.entry.action_show_grouped()
        self.assertNotIn(('open', True), self.calls)

    def test_failed_switch_keeps_dialog(self):
        def fail(*args, **kwargs):
            raise ValidationError('invalid allocation')
        self.entry.order_id._sab_open_receipt_entry = fail
        with self.assertRaises(ValidationError):
            self.entry.action_show_grouped()
        self.assertFalse(self.entry.superseded)

    def test_reactivation_rejected(self):
        self.entry._sab_retire_entry()
        with self.assertRaises(ValidationError):
            self.entry.write({'superseded': False})
        self.assertTrue(self.entry.superseded)

    def test_create_protected_and_normal_default(self):
        with self.assertRaises(ValidationError):
            self.entry.create([{'delivery_note': 'SYN'}])
        with self.assertRaises(ValidationError):
            GUARD['create_reviewed_entry'](self.entry, [{'superseded': False}])
        with self.assertRaises(ValidationError):
            GUARD['create_reviewed_entry'](self.entry, [{'skip_history': [8]}])
        self.assertEqual(GUARD['create_reviewed_entry'](self.entry, [{'delivery_note': 'SYN'}]),
                         [{'delivery_note': 'SYN', 'superseded': False, 'skip_history': []}])

    def test_snapshot_and_membership_immutable(self):
        for vals in ({'snapshot': []}, {'order_id': 9}, {'picking_id': 9},
                     {'group_compatible': False}, {'skip_history': [8]}, {'line_ids': [(5, 0, 0)]},
                     {'line_ids': [(1, 10, {'delivery_qty': 2})]}):
            with self.subTest(vals=vals), self.assertRaises(ValidationError):
                self.entry.write(vals)
        self.assertTrue(self.entry.write({'delivery_note': 'SYN'}))

    def test_lock_conflict(self):
        def fail(*args):
            raise LockNotAvailable()
        self.entry.env.cr.lock = fail
        with self.assertRaisesRegex(ValidationError, 'gleichzeitig'):
            self.entry.action_show_grouped()
        self.assertFalse(self.entry.superseded)

    def test_access_denied_before_lock(self):
        self.entry.allowed = False
        with self.assertRaises(PermissionError):
            self.entry.action_show_grouped()
        self.assertEqual(self.calls, [])

    def test_missing_line_lock(self):
        def fail(table, ids):
            if table.endswith('_line'):
                raise ValueError('missing')
        self.entry.env.cr.lock = fail
        with self.assertRaisesRegex(ValidationError, 'nicht mehr vollständig'):
            self.entry.action_show_grouped()
        self.assertFalse(self.entry.superseded)


if __name__ == '__main__':
    unittest.main()
