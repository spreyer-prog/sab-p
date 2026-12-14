"""Regression: percent delta uses only known nonzero cost references."""
from decimal import Decimal
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType('matrix_percent_test_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from matrix_percent_test_package.sab_material_matrix_columns import percent_delta_text


class MatrixPercentTests(unittest.TestCase):
    def test_two_independent_reference_bases(self):
        self.assertEqual(percent_delta_text(Decimal(860), Decimal(800)), '+7.50 %')
        self.assertEqual(percent_delta_text(Decimal(860), Decimal(920)), '-6.52 %')

    def test_unknown_reference_and_new_article(self):
        self.assertEqual(percent_delta_text(None, Decimal(800)), 'Nicht erfasst')
        self.assertEqual(percent_delta_text(Decimal(860), None), 'Nicht erfasst')
        self.assertEqual(percent_delta_text(Decimal(860), Decimal(0)), '–')
        self.assertEqual(percent_delta_text(Decimal(0), Decimal(0)), '–')

    def test_removed_unchanged_and_rounding(self):
        self.assertEqual(percent_delta_text(Decimal(0), Decimal(800)), '-100.00 %')
        self.assertEqual(percent_delta_text(Decimal(800), Decimal(800)), '+0.00 %')
        self.assertEqual(percent_delta_text(Decimal('799.9999'), Decimal(800)), '+0.00 %')


if __name__ == '__main__':
    unittest.main()
