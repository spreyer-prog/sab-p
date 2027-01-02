"""Regression tests for the shared physical procurement progress policy."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_procurement_progress.py'
spec = importlib.util.spec_from_file_location('sab_procurement_progress', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
progress = module.procurement_progress_percent


class TestProcurementProgress(unittest.TestCase):
    def test_missing_zero_price_article(self):
        self.assertEqual(progress(150, 150, [1.0, 0.0], False), 50.0)

    def test_only_zero_price_article_available(self):
        self.assertEqual(progress(150, 0, [0.0, 1.0], False), 50.0)

    def test_all_prices_known_keep_existing_weighting(self):
        self.assertAlmostEqual(progress(250, 150, [1.0, 0.0], True), 60.0)

    def test_all_zero_prices(self):
        self.assertAlmostEqual(progress(0, 0, [0.5, 1.0], False), 75.0)

    def test_very_small_missing_paid_position_does_not_round_to_complete(self):
        self.assertEqual(progress(1000001, 1000000, [1.0, 0.0], True), 99.99)

    def test_complete_even_with_zero_prices(self):
        self.assertEqual(progress(150, 150, [1.0, 1.0], False), 100.0)

    def test_complete_with_positive_prices(self):
        self.assertEqual(progress(250, 249.9999999999, [1.0, 1.0], True), 100.0)

    def test_no_positive_requirements(self):
        self.assertEqual(progress(0, 0, [], True), 0.0)

    def test_partial_positions_and_mixed_units_use_ratios(self):
        self.assertAlmostEqual(progress(50, 25, [0.5, 0.25, 1.0], False), 100 * 1.75 / 3)


if __name__ == '__main__':
    unittest.main()
