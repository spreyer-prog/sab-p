"""Isolated checks for the actual new matrix column helpers."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'models'))
from sab_material_matrix_columns import matrix_signal_cell, reference_unit_cost


class MatrixColumnTests(unittest.TestCase):
    def test_current_rules(self):
        for rule, expected in [
            (('green', None, ''), ('Grün', 'text-success')),
            (('red', None, ''), ('Rot', 'text-danger')),
            (('yellow', 5.25, 'Stück'), ('Gelb – Bestellgrenze 5.25 Stück', 'text-warning')),
        ]:
            with self.subTest(rule=rule):
                self.assertEqual(matrix_signal_cell([1, 2], {1: {'signal_rule': rule}, 2: {'signal_rule': rule}}), expected)

    def test_unknown_or_conflicting_rules(self):
        green = {'signal_rule': ('green', None, '')}
        red = {'signal_rule': ('red', None, '')}
        self.assertEqual(matrix_signal_cell([1, 2], {1: green}), ('Nicht erfasst', ''))
        self.assertEqual(matrix_signal_cell([1, 2], {1: green, 2: red}), ('Nicht erfasst', ''))
        self.assertEqual(matrix_signal_cell([], {1: green}), ('–', ''))
        self.assertEqual(matrix_signal_cell([1], {1: {'signal_rule': ('invalid', None, '')}}), ('Nicht erfasst', ''))

    def test_yellow_invalid_limit_is_not_green(self):
        for limit, unit in [(0, 'Stück'), (-1, 'Stück'), (float('nan'), 'Stück'), (float('inf'), 'Stück'), (None, 'Stück'), (5, '')]:
            with self.subTest(limit=limit, unit=unit):
                result = matrix_signal_cell([1], {1: {'signal_rule': ('yellow', limit, unit)}})
                self.assertEqual(result, ('Gelb – Bestellgrenze nicht erfasst', 'text-warning'))

    def test_weighted_unit_cost_and_unknowns(self):
        self.assertEqual(reference_unit_cost(Decimal(3), Decimal(10), 'EUR'), '3.3333 EUR')
        self.assertEqual(reference_unit_cost(Decimal(0), Decimal(0), 'EUR'), '–')
        self.assertEqual(reference_unit_cost(None, None, 'EUR'), 'Nicht erfasst')
        self.assertEqual(reference_unit_cost(Decimal(3), None, 'EUR'), 'Nicht erfasst')


if __name__ == '__main__':
    unittest.main()
