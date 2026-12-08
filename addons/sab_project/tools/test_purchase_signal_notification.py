"""Isolated routing tests; Odoo role lookup and mail queue need runtime tests."""
import importlib.util
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_notification.py'
SPEC = importlib.util.spec_from_file_location('signal_notification', SOURCE)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestSignalNotification(unittest.TestCase):
    def test_yellow_routes_both_deciders(self):
        self.assertEqual(MODULE.notification_plan('purchasing_manager', [
            (1, True, False, True), (2, False, True, True), (3, False, False, True),
        ]), {1: 'decision', 2: 'decision'})

    def test_red_informs_manager_and_requests_director(self):
        self.assertEqual(MODULE.notification_plan('management', [
            (1, True, False, True), (2, False, True, True),
        ]), {1: 'information', 2: 'decision'})

    def test_duplicate_partner_gets_only_decision(self):
        for candidates in ([(1, True, False, True), (1, False, True, True)],
                           [(1, False, True, True), (1, True, False, True)]):
            self.assertEqual(MODULE.notification_plan('management', candidates), {1: 'decision'})

    def test_missing_email_never_routes_and_unknown_role_fails(self):
        self.assertEqual(MODULE.notification_plan('management', [(1, False, True, False)]), {})
        with self.assertRaises(ValueError):
            MODULE.notification_plan('unknown', [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
