"""Isolated RFQ adapter regressions using ORM doubles, not an Odoo runtime."""
import importlib
from fractions import Fraction
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
import sys
import unittest

package = ModuleType('_sab_rfq_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_native_rfqs')


class Record(NS):
    def ensure_one(self):
        return self

    def check_access(self, operation):
        if operation != 'read' or getattr(self, 'deny_read', False):
            raise PermissionError(operation)

    def _has_common_reference(self, other):
        return self.reference == other.reference


class Search:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def search(self, domain, **kwargs):
        self.calls.append((domain, kwargs))
        return self.rows


class Env(dict):
    companies = NS(ids=[1, 2])


class TestRFQCommitments(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.company = Record(id=1)
        self.root = Record(id=10, company_id=self.company, usage='internal')
        self.unit = Record(id=20, factor=1, reference=20)
        self.box = Record(id=21, factor=6, reference=20)
        self.warehouse = Record(id=30, company_id=self.company, env=self.env,
                                reception_steps='one_step', lot_stock_id=self.root)
        self.product = Record(id=40, company_id=False, env=self.env, uom_id=self.unit)
        self.picking = Record(id=50, code='incoming', warehouse_id=self.warehouse,
                              default_location_dest_id=self.root)
        self.order = Record(id=60, company_id=self.company, state='draft',
                            picking_type_id=self.picking, dest_address_id=False)
        self.line = self.make_line(70)
        self.env['stock.location'] = Search(NS(ids=[10]))
        self.env['purchase.order.line'] = Search([self.line])

    def make_line(self, identity):
        return Record(id=identity, order_id=self.order, product_id=self.product,
                      display_type=False, qty_received=0, move_ids=[],
                      product_uom_id=self.box, product_qty='0.125',
                      sab_purchase_requirement_id=False)

    def bind(self):
        self.requirement = Record(id=80, optional=False, state='open',
                                  odoo_product_id=self.product, order_id=Record(company_id=self.company),
                                  odoo_purchase_line_id=self.line)
        self.line.sab_purchase_requirement_id = self.requirement

    def read(self):
        return m.read_native_rfq_commitments(self.warehouse, self.product)

    def test_exact_quantity_and_distinct_commitment_type(self):
        row, = self.read()
        self.assertEqual(row, m.RFQCommitment(m.Scope(1, 30, 40, 20), 70, 60, None, Fraction(3, 4)))
        self.assertFalse(hasattr(row, 'remaining'))

    def test_domain_explicit_scope_and_states(self):
        self.read()
        domain, options = self.env['purchase.order.line'].calls[0]
        for predicate in [('order_id.company_id', '=', 1), ('product_id', '=', 40),
                          ('order_id.picking_type_id.warehouse_id', '=', 30),
                          ('order_id.picking_type_id.code', '=', 'incoming'),
                          ('order_id.dest_address_id', '=', False),
                          ('display_type', '=', False), ('order_id.state', 'in', m.OPEN_RFQ_STATES)]:
            self.assertIn(predicate, domain)
        self.assertEqual(options, {'order': 'id'})

    def test_open_states_and_terminal_rejection(self):
        for state in m.OPEN_RFQ_STATES:
            self.order.state = state
            self.assertEqual(len(self.read()), 1)
        for state in ('purchase', 'cancel'):
            self.order.state = state
            with self.assertRaises(ValueError):
                self.read()

    def test_bound_requirement_and_duplicate_binding(self):
        self.bind()
        self.assertEqual(self.read()[0].requirement_id, 80)
        other = self.make_line(71)
        other.sab_purchase_requirement_id = self.requirement
        self.env['purchase.order.line'].rows.append(other)
        with self.assertRaises(ValueError):
            self.read()

    def test_requirement_scope_optional_and_backlink(self):
        self.bind()
        for field, value in [('optional', True), ('state', 'cancel'),
                             ('odoo_product_id', Record(id=99)),
                             ('order_id', Record(company_id=Record(id=2))),
                             ('odoo_purchase_line_id', Record(id=99))]:
            original = getattr(self.requirement, field)
            setattr(self.requirement, field, value)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.read()
            setattr(self.requirement, field, original)

    def test_other_company_warehouse_or_product(self):
        for obj, field, value in [(self.order, 'company_id', Record(id=2)),
                                  (self.picking, 'warehouse_id', Record(id=99)),
                                  (self.line, 'product_id', Record(id=99))]:
            original = getattr(obj, field)
            setattr(obj, field, value)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.read()
            setattr(obj, field, original)

    def test_route_destination_and_multistep(self):
        self.order.dest_address_id = Record(id=90)
        with self.assertRaises(ValueError):
            self.read()
        self.order.dest_address_id = False
        self.picking.default_location_dest_id = Record(id=99, usage='internal', company_id=self.company)
        with self.assertRaises(ValueError):
            self.read()
        self.warehouse.reception_steps = 'two_steps'
        with self.assertRaises(ValueError):
            self.read()

    def test_physical_receipt_history_rejected(self):
        self.line.qty_received = 1
        with self.assertRaises(ValueError):
            self.read()
        self.line.qty_received = 0
        for state in ('draft', 'assigned', 'done'):
            self.line.move_ids = [Record(state=state)]
            with self.assertRaises(ValueError):
                self.read()
        self.line.move_ids = [Record(state='cancel')]
        self.assertEqual(len(self.read()), 1)

    def test_invalid_quantity_or_unit(self):
        self.box.reference = 99
        with self.assertRaises(ValueError):
            self.read()
        self.box.reference = 20
        self.box.factor = 0
        with self.assertRaises(ValueError):
            self.read()
        self.box.factor = 6
        for quantity in (-1, float('nan'), True):
            self.line.product_qty = quantity
            with self.assertRaises(ValueError):
                self.read()

    def test_duplicate_and_zero_quantity(self):
        self.line.product_qty = 0
        self.assertEqual(self.read()[0].quantity, 0)
        self.env['purchase.order.line'].rows.append(self.line)
        with self.assertRaises(ValueError):
            self.read()

    def test_access_and_company_not_bypassed(self):
        self.bind()
        self.requirement.deny_read = True
        with self.assertRaises(PermissionError):
            self.read()
        self.requirement.deny_read = False
        self.env.companies = NS(ids=[2])
        with self.assertRaises(ValueError):
            self.read()
        self.env.companies = NS(ids=[1])
        self.product.env = Env()
        with self.assertRaises(ValueError):
            self.read()


if __name__ == '__main__':
    unittest.main(verbosity=2)
