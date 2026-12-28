"""Read the actual evaluation helpers without starting an Odoo database."""
import ast
from math import isfinite
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load():
    src = ast.parse((ROOT / 'models/sab_cabinet_evaluation.py').read_text(encoding='utf-8'))
    common = ast.parse((ROOT / 'models/sab_bom_material_comparison.py').read_text(encoding='utf-8'))
    names = {'_known_subtotal', '_cost_status', '_ordered_purchase_total_text'}
    functions = [node for node in src.body if isinstance(node, ast.FunctionDef) and node.name in names]
    functions += [node for node in common.body if isinstance(node, ast.FunctionDef) and node.name == '_money']
    namespace = {'isfinite': isfinite, '_': lambda value: value}
    exec(compile(ast.Module(body=functions, type_ignores=[]), 'evaluation.py', 'exec'), namespace)
    return namespace['_ordered_purchase_total_text']


class CabinetEvaluationEvidence(unittest.TestCase):
    currency = SimpleNamespace(name='EUR', decimal_places=2)

    @staticmethod
    def row(amount, uncertain=False, incomplete=False):
        return dict(ordered=amount, uncertain=uncertain, incomplete=incomplete)

    def test_unknown_not_zero(self):
        value = load()([self.row(None, True, True)], self.currency)
        self.assertNotIn('0,00 EUR', value)
        self.assertIn('Zuordnung prüfen', value)

    def test_pending_not_zero(self):
        value = load()([self.row(None, False, True)], self.currency)
        self.assertIn('Noch kein bestätigter Bestell-EK', value)
        self.assertNotIn('0,00 EUR', value)

    def test_partial_total_preserves_evidence(self):
        value = load()([self.row(60), self.row(None, True, True)], self.currency)
        self.assertIn('60,00 EUR', value)
        self.assertIn('1/2 Verteiler', value)
        self.assertIn('prüfen', value)

    def test_all_known(self):
        self.assertEqual(load()([self.row(60), self.row(60)], self.currency), '120,00 EUR')

    def test_known_zero(self):
        self.assertEqual(load()([self.row(0)], self.currency), '0,00 EUR')

    def test_nonfinite(self):
        value = load()([self.row(float('inf'), True), self.row(60)], self.currency)
        self.assertIn('1/2 Verteiler', value)
        self.assertIn('60,00 EUR', value)

class TimeVarianceEvidence(unittest.TestCase):
    def test_only_complete_nonnegative_comparable_hours(self):
        src = ast.parse((ROOT / 'models/sab_cabinet_evaluation.py').read_text(encoding='utf-8'))
        node = next(n for n in src.body if isinstance(n, ast.FunctionDef) and n.name == '_time_variance')
        ns = {'isfinite': isfinite}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'evaluation.py', 'exec'), ns)
        variance = ns['_time_variance']
        self.assertEqual(variance(2, 3), (1, 50))
        self.assertEqual(variance(4, 3), (-1, -25))
        self.assertEqual(variance(0, 1), (1, None))
        self.assertEqual(variance(0, 0), (0, None))
        self.assertEqual(variance(1, 0), (-1, -100))
        for value in (None, -1, float('inf'), float('nan')):
            self.assertEqual(variance(2, value), (None, None))
            self.assertEqual(variance(value, 2), (None, None))
        self.assertIsNone(variance(1e-300, 1e308)[1])
