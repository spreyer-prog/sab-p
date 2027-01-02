"""Isolated checks of the actual delivery selection helper (no Odoo runtime)."""
import ast
import math
from pathlib import Path
import unittest

MODELS = Path(__file__).resolve().parents[1] / 'models'


def load_helper():
    namespace = {'math': math, '_': lambda message: message}
    for filename, name in [('sab_production_dispatch.py', 'dispatch_quantity'),
                           ('sab_cabinet_delivery.py', '_cabinet_selection_display')]:
        tree = ast.parse((MODELS / filename).read_text(encoding='utf-8'))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
        exec(compile(ast.Module(body=[function], type_ignores=[]), filename, 'exec'), namespace)
    return namespace['_cabinet_selection_display']


class TestCabinetSelectionDisplay(unittest.TestCase):
    def display(self, **overrides):
        args = dict(ordered=3, release_state='released', finished=True, reserved=0,
                    delivered=0, available=3, history_review=False, unlinked_history=False,
                    product_count=1)
        args.update(overrides)
        return load_helper()(**args)

    def test_open_vs_bound_capacity(self):
        result = self.display(reserved=1, delivered=1, available=1)
        self.assertEqual(result['open_quantity_display'], '2')
        self.assertEqual(result['available_quantity'], 1)
        self.assertEqual(result['delivery_status'], 'Freigegeben – auswählbar')

    def test_unfinished_and_missing_release(self):
        for state, finished, label in [('blocked', False, 'Fertigung nicht abgeschlossen'),
                                        ('blocked', True, 'Freigabevoraussetzungen fehlen'),
                                        ('ready', True, 'Auslieferungsfreigabe fehlt')]:
            with self.subTest(state=state, finished=finished):
                result = self.display(release_state=state, finished=finished, available=0)
                self.assertEqual(result['open_quantity_display'], '3')
                self.assertEqual(result['available_quantity'], 0)
                self.assertEqual(result['delivery_status'], label)
                self.assertFalse(result['review'])

    def test_finished_can_be_selected_without_an_existing_release(self):
        result = self.display(release_state='ready', finished=True, available=3)
        self.assertEqual(result['available_quantity'], 3)
        self.assertEqual(result['delivery_status'], 'Fertig – Freigabe ausstehend')

    def test_all_open_capacity_bound_not_delivered(self):
        result = self.display(reserved=2, delivered=1, available=0)
        self.assertEqual(result['open_quantity_display'], '2')
        self.assertEqual(result['delivery_status'], 'Offene Menge in Lieferentwürfen gebunden')

    def test_completed_and_return_reopens(self):
        done = self.display(delivered=3, available=0)
        self.assertEqual(done['open_quantity_display'], '0')
        self.assertEqual(done['delivery_status'], 'Vollständig geliefert')
        returned = self.display(delivered=2, available=1)
        self.assertEqual(returned['open_quantity_display'], '1')
        self.assertEqual(returned['available_quantity'], 1)

    def test_ambiguous_history_product_scope_and_quantity(self):
        for values in [dict(history_review=True), dict(unlinked_history=True), dict(product_count=2),
                       dict(release_state='review'), dict(ordered=1.5), dict(delivered=4),
                       dict(reserved=-1), dict(delivered=-1), dict(reserved=3, delivered=1)]:
            with self.subTest(values=values):
                result = self.display(**values)
                self.assertTrue(result['review'])
                self.assertTrue(result['review_reason'])
                self.assertEqual(result['available_quantity'], 0)
                self.assertEqual(result['open_quantity_display'], 'Ungeklärt')
                self.assertEqual(result['delivery_status'], 'Prüfung erforderlich')


if __name__ == '__main__':
    unittest.main()
