import importlib
import json
from pathlib import Path
import sys
from types import ModuleType
import unittest

package = ModuleType('_sab_group_storage_tests')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
storage = importlib.import_module(package.__name__ + '.sab_purchase_signal_group_storage')

IDENTITY = (1, 2, 3)


def keys(role='purchasing_manager', revision=1):
    signal = 'yellow' if role == 'purchasing_manager' else 'red'
    payload = ['sab-purchase-signal-group-v1', IDENTITY, [1, revision], [1, [[4, 1]]],
               4, signal, role, [3, 1] if signal == 'yellow' else None, [4, 1],
               [[5, 1, 4, [2, 1], [2, 1], [[4, 1]]], [6, 1, 4, [2, 1], [2, 1], [[4, 1]]]]]
    return {IDENTITY: (role, json.dumps(payload, separators=(',', ':')))}


class TestGroupStorage(unittest.TestCase):
    def test_pending_and_approval(self):
        current = keys()
        record = storage.prepare_group_request(current, IDENTITY, '  Bedarf  ')
        self.assertEqual(record['reason'], 'Bedarf')
        self.assertFalse(storage.is_group_approved(current, IDENTITY, record))
        record['state'] = storage.authorize_group_decision(current, IDENTITY, record, 'approved', {'purchasing_manager'})
        self.assertTrue(storage.is_group_approved(current, IDENTITY, record))
        with self.assertRaises(ValueError):
            storage.authorize_group_decision(current, IDENTITY, record, 'denied', {'management'})

    def test_red_and_denial(self):
        current = keys('management')
        record = storage.prepare_group_request(current, IDENTITY, 'Bedarf')
        with self.assertRaises(PermissionError):
            storage.authorize_group_decision(current, IDENTITY, record, 'approved', {'purchasing_manager'})
        record['state'] = storage.authorize_group_decision(current, IDENTITY, record, 'denied', {'management'})
        self.assertFalse(storage.is_group_approved(current, IDENTITY, record))

    def test_stale_after_revision_or_no_longer_gated(self):
        current = keys()
        record = storage.prepare_group_request(current, IDENTITY, 'Bedarf')
        with self.assertRaises(ValueError):
            storage.authorize_group_decision(keys(revision=2), IDENTITY, record, 'approved', {'management'})
        record['state'] = 'approved'
        self.assertFalse(storage.is_group_approved(keys(revision=3), IDENTITY, record))
        self.assertFalse(storage.is_group_approved({}, IDENTITY, record))

    def test_corrupt_storage_and_legacy_key(self):
        current = keys()
        record = storage.prepare_group_request(current, IDENTITY, 'Bedarf')
        record['state'] = 'approved'
        for field in ('key_digest', 'approval_key', 'required_role'):
            self.assertFalse(storage.is_group_approved(current, IDENTITY, dict(record, **{field: 'invalid'})))
        with self.assertRaises(ValueError):
            storage.prepare_group_request({IDENTITY: ('management', '["sab-purchase-signal-v2"]')}, IDENTITY, 'Bedarf')

    def test_identity_role_and_reason(self):
        current = keys()
        with self.assertRaises(ValueError):
            storage.prepare_group_request(current, IDENTITY, ' ')
        for identity in ((1, 2, 4), (True, 2, 3)):
            with self.assertRaises(ValueError):
                storage.prepare_group_request({identity: current[IDENTITY]}, identity, 'Bedarf')
        with self.assertRaises(ValueError):
            storage.prepare_group_request({IDENTITY: ('management', current[IDENTITY][1])}, IDENTITY, 'Bedarf')


if __name__ == '__main__':
    unittest.main(verbosity=2)
