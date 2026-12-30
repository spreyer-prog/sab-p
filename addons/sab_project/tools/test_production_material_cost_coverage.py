"""Synthetic tests of actual cost-review source comparison, no database."""
import ast
import unittest
from math import isfinite
from types import SimpleNamespace
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_production_cost_review.py'
tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
method = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
              and node.name == '_material_coverage_differences')
ns = {}
exec(compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE), 'exec'), ns)
compare = ns['_material_coverage_differences']
A = ('native', 1, 'pcs')
B = ('native', 2, 'pcs')
C = ('native', 1, 'm')


class Coverage(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(compare([(A, 2), (A, 4)], [(A, 6)]), [])

    def test_missing(self):
        self.assertEqual(compare([(A, 6), (B, 2)], [(A, 6)]), [(B, 2, 0)])

    def test_partial(self):
        self.assertEqual(compare([(A, 6)], [(A, 4)]), [(A, 6, 4)])

    def test_surplus(self):
        self.assertEqual(compare([(A, 6)], [(A, 7)]), [(A, 6, 7)])

    def test_unit(self):
        self.assertEqual(compare([(A, 6)], [(C, 6)]), [(C, 0, 6), (A, 6, 0)])

    def test_invalid(self):
        for bad in (float('nan'), float('inf'), 0, -1):
            with self.assertRaises(ValueError):
                compare([(A, bad)], [])

    def test_empty(self):
        self.assertEqual(compare([], []), [])


class ConfirmedLaborEvidence(unittest.TestCase):
    def test_booked_hours_do_not_imply_documented_cost(self):
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_confirmed_labor_cost')
        ns = {'isfinite': isfinite}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), ns)
        cost = ns['_confirmed_labor_cost']
        for rows, expected in (
                ([], 0), ([(2, 80, 160), (1, 80, 80)], 240),
                ([(2, 80, 160), (1, 0, 0)], None),
                ([(1, 80, 0)], None), ([(1, None, 80)], None),
                ([(0, 80, 80)], None), ([(1, -1, 1)], None),
                ([(1, 80, float('nan'))], None), ([(1, float('inf'), 80)], None),
                ([(1, 1e308, 1e308), (1, 1e308, 1e308)], None)):
            with self.subTest(rows=rows):
                self.assertEqual(cost(rows), expected)


class DirectCostEvidence(unittest.TestCase):
    def test_direct_cost_uses_native_not_double_counted_journal(self):
        source = SOURCE.with_name('sab_finished_output.py')
        ast_tree = ast.parse(source.read_text(encoding='utf-8'))
        node = next(n for n in ast_tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_output_direct_cost')
        class ValidationError(Exception):
            pass
        ns = {'isfinite': isfinite, 'ValidationError': ValidationError, '_': lambda v: v}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), ns)
        direct = ns['_output_direct_cost']
        currency = SimpleNamespace(is_zero=lambda value: abs(value) < 0.005)
        self.assertEqual(direct(90, 90, 160, currency), 250)
        self.assertEqual(direct(90, 95, 160, currency), 250)
        self.assertEqual(direct(0, 0, 160, currency), 160)
        for values in ((0, 90, 160), (None, 90, 160), (90, None, 160),
                       (90, 90, None), (float('nan'), 90, 160), (90, 90, -1),
                       (1e308, 90, 1e308)):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                direct(*values, currency)


class FinishedCostReconciliation(unittest.TestCase):
    def test_current_cost_is_not_the_booked_value(self):
        from decimal import Decimal, ROUND_HALF_UP
        source = SOURCE.with_name('sab_finished_output.py')
        ast_tree = ast.parse(source.read_text(encoding='utf-8'))
        node = next(n for n in ast_tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_finished_cost_delta')
        ns = {'isfinite': isfinite}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), ns)
        compare = ns['_finished_cost_delta']
        currency = SimpleNamespace(round=lambda value: float(Decimal(str(value)).quantize(
            Decimal('.01'), rounding=ROUND_HALF_UP)))
        for booked, current, expected in ((250, 250, 0), (250, 330, 80),
                                          (250, 200, -50), (10.004, 10.006, .01), (0, 0, 0)):
            with self.subTest(booked=booked, current=current):
                self.assertEqual(compare(booked, current, currency), expected)
        for bad in (None, float('nan'), float('inf'), -1, True, '80'):
            with self.subTest(bad=bad):
                self.assertIsNone(compare(bad, 80, currency))
                self.assertIsNone(compare(80, bad, currency))



class ExactCabinetSources(unittest.TestCase):
    def test_equal_totals_do_not_prove_exact_source_membership(self):
        class Records(list):
            def check_access(self, mode):
                assert mode == 'read'

        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in ('_material_key', '_cabinet_sources_complete')]
        namespace = {'isfinite': isfinite}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), namespace)
        complete = namespace['_cabinet_sources_complete']
        product = SimpleNamespace(_name='product.product', id=1)
        a = SimpleNamespace(id=1, odoo_product_id=product, unit='pcs', quantity=3)
        b = SimpleNamespace(id=2, odoo_product_id=product, unit='pcs', quantity=3)
        order = SimpleNamespace(check_access=lambda mode: None,
            _sab_cabinet_requirement_matches_source=lambda bom, req: req.valid)
        job = SimpleNamespace(order_id=order, bom_id=1)

        def req(origin, *, valid=True, quantity=3, unit='pcs', article=product):
            line = SimpleNamespace(source_cabinet_line_id=origin, odoo_product_id=article, unit=unit)
            return SimpleNamespace(bom_line_id=line, quantity=quantity, valid=valid)

        source = Records([a, b])
        self.assertTrue(complete(job, source, Records([req(a), req(b)])))
        # The old article-only test accepts 3+3 units even with duplicate origin.
        self.assertFalse(compare([(A, 3), (A, 3)], [(A, 3), (A, 3)]))
        self.assertFalse(complete(job, source, Records([req(a), req(a)])))
        self.assertTrue(complete(job, source, Records([req(a)]), require_all=False))
        self.assertFalse(complete(job, source, Records([req(a)])))
        for bad in (req(b, valid=False), req(b, quantity=4), req(b, quantity=float('nan')),
                    req(b, unit='m'), req(b, article=SimpleNamespace(_name='product.product', id=2)),
                    req(SimpleNamespace(id=3))):
            with self.subTest(bad=bad):
                self.assertFalse(complete(job, source, Records([req(a), bad]), require_all=False))

if __name__ == '__main__':
    unittest.main()
