"""Isolated decision-rule tests; NOT Odoo security or integration tests."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('signal_policy', Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_policy.py')
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


class TestSignalPolicy(unittest.TestCase):
    def key(self, **changes):
        values = dict(company_id=1, order_id=2, line_id=3, product_id=4,
                      order_uom_id=5, reference_uom_id=6, quantity=2,
                      reference_quantity=20, signal='yellow', maximum=10,
                      rule_revision=1, line_revision=1)
        return policy.approval_key(**{**values, **changes})

    def test_green(self):
        self.assertIsNone(policy.required_role('green', 10000))

    def test_yellow_boundary(self):
        for quantity in ('9.999', '10', '10.000'):
            self.assertIsNone(policy.required_role('yellow', quantity, 10))
        self.assertEqual(policy.required_role('yellow', '10.000001', 10), 'purchasing_manager')

    def test_red_even_for_fractional_quantity(self):
        self.assertEqual(policy.required_role('red', '0.001'), 'management')

    def test_bad_quantities(self):
        for quantity in (None, True, 0, -1, 'NaN', 'Infinity', '-Infinity', 'abc'):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                policy.required_role('green', quantity)

    def test_bad_yellow_limits(self):
        for maximum in (None, False, 0, -1, 'NaN', 'Infinity'):
            with self.subTest(maximum=maximum), self.assertRaises(ValueError):
                policy.required_role('yellow', 1, maximum)

    def test_unknown_signal_is_not_green(self):
        for signal in (None, False, '', 'blue'):
            with self.assertRaises(ValueError):
                policy.required_role(signal, 1)

    def test_general_approval_not_sufficient(self):
        for required in ('management', 'purchasing_manager'):
            self.assertFalse(policy.may_decide(required, {'purchase_approver', 'purchasing'}))

    def test_role_matrix(self):
        self.assertTrue(policy.may_decide('purchasing_manager', {'purchasing_manager'}))
        self.assertTrue(policy.may_decide('purchasing_manager', {'management'}))
        self.assertTrue(policy.may_decide('management', {'management'}))
        self.assertFalse(policy.may_decide('management', {'purchasing_manager'}))
        self.assertFalse(policy.may_decide(None, {'management'}))

    def test_reason_required(self):
        for reason in (None, False, '', '  \n ', 123):
            with self.assertRaises(ValueError):
                policy.request_reason(reason)
        self.assertEqual(policy.request_reason('  Lieferengpass  '), 'Lieferengpass')

    def test_reference_unit_controls_limit(self):
        self.assertIsNotNone(self.key(quantity=2, reference_quantity=20))
        with self.assertRaises(ValueError):
            self.key(quantity=2, reference_quantity=10)

    def test_matching_decision(self):
        self.assertTrue(policy.matches_approval(self.key(), self.key(quantity='2.00'), 'approved'))

    def test_denial_and_pending_do_not_authorize(self):
        for status in ('denied', 'pending', None, 'cancelled'):
            self.assertFalse(policy.matches_approval(self.key(), self.key(), status))
        self.assertFalse(policy.matches_approval(None, None, 'approved'))

    def test_stale_scope_and_rule(self):
        for change in (dict(company_id=9), dict(order_id=9), dict(line_id=9),
                       dict(product_id=9), dict(order_uom_id=9), dict(reference_uom_id=9),
                       dict(quantity=3), dict(reference_quantity=21), dict(maximum=11),
                       dict(signal='red'), dict(rule_revision=2), dict(line_revision=2)):
            with self.subTest(change=change):
                self.assertFalse(policy.matches_approval(self.key(**change), self.key(), 'approved'))

    def test_missing_identity(self):
        for company in (False, None, 0, -1, '1'):
            with self.assertRaises(ValueError):
                self.key(company_id=company)

    def test_normal_order_not_an_approval_request(self):
        with self.assertRaises(ValueError):
            self.key(signal='green')


if __name__ == '__main__':
    unittest.main(verbosity=2)
