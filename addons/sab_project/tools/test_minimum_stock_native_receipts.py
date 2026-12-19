"""Isolated ORM-double tests; not an Odoo runtime or access-rule test."""
import importlib
from fractions import Fraction
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys
import unittest

package = ModuleType('_sab_receipt_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_native_receipts')


class Record(SimpleNamespace):
    def ensure_one(self):
        return self

    def check_access(self, operation):
        if operation != 'read' or getattr(self, 'deny_read', False):
            raise PermissionError(operation)

    def _has_common_reference(self, other):
        return self.reference == other.reference


class SearchModel:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def search(self, domain, **kwargs):
        self.calls.append((domain, kwargs))
        return self.rows


class Environment(dict):
    companies = SimpleNamespace(ids=[1, 2])


class TestNativeReceiptAdapter(unittest.TestCase):
    def setUp(self):
        self.company = Record(id=1)
        self.other = Record(id=2)
        self.root = Record(id=10, company_id=self.company, usage='internal')
        self.bin = Record(id=11, company_id=self.company, usage='internal')
        self.vendor = Record(id=12, usage='supplier', company_id=False)
        self.unit = Record(id=20, factor=1, reference=20)
        self.box = Record(id=21, factor=6, reference=20)
        self.env = Environment()
        self.warehouse = Record(id=30, company_id=self.company, env=self.env,
                                reception_steps='one_step', lot_stock_id=self.root)
        self.product = Record(id=40, company_id=False, env=self.env, uom_id=self.unit)
        self.picking_type = Record(id=50, code='incoming', warehouse_id=self.warehouse)
        self.order = Record(id=60, company_id=self.company, state='purchase',
                            picking_type_id=self.picking_type)
        self.line = Record(id=70, order_id=self.order, product_id=self.product,
                           product_qty=100, qty_received=97)
        self.env['stock.location'] = SearchModel(SimpleNamespace(ids=[10, 11]))
        self.move = self.make_move(80, 4)
        self.env['stock.move'] = SearchModel([self.move])

    def make_move(self, identity, quantity):
        return Record(id=identity, company_id=self.company, product_id=self.product,
                      purchase_line_id=self.line, state='assigned', location_id=self.vendor,
                      location_dest_id=self.bin, location_final_id=False, move_dest_ids=[],
                      picking_type_id=self.picking_type, product_uom=self.unit,
                      product_uom_qty=quantity, quantity=2)

    def read(self):
        return m.read_confirmed_native_receipts(self.warehouse, self.product)

    def test_domain_uses_explicit_company_product_and_internal_destination(self):
        self.read()
        loc_domain, _ = self.env['stock.location'].calls[0]
        self.assertIn(('id', 'child_of', 10), loc_domain)
        self.assertIn(('company_id', '=', 1), loc_domain)
        domain, options = self.env['stock.move'].calls[0]
        for predicate in [('company_id', '=', 1), ('product_id', '=', 40),
                          ('location_dest_id', 'in', [10, 11]),
                          ('location_id.usage', '=', 'supplier'),
                          ('purchase_line_id.order_id.state', '=', 'purchase'),
                          ('state', 'in', m.OPEN_MOVE_STATES)]:
            self.assertIn(predicate, domain)
        self.assertEqual(options, {'order': 'id'})

    def test_partial_backorder_uses_move_demand_not_po_or_picked_quantity(self):
        row, = self.read()
        self.assertEqual(row, m.Incoming(m.Scope(1, 30, 40, 20), 'native', 80, 4))
        self.env['stock.move'].rows = []
        self.assertEqual(self.read(), ())  # no replacement inferred from qty_received

    def test_separate_backorders_and_exact_package_conversion(self):
        second = self.make_move(81, '0.125')
        second.product_uom = self.box
        self.env['stock.move'].rows.append(second)
        rows = self.read()
        self.assertEqual([r.source_id for r in rows], [80, 81])
        self.assertEqual(sum(r.remaining for r in rows), Fraction(19, 4))

    def test_duplicate_move_rejected(self):
        self.env['stock.move'].rows.append(self.move)
        with self.assertRaises(ValueError):
            self.read()

    def test_terminal_or_draft_move_rejected_if_query_returns_it(self):
        for state in ('done', 'cancel', 'draft'):
            self.move.state = state
            with self.subTest(state=state), self.assertRaises(ValueError):
                self.read()

    def test_unconfirmed_or_cancelled_order_rejected(self):
        for state in ('draft', 'sent', 'to approve', 'cancel'):
            self.order.state = state
            with self.subTest(state=state), self.assertRaises(ValueError):
                self.read()

    def test_other_company_or_product_rejected(self):
        self.move.company_id = self.other
        with self.assertRaises(ValueError):
            self.read()
        self.move.company_id = self.company
        self.line.product_id = Record(id=99)
        with self.assertRaises(ValueError):
            self.read()

    def test_return_and_foreign_destination_rejected(self):
        self.move.location_id, self.move.location_dest_id = self.bin, self.vendor
        with self.assertRaises(ValueError):
            self.read()
        self.move.location_id = self.vendor
        self.move.location_dest_id = Record(id=99, usage='internal', company_id=self.company)
        with self.assertRaises(ValueError):
            self.read()

    def test_multistep_and_chain_require_explicit_reconciliation(self):
        self.warehouse.reception_steps = 'two_steps'
        with self.assertRaises(ValueError):
            self.read()
        self.assertEqual(self.env['stock.move'].calls, [])
        self.warehouse.reception_steps = 'one_step'
        self.move.move_dest_ids = [Record(state='confirmed')]
        with self.assertRaises(ValueError):
            self.read()

    def test_unit_mismatch_invalid_factor_and_negative_demand_rejected(self):
        self.box.reference = 99
        self.move.product_uom = self.box
        with self.assertRaises(ValueError):
            self.read()
        self.box.reference = 20
        self.box.factor = 0
        with self.assertRaises(ValueError):
            self.read()
        self.box.factor = 6
        self.move.product_uom_qty = -1
        with self.assertRaises(ValueError):
            self.read()

    def test_unauthorized_company_or_access_not_bypassed(self):
        self.env.companies = SimpleNamespace(ids=[2])
        with self.assertRaises(ValueError):
            self.read()
        self.env.companies = SimpleNamespace(ids=[1])
        self.line.deny_read = True
        with self.assertRaises(PermissionError):
            self.read()
        self.line.deny_read = False
        self.product.env = Environment()
        with self.assertRaises(ValueError):
            self.read()


if __name__ == '__main__':
    unittest.main(verbosity=2)
