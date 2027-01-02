"""Isolated persistence/decision tests, not ORM or database verification."""
import importlib
from decimal import localcontext
from pathlib import Path
import sys
import types
import unittest

# Load the actual sibling modules without importing Odoo's model registry.
package = types.ModuleType('_sab_signal_storage_tests')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
policy = importlib.import_module(package.__name__ + '.sab_purchase_signal_policy')
storage = importlib.import_module(package.__name__ + '.sab_purchase_signal_storage')


class TestSignalStorage(unittest.TestCase):
    def key(self, **changes):
        values = dict(company_id=1, order_id=2, line_id=3, product_id=4,
                      order_uom_id=5, reference_uom_id=6, quantity='2.00',
                      reference_quantity='20.00', signal='yellow', maximum='10',
                      rule_revision=1, line_revision=1)
        return policy.approval_key(**{**values, **changes})

    def test_request_has_canonical_key_role_and_trimmed_reason(self):
        request = storage.prepare_request(self.key(), '  Ersatzbedarf  ')
        self.assertEqual(request, {'approval_key': storage.encode_key(self.key()),
            'required_role': 'purchasing_manager', 'reason': 'Ersatzbedarf', 'state': 'pending'})
        self.assertEqual(storage.prepare_request(self.key(signal='red'), 'Notfall')['required_role'], 'management')

    def test_numeric_representation_does_not_change_key(self):
        self.assertEqual(storage.encode_key(self.key()),
                         storage.encode_key(self.key(quantity=2, reference_quantity='2E1', maximum='10.000')))

    def test_low_decimal_precision_never_merges_distinct_quantities(self):
        first = self.key(quantity='2.00000000001')
        second = self.key(quantity='2.00000000002')
        with localcontext() as context:
            context.prec = 3
            self.assertNotEqual(storage.encode_key(first), storage.encode_key(second))
            self.assertEqual(storage.encode_key(first), storage.encode_key(self.key(quantity='2.0000000000100')))

    def test_exponent_is_compact(self):
        encoded = storage.encode_key(self.key(quantity='1E+10000'))
        self.assertLess(len(encoded), 200)
        self.assertIn('1e10000', encoded)

    def test_invalid_key_fails_closed(self):
        invalid = (None, [], (), ('forged',)*12,
                   (*self.key()[:8], 'NaN', *self.key()[9:]),
                   (*self.key()[:11], 100), (*self.key(signal='red')[:11], 10))
        for key in invalid:
            with self.subTest(key=key):
                self.assertFalse(storage.is_approved(key, storage.encode_key(self.key()), 'approved'))
                with self.assertRaises(ValueError):
                    storage.encode_key(key)

    def test_reason_is_mandatory(self):
        for reason in (' ', '', None, 123):
            with self.assertRaises(ValueError):
                storage.prepare_request(self.key(), reason)

    def test_yellow_approval_and_denial_require_correct_role(self):
        key = self.key()
        for role in ('management', 'purchasing_manager'):
            for decision in ('approved', 'denied'):
                self.assertEqual(storage.authorize_decision(key, storage.encode_key(key), 'pending', decision, {role}), decision)
        for roles in ({'purchasing'}, {'purchase_approver'}, 'management', set()):
            with self.assertRaises(PermissionError):
                storage.authorize_decision(key, storage.encode_key(key), 'pending', 'approved', roles)

    def test_red_only_management_may_decide(self):
        key = self.key(signal='red')
        for decision in ('approved', 'denied'):
            with self.assertRaises(PermissionError):
                storage.authorize_decision(key, storage.encode_key(key), 'pending', decision, {'purchasing_manager'})
            self.assertEqual(storage.authorize_decision(key, storage.encode_key(key), 'pending', decision, {'management'}), decision)

    def test_terminal_decision_is_not_reopened(self):
        key = self.key()
        for state in ('approved', 'denied', 'cancelled', None):
            with self.assertRaises(ValueError):
                storage.authorize_decision(key, storage.encode_key(key), state, 'approved', {'management'})
        with self.assertRaises(ValueError):
            storage.authorize_decision(key, storage.encode_key(key), 'pending', 'pending', {'management'})

    def test_stale_or_reassigned_request_cannot_be_decided_or_used(self):
        old = storage.encode_key(self.key())
        for change in (dict(company_id=7), dict(order_id=8), dict(line_id=9),
                       dict(product_id=10), dict(order_uom_id=11), dict(reference_uom_id=12),
                       dict(quantity=3), dict(reference_quantity=21), dict(maximum=11),
                       dict(signal='red'), dict(line_revision=2), dict(rule_revision=2)):
            current = self.key(**change)
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    storage.authorize_decision(current, old, 'pending', 'approved', {'management'})
                self.assertFalse(storage.is_approved(current, old, 'approved'))

    def test_only_exact_supported_format_and_approved_state_are_accepted(self):
        key = self.key()
        encoded = storage.encode_key(key)
        self.assertTrue(storage.is_approved(key, encoded, 'approved'))
        for stored in (None, encoded.encode(), encoded + ' ', encoded.replace('-v1', '-v2'), '[]'):
            self.assertFalse(storage.is_approved(key, stored, 'approved'))
        for state in ('pending', 'denied', 'cancelled', None):
            self.assertFalse(storage.is_approved(key, encoded, state))


if __name__ == '__main__':
    unittest.main(verbosity=2)
