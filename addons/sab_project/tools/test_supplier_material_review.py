import ast
import math
from pathlib import Path
from types import SimpleNamespace
import unittest


class ValidationError(Exception):
    pass


def load_helper():
    path = Path(__file__).resolve().parents[1] / 'wizard/sab_supplier_assignment_wizard.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    method = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == '_material_review_values')
    scope = {'math': math, '_': lambda value: value, 'ValidationError': ValidationError}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), scope)
    return scope[method.name]


class SupplierMaterialReviewTests(unittest.TestCase):
    def setUp(self):
        self.plan = load_helper()
        self.product = SimpleNamespace(id=12)
        self.supplier = SimpleNamespace(id=21, net_purchase_price=7.5)
        self.old = SimpleNamespace(id=20, net_purchase_price=10.0)
        self.company = object()
        self.eligible = lambda product, company: [self.supplier] if product == self.product and company is self.company else []

    def line(self, supplier=None, price=10):
        return SimpleNamespace(odoo_product_id=self.product, supplier_product_id=supplier,
                               unit_purchase_price=price)

    def test_prefill_every_allocation_without_mutating_sources(self):
        rows = [self.line(), self.line(self.old)]
        plan = self.plan(rows, {12: self.supplier}, self.eligible, self.company)
        self.assertEqual(plan, [(row, {'supplier_product_id': 21, 'unit_purchase_price': 7.5}) for row in rows])
        self.assertIsNone(rows[0].supplier_product_id)
        self.assertEqual(rows[1].unit_purchase_price, 10)

    def test_unchanged_supplier_preserves_negotiated_zero(self):
        row = self.line(self.supplier, 0)
        self.assertEqual(self.plan([row], {12: self.supplier}, self.eligible, self.company), [])

    def test_new_zero_price_remains_explicit(self):
        self.supplier.net_purchase_price = 0
        self.assertEqual(self.plan([self.line()], {12: self.supplier}, self.eligible, self.company)[0][1]['unit_purchase_price'], 0)

    def test_missing_extra_or_empty_product_scope_is_rejected(self):
        for rows, selected in (([], {12: self.supplier}), ([self.line()], {}), ([self.line()], {12: self.supplier, 13: self.old})):
            with self.subTest(rows=rows, selected=selected), self.assertRaises(ValidationError):
                self.plan(rows, selected, self.eligible, self.company)

    def test_expired_or_foreign_supplier_rejected(self):
        for company in (self.company, object()):
            with self.subTest(company=company), self.assertRaises(ValidationError):
                self.plan([self.line()], {12: self.old}, self.eligible, company)

    def test_invalid_prices_rejected(self):
        for price in (-1, float('nan'), float('inf')):
            self.supplier.net_purchase_price = price
            with self.subTest(price=price), self.assertRaises(ValidationError):
                self.plan([self.line()], {12: self.supplier}, self.eligible, self.company)


class SupplierGroupReviewTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        import json
        path = Path(__file__).resolve().parents[1] / 'wizard/sab_supplier_assignment_wizard.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        names = {'_material_review_group_fingerprint', '_material_review_group_selection'}
        methods = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        self.assertEqual(len(methods), 2)
        def fingerprint(rows):
            return hashlib.sha256(json.dumps(sorted(rows, key=lambda r: r.get('id', 0)),
                sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=str).encode()).hexdigest()
        scope = {'fingerprint': fingerprint, '_': lambda value: value, 'ValidationError': ValidationError}
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), scope)
        self.select = scope['_material_review_group_selection']
        self.row = {'id': 42, 'kind': 'group', 'bom_id': 9, 'revision': 1,
                    'active': True, 'bom_state': 'released', 'purchase_release_state': 'released',
                    'lines': [{'id': 1, 'quantity': 2, 'supplier_product_id': 20, 'unit_purchase_price': 5}]}
        self.scopes = {'42': scope['_material_review_group_fingerprint'](self.row)}
        self.selection = {'12': [21, 7.5], '13': [22, 8.0]}

    def test_only_selected_product_for_exact_group(self):
        self.assertEqual(self.select(self.row, self.scopes, self.selection, [12]), {12: [21, 7.5]})

    def test_other_group_revision_does_not_invalidate_unchanged_rows(self):
        self.assertEqual(self.select(dict(self.row, revision=2), self.scopes, self.selection, [13]), {13: [22, 8.0]})

    def test_changed_allocation_or_status_rejected(self):
        for update in ({'lines': [{'id': 1, 'quantity': 3}]}, {'bom_state': 'draft'}, {'active': False}, {'purchase_release_state': 'draft'}):
            with self.subTest(update=update), self.assertRaises(ValidationError):
                self.select(dict(self.row, **update), self.scopes, self.selection, [12])

    def test_foreign_group_rejected(self):
        with self.assertRaises(ValidationError):
            self.select(dict(self.row, id=43), self.scopes, self.selection, [12])

    def test_missing_product_or_empty_scope_rejected(self):
        for products in ([], [99], [12, 99]):
            with self.subTest(products=products), self.assertRaises(ValidationError):
                self.select(self.row, self.scopes, self.selection, products)


if __name__ == '__main__':
    unittest.main()
