"""Pure v2 scope and storage regressions, without Odoo or a database."""
import importlib
from pathlib import Path
import sys
import types
import unittest

package = types.ModuleType('_sab_signal_v2_tests')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
policy = importlib.import_module(package.__name__ + '.sab_purchase_signal_policy')
storage = importlib.import_module(package.__name__ + '.sab_purchase_signal_storage')


class TestSignalKeyV2(unittest.TestCase):
    def scope(self):
        return dict(company_id=1, order_id=2, line_id=3, product_id=4,
                    order_uom_id=5, reference_uom_id=6, quantity=2,
                    reference_quantity=20, signal='yellow', maximum=10,
                    rule_revision=1, line_revision=1)

    def key(self, **changes):
        values = dict(**self.scope(), order_revision=1,
                      order_uom_chain=((5, 1), (7, 1), (8, 1)),
                      reference_uom_chain=((6, 1), (8, 1)))
        return policy.approval_key_v2(**{**values, **changes})

    def test_v1_is_never_an_approval_for_v2(self):
        legacy = storage.encode_key(policy.approval_key(**self.scope()))
        current = self.key()
        self.assertIn('sab-purchase-signal-v2', storage.encode_key(current))
        self.assertFalse(storage.is_approved(current, legacy, 'approved'))
        with self.assertRaises(ValueError):
            storage.authorize_decision(current, legacy, 'pending', 'approved', {'management'})

    def test_revision_changes_invalidate_even_restored_values(self):
        original = storage.encode_key(self.key())
        for change in (dict(order_revision=3),
                       dict(order_uom_chain=((5, 3), (7, 1), (8, 1))),
                       dict(order_uom_chain=((5, 1), (7, 3), (8, 1))),
                       dict(reference_uom_chain=((6, 3), (8, 1))),
                       dict(order_uom_chain=((5, 1), (7, 1), (8, 3)),
                            reference_uom_chain=((6, 1), (8, 3)))):
            with self.subTest(change=change):
                self.assertFalse(storage.is_approved(self.key(**change), original, 'approved'))

    def test_invalid_or_inconsistent_chains_fail_closed(self):
        for change in (dict(order_revision=True), dict(order_revision=0),
                       dict(order_uom_chain=()), dict(order_uom_chain=[(5, 1), (8, 1)]),
                       dict(order_uom_chain=((9, 1), (8, 1))),
                       dict(order_uom_chain=((5, 1), (5, 2), (8, 1))),
                       dict(order_uom_chain=((5, 0), (8, 1))),
                       dict(order_uom_chain=((5, 1), (9, 1))),
                       dict(order_uom_chain=((5, 1), (8, 2))),
                       dict(order_uom_chain=((5, 1), (7, 1), (8, 1)),
                            reference_uom_chain=((6, 1), (7, 1), (9, 1), (8, 1)))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.key(**change)
        forged = (*self.key()[:13], ((5, 0), (8, 1)), self.key()[14])
        self.assertFalse(storage.is_approved(forged, storage.encode_key(self.key()), 'approved'))

    def test_current_key_is_canonical_and_requires_correct_role(self):
        key = self.key()
        encoded = storage.encode_key(key)
        self.assertEqual(encoded, storage.encode_key(self.key(quantity='2.000')))
        self.assertEqual(storage.prepare_request(key, '  Engpass  ')['approval_key'], encoded)
        self.assertEqual(storage.authorize_decision(key, encoded, 'pending', 'approved',
                                                    {'purchasing_manager'}), 'approved')
        self.assertFalse(storage.is_approved(key, encoded, 'pending'))
        self.assertTrue(storage.is_approved(key, encoded, 'approved'))
        with self.assertRaises(PermissionError):
            storage.authorize_decision(key, encoded, 'pending', 'approved', {'purchasing'})

    def test_same_unit_and_ancestor_as_reference(self):
        same = self.key(reference_uom_id=5,
                        reference_uom_chain=((5, 1), (7, 1), (8, 1)))
        self.assertTrue(storage.is_approved(same, storage.encode_key(same), 'approved'))
        ancestor = self.key(reference_uom_id=7, reference_uom_chain=((7, 1), (8, 1)))
        self.assertTrue(storage.is_approved(ancestor, storage.encode_key(ancestor), 'approved'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
