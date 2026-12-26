"""Run the actual allocation validation with synthetic objects, without Odoo."""
import ast
import math
from pathlib import Path
from types import SimpleNamespace as N
import unittest


class ValidationError(Exception):
    pass


here = Path(__file__).resolve().parent
model = here.parent / 'models' / 'sab_purchase_material_allocation.py'
if not model.exists():  # standalone candidate check
    model = here / 'sab_purchase_material_allocation.py'
source = ast.parse(model.read_text(encoding='utf-8'))
ns = {'ValidationError': ValidationError, '_': lambda s: s,
      'isfinite': math.isfinite, 'isclose': math.isclose}
for node in source.body:
    if (isinstance(node, ast.FunctionDef) and node.name in ('_allocation_values', '_assert_allocations')
            or isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_ERROR' for t in node.targets)):
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(model), 'exec'), ns)
values = ns['_allocation_values']
check = ns['_assert_allocations']


def make_line(**kwargs):
    return N(**dict(dict(id=1, sab_purchase_requirement_id=N(id=2), sab_free_stock_article_id=False,
                         sab_material_allocation_tracked=True, display_type=False,
                         order_id=N(sab_is_suite_order=True), product_id=N(id=3),
                         product_uom_id=N(id=4), product_qty=7), **kwargs))


def make_row(line, **kwargs):
    data = values(line)
    for key in ('requirement_id', 'stock_article_id', 'product_id', 'uom_id'):
        data[key] = N(id=data[key]) if data[key] else False
    return N(**dict(data, purchase_line_id=line, **kwargs))


class AllocationTests(unittest.TestCase):
    def test_project_and_stock(self):
        project = make_line()
        stock = make_line(id=5, sab_purchase_requirement_id=False, sab_free_stock_article_id=N(id=6))
        self.assertEqual(values(project)['allocation_key'], 'requirement:2')
        self.assertEqual(values(stock)['allocation_key'], 'stock:6')
        self.assertTrue(check([project, stock], [make_row(project), make_row(stock)]))

    def test_legacy_and_manual_unchanged(self):
        legacy = make_line(sab_material_allocation_tracked=False)
        manual = make_line(id=5, sab_purchase_requirement_id=False, sab_material_allocation_tracked=False)
        self.assertIsNone(values(manual))
        self.assertTrue(check([legacy, manual], []))
        with self.assertRaises(ValidationError):
            check([legacy], [make_row(legacy)])

    def test_incomplete_or_duplicate_allocation(self):
        line = make_line()
        row = make_row(line)
        for rows in ([], [row, row]):
            with self.subTest(rows=len(rows)), self.assertRaises(ValidationError):
                check([line], rows)

    def test_origin_product_key_and_type_mismatch(self):
        line = make_line()
        for field, value in (('requirement_id', N(id=77)), ('stock_article_id', N(id=77)),
                             ('allocation_key', 'stock:2'), ('product_id', N(id=77))):
            row = make_row(line)
            setattr(row, field, value)
            with self.subTest(field=field), self.assertRaises(ValidationError):
                check([line], [row], check_quantity=False)

    def test_quantity_and_uom_are_checked_after_sync(self):
        line = make_line()
        row = make_row(line)
        line.product_qty = 2.5
        line.product_uom_id = N(id=8)
        with self.assertRaises(ValidationError):
            check([line], [row])
        self.assertTrue(check([line], [row], check_quantity=False))
        row.quantity, row.uom_id = line.product_qty, line.product_uom_id
        self.assertTrue(check([line], [row]))

    def test_nonfinite_quantities_are_rejected(self):
        for bad in (float('inf'), float('-inf'), float('nan')):
            line = make_line()
            row = make_row(line)
            row.quantity = bad
            with self.assertRaises(ValidationError):
                check([line], [row])
            line.product_qty = bad
            with self.assertRaises(ValidationError):
                values(line)

    def test_invalid_source_shape(self):
        for kwargs in (dict(sab_free_stock_article_id=N(id=7)), dict(display_type='line_note'),
                       dict(order_id=N(sab_is_suite_order=False)), dict(product_id=False),
                       dict(product_uom_id=False)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                values(make_line(**kwargs))
        with self.assertRaises(ValidationError):
            check([make_line(sab_purchase_requirement_id=False)], [])


if __name__ == '__main__':
    unittest.main()
