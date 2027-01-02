"""Exercise the actual draft review method without an Odoo runtime."""
import ast
from pathlib import Path
import unittest
from types import SimpleNamespace


SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_cabinet_delivery.py'


class Record(SimpleNamespace):
    def check_access(self, mode):
        if mode != 'read':
            raise AssertionError('Draft review may not write')

    def with_company(self, company):
        return self


class Records(list):
    def mapped(self, path):
        return Records([v for rec in self for v in [getattr(rec, path)] if v])

    def __or__(self, other):
        return Records(self + other)

    @property
    def sab_dispatch_production_id(self):
        return [r.sab_dispatch_production_id for r in self]

    @property
    def product_id(self):
        return self[0].product_id

    def filtered(self, predicate):
        return Records([r for r in self if predicate(r)])


class MaterialLines:
    def __init__(self):
        self.direct = Records()
        self.alias = Records()

    def mapped(self, path):
        return self.direct if path == 'odoo_product_id' else self.alias


class MoveModel:
    def __init__(self, moves):
        self.moves = moves

    def sudo(self):
        return self

    def search(self, domain):
        return self.moves


class Env(dict):
    def ref(self, xmlid):
        assert xmlid == 'uom.product_uom_unit'
        return self.unit


class DraftRouteReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
        model = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                     and n.name == 'StockPickingCabinetDelivery')
        selected = [n for n in tree.body + model.body if isinstance(n, ast.FunctionDef)
                    and n.name in ('_cabinet_delivery_type_eligible', 'sab_cabinet_draft_review_reason')]
        namespace = {'_': lambda s: s, 'dispatch_state': lambda p: 'released',
                     'dispatch_quantity': lambda q: q if q > 0 else False,
                     '_has_unlinked_customer_delivery': lambda env, order: False,
                     '_cabinet_reservation_is_exact': lambda move, picking: True,
                     '_cabinet_history_totals': lambda *args: (0, 0, 0, False)}
        exec(compile(ast.Module(body=selected, type_ignores=[]), str(SOURCE), 'exec'), namespace)
        cls.review = staticmethod(namespace['sab_cabinet_draft_review_reason'])

    def setUp(self):
        company, unit, project = Record(id=1), Record(id=2), Record(id=3)
        source = Record(id=4, usage='internal', company_id=company)
        dest = Record(id=5, usage='customer')
        partner = Record(id=6, property_stock_customer=dest)
        order = Record(state='sale', sab_purchase_ntg_review=False, sab_project_id=project,
                       company_id=company, partner_shipping_id=partner)
        warehouse = Record(company_id=company, delivery_steps='ship_only', lot_stock_id=source)
        ptype = Record(active=True, code='outgoing', company_id=company,
                       warehouse_id=warehouse, default_location_src_id=source)
        product = Record(id=7, active=True, company_id=company, type='consu', is_storable=True,
                         tracking='none', uom_id=unit, product_tmpl_id=Record(
                             sab_is_finished_switchboard=True, sab_is_cabinet_product=False))
        material = MaterialLines()
        production = Record(id=8, order_id=order, project_id=project,
                            sab_dispatch_approved_cabinet_name='UV1', sab_dispatch_approved_quantity=2,
                            bom_id=Record(line_ids=material, cabinet_line_id=Record(odoo_product_id=False)))
        move = Record(sab_dispatch_production_id=production, product_id=product,
                      sab_dispatch_cabinet_label='UV1', state='draft', quantity=0,
                      product_uom_qty=1, company_id=company, location_id=source,
                      location_dest_id=dest, product_uom=unit,
                      move_orig_ids=False, move_dest_ids=False, rule_id=False,
                      origin_returned_move_id=False, procure_method='make_to_stock', location_final_id=False)
        moves = Records([move])
        env = Env({'stock.move': MoveModel(moves)})
        env.company, env.unit = company, unit
        self.picking = Record(ensure_one=lambda: None, env=env, sab_dispatch_order_id=order,
                              state='draft', return_id=False, sab_direct_dispatch=False, company_id=company, partner_id=partner,
                              move_ids=moves, picking_type_id=ptype, location_id=source, location_dest_id=dest,
                              _sab_cabinet_return_review_reason=lambda: 'return branch')
        move.picking_id = self.picking
        self.move, self.product, self.material = move, product, material

    def test_valid_draft_and_assigned(self):
        self.assertFalse(self.review(self.picking))
        self.picking.state = self.move.state = 'assigned'
        self.move.quantity = 1
        self.assertFalse(self.review(self.picking))

    def test_archived_route(self):
        self.picking.picking_type_id.active = False
        self.assertIn('Auslieferungsroute', self.review(self.picking) or '')

    def test_multistep_route(self):
        self.picking.picking_type_id.warehouse_id.delivery_steps = 'pick_ship'
        self.assertIn('Auslieferungsroute', self.review(self.picking) or '')

    def test_changed_source(self):
        self.picking.picking_type_id.default_location_src_id = Record(id=99, usage='internal')
        self.assertIn('Auslieferungsroute', self.review(self.picking) or '')

    def test_foreign_warehouse(self):
        self.picking.picking_type_id.warehouse_id.company_id = Record(id=99)
        self.assertIn('Auslieferungsroute', self.review(self.picking) or '')

    def test_changed_customer_stock_destination_after_reservation(self):
        self.picking.state = self.move.state = 'assigned'
        self.move.quantity = 1
        self.picking.partner_id.property_stock_customer = Record(id=99, usage='customer')
        self.assertIn('Auslieferungsroute', self.review(self.picking) or '')

    def test_product_now_in_material(self):
        self.material.direct.append(self.product)
        self.assertIn('Fertigprodukt', self.review(self.picking) or '')

    def test_product_now_in_material_alias(self):
        self.material.alias.append(self.product)
        self.assertIn('Fertigprodukt', self.review(self.picking) or '')

    def test_product_now_cabinet_housing(self):
        self.move.sab_dispatch_production_id.bom_id.cabinet_line_id.odoo_product_id = self.product
        self.assertIn('Fertigprodukt', self.review(self.picking) or '')

    def test_native_chain_not_a_direct_delivery(self):
        for field in ('move_orig_ids', 'move_dest_ids', 'rule_id', 'origin_returned_move_id', 'location_final_id'):
            with self.subTest(field=field):
                setattr(self.move, field, Record(id=42))
                self.assertIn('Beschaffungskette', self.review(self.picking) or '')
                setattr(self.move, field, False)
        self.move.procure_method = 'make_to_order'
        self.assertIn('Beschaffungskette', self.review(self.picking) or '')

    def test_return_branch_unchanged(self):
        self.picking.return_id = Record(id=42)
        self.picking.picking_type_id.active = False
        self.assertEqual(self.review(self.picking), 'return branch')


if __name__ == '__main__':
    unittest.main()
