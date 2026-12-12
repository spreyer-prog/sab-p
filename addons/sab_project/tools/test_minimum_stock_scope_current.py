"""Isolated freshness checks; no ORM or concurrency assertions."""
import importlib.util
from pathlib import Path
import unittest

source = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_scope_current.py'
spec = importlib.util.spec_from_file_location('scope_current', source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
check_current_snapshot = module.check_current_snapshot


class TestScopeCurrent(unittest.TestCase):
    def setUp(self):
        self.snapshot = dict(company_snapshot_id=1, warehouse_snapshot_id=2,
                             product_snapshot_id=3, uom_snapshot_id=4,
                             requirement_snapshot_id=5, incoming_type_snapshot_id=6,
                             location_snapshot_id=7, required_snapshot='49/8')

    def test_initial_and_revised(self):
        for revision in (0, 1, 23):
            self.assertIsNone(check_current_snapshot(self.snapshot, self.snapshot.copy(),
                                                     revision, revision))

    def test_stale_revision_even_after_return(self):
        for expected in (0, 1, 3, True, '2', None, -1):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                check_current_snapshot(self.snapshot, self.snapshot, 2, expected)

    def test_invalid_current_revision(self):
        for revision in (True, '1', None, -1):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                check_current_snapshot(self.snapshot, self.snapshot, revision, revision)

    def test_every_scope_field_checked(self):
        for key in self.snapshot:
            live = dict(self.snapshot, **{key: 'changed'})
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_current_snapshot(self.snapshot, live, 2, 2)

    def test_missing_fields_fail_closed(self):
        for key in self.snapshot:
            incomplete = self.snapshot.copy()
            del incomplete[key]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_current_snapshot(incomplete, self.snapshot, 0, 0)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_current_snapshot(self.snapshot, incomplete, 0, 0)

    def test_audit_metadata_not_business_scope(self):
        live = dict(self.snapshot, captured_by_uid=9)
        saved = dict(self.snapshot, captured_by_uid=8)
        self.assertIsNone(check_current_snapshot(saved, live, 0, 0))


if __name__ == '__main__':
    unittest.main(verbosity=2)
