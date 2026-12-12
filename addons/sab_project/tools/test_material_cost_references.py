"""Behavioral cost/provenance checks; no Odoo runtime is simulated here."""
import copy
import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('material_cost_logic', ROOT / 'models/sab_material_logic.py')
logic = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(logic)


def row(line_id=1, source_id=False, cabinet_id=1, **values):
    result = {'id': line_id, 'source_id': source_id, 'cabinet_id': cabinet_id,
              'cabinet': f'UV {cabinet_id}', 'lv': '1.1.1',
              'product_id': False, 'odoo_product_id': 10, 'product': 'Artikel A',
              'quantity': 6, 'unit_purchase_price': 10, 'unit': 'pcs',
              'optional': False, 'removed': False}
    result.update(values)
    return result


class TestMaterialReference(unittest.TestCase):
    def test_substitute_compares_original_allocation_not_article(self):
        offer = row()
        current = row(101, 1, product='Artikel B', odoo_product_id=11, unit_purchase_price=17)
        reference = logic.material_reference(current, [offer])
        self.assertTrue(reference['known'])
        self.assertTrue(reference['matched'])
        self.assertEqual((reference['product'], reference['amount'], reference['quantity']),
                         ('Artikel A', 60, 6))
        self.assertEqual(logic.cost_delta(102, reference['amount']), {'delta': 42, 'percent': 70})

    def test_source_id_takes_precedence_over_package_id(self):
        reference = logic.material_reference(row(101, 1), [row(1), row(101, unit_purchase_price=99)])
        self.assertEqual(reference['amount'], 60)

    def test_same_article_in_two_cabinets_keeps_individual_cost(self):
        baseline = [row(1, cabinet_id=1), row(2, cabinet_id=2, quantity=3, unit_purchase_price=20)]
        first = logic.material_reference(row(101, 1, quantity=9), baseline)
        second = logic.material_reference(row(102, 2, cabinet_id=2), baseline)
        self.assertEqual((first['quantity'], first['unit_price']), (6, 10))
        self.assertEqual((second['quantity'], second['unit_price']), (3, 20))

    def test_new_allocation_same_product_has_zero_reference(self):
        reference = logic.material_reference(row(103, 3), [row(1)])
        self.assertEqual((reference['known'], reference['matched'], reference['amount']), (True, False, 0))
        self.assertEqual(logic.cost_delta(60, reference['amount']), {'delta': 60, 'percent': None})

    def test_unsaved_new_row_has_no_reference(self):
        reference = logic.material_reference(row(False), [row(1)])
        self.assertEqual((reference['matched'], reference['amount']), (False, 0))

    def test_cabinet_identity_is_part_of_reference(self):
        reference = logic.material_reference(row(101, 1, cabinet_id=2), [row(1, cabinet_id=1)])
        self.assertFalse(reference['matched'])

    def test_optional_cost_stays_separate(self):
        reference = logic.material_reference(row(101, 1), [row(1, optional=True)])
        self.assertEqual((reference['amount'], reference['optional_amount'], reference['optional']),
                         (0, 60, True))

    def test_removed_reference_has_no_active_cost(self):
        reference = logic.material_reference(row(101, 1), [row(1, removed=True)])
        self.assertEqual((reference['amount'], reference['optional_amount'], reference['removed']),
                         (0, 0, True))

    def test_unknown_reference_does_not_invent_zero(self):
        reference = logic.material_reference(row(101, 1), [row(1)], known=False)
        self.assertFalse(reference['known'])
        for field in ('amount', 'optional_amount', 'quantity', 'unit_price'):
            self.assertIsNone(reference[field])
        self.assertEqual(logic.cost_delta(60, reference['amount'], reference['known']),
                         {'delta': None, 'percent': None})

    def test_known_zero_remains_a_valid_reference(self):
        reference = logic.material_reference(row(101, 1), [row(1, unit_purchase_price=0)])
        self.assertEqual((reference['known'], reference['matched'], reference['amount']), (True, True, 0))

    def test_duplicate_snapshot_identity_is_rejected(self):
        with self.assertRaises(ValueError):
            logic.material_reference(row(101, 1), [row(1), row(1, unit_purchase_price=20)])

    def test_snapshot_without_persistent_source_is_rejected(self):
        with self.assertRaises(ValueError):
            logic.material_reference(row(101, 1), [row(False)])

    def test_decimal_delta_has_no_binary_rounding_noise(self):
        self.assertEqual(logic.cost_delta(.3, .1), {'delta': .2, 'percent': 200})
        self.assertEqual(logic.comparison([row(quantity=1, unit_purchase_price=.1)],
                                         [row(quantity=1, unit_purchase_price=.3)])['delta'], .2)

    def test_lower_current_cost_has_negative_delta(self):
        self.assertEqual(logic.cost_delta(45, 60), {'delta': -15, 'percent': -25})

    def test_known_but_missing_value_is_invalid(self):
        with self.assertRaises(ValueError):
            logic.cost_delta(60, None)

    def test_non_finite_current_cost_is_rejected_even_when_reference_unknown(self):
        with self.assertRaises(ValueError):
            logic.cost_delta(float('nan'), None, False)


class TestMaterialPreview(unittest.TestCase):
    def setUp(self):
        self.originals = [row(101, 1), row(102, 2, cabinet_id=2)]

    def test_partial_edit_retains_unselected_allocations(self):
        projected = logic.material_preview(self.originals, [{'id': 101, 'quantity': 9}])
        self.assertEqual(logic.totals(projected)['normal'], 150)
        self.assertEqual(projected[1], self.originals[1])
        self.assertEqual(projected[0]['source_id'], 1)

    def test_omitting_an_original_is_not_implicit_deletion(self):
        projected = logic.material_preview(self.originals, [])
        self.assertEqual(logic.totals(projected)['normal'], 120)
        self.assertEqual(len(projected), 2)

    def test_removal_requires_explicit_flag(self):
        projected = logic.material_preview(self.originals, [{'id': 101, 'removed': True}])
        self.assertEqual(logic.totals(projected)['normal'], 60)
        self.assertEqual(projected[0]['source_id'], 1)

    def test_multiple_new_allocations_survive(self):
        projected = logic.material_preview(self.originals, [row(False, quantity=2), row(False, quantity=3)])
        self.assertEqual(len(projected), 4)
        self.assertEqual(logic.totals(projected)['normal'], 170)

    def test_no_input_is_mutated_or_shared_by_result(self):
        originals = copy.deepcopy(self.originals)
        edits = [{'id': 101, 'quantity': 9}]
        projected = logic.material_preview(self.originals, edits)
        projected[1]['quantity'] = 999
        self.assertEqual(self.originals, originals)
        self.assertEqual(edits, [{'id': 101, 'quantity': 9}])

    def test_foreign_or_duplicate_edit_is_rejected(self):
        for edits in ([{'id': 999, 'quantity': 1}], [{'id': 101}, {'id': 101}]):
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                logic.material_preview(self.originals, edits)

    def test_source_cabinet_or_lv_cannot_be_reassigned(self):
        for key, value in (('source_id', 2), ('cabinet_id', 2), ('lv', '9.9.9')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                logic.material_preview(self.originals, [{'id': 101, key: value}])

    def test_false_and_empty_lv_are_equivalent_without_rewriting_original(self):
        originals = [row(101, 1, lv='')]
        projected = logic.material_preview(originals, [{'id': 101, 'lv': False, 'quantity': 9}])
        self.assertEqual(projected[0]['lv'], '')

    def test_new_row_cannot_borrow_a_source_identity(self):
        with self.assertRaises(ValueError):
            logic.material_preview(self.originals, [row(False, source_id=1)])


class TestAllocationComparison(unittest.TestCase):
    def test_all_three_stages_use_same_allocation_and_different_costs(self):
        results = logic.allocation_comparison(
            [row(101, 1, unit_purchase_price=8)], [row(1)], [row(1, unit_purchase_price=17)])
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual((result['offer']['amount'], result['technical']['amount'], result['current_amount']),
                         (60, 102, 48))
        self.assertEqual((result['offer_delta'], result['technical_delta']), (-12, -54))

    def test_deleted_offer_and_technical_positions_still_contribute_to_variance(self):
        current = [row(101, 1, quantity=9)]
        offer = [row(1), row(2, cabinet_id=2, quantity=4)]
        technical = [row(1, unit_purchase_price=12), row(3, cabinet_id=2, quantity=2)]
        results = logic.allocation_comparison(current, offer, technical)
        self.assertEqual([r['identity'][1] for r in results], [1, 2, 3])
        self.assertIsNone(results[1]['current'])
        self.assertEqual(results[1]['position']['product'], 'Artikel A')
        self.assertEqual((results[1]['current_amount'], results[1]['offer_delta']), (0, -40))
        self.assertEqual(results[2]['technical_delta'], -20)
        self.assertEqual(sum(r['offer_delta'] for r in results),
                         logic.comparison(offer, current)['delta'])
        self.assertEqual(sum(r['technical_delta'] for r in results),
                         logic.comparison(technical, current)['delta'])

    def test_new_technical_material_has_zero_offer_reference(self):
        results = logic.allocation_comparison([row(103, 3)], [], [row(3, unit_purchase_price=17)])
        self.assertEqual((results[0]['offer']['known'], results[0]['offer']['amount']), (True, 0))
        self.assertEqual((results[0]['offer_delta'], results[0]['technical_delta']), (60, -42))

    def test_unknown_technical_snapshot_stays_unknown_for_every_line(self):
        result = logic.allocation_comparison([row(101, 1)], [row(1)], [], technical_known=False)[0]
        self.assertFalse(result['technical']['known'])
        self.assertIsNone(result['technical_delta'])
        self.assertIsNone(result['technical_percent'])
        self.assertEqual(result['offer_delta'], 0)

    def test_removed_current_position_is_retained_with_zero_current_cost(self):
        result = logic.allocation_comparison([row(101, 1, removed=True)], [row(1)], [row(1)])[0]
        self.assertEqual((result['current_amount'], result['offer_delta'], result['technical_delta']),
                         (0, -60, -60))
        self.assertIsNotNone(result['current'])

    def test_optional_current_cost_is_separate(self):
        result = logic.allocation_comparison([row(101, 1, optional=True)], [row(1)], [row(1)])[0]
        self.assertEqual((result['current_amount'], result['current_optional_amount']), (0, 60))
        self.assertEqual(result['offer_delta'], -60)

    def test_multiple_unsaved_rows_do_not_collapse(self):
        results = logic.allocation_comparison([row(False, quantity=2), row(False, quantity=3)], [], [])
        self.assertEqual(len(results), 2)
        self.assertEqual([r['offer_delta'] for r in results], [20, 30])

    def test_duplicate_current_source_is_rejected(self):
        with self.assertRaises(ValueError):
            logic.allocation_comparison([row(101, 1), row(102, 1)], [row(1)], [row(1)])

    def test_reference_product_names_are_not_used_as_identity(self):
        results = logic.allocation_comparison([row(102, 2)], [row(1)], [row(1)])
        self.assertEqual(len(results), 2)
        self.assertEqual([r['offer_delta'] for r in results], [60, -60])

    def test_comparison_does_not_mutate_snapshots(self):
        current, offer, technical = [row(101, 1)], [row(1)], [row(1)]
        snapshots = copy.deepcopy((current, offer, technical))
        result = logic.allocation_comparison(current, offer, technical)
        result[0]['position']['quantity'] = 999
        result[0]['current']['quantity'] = 888
        self.assertEqual((current, offer, technical), snapshots)


if __name__ == '__main__':
    unittest.main(verbosity=2)
