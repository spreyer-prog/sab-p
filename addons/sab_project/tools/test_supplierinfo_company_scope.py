"""Exercise the actual supplierinfo synchronization method in isolation."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


class ValidationError(Exception):
    pass


SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_bridge_runtime.py'
METHOD = next(node for node in ast.walk(ast.parse(SOURCE.read_text(encoding='utf-8')))
              if isinstance(node, ast.FunctionDef) and node.name == '_sab_sync_supplierinfo')
SCOPE = {'ValidationError': ValidationError, '_': lambda value: value}
exec(compile(ast.Module(body=[METHOD], type_ignores=[]), str(SOURCE), 'exec'), SCOPE)
sync = SCOPE[METHOD.name]


class Info:
    def __init__(self, identity, values):
        self.id = identity
        self.values = dict(values)
        self.writes = 0

    @property
    def company_id(self):
        return SimpleNamespace(id=self.values['company_id'])

    @property
    def partner_id(self):
        return SimpleNamespace(id=self.values['partner_id'])

    @property
    def product_id(self):
        return SimpleNamespace(id=self.values['product_id'])

    @property
    def product_code(self):
        return self.values['product_code']

    def sudo(self):
        return self

    def write(self, values):
        self.values.update(values)
        self.writes += 1


class Rows(list):
    def __getattr__(self, name):
        if len(self) == 1:
            return getattr(self[0], name)
        raise AttributeError(name)

    def __eq__(self, other):
        if isinstance(other, Info):
            return len(self) == 1 and self[0] is other
        return super().__eq__(other)


class InfoModel:
    def __init__(self):
        self.rows = []

    def sudo(self):
        return self

    def browse(self):
        return Rows()

    def create(self, values):
        row = Info(len(self.rows) + 1, values)
        self.rows.append(row)
        return row

    def search(self, domain, limit):
        return Rows(row for row in self.rows
                    if all(operator == '=' and row.values.get(key) == value
                           for key, operator, value in domain))[:limit]


# Slicing a recordset in Odoo retains its model and recordset methods.
class Model(InfoModel):
    def search(self, domain, limit):
        return Rows(super().search(domain, limit))


class Article:
    def __init__(self, model, company=1):
        self.model = model
        self.company = company
        self.odoo_supplierinfo_id = Rows()
        self.active = True

    def _sab_supplierinfo_values(self):
        return {'partner_id': 7, 'product_id': 8, 'product_code': '0001',
                'company_id': self.company, 'currency_id': self.company + 10,
                'price': 25.0}

    def with_context(self, **context):
        assert context == {'skip_sab_supplierinfo_sync': True}
        return self

    def write(self, values):
        self.odoo_supplierinfo_id = self.model.rows[values['odoo_supplierinfo_id'] - 1]


class Empty(Rows):
    def sudo(self):
        return self


class Selection(list):
    def __init__(self, article):
        super().__init__([article])
        self.env = {'product.supplierinfo': article.model}

    def filtered(self, name):
        return [row for row in self if getattr(row, name)]


class TestSupplierInfoCompanyScope(unittest.TestCase):
    def setUp(self):
        self.model = Model()
        self.article = Article(self.model)
        self.article.odoo_supplierinfo_id = Empty()
        self.selection = Selection(self.article)

    def test_company_switch_creates_separate_native_source_and_reuses_it(self):
        sync(self.selection)
        first = self.article.odoo_supplierinfo_id
        snapshot = dict(first.values)
        self.article.company = 2
        sync(self.selection)
        second = self.article.odoo_supplierinfo_id
        self.assertIsNot(first, second)
        self.assertEqual(first.values, snapshot)
        self.assertEqual(second.values['company_id'], 2)
        self.article.company = 1
        sync(self.selection)
        self.assertIs(self.article.odoo_supplierinfo_id, first)
        self.assertEqual(len(self.model.rows), 2)

    def test_global_price_row_is_not_reassigned_to_current_company(self):
        shared = self.model.create({**self.article._sab_supplierinfo_values(), 'company_id': False})
        self.article.odoo_supplierinfo_id = shared
        sync(self.selection)
        self.assertEqual(shared.values['company_id'], False)
        self.assertEqual(shared.writes, 0)
        self.assertEqual(self.article.odoo_supplierinfo_id.values['company_id'], 1)

    def test_foreign_pointer_reuses_exact_current_company_row(self):
        local = self.model.create(self.article._sab_supplierinfo_values())
        self.article.company = 2
        foreign = self.model.create(self.article._sab_supplierinfo_values())
        self.article.odoo_supplierinfo_id = foreign
        self.article.company = 1
        sync(self.selection)
        self.assertEqual(self.article.odoo_supplierinfo_id, local)
        self.assertEqual(foreign.writes, 0)
        self.assertEqual(len(self.model.rows), 2)

    def test_ambiguous_current_company_lookup_does_not_change_any_row(self):
        first = self.model.create(self.article._sab_supplierinfo_values())
        second = self.model.create(self.article._sab_supplierinfo_values())
        with self.assertRaises(ValidationError):
            sync(self.selection)
        self.assertEqual((first.writes, second.writes), (0, 0))
        self.assertFalse(self.article.odoo_supplierinfo_id)

    def test_same_company_link_keeps_existing_record_for_source_edit(self):
        sync(self.selection)
        linked = self.article.odoo_supplierinfo_id
        self.article._sab_supplierinfo_values = lambda: {**linked.values, 'product_code': '0002'}
        sync(self.selection)
        self.assertIs(self.article.odoo_supplierinfo_id, linked)
        self.assertEqual(linked.values['product_code'], '0002')
        self.assertEqual(len(self.model.rows), 1)

    def test_inactive_article_does_not_sync(self):
        self.article.active = False
        self.assertTrue(sync(self.selection))
        self.assertFalse(self.model.rows)

    def test_exact_explicit_link_preserves_other_price_tier(self):
        sync(self.selection)
        linked = self.article.odoo_supplierinfo_id
        other = self.model.create({**self.article._sab_supplierinfo_values(), 'price': 99.0})
        self.article._sab_supplierinfo_values = lambda: {**linked.values, 'price': 27.0}
        sync(self.selection)
        self.assertIs(self.article.odoo_supplierinfo_id, linked)
        self.assertEqual(linked.values['price'], 27.0)
        self.assertEqual(other.values['price'], 99.0)
        self.assertEqual(other.writes, 0)

    def test_reference_edit_cannot_overwrite_another_existing_identity(self):
        sync(self.selection)
        linked = self.article.odoo_supplierinfo_id
        self.article._sab_supplierinfo_values = lambda: {**linked.values, 'product_code': '0002'}
        other = self.model.create({**self.article._sab_supplierinfo_values(), 'price': 99.0})
        before = (dict(linked.values), dict(other.values), linked.writes, other.writes)
        with self.assertRaises(ValidationError):
            sync(self.selection)
        self.assertEqual((linked.values, other.values, linked.writes, other.writes), before)
        self.assertIs(self.article.odoo_supplierinfo_id, linked)

    def test_wrong_same_company_partner_or_product_pointer_is_not_repurposed(self):
        for field in ('partner_id', 'product_id'):
            with self.subTest(field=field):
                self.model.rows.clear()
                linked = self.model.create({**self.article._sab_supplierinfo_values(), field: 99})
                self.article.odoo_supplierinfo_id = linked
                before = dict(linked.values)
                with self.assertRaises(ValidationError):
                    sync(self.selection)
                self.assertEqual(linked.values, before)
                self.assertEqual(linked.writes, 0)
                self.assertIs(self.article.odoo_supplierinfo_id, linked)


if __name__ == '__main__':
    unittest.main()
