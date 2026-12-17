"""Isolated checks for missing-price presentation, no Odoo runtime."""
import sys
import types
from pathlib import Path
import unittest

package = types.ModuleType('material_cost_visibility_test_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from material_cost_visibility_test_package.sab_material_cost_visibility import (
    has_unpriced_rows, known_amount, reference_price_missing,
    visible_delta, visible_reference_amount, review_cost_visibility,
)


def row(qty=6, price=10, **extra):
    return dict(quantity=qty, unit_purchase_price=price, **extra)


def reference(**extra):
    return dict(dict(known=True, matched=True, removed=False, quantity=6,
                     unit_price=10, optional=False, amount=60, optional_amount=0), **extra)


class MaterialCostVisibilityTests(unittest.TestCase):
    def test_missing_current_price_cannot_be_a_saving(self):
        self.assertTrue(has_unpriced_rows([row(price=0), row()]))
        self.assertIsNone(known_amount([row(price=0), row()], False))
        self.assertEqual(visible_delta(None, 120), {'delta': None, 'percent': None})

    def test_missing_reference_cannot_be_a_cost_increase(self):
        self.assertEqual(visible_delta(60, None), {'delta': None, 'percent': None})
        self.assertIsNone(visible_reference_amount(reference(unit_price=0, amount=0)))

    def test_removed_zero_and_absent_are_not_unknown_prices(self):
        rows = [row(price=0, removed=True), row(qty=0, price=0)]
        self.assertFalse(has_unpriced_rows(rows))
        self.assertEqual(known_amount(rows, False), 0)
        self.assertFalse(reference_price_missing(reference(removed=True, unit_price=0)))
        self.assertFalse(reference_price_missing(reference(matched=False, unit_price=0)))
        self.assertEqual(visible_delta(0, 60), {'delta': -60, 'percent': -100})

    def test_optional_missing_price_does_not_inflate_normal_cost(self):
        rows = [row(), row(price=0, optional=True)]
        self.assertTrue(has_unpriced_rows(rows))
        self.assertEqual(known_amount(rows, False), 60)
        self.assertIsNone(known_amount(rows, True))
        ref = reference(optional=True, unit_price=0, amount=0, optional_amount=0)
        self.assertEqual(visible_reference_amount(ref), 0)
        self.assertIsNone(visible_reference_amount(ref, optional=True))

    def test_unknown_snapshot_is_not_known_zero(self):
        self.assertFalse(has_unpriced_rows(None))
        self.assertIsNone(known_amount(None, False))
        self.assertIsNone(visible_reference_amount(reference(known=False)))
        self.assertEqual(visible_reference_amount(reference(matched=False, amount=0)), 0)

    def test_known_comparisons_are_unchanged(self):
        self.assertEqual(visible_delta(72, 60), {'delta': 12, 'percent': 20})
        self.assertEqual(visible_delta(60, 0), {'delta': 60, 'percent': None})
        self.assertFalse(has_unpriced_rows([row()]))
        self.assertEqual(visible_reference_amount(reference()), 60)

    def test_release_review_known(self):
        self.assertEqual(review_cost_visibility([row()], [row(qty=9)], True), (True, True))

    def test_release_review_missing_current(self):
        self.assertEqual(review_cost_visibility([row()], [row(price=0), row()], True), (True, False))

    def test_release_review_missing_baseline(self):
        self.assertEqual(review_cost_visibility([row(price=0)], [row()], True), (False, True))

    def test_release_review_unknown_snapshot(self):
        self.assertEqual(review_cost_visibility([], [row()], False), (False, True))

    def test_release_review_optional(self):
        rows = [row(), row(price=0, optional=True)]
        self.assertEqual(review_cost_visibility(rows, rows, True), (True, True))

    def test_release_review_removed_zero(self):
        rows = [row(price=0, removed=True), row(qty=0, price=0)]
        self.assertEqual(review_cost_visibility([row()], rows, True), (True, True))

    def test_release_review_both_missing(self):
        self.assertEqual(review_cost_visibility([row(price=0)], [row(price=0)], True), (False, False))

    def test_release_review_invalid(self):
        with self.assertRaises(ValueError):
            review_cost_visibility([row()], [row(price=-1)], True)


if __name__ == '__main__':
    unittest.main()
