"""Exercise the actual candidate resolver with isolated synthetic rows."""
import ast
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_supplier_assignment_wizard.py'
METHODS = {'_candidates', '_supplierinfo_available_in_company'}
methods = [node for node in ast.walk(ast.parse(SOURCE.read_text(encoding='utf-8')))
           if isinstance(node, ast.FunctionDef) and node.name in METHODS]
for method in methods:
    method.decorator_list = []
SCOPE = {'fields': SimpleNamespace(Date=SimpleNamespace(context_today=lambda self: date(2026, 12, 16)))}
exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), 'exec'), SCOPE)


class Rows(list):
    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))

    def browse(self):
        return Rows()

    def search(self, domain):
        return self


class NativeInfo:
    def __init__(self, company):
        self.company_id = company
        self.partner_id = SimpleNamespace(id=7)
        self.product_id = SimpleNamespace(id=8)
        self.product_code = '0001'

    def sudo(self):
        return self


class NativeModel:
    def __init__(self, rows):
        self.rows = rows

    def search_count(self, domain, limit):
        assert limit == 2
        assert all(operator == '=' for key, operator, value in domain)
        return min(limit, sum(all(row[key] == value for key, operator, value in domain)
                              for row in self.rows))


class Env(dict):
    pass


class Resolver:
    _candidates = SCOPE['_candidates']
    _supplierinfo_available_in_company = SCOPE.get('_supplierinfo_available_in_company')


class TestSupplierInfoCandidateCompanyScope(unittest.TestCase):
    def setUp(self):
        self.a = SimpleNamespace(id=1)
        self.b = SimpleNamespace(id=2)
        self.product = SimpleNamespace(id=8, active=True, company_id=False, uom_id='pcs')
        self.partner = SimpleNamespace(id=7, active=True, company_id=False)
        self.article = SimpleNamespace(active=True, odoo_product_id=self.product,
            supplier_id=SimpleNamespace(active=True, partner_id=self.partner),
            odoo_supplierinfo_id=NativeInfo(self.b), supplier_article_number='0001',
            valid_from=False, valid_until=False, _sab_odoo_uom=lambda: 'pcs')
        self.row = {'partner_id': 7, 'product_id': 8, 'product_code': '0001', 'company_id': 1}
        self.rows = [self.row.copy()]
        self.wizard = Resolver()
        self.wizard.env = Env({'sab.supplier.product': Rows([self.article]),
                               'product.supplierinfo': NativeModel(self.rows)})
        self.wizard.env.companies = [self.a]

    def test_foreign_last_pointer_with_exact_local_row_is_eligible(self):
        self.assertEqual(self.wizard._candidates(self.product, self.a), [self.article])
        self.assertEqual(self.article.odoo_supplierinfo_id.company_id, self.b)

    def test_foreign_only_is_not_eligible(self):
        self.rows.clear()
        self.assertFalse(self.wizard._candidates(self.product, self.a))

    def test_wrong_code_product_partner_or_company_is_not_a_match(self):
        for field, value in [('product_code', '1'), ('product_id', 9),
                             ('partner_id', 99), ('company_id', 2)]:
            with self.subTest(field=field):
                self.rows[:] = [{**self.row, field: value}]
                self.assertFalse(self.wizard._candidates(self.product, self.a))

    def test_ambiguous_local_rows_are_not_eligible(self):
        self.rows.append(self.row.copy())
        self.assertFalse(self.wizard._candidates(self.product, self.a))

    def test_local_pointer_remains_eligible(self):
        self.article.odoo_supplierinfo_id = NativeInfo(self.a)
        self.assertEqual(self.wizard._candidates(self.product, self.a), [self.article])

    def test_wrong_company_contact_or_product_stays_blocked(self):
        self.partner.company_id = self.b
        self.assertFalse(self.wizard._candidates(self.product, self.a))
        self.partner.company_id = False
        self.product.company_id = self.b
        self.assertFalse(self.wizard._candidates(self.product, self.a))

    def test_company_outside_allowed_scope_stays_blocked(self):
        self.article.odoo_supplierinfo_id = NativeInfo(self.b)
        self.assertFalse(self.wizard._candidates(self.product, self.b))

    def test_invalid_unit_date_or_blank_code_stays_blocked(self):
        self.assertFalse(self.wizard._candidates(self.product, self.a, 'm'))
        self.article.valid_until = date(2026, 12, 15)
        self.assertFalse(self.wizard._candidates(self.product, self.a))
        self.article.valid_until = False
        self.article.supplier_article_number = ' '
        self.assertFalse(self.wizard._candidates(self.product, self.a))

    def test_local_pointer_must_match_exact_partner_product_and_code(self):
        self.article.odoo_supplierinfo_id = NativeInfo(self.a)
        for field, wrong in [('partner_id', SimpleNamespace(id=99)),
                             ('product_id', SimpleNamespace(id=99)),
                             ('product_code', '1')]:
            with self.subTest(field=field):
                info = self.article.odoo_supplierinfo_id
                original = getattr(info, field)
                setattr(info, field, wrong)
                self.assertFalse(self.wizard._candidates(self.product, self.a))
                setattr(info, field, original)
        self.assertEqual(self.wizard._candidates(self.product, self.a), [self.article])

    def test_global_pointer_requires_unambiguous_local_target(self):
        self.article.odoo_supplierinfo_id = NativeInfo(False)
        self.rows.append(self.row.copy())
        self.assertFalse(self.wizard._candidates(self.product, self.a))
        self.rows.clear()
        self.assertEqual(self.wizard._candidates(self.product, self.a), [self.article])

    def test_explicit_exact_local_pointer_keeps_native_price_tiers_selectable(self):
        self.article.odoo_supplierinfo_id = NativeInfo(self.a)
        self.rows.append(self.row.copy())
        self.assertEqual(self.wizard._candidates(self.product, self.a), [self.article])


if __name__ == '__main__':
    unittest.main()
