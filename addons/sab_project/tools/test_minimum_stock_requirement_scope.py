"""Isolated requirement scope regressions; ORM doubles, not an Odoo runtime."""
import importlib
from fractions import Fraction
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
import sys
import unittest

package = ModuleType('_sab_requirement_scope_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_requirement_scope')


class Record(NS):
    def ensure_one(self):
        return self

    def check_access(self, operation):
        if operation != 'read' or getattr(self, 'deny_read', False):
            raise PermissionError(operation)

    def _sab_expected_odoo_uom(self):
        return self.expected


class TestRequirementScope(unittest.TestCase):
    def setUp(self):
        self.env = NS(companies=NS(ids=[1, 2]))
        self.company = Record(id=1)
        self.unit = Record(id=20)
        self.product = Record(id=30, active=True, company_id=False, uom_id=self.unit)
        self.order = Record(id=40, company_id=self.company)
        self.bom = Record(id=50, order_id=self.order, state='released',
                          purchase_release_state='released', bom_scope='procurement')
        self.req = Record(id=60, env=self.env, state='open', optional=False,
                          odoo_purchase_line_id=False, purchase_order_line_id=False,
                          stock_movement_id=False, stock_movement_ids=[], bom_id=self.bom,
                          order_id=self.order, odoo_product_id=self.product, unit='pcs',
                          expected=self.unit, quantity='6.125')
        self.warehouse = self.make_warehouse(70, 80, 90)

    def make_warehouse(self, identity, location_id, incoming_id):
        location = Record(id=location_id, company_id=self.company, active=True, usage='internal')
        warehouse = Record(id=identity, company_id=self.company, active=True,
                           env=self.env, reception_steps='one_step', lot_stock_id=location)
        warehouse.in_type_id = Record(id=incoming_id, active=True, code='incoming',
                                      company_id=self.company, warehouse_id=warehouse,
                                      default_location_dest_id=location)
        return warehouse

    def resolve(self, warehouse=None):
        return m.resolve_unbound_requirement_scope(self.req, warehouse or self.warehouse)

    def reject_changes(self, changes):
        for record, field, value in changes:
            old = getattr(record, field)
            setattr(record, field, value)
            try:
                with self.subTest(field=field), self.assertRaises(ValueError):
                    self.resolve()
            finally:
                setattr(record, field, old)

    def test_explicit_warehouse_and_exact_quantity(self):
        row = self.resolve()
        self.assertEqual(row, m.RequirementScopeCandidate(m.Scope(1, 70, 30, 20), 60, 90, Fraction(49, 8)))
        other = self.resolve(self.make_warehouse(71, 81, 91))
        self.assertEqual(other.scope.warehouse_id, 71)
        self.assertEqual(other.incoming_type_id, 91)
        self.assertFalse(hasattr(row, 'shortage'))

    def test_missing_warehouse_is_not_inferred(self):
        with self.assertRaises(ValueError):
            m.resolve_unbound_requirement_scope(self.req, False)

    def test_only_open_mandatory_released_demand(self):
        self.reject_changes([(self.req, 'state', 'ordered'), (self.req, 'optional', True),
                             (self.bom, 'state', 'draft'), (self.bom, 'purchase_release_state', 'draft'),
                             (self.bom, 'bom_scope', 'cabinet'), (self.bom, 'order_id', Record(id=41))])

    def test_any_visible_history_blocks_assignment(self):
        self.reject_changes([(self.req, 'odoo_purchase_line_id', Record(id=1, state='cancel')),
                             (self.req, 'purchase_order_line_id', Record(id=2)),
                             (self.req, 'stock_movement_id', Record(id=3)),
                             (self.req, 'stock_movement_ids', [Record(id=4)])])

    def test_company_is_from_order_not_default_environment(self):
        self.env.company = Record(id=2)
        self.assertEqual(self.resolve().scope.company_id, 1)
        self.reject_changes([(self.warehouse, 'company_id', Record(id=2)),
                             (self.order, 'company_id', Record(id=2)),
                             (self.product, 'company_id', Record(id=2)),
                             (self.env, 'companies', NS(ids=[2]))])

    def test_location_route_and_active_checks(self):
        location, incoming = self.warehouse.lot_stock_id, self.warehouse.in_type_id
        self.reject_changes([(self.warehouse, 'reception_steps', 'two_steps'),
                             (self.warehouse, 'active', False), (location, 'active', False),
                             (location, 'usage', 'supplier'), (location, 'company_id', Record(id=2)),
                             (incoming, 'active', False), (incoming, 'code', 'internal'),
                             (incoming, 'company_id', Record(id=2)),
                             (incoming, 'warehouse_id', Record(id=71)),
                             (incoming, 'default_location_dest_id', Record(id=81))])

    def test_product_and_units(self):
        for unit in ('pcs', 'm', 'kg'):
            self.req.unit = unit
            self.assertEqual(self.resolve().required, Fraction(49, 8))
        self.reject_changes([(self.req, 'unit', 'flat'), (self.req, 'unit', 'pack'),
                             (self.product, 'uom_id', Record(id=21)), (self.product, 'active', False),
                             (self.req, 'odoo_product_id', False)])

    def test_invalid_quantity(self):
        self.reject_changes([(self.req, 'quantity', value) for value in (0, -1, True, float('nan'), 'x')])

    def test_read_permissions_and_env(self):
        for record in (self.req, self.bom, self.order, self.company, self.warehouse,
                       self.product, self.unit, self.warehouse.lot_stock_id, self.warehouse.in_type_id):
            record.deny_read = True
            with self.subTest(record=record.id), self.assertRaises(PermissionError):
                self.resolve()
            record.deny_read = False
        self.reject_changes([(self.warehouse, 'env', NS(companies=NS(ids=[1])))])


if __name__ == '__main__':
    unittest.main(verbosity=2)
