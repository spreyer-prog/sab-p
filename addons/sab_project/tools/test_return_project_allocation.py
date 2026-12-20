"""Isolated execution of the actual return allocation and replay guard."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class ValidationError(Exception):
    pass


class Rows(list):
    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))

    def __getattr__(self, field):
        assert len(self) == 1, (field, len(self))
        return getattr(self[0], field)


class Store:
    def __init__(self, rows=()):
        self.rows = Rows(rows)
        self.created = []

    def sudo(self):
        return self

    def search(self, domain):
        def matches(row):
            for field, op, value in domain:
                actual = getattr(row, field)
                if op == '=' and actual != value:
                    return False
                if op == '!=' and actual == value:
                    return False
                if op == 'in' and actual not in value:
                    return False
            return True
        return self.rows.filtered(matches)

    def search_count(self, domain):
        return len(self.search(domain))

    def create(self, vals):
        self.created.append(vals)
        self.rows.append(NS(**vals))


class Requirement:
    id = 9
    unit = 'pcs'
    product_id = NS(id=42)
    project_id = NS(id=10)
    project_reserved_quantity = 6

    def invalidate_recordset(self, fields=None):
        pass


def load_actual_class():
    source = Path(__file__).resolve().parents[1] / 'models/sab_odoo_stock_bridge_fix.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    namespace = {'ValidationError': ValidationError, '_': lambda message: message}
    cls.bases = [ast.Name(id='object', ctx=ast.Load())]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(source), 'exec'), namespace)
    return namespace[cls.name]


class ReturnAllocationTest(unittest.TestCase):
    def setUp(self):
        self.req = Requirement()
        self.product = NS(id=42)
        self.origin = NS(id=1, sab_purchase_requirement_id=self.req, quantity=6,
                         purchase_line_id=NS(sab_material_allocation_tracked=False))
        self.move = self.make_move(2, 2)
        self.stock = Store()
        self.events = Store()
        self.picking = load_actual_class()()
        self.picking.env = {'stock.move': self.stock, 'sab.stock.movement': self.events}
        self.picking._sab_move_quantity_in_requirement_uom = lambda move, requirement: move.quantity
        self.project_share = 4
        self.picking._sab_receipt_project_assignment = self.resolve_share
        self.released = []
        self.picking._sab_create_bridge_movement = lambda **vals: self.released.append(vals['quantity'])

    def resolve_share(self, *args, require_known=False):
        if require_known and self.project_share is None:
            raise ValidationError('Neue Projektlieferung ohne nachgewiesene Lagerzuordnung.')
        return self.project_share

    def make_move(self, identity, quantity):
        return NS(id=identity, quantity=quantity, sab_purchase_requirement_id=self.req,
                  origin_returned_move_id=self.origin, product_id=self.product,
                  location_dest_id=NS(usage='supplier'), _is_purchase_return=lambda: True,
                  picking_id=NS(id=identity, name='RETURN'), state='done')

    def add_prior(self, qty, release):
        prior = self.make_move(3, qty)
        prior.origin_returned_move_id = self.origin.id
        self.stock.rows.append(prior)
        self.events.rows.append(NS(odoo_stock_move_id=prior.id, odoo_bridge_event='return_issue',
                                   movement_type='issue', quantity=qty, purchase_requirement_id=False,
                                   odoo_product_id=self.product, unit=self.req.unit))
        if release:
            self.events.rows.append(NS(odoo_stock_move_id=prior.id, odoo_bridge_event='return_release',
                                       movement_type='release', quantity=release, purchase_requirement_id=self.req,
                                       odoo_product_id=self.product, unit=self.req.unit))

    def allocate(self, qty):
        return self.picking._sab_return_project_quantity(self.move, self.req, qty)

    def test_free_share(self):
        self.assertEqual(self.allocate(2), 0)

    def test_mixed_share(self):
        self.assertEqual(self.allocate(3), 1)

    def test_fully_free_receipt(self):
        self.project_share = 0
        self.assertEqual(self.allocate(6), 0)

    def test_all_project(self):
        self.project_share = 6
        self.assertEqual(self.allocate(2), 2)

    def test_repeat_returns_consume_free_share_once(self):
        self.add_prior(1, 0)
        self.assertEqual(self.allocate(2), 1)

    def test_preexisting_mixed_return(self):
        self.add_prior(3, 1)
        self.assertEqual(self.allocate(2), 2)
        with self.assertRaises(ValidationError):
            self.allocate(4)

    def test_missing_project_reservation(self):
        self.req.project_reserved_quantity = 0
        with self.assertRaises(ValidationError):
            self.allocate(3)

    def test_legacy_unknown(self):
        self.project_share = None
        self.assertEqual(self.allocate(2), 2)

    def test_tracked_unknown_split_is_not_legacy(self):
        self.origin.purchase_line_id.sab_material_allocation_tracked = True
        self.project_share = None
        with self.assertRaisesRegex(ValidationError, 'nachgewiesene Lagerzuordnung'):
            self.allocate(2)
        with self.assertRaisesRegex(ValidationError, 'nachgewiesene Lagerzuordnung'):
            self.picking._sab_bridge_done_purchase_move(self.move)
        self.assertFalse(self.released or self.events.created)

    def test_tracked_known_free_split(self):
        self.origin.purchase_line_id.sab_material_allocation_tracked = True
        self.assertEqual(self.allocate(2), 0)
        self.assertEqual(self.allocate(3), 1)

    def test_wrong_requirement(self):
        self.origin.sab_purchase_requirement_id = NS(id=123)
        with self.assertRaises(ValidationError):
            self.allocate(2)

    def test_missing_previous_issue(self):
        self.add_prior(2, 0)
        self.events.rows.clear()
        with self.assertRaises(ValidationError):
            self.allocate(2)

    def test_free_issue_and_replay(self):
        self.picking._sab_bridge_done_purchase_move(self.move)
        self.assertEqual(self.released, [])
        self.assertEqual(len(self.events.created), 1)
        self.assertFalse(self.events.created[0]['project_id'])
        # The second bridge invocation must not reconsider the allocation.
        self.project_share = 6
        self.picking._sab_bridge_done_purchase_move(self.move)
        self.assertEqual(self.released, [])
        self.assertEqual(len(self.events.created), 1)

    def test_project_issue(self):
        self.move.quantity = 3
        self.picking._sab_bridge_done_purchase_move(self.move)
        self.assertEqual(self.released, [1])
        self.assertFalse(self.events.created[0]['project_id'])


if __name__ == '__main__':
    unittest.main()
