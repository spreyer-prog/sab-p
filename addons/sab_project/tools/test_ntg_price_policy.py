import sys
import unittest
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "models"))
from ntg_price_policy import ntg_multiplier


class TestNtgPricePolicy(unittest.TestCase):
    def test_existing_and_normal_rows_are_neutral(self):
        self.assertEqual(ntg_multiplier(False, True, 1.35), 1.0)
        self.assertEqual(ntg_multiplier(True, False, 1.35), 1.0)

    def test_configured_factor_used_once(self):
        for factor, expected in ((1.10, "61.50"), (1.20, "67.09"), (1.35, "75.48")):
            with self.subTest(factor=factor):
                price = Decimal("55.91") * Decimal(str(ntg_multiplier(True, True, factor)))
                self.assertEqual(price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), Decimal(expected))

    def test_toggle_on_off_on_does_not_accumulate(self):
        base = 55.91
        self.assertEqual([round(base * ntg_multiplier(True, flag, 1.2), 2)
                          for flag in (True, False, True)], [67.09, 55.91, 67.09])

    def test_invalid_factors_fail_closed(self):
        for factor in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(factor=factor), self.assertRaises(ValueError):
                ntg_multiplier(True, True, factor)
