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


class PurchaseReceiptValueEvidence(unittest.TestCase):
    def test_receipt_subtotals_preserve_unknown_values(self):
        src = ast.parse((ROOT / 'models/sab_cabinet_evaluation.py').read_text(encoding='utf-8'))
        common = ast.parse((ROOT / 'models/sab_bom_material_comparison.py').read_text(encoding='utf-8'))
        nodes = [node for node in src.body if isinstance(node, ast.FunctionDef)
                 and node.name in {'_known_subtotal', '_open_purchase_value_text'}]
        nodes += [node for node in common.body if isinstance(node, ast.FunctionDef) and node.name == '_money']
        ns = {'isfinite': isfinite, '_': lambda value: value}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'receipt_evidence.py', 'exec'), ns)
        currency = SimpleNamespace(name='EUR', decimal_places=2)
        value = ns['_open_purchase_value_text']
        rows = [{'open_value': 40, 'received_value': 20}, {'open_value': 0, 'received_value': 60}]
        self.assertEqual(value(rows, currency), '40,00 EUR')
        self.assertEqual(value(rows, currency, value_key='received_value'), '80,00 EUR')
        self.assertIn('80,00 EUR (nur nachgewiesene Werte', value(rows + [{'received_value': None}], currency, value_key='received_value'))
        self.assertNotIn('0,00 EUR', value([{'received_value': None}], currency, value_key='received_value'))
        self.assertEqual(value([{'received_value': 0}], currency, value_key='received_value'), '0,00 EUR')


class PurchaseVarianceAndTimeEvidence(unittest.TestCase):
    def helpers(self):
        src = ast.parse((ROOT / 'models/sab_cabinet_evaluation.py').read_text(encoding='utf-8'))
        common = ast.parse((ROOT / 'models/sab_bom_material_comparison.py').read_text(encoding='utf-8'))
        nodes = [node for node in src.body if isinstance(node, ast.FunctionDef)
                 and node.name in {'_sum_known', '_purchase_variance_text', '_cabinet_time_totals'}]
        nodes += [node for node in common.body if isinstance(node, ast.FunctionDef) and node.name == '_money']
        ns = {'isfinite': isfinite, '_': lambda value: value}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'cabinet_evidence.py', 'exec'), ns)
        return ns

    def test_purchase_variance_only_complete_same_currency(self):
        ns = self.helpers()
        fn = ns['_purchase_variance_text']
        eur = SimpleNamespace(id=1, name='EUR', decimal_places=2)
        usd = SimpleNamespace(id=2, name='USD', decimal_places=2)
        def row(ordered, material, **kw):
            return dict(currency=eur, cost_currency=eur, ordered=ordered,
                        material=material, uncertain=False, incomplete=False) | kw
        self.assertEqual(fn([row(80, 60)], eur), '+20,00 EUR')
        self.assertEqual(fn([row(40, 60)], eur), '-20,00 EUR')
        self.assertEqual(fn([row(80, 60), row(40, 60)], eur), '0,00 EUR')
        self.assertEqual(fn([row(0, 60)], eur), '-60,00 EUR')
        for bad in (row(80, 60, uncertain=True), row(80, 60, incomplete=True),
                    row(None, 60), row(80, float('nan')), row(80, 60, currency=usd)):
            self.assertIn('vergleichbar', fn([row(60, 60), bad], eur))
        self.assertIn('vergleichbar', fn([], eur))

    def test_purchase_variance_with_documented_ntg_reference(self):
        fn = self.helpers()['_purchase_variance_text']
        eur = SimpleNamespace(id=1, name='EUR', decimal_places=2)
        usd = SimpleNamespace(id=2, name='USD', decimal_places=2)

        def row(**kw):
            return dict(currency=eur, cost_currency=eur, ordered=150, material=60,
                        ntg_material=78, uncertain=False, incomplete=False) | kw

        self.assertEqual(fn([row()], eur), '+90,00 EUR')
        self.assertEqual(fn([row()], eur, include_ntg=True), '+12,00 EUR')
        self.assertEqual(fn([row(ordered=138)], eur, include_ntg=True), '0,00 EUR')
        self.assertEqual(fn([row(ordered=130)], eur, include_ntg=True), '-8,00 EUR')
        self.assertEqual(fn([row(), row(ordered=60, ntg_material=0)], eur, include_ntg=True), '+12,00 EUR')
        for bad in (row(ntg_material=None), row(ntg_material=-1), row(ntg_material=float('nan')),
                    row(ntg_material=True), row(incomplete=True), row(uncertain=True),
                    row(currency=usd), row(cost_currency=usd), row(ordered=None)):
            self.assertIn('vergleichbar', fn([row(), bad], eur, include_ntg=True))

    def test_readable_zero_hours_and_open_times(self):
        fn = self.helpers()['_cabinet_time_totals']
        self.assertEqual(fn([], []), dict(actual=0, draft=0, actual_mechanical=0,
                         actual_wiring=0, actual_testing=0, actual_other=0))
        draft = [SimpleNamespace(hours=2, activity_type='mechanical')]
        self.assertEqual(fn([], draft)['actual'], 0)
        self.assertEqual(fn([], draft)['draft'], 2)
        confirmed = [SimpleNamespace(hours=3, activity_type='wiring'),
                     SimpleNamespace(hours=1, activity_type='engineering')]
        self.assertEqual(fn(confirmed, draft), dict(actual=4, draft=2, actual_mechanical=0,
                         actual_wiring=3, actual_testing=0, actual_other=1))
        self.assertIsNone(fn([SimpleNamespace(hours=float('nan'), activity_type='wiring')], [])['actual'])


class PurchaseCoverageEvidence(unittest.TestCase):
    def test_mixed_stock_and_open_purchase_coverage(self):
        src = ast.parse((ROOT / 'models/sab_cabinet_evaluation.py').read_text(encoding='utf-8'))
        node = next(n for n in src.body if isinstance(n, ast.FunctionDef) and n.name == '_purchase_coverage')
        ns = {'isfinite': isfinite}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'evaluation.py', 'exec'), ns)
        coverage = ns['_purchase_coverage']
        for values, expected in (
                ((10, 4, 0, 6), (4, 0)),
                ((10, 6, 0, 4), (6, 0)),
                ((10, 10, 0, 0), (10, 0)),
                ((10, 0, 10, 0), (10, 0)),
                ((10, 4, 0, 0), (4, 6)),
                ((10, 8, 0, 2), (8, 0)),
                ((10, 4, 0, 4), (4, 2)),
                ((10, 8, 3, 2), (10, 0))):
            with self.subTest(values=values):
                self.assertEqual(coverage(*values), expected)
        for value in (-1, float('inf'), float('nan')):
            for index in range(4):
                values = [10, 4, 0, 6]
                values[index] = value
                with self.assertRaises(ValueError):
                    coverage(*values)
        with self.assertRaises(ValueError):
            coverage(10, 1e308, 1e308, 0)


class PostedMarginEvidence(unittest.TestCase):
    def test_results_and_missing_evidence(self):
        src = ast.parse((ROOT / 'models/sab_cabinet_margin.py').read_text(encoding='utf-8'))
        nodes = [node for node in src.body if isinstance(node, ast.FunctionDef)
                 and node.name in {'_add', '_outcome', '_values'}]
        ns = {'isfinite': isfinite}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'margin.py', 'exec'), ns)
        currency = SimpleNamespace(round=lambda value: round(value, 2))

        def result(net, direct, extra):
            return ns['_values']('UV', net, net, None, None, direct, extra, currency, '')

        self.assertIsNone(result(183.14, 157, None)['margin'])
        self.assertEqual(result(183.14, 157, None)['contribution'], 26.14)
        self.assertIsNone(result(183.14, None, 0)['result'])
        self.assertIsNone(result(0, 157, 0)['margin'])
        self.assertIsNone(result(157, 157, float('nan'))['result'])
        self.assertEqual(result(100, 157, 1)['margin'], -58)
        self.assertEqual(result(183.14, 157, 0)['result'], 26.14)
        self.assertEqual(result(4008.24, 254, 0)['result'], 3754.24)
        self.assertEqual(result(4191.38, 411, 0)['result'], 3780.38)
        self.assertAlmostEqual(result(4191.38, 411, 0)['margin'], 100 * 3780.38 / 4191.38)

    def test_offsets_are_not_project_settlement(self):
        src = ast.parse((ROOT / 'models/sab_cabinet_margin.py').read_text(encoding='utf-8'))
        node = next(n for n in src.body if isinstance(n, ast.FunctionDef) and n.name == '_billing_differs')
        ns = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'margin.py', 'exec'), ns)
        currency = SimpleNamespace(compare_amounts=lambda x, y: round(x - y, 2))
        rows = [dict(contract=100, net=150), dict(contract=100, net=50)]
        self.assertTrue(ns['_billing_differs'](200, 200, rows, currency))
        rows = [dict(contract=100, net=100), dict(contract=100, net=100)]
        self.assertFalse(ns['_billing_differs'](200, 200, rows, currency))
        self.assertTrue(ns['_billing_differs'](240, 200, rows, currency))
