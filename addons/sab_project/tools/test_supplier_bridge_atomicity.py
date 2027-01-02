"""Exercise native supplier/article bridge transaction boundaries without Odoo."""
import ast
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import unittest


class SyncFailure(Exception):
    pass


class Transaction:
    def __init__(self):
        self.events = []
        self.savepoints = 0

    @contextmanager
    def savepoint(self):
        self.savepoints += 1
        snapshot = self.events[:]
        try:
            yield
        except Exception:
            self.events[:] = snapshot
            raise


class Base:
    def __init__(self, fail=False, context=None):
        self.env = SimpleNamespace(cr=Transaction(), context=context or {})
        self.fail = fail

    def create(self, vals_list):
        self.env.cr.events.extend(('sab', dict(vals)) for vals in vals_list)
        return self

    def write(self, vals):
        self.env.cr.events.append(('sab', dict(vals)))
        return True

    def _sync(self):
        self.env.cr.events.append(('native', 1))
        if self.fail:
            raise SyncFailure('second native source failed')
        self.env.cr.events.append(('native', 2))

    _sab_ensure_partner = _sync
    _sab_sync_supplierinfo = _sync


SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_bridge_runtime.py'
CLASS_NAMES = ('SabSupplierOdooPurchaseBridge', 'SabSupplierProductOdooPurchaseBridge')
classes = []
for node in ast.parse(SOURCE.read_text(encoding='utf-8')).body:
    if isinstance(node, ast.ClassDef) and node.name in CLASS_NAMES:
        node.bases = [ast.Name(id='Base', ctx=ast.Load())]
        node.body = [m for m in node.body if isinstance(m, ast.FunctionDef) and m.name in ('create', 'write')]
        for method in node.body:
            method.decorator_list = []
        classes.append(node)
assert {c.name for c in classes} == set(CLASS_NAMES)
scope = {'Base': Base}
exec(compile(ast.fix_missing_locations(ast.Module(body=classes, type_ignores=[])), str(SOURCE), 'exec'), scope)


class TestSupplierBridgeAtomicity(unittest.TestCase):
    def _cases(self):
        return [(scope[CLASS_NAMES[0]], {'name': 'new'}, 'skip_sab_supplier_partner_sync'),
                (scope[CLASS_NAMES[1]], {'purchase_price': 17.0}, 'skip_sab_supplierinfo_sync')]

    def test_batch_create_failure_rolls_back_sab_and_native_changes(self):
        for cls, values, _ in self._cases():
            with self.subTest(model=cls.__name__):
                record = cls(fail=True)
                record.env.cr.events.append(('previous', 1))
                with self.assertRaises(SyncFailure):
                    record.create([values, values])
                self.assertEqual(record.env.cr.events, [('previous', 1)])

    def test_write_failure_rolls_back_sab_and_native_changes(self):
        for cls, values, _ in self._cases():
            with self.subTest(model=cls.__name__):
                record = cls(fail=True)
                record.env.cr.events.append(('previous', 1))
                with self.assertRaises(SyncFailure):
                    record.write(values)
                self.assertEqual(record.env.cr.events, [('previous', 1)])

    def test_successful_sync_preserves_results_and_order(self):
        for cls, values, _ in self._cases():
            with self.subTest(model=cls.__name__):
                record = cls()
                self.assertIs(record.create([values]), record)
                self.assertTrue(record.write(values))
                self.assertEqual(record.env.cr.events, [('sab', values), ('native', 1), ('native', 2)] * 2)

    def test_existing_skip_and_unwatched_write_preserved(self):
        for cls, values, skip in self._cases():
            with self.subTest(model=cls.__name__):
                record = cls(fail=True, context={skip: True})
                record.create([values])
                record.write(values)
                record.env.context.clear()
                record.write({'note': 'unwatched'})
                self.assertEqual(record.env.cr.events, [('sab', values)] * 2 + [('sab', {'note': 'unwatched'})])
                self.assertEqual(record.env.cr.savepoints, 0)


if __name__ == '__main__':
    unittest.main()
