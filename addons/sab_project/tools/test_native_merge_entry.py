"""Exercise the actual standard RFQ merge dispatcher without an Odoo runtime."""
import ast
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import unittest


class ValidationError(Exception):
    pass


class NativeOrders:
    def __init__(self, markers, *, refreshed=None, lock_error=False):
        self.markers = tuple(markers)
        self.refreshed = refreshed
        self.lock_error = lock_error
        self.calls = []
        self.env = SimpleNamespace(cr=self)

    @contextmanager
    def savepoint(self):
        self.calls.append('savepoint')
        try:
            yield
        except Exception:
            self.calls.append('rollback')
            raise

    def exists(self):
        return self

    def __bool__(self):
        return bool(self.markers)

    def _sab_lock_membership_heads(self):
        self.calls.append('lock')
        if self.lock_error:
            raise ValidationError('locked')

    def invalidate_recordset(self, fields):
        if fields != ['sab_is_suite_order']:
            raise AssertionError(fields)
        self.calls.append('refresh')
        if self.refreshed is not None:
            self.markers = tuple(self.refreshed)

    def filtered(self, field):
        if field != 'sab_is_suite_order':
            raise AssertionError(field)
        self.calls.append('classify')
        return self if all(self.markers) else NativeOrders([True for marker in self.markers if marker])

    def action_merge(self):
        self.calls.append('native')
        return 'native'

    def action_sab_merge_selected_orders(self):
        self.calls.append('protected')
        return 'protected'


path = Path(__file__).resolve().parents[1] / 'models/sab_purchase_bulk_and_merge.py'
cls = next(node for node in ast.parse(path.read_text(encoding='utf-8')).body
           if isinstance(node, ast.ClassDef) and node.name == 'PurchaseOrderSabBulkAndMerge')
# Preserve the real zero-argument super() closure. If the override is absent,
# inherit the native route, as the original module would do.
cls = ast.ClassDef(name=cls.name, bases=[ast.Name(id='NativeOrders', ctx=ast.Load())],
                   keywords=[], decorator_list=[], body=[node for node in cls.body
                   if isinstance(node, ast.FunctionDef) and node.name == 'action_merge'] or [ast.Pass()])
ns = {'NativeOrders': NativeOrders, 'ValidationError': ValidationError, '_': lambda text: text}
exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(path), 'exec'), ns)
Orders = ns[cls.name]


class NativeMergeEntryTests(unittest.TestCase):
    def test_protected_native_action_uses_existing_safe_path(self):
        orders = Orders([True, True])
        self.assertEqual(orders.action_merge(), 'protected')
        self.assertEqual(orders.calls, ['savepoint', 'lock', 'refresh', 'classify', 'protected'])

    def test_standard_native_action_still_delegates(self):
        orders = Orders([False, False])
        self.assertEqual(orders.action_merge(), 'native')
        self.assertNotIn('protected', orders.calls)

    def test_mixed_selection_aborts_before_mutations(self):
        for markers in ([True, False], [False, True]):
            with self.subTest(markers=markers):
                orders = Orders(markers)
                with self.assertRaisesRegex(ValidationError, 'getrennt'):
                    orders.action_merge()
                self.assertEqual(orders.calls, ['savepoint', 'lock', 'refresh', 'classify', 'rollback'])

    def test_cached_marker_cannot_select_native_route(self):
        orders = Orders([False, False], refreshed=[True, False])
        with self.assertRaises(ValidationError):
            orders.action_merge()
        self.assertNotIn('native', orders.calls)
        orders = Orders([False, False], refreshed=[True, True])
        self.assertEqual(orders.action_merge(), 'protected')

    def test_lock_failure_cannot_fall_back_to_native_merge(self):
        orders = Orders([True, True], lock_error=True)
        with self.assertRaisesRegex(ValidationError, 'locked'):
            orders.action_merge()
        self.assertEqual(orders.calls, ['savepoint', 'lock', 'rollback'])

    def test_empty_selection_still_delegates(self):
        orders = Orders([])
        self.assertEqual(orders.action_merge(), 'native')
        self.assertEqual(orders.calls, ['native'])


if __name__ == '__main__':
    unittest.main()
