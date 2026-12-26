"""Execute real preflight and receipt-cost functions with isolated ORM doubles."""
import ast
from math import isfinite, nan, inf
from pathlib import Path
from types import SimpleNamespace as N
from unittest import TestCase, main
from unittest.mock import Mock


class ValidationError(Exception):
    pass


models = Path(__file__).resolve().parents[1] / 'models'
scope = {'ValidationError': ValidationError, '_': lambda message: message, 'isfinite': isfinite,
         '_assert_bound_material_line': Mock()}
for filename, names in (
        ('sab_receipt_cost.py', {'project_purchase_net_cost', 'project_receipt_net_cost', 'check_receipt_company_currency'}),
        ('sab_native_purchase_material_validation.py', {'_assert_bound_supplier_line'})):
    path = models / filename
    nodes = [node for node in ast.parse(path.read_text(encoding='utf-8')).body
             if isinstance(node, ast.FunctionDef) and node.name in names]
    # Missing new helper must not prevent executing the old baseline.
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), scope)


class TestProjectPurchaseCostPreflight(TestCase):
    def setUp(self):
        partner = N(id=1)
        supplier = N(partner_id=partner)
        article = N(supplier_id=supplier, supplier_article_number='SYN-A', _sab_odoo_uom=lambda: 'pcs')
        self.product = N(id=1)
        self.uom = N(_compute_price=lambda net, target: net / 6)
        self.company = N(currency_id=1)
        self.order = N(company_id=self.company, currency_id=1, partner_id=partner, sab_supplier_id=supplier)
        self.requirement = N(name='UV1', supplier_product_id=article,
                             odoo_product_id=self.product, _sab_expected_odoo_uom=lambda: 'pcs',
                             _sab_check_stock_uoms=lambda unit: 'pcs', _sab_check_native_supplier_articles=Mock())
        self.line = N(order_id=self.order, sab_purchase_requirement_id=self.requirement,
                      product_id=self.product, product_uom_id=self.uom, price_unit=187.5, discount=20,
                      name='Synthetischer Artikel\nLieferanten-Art.-Nr.: SYN-A')
        self.move = N(purchase_line_id=self.line, company_id=self.company, product_id=self.product)

    def check(self):
        return scope['_assert_bound_supplier_line'](self.line)

    def receipt(self):
        return scope['project_receipt_net_cost'](self.move, self.requirement)

    def test_valid_discount_and_pack_price(self):
        self.check()
        self.assertAlmostEqual(self.receipt(), 25)

    def test_explicit_free_and_full_discount(self):
        for price, discount in ((0, 0), (187.5, 100)):
            self.line.price_unit, self.line.discount = price, discount
            self.check()
            self.assertEqual(self.receipt(), 0)

    def test_valid_surcharge(self):
        self.line.discount = -20
        self.check()
        self.assertAlmostEqual(self.receipt(), 37.5)

    def test_negative_price(self):
        self.line.price_unit = -1
        with self.assertRaisesRegex(ValidationError, 'Einkaufspreis'):
            self.check()

    def test_invalid_discount(self):
        self.line.discount = 101
        with self.assertRaisesRegex(ValidationError, 'Rabatt'):
            self.check()

    def test_nonfinite_price_discount_and_net(self):
        for price, discount in ((nan, 0), (inf, 0), (25, nan), (25, inf), (25, -inf), (1e308, -1e308)):
            with self.subTest(price=price, discount=discount), self.assertRaises(ValidationError):
                self.line.price_unit, self.line.discount = price, discount
                self.check()

    def test_invalid_uom_converted_price(self):
        for converted in (nan, inf, -1):
            self.uom._compute_price = lambda net, target: converted
            with self.subTest(converted=converted), self.assertRaisesRegex(ValidationError, 'umgerechneter'):
                self.check()

    def test_unbound_line_unchanged(self):
        self.line.sab_purchase_requirement_id = False
        self.line.price_unit = -1
        self.check()

    def test_preflight_has_no_price_write(self):
        before = (self.line.price_unit, self.line.discount, self.line.product_uom_id)
        self.check()
        self.assertEqual((self.line.price_unit, self.line.discount, self.line.product_uom_id), before)


if __name__ == '__main__':
    main()
