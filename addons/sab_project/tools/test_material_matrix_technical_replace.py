"""Isolated exercise of the real replacement action; no Odoo runtime."""
import ast
import math
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import unittest


class ValidationError(Exception):
    pass


class Product:
    def __init__(self, id, **kw):
        self.__dict__.update(dict(id=id, active=True, type='consu', sab_is_montage_time=False,
                                  company_id=False, uom_id=1), **kw)
    def exists(self):
        return self
    def check_access(self, mode):
        pass


class Lines:
    def __init__(self):
        self.bom_id = SimpleNamespace(order_id=SimpleNamespace(company_id=8))
        self.rows = [{'id': 1, 'odoo_product_id': 10, 'quantity': 6},
                     {'id': 3, 'odoo_product_id': 10, 'quantity': 6}]
        self.writes = []
    def _sab_matrix_replacement_snapshot(self):
        return self.rows
    def write(self, vals):
        self.writes.append(vals)


def load_action():
    source = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_edit.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'MatrixTechnicalReplace')
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == 'action_apply')
    @contextmanager
    def audit(env, boms, reason):
        env.audit.append(reason)
        yield
    namespace = {'_': lambda value: value, 'math': math, 'ValidationError': ValidationError,
                 '_engineer': lambda env: env.engineer(), '_technical_edit': audit}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), 'exec'), namespace)
    return namespace[method.name]


class TechnicalReplacementTests(unittest.TestCase):
    def setUp(self):
        self.lines = Lines()
        self.source = Product(10)
        self.target = Product(11)
        self.audit = []
        self.wizard = SimpleNamespace(ensure_one=lambda: None, check_access=lambda mode: None,
            env=SimpleNamespace(engineer=lambda: None, audit=self.audit), line_ids=self.lines,
            source_fingerprint=[dict(row) for row in self.lines.rows], matrix_scope=False, product_id=self.target,
            unit_purchase_price=17.0, reason=' Geprüfter Ersatz ', operation='replace')
        class Env(SimpleNamespace):
            def __getitem__(self, key):
                return SimpleNamespace(browse=lambda id: self.source)
        self.wizard.env = Env(engineer=lambda: None, audit=self.audit, source=self.source)
        self.action = load_action()

    def test_exact_change_drops_stale_identity_and_supplier_but_not_quantity(self):
        self.assertEqual(self.action(self.wizard), {'type': 'ir.actions.act_window_close'})
        self.assertEqual(self.lines.writes, [{'odoo_product_id': 11, 'product_id': False,
            'supplier_product_id': False, 'unit_purchase_price': 17.0}])
        self.assertEqual(self.audit, ['Technik: Sammelaustausch: Geprüfter Ersatz'])

    def test_stale_selection_rejected(self):
        self.lines.rows[0]['quantity'] = 7
        with self.assertRaises(ValidationError): self.action(self.wizard)
        self.assertFalse(self.lines.writes)

    def test_invalid_price_or_reason_rejected(self):
        for price in (0, -1, float('nan'), float('inf')):
            with self.subTest(price=price):
                self.wizard.unit_purchase_price = price
                with self.assertRaises(ValidationError): self.action(self.wizard)
        self.wizard.unit_purchase_price = 17
        self.wizard.reason = '  '
        with self.assertRaises(ValidationError): self.action(self.wizard)
        self.assertFalse(self.lines.writes)

    def test_incompatible_article_rejected(self):
        for kw in ({'active': False}, {'type': 'service'}, {'sab_is_montage_time': True},
                   {'company_id': 9}, {'uom_id': 2}):
            with self.subTest(kw=kw):
                self.wizard.product_id = Product(11, **kw)
                with self.assertRaises(ValidationError): self.action(self.wizard)
        self.wizard.product_id = self.source
        with self.assertRaises(ValidationError): self.action(self.wizard)
        self.assertFalse(self.lines.writes)

    def test_role_check_precedes_mutation(self):
        def deny(): raise PermissionError('role')
        self.wizard.env.engineer = deny
        with self.assertRaises(PermissionError): self.action(self.wizard)
        self.assertFalse(self.lines.writes)


if __name__ == '__main__':
    unittest.main()
