"""Exercise the shared selector's actual method body without an Odoo runtime."""
import ast
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

TODAY = date(2026, 12, 14)
COMPANY = NS(id=1)
OTHER_COMPANY = NS(id=2)


class Records(list):
    def browse(self):
        return Records()

    def search(self, domain):
        return Records(row for row in self if row.active and row.odoo_product_id.id == domain[1][2]
                       and row.supplier_id.partner_id)

    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))


class Env(dict):
    pass


class NativeInfo(NS):
    def sudo(self):
        return self


class EmptyNativePriceRows:
    def search_count(self, domain, limit):
        # These fixtures have no additional native price rows.
        return 0


def article(**changes):
    row = NS(active=True, odoo_product_id=NS(id=7),
             supplier_id=NS(active=True, partner_id=NS(id=17, active=True, company_id=False)),
             odoo_supplierinfo_id=NativeInfo(company_id=False), valid_from=False, valid_until=False,
             supplier_article_number='A-7', _sab_odoo_uom=lambda: 'pcs')
    for key, value in changes.items():
        setattr(row, key, value)
    return row


path = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_supplier_assignment_wizard.py'
methods = [node for node in ast.walk(ast.parse(path.read_text(encoding='utf-8')))
           if isinstance(node, ast.FunctionDef) and node.name in {'_candidates', '_supplierinfo_available_in_company'}]
for method in methods:
    method.decorator_list = []
ns = {'fields': NS(Date=NS(context_today=lambda self: TODAY))}
exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), ns)


class Resolver:
    _candidates = ns['_candidates']
    _supplierinfo_available_in_company = ns['_supplierinfo_available_in_company']


class TestSupplierCandidates(unittest.TestCase):
    def choose(self, rows, expected=None, *, company=COMPANY, product=None):
        wizard = Resolver()
        wizard.env = Env({'sab.supplier.product': Records(rows),
                          'product.supplierinfo': EmptyNativePriceRows()})
        wizard.env.companies = [COMPANY]
        product = product if product is not None else NS(id=7, uom_id='pcs', active=True, company_id=False)
        return wizard._candidates(product, company, expected)

    def test_valid_global_and_company_supplier(self):
        global_row = article(valid_from=TODAY, valid_until=TODAY)
        company_row = article(supplier_id=NS(active=True, partner_id=NS(id=17, active=True, company_id=COMPANY)),
                              odoo_supplierinfo_id=NativeInfo(company_id=COMPANY, partner_id=NS(id=17),
                                                               product_id=NS(id=7), product_code='A-7'))
        self.assertEqual(self.choose([global_row, company_row]), [global_row, company_row])

    def test_inactive_supplier_or_contact_not_eligible(self):
        self.assertEqual(self.choose([
            article(supplier_id=NS(active=False, partner_id=NS(id=17, active=True, company_id=False))),
            article(supplier_id=NS(active=True, partner_id=NS(id=17, active=False, company_id=False))),
        ]), [])

    def test_wrong_company_not_eligible(self):
        self.assertEqual(self.choose([
            article(supplier_id=NS(active=True, partner_id=NS(id=17, active=True, company_id=OTHER_COMPANY))),
            article(odoo_supplierinfo_id=NativeInfo(company_id=OTHER_COMPANY)),
        ]), [])

    def test_date_range_inclusive(self):
        current = article(valid_from=TODAY, valid_until=TODAY)
        self.assertEqual(self.choose([article(valid_until=TODAY-timedelta(days=1)),
                                     article(valid_from=TODAY+timedelta(days=1)), current]), [current])

    def test_blank_supplier_number_not_eligible(self):
        good = article()
        self.assertEqual(self.choose([article(supplier_article_number='  '),
                                     article(supplier_article_number=False), good]), [good])

    def test_incompatible_unit_not_eligible(self):
        good = article()
        self.assertEqual(self.choose([article(_sab_odoo_uom=lambda: 'kg'), good]), [good])

    def test_explicit_requirement_unit_takes_precedence(self):
        meter = article(_sab_odoo_uom=lambda: 'm')
        self.assertEqual(self.choose([article(), meter], 'm'), [meter])

    def test_archived_article_and_foreign_product_not_eligible(self):
        self.assertEqual(self.choose([article(active=False), article(odoo_product_id=NS(id=8))]), [])

    def test_inactive_or_foreign_product_and_unallowed_company(self):
        for product in (NS(id=7, uom_id='pcs', active=False, company_id=False),
                        NS(id=7, uom_id='pcs', active=True, company_id=OTHER_COMPANY)):
            self.assertEqual(self.choose([article()], product=product), [])
        self.assertEqual(self.choose([article()], company=OTHER_COMPANY), [])


if __name__ == '__main__':
    unittest.main()
