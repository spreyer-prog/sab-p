"""Isolated actual booking-finalizer regression for lost direct PO links."""
import ast
from pathlib import Path
from types import SimpleNamespace as Record
import unittest


class ValidationError(Exception):
    pass


class Move(Record):
    def __getitem__(self, field):
        return getattr(self, field)

    def check_access(self, mode):
        if self.denied:
            raise PermissionError(mode)

    def write(self, vals):
        self.writes.append(vals)
        self.purchase_line_id = self.origin_returned_move_id.purchase_line_id


class Rows(list):
    @property
    def ids(self):
        return [row.id for row in self]

    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))


class NativePicking(list):
    @property
    def move_ids(self):
        return Rows(move for picking in self for move in picking.move_ids)

    def _action_done(self):
        for picking in self:
            for move in picking.move_ids:
                if move.state in ('done', 'cancel'):
                    continue
                # Model the native purchase_stock fallback only, not a real Odoo test.
                if not move.purchase_line_id:
                    move.purchase_line_id = picking.first_product_line
                move.state = 'done'
        return True


def load_finalizer():
    root = Path(__file__).resolve().parents[1] / 'models'
    ns = {'ValidationError': ValidationError, 'NativePicking': NativePicking}
    for filename in ('sab_direct_receipt_assignment.py', 'sab_stock_booking_boundary.py',
                     'sab_odoo_supplier_return_assignment_fix.py'):
        tree = ast.parse((root / filename).read_text(encoding='utf-8'))
        nodes = [node for node in tree.body if isinstance(node, (ast.Assign, ast.FunctionDef))]
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == 'StockPickingSabSupplierReturnFinalize':
                node.bases = [ast.Name(id='NativePicking', ctx=ast.Load())]
                nodes.append(node)
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), filename, 'exec'), ns)
    return ns['StockPickingSabSupplierReturnFinalize']


class DirectReturnPurchaseLinkTest(unittest.TestCase):
    def setUp(self):
        self.company, self.product = Record(id=1), Record(id=2)
        self.supplier, self.stock = Record(id=3, usage='supplier'), Record(id=4, usage='internal')
        self.order = Record(sab_is_suite_order=True, company_id=self.company)
        project, package, cabinet = Record(id=5), Record(id=6), Record(id=7)
        requirement = Record(id=8, odoo_product_id=self.product, project_id=project,
                             bom_id=package, source_cabinet_bom_id=cabinet)
        self.project_line = Record(id=9, sab_purchase_requirement_id=requirement,
                                   sab_material_allocation_tracked=False,
                                   sab_free_stock_article_id=False, product_id=self.product,
                                   order_id=self.order, _sab_check_persisted_material_allocations=lambda: True)
        requirement.odoo_purchase_line_id = self.project_line
        self.free_line = Record(id=10, sab_purchase_requirement_id=False,
                                sab_free_stock_article_id=Record(id=12), product_id=self.product,
                                order_id=self.order, _sab_check_persisted_material_allocations=lambda: True)
        self.assignment = dict(sab_purchase_requirement_id=requirement, sab_project_id=project,
                               sab_procurement_bom_id=package, sab_source_cabinet_bom_id=cabinet)
        self.validated, self.mirrored = [], []
        self.Finalizer = load_finalizer()

    def make(self, line, *, existing=False):
        assignment = self.assignment if line == self.project_line else dict.fromkeys(self.assignment, False)
        origin = Move(id=20, state='done', origin_returned_move_id=False, purchase_line_id=line,
                      company_id=self.company, product_id=self.product, location_id=self.supplier,
                      location_dest_id=self.stock, **assignment)
        move = Move(id=21, state='assigned', origin_returned_move_id=origin,
                    purchase_line_id=line if existing else False, company_id=self.company,
                    product_id=self.product, location_id=self.stock, location_dest_id=self.supplier,
                    _is_purchase_return=lambda: True, denied=False, writes=[], **assignment)
        picking = Record(move_ids=Rows([move]), first_product_line=self.free_line if line == self.project_line else self.project_line,
                         _sab_free_stock_purchase_line=lambda row: row.origin_returned_move_id.purchase_line_id,
                         _sab_validate_free_stock_move=lambda row, resolved: self.validated.append((row.id, resolved.id)),
                         _sab_bridge_done_purchase_move=lambda row: self.mirrored.append(row.id))
        return self.Finalizer([picking]), move, origin

    def test_project_exact_origin_before_native_matching(self):
        action, move, origin = self.make(self.project_line)
        action._action_done()
        self.assertIs(move.purchase_line_id, self.project_line)
        self.assertEqual(move.writes, [{'purchase_line_id': self.project_line.id}])
        self.assertEqual(self.mirrored, [move.id])
        self.assertIs(origin.purchase_line_id, self.project_line)
        action._action_done()
        self.assertEqual(len(move.writes), 1)
        self.assertEqual(self.mirrored, [move.id])

    def test_free_stock_not_first_project_product(self):
        action, move, origin = self.make(self.free_line)
        action._action_done()
        self.assertIs(move.purchase_line_id, self.free_line)
        self.assertEqual(self.validated, [(move.id, self.free_line.id)])
        self.assertEqual(self.mirrored, [])
        self.assertIs(origin.purchase_line_id, self.free_line)

    def test_free_stock_validation_precedes_write(self):
        action, move, _origin = self.make(self.free_line)
        def reject(*args):
            raise ValidationError('invalid source')
        action[0]._sab_validate_free_stock_move = reject
        with self.assertRaises(ValidationError):
            action._action_done()
        self.assertFalse(move.writes)
        self.assertEqual(move.state, 'assigned')

    def test_access_denial_precedes_write(self):
        action, move, _origin = self.make(self.project_line)
        move.denied = True
        with self.assertRaises(PermissionError):
            action._action_done()
        self.assertFalse(move.writes)
        self.assertEqual(move.state, 'assigned')

    def test_already_linked_and_historical_untouched(self):
        action, move, _origin = self.make(self.project_line, existing=True)
        old = Move(**vars(move))
        old.id, old.state, old.purchase_line_id, old.writes = 22, 'done', False, []
        action[0].move_ids.append(old)
        action._action_done()
        self.assertFalse(move.writes or old.writes)
        self.assertFalse(old.purchase_line_id)
        self.assertEqual(self.mirrored, [move.id])

    def test_ordinary_native_return_not_rebound(self):
        ordinary = Record(id=30, sab_purchase_requirement_id=False,
                          sab_free_stock_article_id=False, product_id=self.product,
                          order_id=Record(sab_is_suite_order=False), sab_material_allocation_tracked=False)
        action, move, _origin = self.make(ordinary)
        action._action_done()
        self.assertFalse(move.writes)
        self.assertIs(move.purchase_line_id, action[0].first_product_line)

    def test_wrong_project_identity_still_rejected(self):
        action, move, _origin = self.make(self.project_line)
        move.sab_project_id = Record(id=777)
        with self.assertRaises(ValidationError):
            action._action_done()
        self.assertFalse(move.writes)
        self.assertEqual(move.state, 'assigned')


if __name__ == '__main__':
    unittest.main()
