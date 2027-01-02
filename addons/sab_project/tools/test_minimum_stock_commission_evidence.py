"""Exercise the actual read-only native commission adapter with synthetic records."""
import ast
from fractions import Fraction as F
from pathlib import Path
from types import SimpleNamespace as Record
import unittest


class Records(list):
    @property
    def ids(self):
        return [r.id for r in self]

    def with_context(self, **kw):
        return self


class Environment(dict):
    def ref(self, name):
        if name != 'stock.stock_location_production':
            raise AssertionError(name)
        raise ValueError('External ID not found in the system: ' + name)


class CommissionEvidence(unittest.TestCase):
    def setUp(self):
        company, unit = Record(id=1), Record(id=2)
        self.product = Record(id=3, uom_id=unit)
        root = Record(id=4, usage='internal', company_id=company)
        self.env = Environment({'stock.move': Records()})
        self.env.destination = Record(id=5, usage='production', company_id=False,
                                      check_access=lambda mode: None)
        self.warehouse = Record(id=6, env=self.env, company_id=company, lot_stock_id=root)
        self.owner = Record(id=7, bom_id=Record(id=8), project_id=Record(id=9),
                            source_cabinet_bom_id=Record(id=10))
        operation = Record(code='internal', warehouse_id=self.warehouse, company_id=company)
        picking = Record(sab_is_suite_commissioning=True, state='done', company_id=company,
                         picking_type_id=operation, sab_procurement_bom_id=self.owner.bom_id,
                         location_id=root, location_dest_id=self.env.destination,
                         check_access=lambda mode: None)
        self.move = Record(id=11, state='done', company_id=company, product_id=self.product,
                           picking_id=picking, picking_type_id=operation,
                           sab_purchase_requirement_id=self.owner, sab_project_id=self.owner.project_id,
                           sab_procurement_bom_id=self.owner.bom_id,
                           sab_source_cabinet_bom_id=self.owner.source_cabinet_bom_id,
                           location_id=root, location_dest_id=self.env.destination, product_uom=unit,
                           purchase_line_id=False, origin_returned_move_id=False,
                           move_orig_ids=False, move_dest_ids=False, restrict_partner_id=False,
                           scrap_id=False, quantity=6)
        self.moves = Records([self.move])
        self.related = Records()
        self.domains = []
        source = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_native_ordering.py'
        tree = ast.parse(source.read_text())
        method = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                      and n.name == '_verified_native_commissions')
        scope = {'Fraction': F, '_quantity': lambda x: F(str(x)), '_complete': self.complete}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), 'exec'), scope)
        self.verify = scope[method.name]

    def complete(self, model, domain):
        self.domains.append(domain)
        return self.related if ('origin_returned_move_id', 'in', self.moves.ids) in domain else self.moves

    def verify_quantity(self, quantity=6):
        return self.verify(self.warehouse, self.product, {self.owner.id: self.owner},
                           {self.owner.id: F(quantity)})

    def test_exact_native_scope_and_quantity(self):
        self.assertEqual(self.verify_quantity(), {(11, 7): F(6)})
        self.assertIn(('company_id', '=', 1), self.domains[0])
        self.assertIn(('product_id', '=', 3), self.domains[0])
        self.assertIn(('origin_returned_move_id', 'in', [11]), self.domains[1])

    def test_no_moves_requires_no_commissioned_quantity(self):
        self.moves.clear()
        self.assertEqual(self.verify_quantity(0), {})
        with self.assertRaises(ValueError):
            self.verify_quantity(6)

    def test_wrong_owner_scope_route_or_uom(self):
        for field, value in (('sab_purchase_requirement_id', Record(id=99)),
                             ('sab_project_id', Record(id=99)),
                             ('sab_source_cabinet_bom_id', Record(id=99)),
                             ('location_id', Record(id=99)), ('product_uom', Record(id=99)),
                             ('purchase_line_id', Record(id=99)), ('state', 'assigned')):
            with self.subTest(field=field):
                original = getattr(self.move, field)
                setattr(self.move, field, value)
                try:
                    with self.assertRaises(ValueError):
                        self.verify_quantity()
                finally:
                    setattr(self.move, field, original)

    def test_related_return_and_duplicate_evidence_rejected(self):
        self.related.append(Record(id=12))
        with self.assertRaises(ValueError):
            self.verify_quantity()
        self.related.clear()
        self.moves.append(self.move)
        with self.assertRaises(ValueError):
            self.verify_quantity()

    def test_native_total_must_match_journal(self):
        for expected in (0, 5, 7):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                self.verify_quantity(expected)

    def test_company_specific_historical_destination(self):
        destination = Record(id=20, usage='production', company_id=self.warehouse.company_id,
                             check_access=lambda mode: None)
        self.move.picking_id.location_dest_id = destination
        self.move.location_dest_id = destination
        self.assertEqual(self.verify_quantity(), {(11, 7): F(6)})

    def test_inconsistent_or_invalid_destination_rejected(self):
        for picking_location, move_location in (
                (False, self.env.destination),
                (self.env.destination, Record(id=20)),
                (Record(id=21, usage='internal', company_id=False, check_access=lambda mode: None), None),
                (Record(id=22, usage='production', company_id=Record(id=99), check_access=lambda mode: None), None)):
            with self.subTest(picking_location=picking_location):
                self.move.picking_id.location_dest_id = picking_location
                self.move.location_dest_id = picking_location if move_location is None else move_location
                with self.assertRaises(ValueError):
                    self.verify_quantity()

    def test_destination_access_checked(self):
        def denied(mode):
            raise PermissionError(mode)
        self.env.destination.check_access = denied
        with self.assertRaises(PermissionError):
            self.verify_quantity()


if __name__ == '__main__':
    unittest.main()
