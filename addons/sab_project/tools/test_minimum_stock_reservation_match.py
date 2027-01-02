"""Independent exact-key reservation regressions; no Odoo runtime."""
import importlib.util
from pathlib import Path
from fractions import Fraction
import unittest

spec = importlib.util.spec_from_file_location('sab_reservation_match', Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_reservation_match.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestReservationMatch(unittest.TestCase):
    def setUp(self):
        self.key = m.StockKey(1, None, None)
        self.other = m.StockKey(1, 2, 3)

    def test_exact_native_attribution(self):
        result = m.match_native_reservations(
            [m.QuantReservation(1, self.key, '2.5'), m.QuantReservation(2, self.key, '1.5')],
            [m.MoveReservation(1, self.key, 7, '1.25'), m.MoveReservation(2, self.key, 7, '0.75'),
             m.MoveReservation(3, self.key, None, 2)])
        self.assertEqual(result, m.ReservationMatch(((7, Fraction(2)),), Fraction(2), ()))

    def test_same_total_different_lot_or_package_not_match(self):
        result = m.match_native_reservations([m.QuantReservation(1, self.key, 4)],
            [m.MoveReservation(2, self.other, 7, 4)])
        self.assertEqual(result.matched_requirements, ())
        self.assertEqual(len(result.differences), 2)

    def test_partial_match_is_not_attribution(self):
        result = m.match_native_reservations(
            [m.QuantReservation(1, self.key, 3), m.QuantReservation(2, self.other, 2)],
            [m.MoveReservation(1, self.key, 7, 3), m.MoveReservation(2, self.other, 8, 1)])
        self.assertEqual(result.matched_requirements, ())
        self.assertEqual(result.differences, ((self.other, Fraction(2), Fraction(1)),))

    def test_empty_and_zero(self):
        self.assertEqual(m.match_native_reservations([], []), m.ReservationMatch((), Fraction(0), ()))
        self.assertEqual(m.match_native_reservations([m.QuantReservation(1, self.key, 0)], []).differences, ())

    def test_duplicate_id_rejected_in_each_source(self):
        q = m.QuantReservation(1, self.key, 2)
        line = m.MoveReservation(1, self.key, 7, 2)
        for quants, lines in (([q, q], []), ([], [line, line])):
            with self.assertRaises(ValueError):
                m.match_native_reservations(quants, lines)

    def test_invalid_quantity_or_identity(self):
        for value in (True, -1, 'NaN', 'Infinity', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                m.match_native_reservations([m.QuantReservation(1, self.key, value)], [])
        for value in (True, 0, -1):
            with self.subTest(identity=value), self.assertRaises(ValueError):
                m.match_native_reservations([], [m.MoveReservation(1, self.key, value, 2)])

    def test_distinct_requirements_not_netted(self):
        result = m.match_native_reservations([m.QuantReservation(1, self.key, '0.3')],
            [m.MoveReservation(1, self.key, 8, '0.1'), m.MoveReservation(2, self.key, 7, '0.2')])
        self.assertEqual(result.matched_requirements, ((7, Fraction(1, 5)), (8, Fraction(1, 10))))


    def test_exact_fraction_quantities(self):
        result = m.match_native_reservations(
            [m.QuantReservation(1, self.key, Fraction(1, 3))],
            [m.MoveReservation(1, self.key, 7, Fraction(1, 3))])
        self.assertEqual(result.matched_requirements, ((7, Fraction(1, 3)),))
        self.assertFalse(result.differences)
        with self.assertRaises(ValueError):
            m.match_native_reservations([m.QuantReservation(1, self.key, Fraction(-1, 3))], [])

    def test_zero_line_is_not_reservation_ownership(self):
        result = m.match_native_reservations([], [m.MoveReservation(1, self.key, 7, 0)])
        self.assertEqual(result, m.ReservationMatch((), Fraction(0), ()))
        with self.assertRaises(ValueError):
            m.match_native_reservations([], [m.MoveReservation(1, self.key, 0, 0)])


if __name__ == '__main__':
    unittest.main()
