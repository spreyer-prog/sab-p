"""Two real PostgreSQL connections, only in the disposable Community CI DB.

Run after module installation, before the CI database container is destroyed.
This exercises the actual installed fence table, not the business write paths.
"""
import importlib.util
import os
from pathlib import Path
import unittest
from contextlib import contextmanager

source = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_transaction_gate.py'
spec = importlib.util.spec_from_file_location('minimum_stock_transaction_gate', source)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

COMPANY = 2000000000
PRODUCT = 2000000000


@contextmanager
def connection():
    if os.environ.get('SAB_GATE_DISPOSABLE_CI') != 'yes':
        raise RuntimeError('Only the disposable Community CI database is permitted')
    import psycopg2
    db = psycopg2.connect(host='db', dbname='sab_ci', user='odoo',
                          password='sab_test_only', connect_timeout=5,
                          options='-c statement_timeout=5000 -c lock_timeout=1500')
    try:
        db.set_session(isolation_level='REPEATABLE READ', autocommit=False)
        with db.cursor() as cr:
            cr.execute('SELECT current_database(), current_setting(\'transaction_isolation\')')
            if cr.fetchone() != ('sab_ci', 'repeatable read'):
                raise RuntimeError('Unexpected database or isolation level')
        db.rollback()
        yield db
    finally:
        db.close()


def scope(offset, warehouse=1, company=COMPANY):
    return (company, warehouse, PRODUCT + offset, 1)


def acquire(db, *scopes):
    with db.cursor() as cr:
        return gate.acquire_transaction_gates(cr, scopes)


def state(db, target):
    with db.cursor() as cr:
        cr.execute('SELECT flip FROM sab_minimum_stock_transaction_gate '
                   'WHERE company_snapshot_id=%s AND product_snapshot_id=%s',
                   (target[0], target[2]))
        row = cr.fetchone()
        return None if row is None else row[0]


class TestPostgresGate(unittest.TestCase):
    def assert_sqlstate(self, expected, callback):
        import psycopg2
        with self.assertRaises(psycopg2.Error) as raised:
            callback()
        self.assertEqual(raised.exception.pgcode, expected)

    def test_concurrent_first_insert_requires_fresh_transaction(self):
        target = scope(1)
        with connection() as first, connection() as stale:
            self.assertIsNone(state(stale, target))
            acquire(first, target)
            first.commit()
            self.assert_sqlstate('40001', lambda: acquire(stale, target))
            stale.rollback()
            self.assertTrue(state(stale, target))
            acquire(stale, target)
            self.assertFalse(state(stale, target))
            stale.commit()
            self.assertFalse(state(first, target))

    def test_existing_row_change_rejects_stale_snapshot(self):
        target = scope(2)
        with connection() as first, connection() as stale:
            self.assertIsNone(state(first, target))
            acquire(first, target)
            first.commit()
            self.assertTrue(state(stale, target))
            acquire(first, target)
            first.commit()
            self.assert_sqlstate('40001', lambda: acquire(stale, target))
            stale.rollback()
            self.assertFalse(state(stale, target))
            acquire(stale, target)
            stale.commit()
            self.assertTrue(state(first, target))

    def test_held_gate_blocks_other_warehouse_and_rollback_releases(self):
        target = scope(3)
        other_warehouse = scope(3, warehouse=9)
        with connection() as first, connection() as second:
            self.assertIsNone(state(first, target))
            acquire(first, target)
            self.assert_sqlstate('55P03', lambda: acquire(second, other_warehouse))
            second.rollback()
            first.rollback()
            self.assertIsNone(state(second, target))
            acquire(second, other_warehouse)
            second.commit()
            self.assertTrue(state(first, target))

    def test_distinct_company_or_product_does_not_share_gate(self):
        target = scope(4)
        other_product = scope(5)
        other_company = scope(4, company=COMPANY + 1)
        with connection() as first, connection() as second:
            self.assertIsNone(state(first, target))
            self.assertIsNone(state(second, other_product))
            self.assertIsNone(state(second, other_company))
            acquire(first, target)
            self.assertEqual(acquire(second, other_product, other_company),
                             ((COMPANY, PRODUCT + 5), (COMPANY + 1, PRODUCT + 4)))
            second.commit()
            first.rollback()
            self.assertIsNone(state(first, target))
            self.assertTrue(state(first, other_product))
            self.assertTrue(state(first, other_company))

    def test_batch_rollback_does_not_leave_partial_gate(self):
        targets = (scope(6), scope(7))
        with connection() as first, connection() as second:
            for target in targets:
                self.assertIsNone(state(first, target))
            acquire(first, *reversed(targets))
            first.rollback()
            for target in targets:
                self.assertIsNone(state(second, target))
            acquire(second, *targets)
            second.commit()
            for target in targets:
                self.assertTrue(state(first, target))


if __name__ == '__main__':
    unittest.main(verbosity=2)
