"""Run the actual native source guard with isolated ORM doubles."""
import ast
from pathlib import Path
import unittest
from types import SimpleNamespace as N
from unittest.mock import Mock


class ValidationError(Exception): pass


source = Path(__file__).resolve().parents[1] / "models" / "sab_native_purchase_material_validation.py"
node, = [node for node in ast.parse(source.read_text(encoding="utf-8")).body
         if isinstance(node, ast.FunctionDef) and node.name == "_assert_bound_supplier_line"]
scope = {"ValidationError": ValidationError, "_": lambda message: message,
         "project_purchase_net_cost": Mock()}
exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), scope)
check_source = scope[node.name]

class SupplierSourceTests(unittest.TestCase):
    def setUp(self):
        self.partner = N(id=1)
        self.supplier = N(id=1, partner_id=self.partner)
        self.article = N(supplier_id=self.supplier, supplier_article_number='1SL1922A00',
                         _sab_odoo_uom=lambda: 'pcs')
        self.requirement = N(name='SYN-1', supplier_product_id=self.article,
                             _sab_check_native_supplier_articles=Mock(),
                             _sab_expected_odoo_uom=lambda: 'pcs')
        currency = N(id=10)
        self.order = N(partner_id=self.partner, sab_supplier_id=self.supplier,
                       company_id=N(id=2, currency_id=currency), currency_id=currency)
        self.line = N(sab_purchase_requirement_id=self.requirement, order_id=self.order,
                      name='Synthetic article\nLieferanten-Art.-Nr.: 1SL1922A00')
        self.material = Mock()
        self.cost = Mock()
        scope["_assert_bound_material_line"] = self.material
        scope["project_purchase_net_cost"] = self.cost

    def check(self): check_source(self.line)
    def reject(self):
        with self.assertRaises(ValidationError): self.check()

    def test_correct_source(self):
        self.check()
        self.material.assert_called_once_with(self.line)
        self.cost.assert_called_once_with(self.line, self.requirement)
        self.requirement._sab_check_native_supplier_articles.assert_called_once_with(company=self.order.company_id)
    def test_wrong_partner(self):
        self.order.partner_id = N(id=2); self.reject()
    def test_wrong_suite_supplier(self):
        self.order.sab_supplier_id = N(id=2); self.reject()
    def test_missing_partner(self):
        self.supplier.partner_id = False; self.order.partner_id = False; self.reject()
    def test_old_code(self):
        self.article.supplier_article_number = 'NEW'; self.reject()
    def test_wrong_code(self):
        self.line.name = 'Article\nLieferanten-Art.-Nr.: 1'; self.reject()
    def test_missing_code(self):
        self.line.name = 'Article'; self.reject()
    def test_duplicate_code(self):
        self.line.name += '\nLieferanten-Art.-Nr.: 1'; self.reject()
    def test_legacy_header_without_supplier(self):
        self.order.sab_supplier_id = False; self.check()
    def test_unbound_text_line_unchanged(self):
        self.line.sab_purchase_requirement_id = False; self.check(); self.material.assert_not_called()
    def test_existing_article_error_propagates(self):
        self.requirement._sab_check_native_supplier_articles.side_effect = ValidationError('expired'); self.reject()
    def test_changed_supplier_unit(self):
        self.article._sab_odoo_uom = lambda: 'm'; self.reject()
    def test_foreign_order_currency_rejected(self):
        self.order.currency_id = N(id=20)
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
            self.check()
    def test_unbound_text_with_foreign_currency_unchanged(self):
        self.line.sab_purchase_requirement_id = False
        self.order.currency_id = N(id=20)
        self.check(); self.material.assert_not_called()

if __name__ == '__main__': unittest.main()
