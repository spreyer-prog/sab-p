"""Isolated checks of the real new receipt valuation helpers (not Odoo tests)."""
import ast
import math
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class ValidationError(Exception):
    pass


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_receipt_cost.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
context = {'_': lambda value: value, 'ValidationError': ValidationError, 'isfinite': math.isfinite}
exec(compile(ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)],
                        type_ignores=[]), str(path), 'exec'), context)


class TestReceiptCost(unittest.TestCase):
    def setUp(self):
        self.company = NS(id=1, currency_id=10)
        self.product = NS(id=3)
        self.unit = NS(_compute_price=lambda net, target: net / 6)
        self.line = NS(order_id=NS(company_id=self.company, currency_id=10),
                       product_id=self.product, product_uom_id=self.unit,
                       price_unit=187.5, discount=20)
        self.requirement = NS(odoo_product_id=self.product, odoo_purchase_line_id=self.line,
                              _sab_check_stock_uoms=lambda unit: 1)
        self.move = NS(purchase_line_id=self.line, company_id=self.company, product_id=self.product)

    def cost(self):
        return context['project_receipt_net_cost'](self.move, self.requirement)

    def test_pack_price_and_discount(self):
        self.assertAlmostEqual(self.cost(), 25)
        self.line.discount = -20
        self.assertAlmostEqual(self.cost(), 37.5)

    def test_explicit_zero_price_and_full_discount_are_valid(self):
        self.line.discount = 100
        self.assertEqual(self.cost(), 0)
        self.line.discount = 0
        self.line.price_unit = 0
        self.assertEqual(self.cost(), 0)

    def test_foreign_currency_cannot_be_used_as_company_ek(self):
        self.line.order_id.currency_id = 20
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
            self.cost()

    def test_wrong_company_or_missing_currency(self):
        for company in (NS(id=2, currency_id=10), NS(id=1, currency_id=False), False):
            with self.subTest(company=company), self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
                context['check_receipt_company_currency'](self.line, company)

    def test_missing_source_is_not_zero_cost(self):
        self.move.purchase_line_id = False
        self.requirement.odoo_purchase_line_id = False
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
            self.cost()

    def test_existing_fallback_is_still_checked(self):
        self.move.purchase_line_id = False
        self.assertAlmostEqual(self.cost(), 25)
        self.line.order_id.currency_id = 20
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
            self.cost()

    def test_wrong_product(self):
        self.line.product_id = NS(id=4)
        with self.assertRaisesRegex(ValidationError, 'Artikel'):
            self.cost()

    def test_invalid_price_or_discount(self):
        for price, discount in ((-1, 0), (math.nan, 0), (math.inf, 0), (25, 101),
                                (0, 101), (25, math.nan), (25, math.inf), (25, -math.inf),
                                (1e308, -1e308)):
            with self.subTest(price=price, discount=discount), self.assertRaises(ValidationError):
                self.line.price_unit, self.line.discount = price, discount
                self.cost()

    def test_invalid_converted_cost(self):
        for value in (math.nan, math.inf, -1):
            with self.subTest(value=value), self.assertRaisesRegex(ValidationError, 'umgerechneter'):
                self.unit._compute_price = lambda net, target: value
                self.cost()

    def test_wrong_reference_unit_is_not_swallowed(self):
        def reject(unit):
            raise ValidationError('Mengeneinheit')
        self.requirement._sab_check_stock_uoms = reject
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
            self.cost()


if __name__ == '__main__':
    unittest.main()
