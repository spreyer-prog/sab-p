"""Exercise the actual _post boundary with isolated transaction doubles."""
import ast
import builtins
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class Records:
    def __init__(self, rows=(), env=None):
        self.rows, self.env = list(rows), env

    def __iter__(self):
        return iter(self.rows)

    def __bool__(self):
        return bool(self.rows)

    def __len__(self):
        return len(self.rows)

    @property
    def ids(self):
        return [row.id for row in self]

    def __getattr__(self, name):
        result = []
        for row in self:
            value = getattr(row, name)
            if isinstance(value, Records):
                result.extend(x for x in value if x not in result)
            elif value not in result:
                result.append(value)
        return Records(result, self.env)

    def filtered(self, predicate):
        if isinstance(predicate, str):
            name = predicate
            predicate = lambda row: bool(getattr(row, name))
        return Records([row for row in self if predicate(row)], self.env)

    def __or__(self, other):
        return Records(self.rows + [row for row in other if row not in self.rows], self.env)

    def __and__(self, other):
        return Records([row for row in self if row in other.rows], self.env)

    def __sub__(self, other):
        return Records([row for row in self if row not in other.rows], self.env)

    def browse(self):
        return Records(env=self.env)

    def sudo(self):
        return self

    def check_access(self, mode):
        self.env.events.append(('access', mode))

    def _sab_lock_bom_order(self):
        self.env.events.append(('order-lock', self.ids))

    def _sab_check_offer_header_billing_total(self):
        self.env.events.append(('header-total', self.ids))
        if self and self.env.fail_header:
            raise ValueError('synthetic header total failure')

    def _sab_require_purchase_ntg_review_complete(self):
        self.env.events.append(('invoice-review', self.ids))

    def _post(self, soft=True):
        self.env.events.append(('native-post', soft))
        for row in self:
            if not soft or row.date <= date(2026, 12, 20):
                row.state = 'posted'
        if self.env.fail_native:
            raise RuntimeError('synthetic native failure')
        return self


class Environment:
    def __init__(self):
        self.cr = self
        self.uid = 23
        self.events, self.gates, self.moves = [], [], []
        self.fail_native = self.fail_guard = self.fail_header = False

    def __getitem__(self, name):
        if name != 'sale.order':
            raise KeyError(name)
        return Records(env=self)

    def flush_all(self):
        self.events.append(('flush',))

    def invalidate_all(self, flush=False):
        self.events.append(('invalidate', flush))

    @contextmanager
    def savepoint(self):
        states, gates = [row.state for row in self.moves], self.gates[:]
        self.events.append(('savepoint',))
        try:
            yield
        except BaseException:
            for row, state in zip(self.moves, states):
                row.state = state
            self.gates[:] = gates
            raise


def acquire(cr, ids):
    cr.gates.extend(ids)
    cr.events.append(('billing-gate', ids))


def guard(order, moves):
    env = moves.env
    env.events.append(('refund-guard', order.id))
    if env.fail_guard:
        raise ValueError('synthetic guard failure')


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_billing.py'
if not path.exists():
    path = Path(__file__).with_name('candidate.py')
tree = ast.parse(path.read_text(encoding='utf-8'))
node = next(n for n in tree.body
            if isinstance(n, ast.ClassDef) and n.name == 'AccountMovePurchaseNtgBilling')
authorization = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in (
    '_is_authorized_final_booking', '_is_authorized_delivery_booking', '_is_sab_ntg_invoice')]
# This suite tests ordinary postings and rollbacks, outside a checked delivery.
_DELIVERY_POSTING = ContextVar('test_atomic_delivery_posting', default=None)


def _import_billing_dependency(name, globals=None, locals=None, fromlist=(), level=0):
    if level == 1 and name == 'sab_delivery_invoice':
        return NS(_POSTING=_DELIVERY_POSTING)
    return builtins.__import__(name, globals, locals, fromlist, level)


context = dict(models=NS(Model=Records), _FINAL_BOOKING=ContextVar('test_final_booking', default=None),
               __builtins__=dict(vars(builtins), __import__=_import_billing_dependency),
               fields=NS(Date=NS(context_today=lambda self: date(2026, 12, 20))),
               _acquire_billing_gates=acquire, _lock_ntg_source_rows=lambda rows: None,
               _check_purchase_ntg_document_identity=lambda order, move: None,
               _check_original_purchase_ntg_refunds=guard,
               _check_original_purchase_ntg_billing=lambda order, pending: None)
exec(compile(ast.Module(body=[*authorization, node], type_ignores=[]), str(path), 'exec'), context)
Posting = context['AccountMovePurchaseNtgBilling']


class AtomicPostingTest(unittest.TestCase):
    def setUp(self):
        self.env = Environment()

    def move(self, id, *, project=True, review=True, kind='out_refund', future=False):
        reviews = Records([NS(sab_purchase_ntg_review=True, sab_purchase_ntg_source_ids=Records(),
                              sab_calculation_line_ids=Records())] if review else [])
        order = NS(id=id, sab_project_id=project, sab_purchase_ntg_review_ids=reviews,
                   sab_purchase_ntg_review=False)
        line = NS(order_id=Records([order], self.env))
        row = NS(id=id, state='draft', move_type=kind,
                 date=date(2026, 12, 21 if future else 20),
                 invoice_line_ids=Records([NS(sale_line_ids=Records([line], self.env))], self.env))
        self.env.moves.append(row)
        return row

    def post(self, soft=True):
        return Posting(self.env.moves, self.env)._post(soft=soft)

    def test_refund_without_review_takes_fence(self):
        row = self.move(1, review=False)
        self.post()
        self.assertEqual(self.env.gates, [1])
        self.assertIn(('refund-guard', 1), self.env.events)
        self.assertIn(('header-total', []), self.env.events)
        self.assertEqual(row.state, 'posted')

    def test_native_failure_rolls_back_mixed_batch(self):
        first = self.move(1, kind='out_invoice')
        second = self.move(2)
        ordinary = self.move(3, project=False)
        self.env.fail_native = True
        with self.assertRaisesRegex(RuntimeError, 'native failure'):
            self.post(soft=False)
        self.assertEqual([first.state, second.state, ordinary.state], ['draft'] * 3)
        self.assertEqual(self.env.gates, [])
        self.assertIn(('native-post', False), self.env.events)

    def test_guard_failure_rolls_back_fence(self):
        row = self.move(1)
        self.env.fail_guard = True
        with self.assertRaisesRegex(ValueError, 'guard failure'):
            self.post()
        self.assertEqual(row.state, 'draft')
        self.assertEqual(self.env.gates, [])
        self.assertNotIn(('native-post', True), self.env.events)

    def test_successful_mixed_batch_posts_once(self):
        self.move(1, kind='out_invoice')
        self.move(2)
        result = self.post(soft=False)
        self.assertEqual(result.ids, [1, 2])
        self.assertEqual(self.env.gates, [1, 2])
        self.assertEqual(self.env.events.count(('native-post', False)), 1)
        self.assertEqual(self.env.events.count(('header-total', [1])), 1)
        self.assertLess(self.env.events.index(('billing-gate', [1, 2])),
                        self.env.events.index(('header-total', [1])))
        self.assertLess(self.env.events.index(('header-total', [1])),
                        self.env.events.index(('native-post', False)))
        self.assertEqual([x.state for x in self.env.moves], ['posted', 'posted'])

    def test_header_total_failure_rolls_back_mixed_batch(self):
        first = self.move(1, kind='out_invoice')
        second = self.move(2)
        self.env.fail_header = True
        with self.assertRaisesRegex(ValueError, 'header total failure'):
            self.post(soft=False)
        self.assertEqual([first.state, second.state], ['draft', 'draft'])
        self.assertEqual(self.env.gates, [])
        self.assertIn(('header-total', [1]), self.env.events)
        self.assertNotIn(('native-post', False), self.env.events)

    def test_ordinary_and_future_posting_unchanged(self):
        ordinary = self.move(1, project=False)
        future = self.move(2, future=True)
        self.post()
        self.assertEqual((ordinary.state, future.state), ('posted', 'draft'))
        self.assertEqual(self.env.gates, [])
        self.assertNotIn(('savepoint',), self.env.events)


if __name__ == '__main__':
    unittest.main()
