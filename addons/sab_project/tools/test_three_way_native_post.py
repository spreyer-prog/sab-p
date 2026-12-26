"""Execute native-post preflight and approval guards in an isolated harness."""
import ast
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class ValidationError(Exception):
    pass


class Records(list):
    def filtered(self, f):
        return type(self)(x for x in self if f(x))

    def check_access(self, mode):
        pass

    def mapped(self, name):
        return Records(line for m in self for line in m.lines)

    def _sab_check_persisted_material_allocations(self):
        if any(not line.allocation_valid for line in self):
            raise ValidationError('persistierte Materialzuordnung')


class Base(Records):
    def _post(self, soft=True):
        return [m for m in self if not soft or m.date <= TODAY]

    def create(self, vals):
        return vals

    def write(self, vals):
        return vals


TODAY = date(2026, 12, 12)
fields = NS(Date=NS(context_today=lambda self: TODAY))
api = NS(model_create_multi=lambda f: f)
_ = lambda message: message
GATES = []


def acquire_company_product_gates(cr, keys):
    GATES.extend(sorted(keys))


def load_model():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_three_way_match.py'
    module = ast.parse(path.read_text())
    approval = next(n for n in module.body if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == '_APPROVAL_FIELDS'
                            for t in n.targets))
    klass = next(n for n in module.body if isinstance(n, ast.ClassDef)
                 and n.name == 'AccountMoveSabThreeWayMatch')
    klass.bases = [ast.Name(id='Base', ctx=ast.Load())]
    klass.body = [n for n in klass.body if isinstance(n, ast.FunctionDef)
                  and n.name in {'_post', 'create', 'write'}]
    namespace = dict(globals())
    exec(compile(ast.fix_missing_locations(ast.Module(
        body=[approval, klass], type_ignores=[])), str(path), 'exec'), namespace)
    return namespace[klass.name], namespace['_APPROVAL_FIELDS']


def move(*, future=False, suite=True, mismatch=False, approved=False, kind='in_invoice'):
    m = NS(date=date(2026, 12, 13) if future else TODAY, sab_is_suite_vendor_bill=suite,
           state='draft', move_type=kind,
           sab_three_way_match_state='mismatch' if mismatch else 'matched',
           sab_three_way_override_approved=approved, sab_three_way_approved_fingerprint='ok',
           sab_three_way_message='test', lines=[NS(display_type=False,
               order_id=NS(sab_is_suite_order=True, company_id=NS(id=1)),
               product_id=NS(id=2), allocation_valid=True)], seen=[])
    m._compute_sab_three_way_match = lambda pending: m.seen.append(list(pending))
    m._sab_three_way_current_fingerprint = lambda pending: 'ok'
    return m


class TestThreeWayNativePost(unittest.TestCase):
    def setUp(self):
        GATES.clear()
        self.model, self.approval_fields = load_model()

    def records(self, *moves):
        r = self.model(moves)
        r.env = NS(flush_all=lambda: None, invalidate_all=lambda **k: None,
                   cr=None, context={})
        return r

    def call(self, *moves, soft=True):
        return self.records(*moves)._post(soft=soft)

    def test_direct_due_blocks(self):
        m = move(mismatch=True)
        with self.assertRaises(ValidationError):
            self.call(m)
        self.assertEqual(GATES, [(1, 2)])

    def test_future_not_posted_or_counted(self):
        a, b = move(), move(future=True, mismatch=True)
        self.assertEqual(self.call(a, b), [a])
        self.assertEqual(a.seen, [[a]])
        self.assertFalse(b.seen)

    def test_explicit_future(self):
        with self.assertRaises(ValidationError):
            self.call(move(future=True, mismatch=True), soft=False)

    def test_regular_unchanged(self):
        m = move(suite=False, mismatch=True)
        self.assertEqual(self.call(m), [m])
        self.assertEqual(GATES, [])

    def test_approval_and_stale(self):
        m = move(mismatch=True, approved=True)
        self.assertEqual(self.call(m), [m])
        m.sab_three_way_approved_fingerprint = 'old'
        with self.assertRaises(ValidationError):
            self.call(m)

    def test_allocation_error_cannot_be_approved_as_deviation(self):
        for kind in ('in_invoice', 'in_refund'):
            for mismatch, approved in ((False, False), (True, True)):
                m = move(kind=kind, mismatch=mismatch, approved=approved)
                m.lines[0].allocation_valid = False
                with self.subTest(kind=kind, mismatch=mismatch), self.assertRaisesRegex(ValidationError, 'persistierte'):
                    self.call(m)
                self.assertFalse(m.seen)

    def test_same_type_batch(self):
        a, b, c = move(), move(), move(kind='in_refund')
        self.call(a, b, c)
        self.assertEqual(a.seen, [[a, b]])
        self.assertEqual(c.seen, [[c]])

    def test_create_injection(self):
        r = self.records()
        for field in self.approval_fields:
            with self.subTest(field=field), self.assertRaises(ValidationError):
                r.create([{field: True}])

    def test_write_injection(self):
        r = self.records()
        for field in self.approval_fields:
            with self.subTest(field=field), self.assertRaises(ValidationError):
                r.write({field: False})

    def test_context_default_injection(self):
        r = self.records()
        for field in self.approval_fields:
            r.env.context = {'default_' + field: True}
            with self.subTest(field=field), self.assertRaises(ValidationError):
                r.create([{}])

    def test_ordinary_operations(self):
        r = self.records()
        self.assertEqual(r.create([{'ref': 'X'}]), [{'ref': 'X'}])
        self.assertEqual(r.write({'ref': 'Y'}), {'ref': 'Y'})


if __name__ == '__main__':
    unittest.main()
