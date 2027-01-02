"""Isolated checks for append-only reassessment evidence (not Odoo ORM)."""
from pathlib import Path
from runpy import run_path
import json
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_decision_history.py'
policy = run_path(str(path))
effective = policy['effective_no_bill_snapshot']
append = policy['append_no_bill_reassessment']
describe = policy['describe_no_bill_reassessments']


class TestDecisionHistory(unittest.TestCase):
    def setUp(self):
        self.initial = [[7, 2, 'pcs', 13.0]]
        self.second = [[7, 3, 'pcs', 13.0]]
        self.third = [[7, 4, 'pcs', 13.0]]

    def add(self, history=False, snapshot=None):
        return append(self.initial, history, self.second if snapshot is None else snapshot,
                      'SYN interne Mehrkosten', 9, 'SYN Manager', '2026-12-19 18:47:00')

    def test_existing_decision_without_history(self):
        for empty in (None, False, []):
            self.assertEqual(effective(self.initial, empty), self.initial)

    def test_append_preserves_initial_and_prior_history(self):
        first = self.add()
        original_first = json.loads(json.dumps(first))
        result = self.add(first, self.third)
        self.assertEqual(first, original_first)
        self.assertEqual(result[0], original_first[0])
        self.assertEqual(self.initial, [[7, 2, 'pcs', 13.0]])
        self.assertEqual(effective(self.initial, result), self.third)

    def test_json_roundtrip_and_detached_snapshot(self):
        result = self.add()
        self.second[0][1] = 100
        self.assertEqual(effective(self.initial, json.loads(json.dumps(result))), [[7, 3, 'pcs', 13.0]])

    def test_repeated_same_scope_rejected(self):
        history = self.add()
        with self.assertRaises(ValueError):
            self.add(history)

    def test_return_to_original_is_new_explicit_decision(self):
        history = self.add()
        self.assertNotEqual(effective(self.initial, history), self.initial)
        history = self.add(history, self.initial)
        self.assertEqual(len(history), 2)
        self.assertEqual(effective(self.initial, history), self.initial)

    def test_no_missing_or_malformed_initial_evidence(self):
        for invalid in (False, [], {}, [[]], [['fake']]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                effective(invalid, self.add())

    def test_no_invalid_history(self):
        valid = self.add()[0]
        for invalid in ({}, 'x', [None], [dict(valid, actor_id=True)], [dict(valid, reason=' ')],
                        [dict(valid, actor_name='')], [dict(valid, decided_at='')],
                        [dict(valid, snapshot=[])], [dict(valid, unexpected=1)]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                effective(self.initial, invalid)

    def test_append_rejects_empty_reason_and_invalid_actor(self):
        for reason, actor in (('', 9), ('SYN', 0), ('SYN', True)):
            with self.subTest(reason=reason, actor=actor), self.assertRaises(ValueError):
                append(self.initial, [], self.second, reason, actor, 'SYN Manager', '2026-12-19 18:47:00')

    def test_audit_summary_contains_actor_time_reason_and_source(self):
        result = describe(self.add())
        for expected in ('2026-12-19 18:47:00', 'SYN Manager (ID 9)', 'SYN interne Mehrkosten', 'Materialpositionen: 7'):
            self.assertIn(expected, result)
        self.assertEqual(describe(False), '')


if __name__ == '__main__':
    unittest.main()
