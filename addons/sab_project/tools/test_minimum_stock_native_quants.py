"""Isolated native quant regressions; ORM doubles, no Odoo runtime."""
import importlib
from fractions import Fraction
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
import sys
import unittest

package = ModuleType('_sab_native_quant_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_native_quants')


class Record(NS):
    def ensure_one(self):
        return self

    def check_access(self, operation):
        if operation != 'read' or getattr(self, 'deny_read', False):
            raise PermissionError(operation)


class Rows(list):
    @property
    def ids(self):
        return [row.id for row in self]


class Model:
    def __init__(self, rows):
        self.rows = Rows(rows)
        self.domain = None
        self.context = None

    def with_context(self, **context):
        self.context = context
        return self

    def search(self, domain, **kwargs):
        self.domain = domain
        return self.rows


class Env(dict):
    companies = NS(ids=[1, 2])
    company = Record(id=2)


class TestNativeQuantEvidence(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.company = Record(id=1)
        self.root = Record(id=10, active=True, usage='internal', company_id=self.company)
        self.child = Record(id=11, active=True, usage='internal', company_id=self.company)
        self.product = Record(id=20, env=self.env, active=True, is_storable=True,
                              company_id=False, uom_id=Record(id=30))
        self.warehouse = Record(id=40, env=self.env, active=True, company_id=self.company,
                                lot_stock_id=self.root)
        self.env['stock.location'] = Model([self.root, self.child])
        self.env['stock.quant'] = Model([self.quant(50, self.root, '8.125', '2.25'),
                                        self.quant(51, self.child, '-1.125', '0.75')])

    def quant(self, identity, location, quantity, reserved):
        return Record(id=identity, location_id=location, company_id=self.company,
                      product_id=self.product, owner_id=False, quantity=quantity,
                      reserved_quantity=reserved)

    def read(self):
        return m.read_native_quant_evidence(self.warehouse, self.product)

    def test_exact_signed_totals_and_identity(self):
        result = self.read()
        self.assertEqual(result, m.QuantEvidence(m.Scope(1, 40, 20, 30), (50, 51),
                                                Fraction(7), Fraction(3), Fraction(4)))

    def test_explicit_domain_excludes_consignment_and_other_scopes(self):
        self.read()
        self.assertEqual(self.env['stock.location'].context, {'active_test': False})
        self.assertEqual(self.env['stock.location'].domain, [
            ('id', 'child_of', 10), ('usage', '=', 'internal'), ('company_id', '=', 1)])
        self.assertEqual(self.env['stock.quant'].domain, [
            ('location_id', 'in', [10, 11]), ('company_id', '=', 1),
            ('product_id', '=', 20), ('owner_id', '=', False)])

    def test_negative_available_not_clamped(self):
        self.env['stock.quant'].rows = Rows([self.quant(50, self.root, '-2', '1')])
        self.assertEqual(self.read().native_free, -3)

    def test_empty_visible_quants(self):
        self.env['stock.quant'].rows.clear()
        self.assertEqual(self.read().quant_ids, ())
        self.assertEqual(self.read().native_free, 0)

    def test_duplicate_quant_rejected(self):
        self.env['stock.quant'].rows.append(self.env['stock.quant'].rows[0])
        with self.assertRaises(ValueError):
            self.read()

    def test_wrong_scope_rejected_even_if_search_returns_row(self):
        quant = self.env['stock.quant'].rows[0]
        for field, value in [('company_id', Record(id=2)), ('product_id', Record(id=21)),
                             ('owner_id', Record(id=3)), ('location_id', Record(id=99))]:
            old = getattr(quant, field)
            setattr(quant, field, value)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.read()
            setattr(quant, field, old)

    def test_archived_stock_and_invalid_numbers_rejected(self):
        self.child.active = False
        with self.assertRaises(ValueError):
            self.read()
        self.child.active = True
        quant = self.env['stock.quant'].rows[0]
        for field, value in [('quantity', 'NaN'), ('quantity', True), ('reserved_quantity', '-1')]:
            old = getattr(quant, field)
            setattr(quant, field, value)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.read()
            setattr(quant, field, old)

    def test_read_permission_checked(self):
        for record in (self.warehouse, self.product, self.company, self.root,
                       self.product.uom_id, self.env['stock.quant'].rows[0], self.child):
            record.deny_read = True
            with self.subTest(record=record.id), self.assertRaises(PermissionError):
                self.read()
            record.deny_read = False

    def test_nonstorable_and_hidden_root_rejected(self):
        self.product.is_storable = False
        with self.assertRaises(ValueError):
            self.read()
        self.product.is_storable = True
        self.env['stock.location'].rows.remove(self.root)
        with self.assertRaises(ValueError):
            self.read()


if __name__ == '__main__':
    unittest.main(verbosity=2)
