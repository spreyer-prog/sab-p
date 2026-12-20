"""Isolate the actual lifecycle wrappers; Odoo tests cover real ORM rollback."""
import ast
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import unittest


class Failure(Exception):
    pass


class Cursor:
    def __init__(self):
        self.events = ['previous']
        self.savepoints = 0

    @contextmanager
    def savepoint(self):
        self.savepoints += 1
        before = self.events[:]
        try:
            yield
        except Exception:
            self.events[:] = before
            raise


class Native:
    def __init__(self, rows, fail=False):
        self.rows = rows
        self.fail = fail
        self.env = SimpleNamespace(cr=Cursor())

    def filtered(self, predicate):
        if isinstance(predicate, str):
            return [r for r in self.rows if getattr(r, predicate)]
        return [r for r in self.rows if predicate(r)]

    def _operation(self, name, *args):
        self.env.cr.events.append((name, args, 'native mutation'))
        self.env.cr.events.append((name, args, 'SAB link or audit mutation'))
        if self.fail:
            raise Failure('late lifecycle error')
        return name, args

    def button_confirm(self):
        return self._operation('button_confirm')

    def button_approve(self, force=False):
        return self._operation('button_approve', force)

    def button_cancel(self):
        return self._operation('button_cancel')

    def unlink(self):
        return self._operation('unlink')


SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_lifecycle_atomicity.py'
ORDER = 'PurchaseOrderSabLifecycleAtomicity'
LINE = 'PurchaseOrderLineSabLifecycleAtomicity'
classes = []
for node in ast.parse(SOURCE.read_text(encoding='utf-8')).body:
    if isinstance(node, ast.ClassDef) and node.name in (ORDER, LINE):
        node.bases = [ast.Name(id='Native', ctx=ast.Load())]
        node.body = [m for m in node.body if isinstance(m, ast.FunctionDef)]
        classes.append(node)
assert {c.name for c in classes} == {ORDER, LINE}
namespace = {'Native': Native}
exec(compile(ast.fix_missing_locations(ast.Module(body=classes, type_ignores=[])), str(SOURCE), 'exec'), namespace)


def order(suite):
    return SimpleNamespace(sab_is_suite_order=suite)


def line(suite=False, requirement=False, stock=False, tracked=False):
    return SimpleNamespace(order_id=order(suite), sab_purchase_requirement_id=requirement,
                           sab_free_stock_article_id=stock, sab_material_allocation_tracked=tracked)


class TestPurchaseLifecycleAtomicity(unittest.TestCase):
    def test_all_order_entries_rollback_caught_failure(self):
        for name, args in [('button_confirm', ()), ('button_approve', (True,)),
                           ('button_cancel', ()), ('unlink', ())]:
            with self.subTest(name=name):
                record = namespace[ORDER]([order(True)], fail=True)
                with self.assertRaises(Failure):
                    getattr(record, name)(*args)
                self.assertEqual(record.env.cr.events, ['previous'])
                self.assertEqual(record.env.cr.savepoints, 1)

    def test_mixed_order_batch_is_atomic(self):
        record = namespace[ORDER]([order(False), order(True)], fail=True)
        with self.assertRaises(Failure):
            record.button_cancel()
        self.assertEqual(record.env.cr.events, ['previous'])

    def test_all_protected_line_sources_rollback(self):
        for row in [line(suite=True), line(requirement=True), line(stock=True), line(tracked=True)]:
            with self.subTest(row=row):
                record = namespace[LINE]([row], fail=True)
                with self.assertRaises(Failure):
                    record.unlink()
                self.assertEqual(record.env.cr.events, ['previous'])

    def test_success_and_force_forwarded(self):
        record = namespace[ORDER]([order(True)])
        self.assertEqual(record.button_approve(force=True), ('button_approve', (True,)))
        self.assertEqual(record.env.cr.savepoints, 1)
        self.assertEqual(len(record.env.cr.events), 3)
        self.assertEqual(namespace[LINE]([line(suite=True)]).unlink(), ('unlink', ()))

    def test_regular_native_and_empty_recordsets_unchanged(self):
        for cls, rows, method in [(ORDER, [order(False)], 'button_cancel'),
                                  (ORDER, [], 'button_approve'),
                                  (LINE, [line()], 'unlink'), (LINE, [], 'unlink')]:
            with self.subTest(cls=cls, rows=rows):
                record = namespace[cls](rows)
                getattr(record, method)()
                self.assertEqual(record.env.cr.savepoints, 0)


if __name__ == '__main__':
    unittest.main()
