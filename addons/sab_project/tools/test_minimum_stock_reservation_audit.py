"""Isolated reservation ledger evidence tests; no Odoo runtime."""
import importlib.util
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

spec = importlib.util.spec_from_file_location('reservation_audit', Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_reservation_audit.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
R = m.ReservationRow


class Record(NS):
    def ensure_one(self):
        return self

    def check_access(self, operation):
        if operation != 'read' or getattr(self, 'denied', False):
            raise PermissionError(operation)


class TestReservationAudit(unittest.TestCase):
    def test_exact_balance_and_closed_history_retained(self):
        result = m.summarize_reservations([R(1, 2, 'm', 'reserve', '0.3'), R(2, 2, 'm', 'release', '0.1'), R(3, 3, 'pcs', 'reserve', 4), R(4, 3, 'pcs', 'release', 4)])
        self.assertEqual(result, m.ReservationAudit(4, (((2, 'm'), Fraction(1, 5)), ((3, 'pcs'), Fraction(0))), ()))

    def test_cross_owner_and_unit_never_net(self):
        result = m.summarize_reservations([R(1, 2, 'm', 'reserve', 5), R(2, 3, 'm', 'release', 5), R(3, 2, 'kg', 'release', 5)])
        self.assertEqual(dict(result.balances), {(2, 'm'): 5, (3, 'm'): -5, (2, 'kg'): -5})

    def test_anonymous_rows_do_not_cancel(self):
        self.assertEqual(m.summarize_reservations([R(4, None, 'pcs', 'reserve', 2), R(1, None, 'pcs', 'release', 2)]), m.ReservationAudit(2, (), (1, 4)))

    def test_duplicate_identity_rejected(self):
        with self.assertRaises(ValueError):
            m.summarize_reservations([R(1, 2, 'pcs', 'reserve', 1), R(1, 2, 'pcs', 'release', 1)])

    def test_invalid_rows_rejected(self):
        for row in [R(0, 2, 'pcs', 'reserve', 1), R(1, False, 'pcs', 'reserve', 1), R(1, 2, '', 'reserve', 1), R(1, 2, 'pcs', 'receipt', 1)] + [R(1, 2, 'pcs', 'reserve', q) for q in (0, -1, True, 'NaN', 'Infinity', 'x')]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                m.summarize_reservations([row])

    def test_empty_is_visible_evidence_only(self):
        self.assertEqual(m.summarize_reservations([]), m.ReservationAudit(0, (), ()))

    def setUp(self):
        self.product = Record(id=20)
        self.legacy = Record(id=30, odoo_product_id=self.product)
        self.requirement = Record(id=40, odoo_product_id=Record(id=99))
        self.movement = Record(id=50, odoo_product_id=False, product_id=self.legacy, purchase_requirement_id=self.requirement, movement_type='reserve', unit='pcs', quantity=6)
        self.domain = None
        def search(domain, order):
            self.domain = domain
            self.assertEqual(order, 'id')
            return [self.movement]
        self.product.env = {'sab.stock.movement': NS(search=search)}

    def test_adapter_includes_legacy_only_and_historical_product(self):
        result = m.read_legacy_reservation_audit(self.product)
        self.assertEqual(dict(result.balances), {(40, 'pcs'): 6})
        self.assertIn(('product_id.odoo_product_id', '=', 20), self.domain)
        self.assertIn(('odoo_product_id', '=', 20), self.domain)

    def test_adapter_rejects_conflicting_links(self):
        self.movement.odoo_product_id = Record(id=21)
        with self.assertRaises(ValueError):
            m.read_legacy_reservation_audit(self.product)

    def test_adapter_checks_access(self):
        self.movement.odoo_product_id = self.product
        for record in (self.product, self.legacy, self.requirement, self.movement):
            record.denied = True
            with self.subTest(record=record.id), self.assertRaises(PermissionError):
                m.read_legacy_reservation_audit(self.product)
            record.denied = False

    def test_adapter_native_only(self):
        self.movement.product_id = False
        self.movement.odoo_product_id = self.product
        self.assertEqual(dict(m.read_legacy_reservation_audit(self.product).balances), {(40, 'pcs'): 6})


if __name__ == '__main__':
    unittest.main(verbosity=2)
