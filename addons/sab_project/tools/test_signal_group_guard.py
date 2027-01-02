import importlib
import json
from pathlib import Path
import sys
from types import ModuleType
import unittest

package = ModuleType('_sab_group_guard_tests')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
storage = importlib.import_module(package.__name__ + '.sab_purchase_signal_group_storage')

A, B = (1, 2, 3), (1, 4, 3)


def keys(*identities, revision=1):
    return {identity: ('management', json.dumps([
        'sab-purchase-signal-group-v1', identity, [1, revision], [1, [[4, 1]]],
        4, 'red', 'management', None, [2, 1], [[5, 1, 4, [2, 1], [2, 1], [[4, 1]]]],
    ], separators=(',', ':'))) for identity in identities}


def approved(current, identity):
    record = storage.prepare_group_request(current, identity, 'Bedarf')
    record.update(state='approved', company_snapshot_id=identity[0],
                  order_snapshot_id=identity[1], product_snapshot_id=identity[2])
    return record


class TestGroupGuard(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(storage.group_approval_digests({}), ())
        self.assertEqual(storage.missing_group_approvals({}, {}), ())

    def test_all_groups_required(self):
        current = keys(A, B)
        first, second = approved(current, A), approved(current, B)
        records = {first['key_digest']: first}
        self.assertEqual(storage.missing_group_approvals(current, records), (B,))
        records[second['key_digest']] = second
        self.assertEqual(storage.missing_group_approvals(current, records), ())
        self.assertEqual(storage.group_approval_digests(current), tuple(sorted(records)))

    def test_pending_denied_stale(self):
        current = keys(A)
        record = approved(current, A)
        for state in ('pending', 'denied'):
            self.assertEqual(storage.missing_group_approvals(current, {
                record['key_digest']: dict(record, state=state)}), (A,))
        self.assertEqual(storage.missing_group_approvals(keys(A, revision=2), {
            record['key_digest']: record}), (A,))

    def test_corrupt_snapshot_or_key(self):
        current = keys(A)
        record = approved(current, A)
        for field in ('company_snapshot_id', 'order_snapshot_id', 'product_snapshot_id',
                      'approval_key', 'key_digest', 'required_role'):
            self.assertEqual(storage.missing_group_approvals(current, {
                record['key_digest']: dict(record, **{field: 'invalid'})}), (A,))
        self.assertEqual(storage.missing_group_approvals(current, {
            record['key_digest']: dict(record, company_snapshot_id=True)}), (A,))

    def test_malformed_current_key_fails_closed(self):
        bad = {A: keys(B)[B]}
        with self.assertRaises(ValueError):
            storage.group_approval_digests(bad)
        with self.assertRaises(ValueError):
            storage.missing_group_approvals(bad, {})


if __name__ == '__main__':
    unittest.main(verbosity=2)
