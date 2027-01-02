"""Isolated selected-line gate contract; no ORM or PostgreSQL runtime."""
import ast
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import unittest


class ValidationError(Exception):
    pass


# Mock only key serialization/validation and ORM interfaces; the actual V2
# encoding has its own policy/storage tests. Execute the real guard body.
def encode_key(key):
    return json.dumps(key, separators=(',', ':'))


def is_approved(key, text, state):
    return state == 'approved' and text == encode_key(key)


path = Path(__file__).resolve().parents[1] / 'models/sab_purchase_signal_locking.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
           and n.name == 'PurchaseOrderLineSignalLocking')
method = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
              and n.name == '_sab_assert_signal_approvals')
ns = dict(sha256=sha256, ValidationError=ValidationError, encode_key=encode_key, is_approved=is_approved)
exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), ns)


def key(line=3, signal='yellow', revision=1):
    return (1, 2, line, 4, 5, 5, 1, revision, 2, 2, signal,
            1 if signal == 'yellow' else None, 1, ((5, 1),), ((5, 1),))


def decision(scope, **changes):
    data = dict(key_digest=sha256(encode_key(scope).encode()).hexdigest(),
                approval_key=encode_key(scope), state='approved', company_snapshot_id=scope[0],
                order_snapshot_id=scope[1], line_snapshot_id=scope[2], product_snapshot_id=scope[3],
                required_role='management' if scope[10] == 'red' else 'purchasing_manager',
                decided_by_uid=9, decided_at='2026-12-08')
    return SimpleNamespace(**{**data, **changes})


class Store:
    def __init__(self, records):
        self.records = records
        self.calls = []

    def with_context(self, context):
        self.calls.append(('context', context))
        return self

    def sudo(self):
        self.calls.append(('sudo',))
        return self

    def search(self, domain):
        self.calls.append(('search', domain))
        # Return even mismatched records to exercise defensive checks.
        return self.records


class Lines:
    _sab_assert_signal_approvals = ns['_sab_assert_signal_approvals']

    def __init__(self, scopes, records=(), ids=None):
        self.ids = list(scopes) if ids is None else ids
        self.scopes = scopes
        self.store = Store(records)
        self.env = {'sab.purchase.signal.request': self.store}
        self.locked = False

    def _sab_locked_signal_scopes(self):
        self.locked = True
        return self.scopes


class TestSignalBatchGuard(unittest.TestCase):
    def test_green_and_display_lines_need_no_audit_lookup(self):
        lines = Lines({3: None, 4: None})
        self.assertTrue(lines._sab_assert_signal_approvals())
        self.assertTrue(lines.locked)
        self.assertEqual(lines.store.calls, [])

    def test_exact_approved_batch_with_mixed_roles(self):
        first, second = key(), key(4, 'red')
        lines = Lines({3: first, 4: second, 5: None}, [decision(first), decision(second)])
        self.assertTrue(lines._sab_assert_signal_approvals())
        self.assertEqual(lines.store.calls[:2], [('context', {}), ('sudo',)])
        self.assertEqual(lines.store.calls[2][1], [('key_digest', 'in', sorted([
            decision(first).key_digest, decision(second).key_digest])), ('state', '=', 'approved')])

    def test_pending_denied_stale_or_missing_decision_fails(self):
        current = key()
        for records in ([], [decision(current, state='pending')], [decision(current, state='denied')],
                        [decision(key(revision=2))]):
            with self.subTest(records=records), self.assertRaisesRegex(ValidationError, '3'):
                Lines({3: current}, records)._sab_assert_signal_approvals()

    def test_digest_alone_never_authorizes(self):
        current = key(signal='red')
        for changes in ({'approval_key': '[]'}, {'company_snapshot_id': 9}, {'order_snapshot_id': 9},
                        {'line_snapshot_id': 9}, {'product_snapshot_id': 9},
                        {'required_role': 'purchasing_manager'}, {'decided_by_uid': 0}, {'decided_at': False}):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                Lines({3: current}, [decision(current, **changes)])._sab_assert_signal_approvals()

    def test_every_selected_line_must_be_accounted_for(self):
        for lines in (Lines({3: None}, ids=[3, 4]), Lines({3: key(4)}), Lines({3: key()[:12]}),
                      Lines({3: key(), 4: key(4)}, [decision(key())])):
            with self.subTest(lines=lines), self.assertRaises(ValidationError):
                lines._sab_assert_signal_approvals()


if __name__ == '__main__':
    unittest.main(verbosity=2)
