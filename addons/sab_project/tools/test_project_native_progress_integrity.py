"""Execute the operative project progress helpers with isolated ORM doubles."""
import ast
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as N
import unittest


class ValidationError(Exception):
    pass


def convert(requirement, line):
    if line.product_id != requirement.odoo_product_id:
        raise ValidationError('wrong product')
    if line.error:
        raise line.error
    return line.quantities


source = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_project_status.py'
names = {'_verified_native_requirement_quantities', '_project_native_purchase_progress'}
nodes = [node for node in ast.parse(source.read_text(encoding='utf-8')).body
         if isinstance(node, ast.FunctionDef) and node.name in names]
scope = {'isfinite': isfinite, 'ValidationError': ValidationError,
         '_': lambda message: message, '_native_requirement_quantities': convert}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), scope)
progress = scope['_project_native_purchase_progress']


class ProjectProgress(unittest.TestCase):
    def setUp(self):
        self.product = object()
        self.req = N(odoo_product_id=self.product)
        self.line = N(display_type=False, product_id=self.product,
                      sab_purchase_requirement_id=self.req, order_id=N(state='purchase'),
                      error=None, quantities=(6, 2))

    def check(self):
        return progress(self.req, self.line, 6)

    def test_partial(self):
        self.assertEqual(self.check(), (4, 2, False))

    def test_draft(self):
        self.line.order_id.state = 'draft'
        self.line.quantities = (6, 0)
        self.assertEqual(self.check(), (0, 0, False))

    def test_overdelivery(self):
        self.line.quantities = (6, 8)
        self.assertEqual(self.check(), (0, 6, False))

    def test_wrong_requirement(self):
        self.line.sab_purchase_requirement_id = object()
        self.assertTrue(self.check()[2])
        self.assertEqual(self.check()[:2], (0, 0))

    def test_text(self):
        self.line.display_type = 'line_note'
        self.assertTrue(self.check()[2])

    def test_wrong_product(self):
        self.line.product_id = object()
        self.assertTrue(self.check()[2])

    def test_unit_error(self):
        self.line.error = ValidationError('wrong unit')
        self.assertEqual(self.check(), (0, 0, 'wrong unit'))

    def test_invalid_quantity(self):
        for q in [(float('nan'), 0), (-1, 0), (6, float('inf'))]:
            with self.subTest(q=q):
                self.line.quantities = q
                self.assertTrue(self.check()[2])

    def test_access_error(self):
        self.line.error = PermissionError('not allowed')
        with self.assertRaises(PermissionError):
            self.check()

    def test_negative_net(self):
        self.line.quantities = (6, -2)
        self.assertEqual(self.check(), (6, 0, False))


if __name__ == '__main__':
    unittest.main()
