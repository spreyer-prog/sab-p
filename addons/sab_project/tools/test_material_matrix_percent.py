"""Regression: percent delta uses only known nonzero cost references."""
from decimal import Decimal
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType('matrix_percent_test_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from matrix_percent_test_package.sab_material_matrix_columns import percent_delta_text, render_percent_delta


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

    def test_rendered_sign_and_unknown_are_distinct(self):
        for now, base, expected in [(860, 800, 'text-danger'), (860, 920, 'text-success'),
                                    (0, 800, 'text-success')]:
            with self.subTest(now=now, base=base):
                self.assertIn(expected, render_percent_delta(Decimal(now), Decimal(base)))
        for now, base, expected in [
            (None, Decimal(10), 'Nicht erfasst'), (Decimal(10), None, 'Nicht erfasst'),
            (Decimal(10), Decimal(0), '–'), (Decimal(10), Decimal(10), '+0.00 %'),
            (Decimal('9.9999'), Decimal(10), '+0.00 %'),
        ]:
            with self.subTest(now=now, base=base):
                self.assertEqual(render_percent_delta(now, base), expected)


if __name__ == '__main__':
    unittest.main()
