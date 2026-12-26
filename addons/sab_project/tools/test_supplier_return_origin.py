"""Execute the actual native supplier return origin guard without Odoo."""
import ast
from contextlib import nullcontext
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class ValidationError(Exception):
    pass


class Record(NS):
    def __getitem__(self, field):
        return getattr(self, field)


class Rows(list):
    @property
    def ids(self):
        return [row.id for row in self]

    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))


class Env(dict):
    cr = NS(savepoint=nullcontext)


class WizardBase:
    def action_create_returns(self):
        return {'res_id': 123}


class PickingBase(list):
    @property
    def move_ids(self):
        return Rows(move for picking in self for move in picking.move_ids)

    def _action_done(self):
        for picking in self:
            for move in picking.move_ids:
                if move.state not in ('done', 'cancel'):
                    move.state = 'done'
        return True


def load_guard():
    root = Path(__file__).resolve().parents[1] / 'models'
    namespace = {'ValidationError': ValidationError, 'WizardBase': WizardBase, 'PickingBase': PickingBase}
    for filename in ('sab_direct_receipt_assignment.py', 'sab_stock_booking_boundary.py',
                     'sab_odoo_supplier_return_assignment_fix.py'):
        path = root / filename
        tree = ast.parse(path.read_text(encoding='utf-8'))
        nodes = [node for node in tree.body if isinstance(node, (ast.Assign, ast.FunctionDef))]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                base = 'WizardBase' if node.name.startswith('StockReturn') else 'PickingBase'
                node.bases = [ast.Name(id=base, ctx=ast.Load())]
                exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])),
                             str(path), 'exec'), namespace)
    return namespace


class SupplierReturnOriginTest(unittest.TestCase):
    def setUp(self):
        ns = load_guard()
        self.ns = ns
        self.guard = ns.get('_project_return_assignment')
        self.fields = ns.get('_ASSIGNMENT_FIELDS', (
            'sab_purchase_requirement_id', 'sab_project_id',
            'sab_procurement_bom_id', 'sab_source_cabinet_bom_id'))
        self.company = Record(id=1)
        self.product = Record(id=2)
        self.supplier = Record(id=3, usage='supplier')
        self.stock = Record(id=4, usage='internal')
        self.project = Record(id=5)
        self.package = Record(id=6)
        self.cabinet = Record(id=7)
        self.requirement = Record(id=8, odoo_product_id=self.product, project_id=self.project,
                                  bom_id=self.package, source_cabinet_bom_id=self.cabinet)
        self.line = Record(id=9, sab_purchase_requirement_id=self.requirement,
                           sab_material_allocation_tracked=False,
                           product_id=self.product, order_id=Record(sab_is_suite_order=True, company_id=self.company))
        self.line._sab_check_persisted_material_allocations = lambda: True
        self.requirement.odoo_purchase_line_id = self.line
        self.values = dict(zip(self.fields, (self.requirement, self.project, self.package, self.cabinet)))
        self.source = Record(id=10, state='done', origin_returned_move_id=False,
                             purchase_line_id=self.line, company_id=self.company, product_id=self.product,
                             location_id=self.supplier, location_dest_id=self.stock, **self.values)
        self.move = Record(id=11, state='assigned', origin_returned_move_id=self.source,
                           purchase_line_id=self.line, company_id=self.company, product_id=self.product,
                           location_id=self.stock, location_dest_id=self.supplier,
                           _is_purchase_return=lambda: True, **self.values)

    def check(self, **kw):
        self.assertIsNotNone(self.guard, 'native origin guard missing')
        return self.guard(self.move, **kw)

    def wizard(self):
        self.writes = []
        self.move.sudo = lambda: self.move
        self.move.write = lambda vals: self.writes.append(vals)
        self.move.check_access = lambda mode: None
        picking = NS(move_ids=[self.move])
        wizard = self.ns['StockReturnPickingSabSupplierReturnAssignment']()
        wizard.env = Env({'stock.picking': NS(browse=lambda i: NS(exists=lambda: picking))})
        return wizard

    def test_native_wizard_does_not_infer_lost_origin(self):
        self.source.sab_purchase_requirement_id = False
        wizard = self.wizard()
        with self.assertRaises(ValidationError):
            wizard.action_create_returns()
        self.assertFalse(self.writes)

    def test_native_wizard_copies_valid_origin(self):
        wizard = self.wizard()
        self.assertEqual(wizard.action_create_returns(), {'res_id': 123})
        self.assertEqual(self.writes, [dict(zip(self.fields, (8, 5, 6, 7)))])

    def test_native_booking_blocks_mismatched_return_before_super(self):
        self.move.sab_project_id = Record(id=100)
        picking = NS(move_ids=Rows([self.move]), _sab_bridge_done_purchase_move=lambda move: None)
        action = self.ns['StockPickingSabSupplierReturnFinalize']([picking])
        with self.assertRaises(ValidationError):
            action._action_done()
        self.assertEqual(self.move.state, 'assigned')

    def test_tracked_origin_requires_original_ledger_before_booking(self):
        self.line.sab_material_allocation_tracked = True
        def reject(*args):
            raise ValidationError('Neue Projektlieferung ohne nachgewiesene Lagerzuordnung.')
        self.source.picking_id = NS(_sab_return_receipt_project_share=reject)
        wizard = self.wizard()
        with self.assertRaisesRegex(ValidationError, 'nachgewiesene Lagerzuordnung'):
            wizard.action_create_returns()
        self.assertFalse(self.writes)
        picking = NS(move_ids=Rows([self.move]), _sab_bridge_done_purchase_move=lambda move: None)
        action = self.ns['StockPickingSabSupplierReturnFinalize']([picking])
        with self.assertRaisesRegex(ValidationError, 'nachgewiesene Lagerzuordnung'):
            action._action_done()
        self.assertEqual(self.move.state, 'assigned')

    def test_tracked_known_origin_uses_exact_ledger(self):
        self.line.sab_material_allocation_tracked = True
        seen = []
        self.source.picking_id = NS(_sab_return_receipt_project_share=lambda origin, req: seen.append((origin.id, req.id)) or (6, 4))
        self.assertEqual(self.check(check_existing=True), dict(zip(self.fields, (8, 5, 6, 7))))
        self.assertEqual(seen, [(10, 8)])
        self.source.picking_id = False
        with self.assertRaisesRegex(ValidationError, 'Retourenzuordnung'):
            self.check(check_existing=True)

    def test_native_booking_mirrors_valid_return_only_once(self):
        mirrored = []
        picking = NS(move_ids=Rows([self.move]), _sab_bridge_done_purchase_move=lambda move: mirrored.append(move.id))
        action = self.ns['StockPickingSabSupplierReturnFinalize']([picking])
        self.assertTrue(action._action_done())
        self.assertEqual(self.move.state, 'done')
        self.assertEqual(mirrored, [11])
        self.assertTrue(action._action_done())
        self.assertEqual(mirrored, [11])

    def test_native_booking_ignores_historical_inconsistent_return(self):
        old = Record(**vars(self.move))
        old.id = 12
        old.state = 'done'
        old.sab_project_id = Record(id=100)
        mirrored = []
        picking = NS(move_ids=Rows([old, self.move]), _sab_bridge_done_purchase_move=lambda move: mirrored.append(move.id))
        action = self.ns['StockPickingSabSupplierReturnFinalize']([picking])
        self.assertTrue(action._action_done())
        self.assertEqual(mirrored, [11])
        self.assertEqual(old.sab_project_id.id, 100)

    def test_exact_origin(self):
        self.assertEqual(self.check(check_existing=True), dict(zip(self.fields, (8, 5, 6, 7))))

    def test_new_move_gets_origin_values(self):
        for name in self.fields:
            setattr(self.move, name, False)
        self.assertEqual(self.check(), dict(zip(self.fields, (8, 5, 6, 7))))
        self.assertFalse(any(self.move[name] for name in self.fields))
        with self.assertRaises(ValidationError):
            self.check(check_existing=True)

    def test_missing_origin_requirement_not_inferred(self):
        self.source.sab_purchase_requirement_id = False
        with self.assertRaises(ValidationError):
            self.check()

    def test_wrong_origin_cabinet_not_reconstructed(self):
        self.source.sab_source_cabinet_bom_id = Record(id=100)
        with self.assertRaises(ValidationError):
            self.check()

    def test_wrong_return_project_blocked_before_post(self):
        self.move.sab_project_id = Record(id=100)
        with self.assertRaises(ValidationError):
            self.check(check_existing=True)

    def test_unbooked_missing_or_nested_origin_blocked(self):
        for field, value in [('state', 'assigned'), ('origin_returned_move_id', Record(id=99)),
                             ('location_id', self.stock)]:
            old = getattr(self.source, field)
            setattr(self.source, field, value)
            with self.subTest(field=field), self.assertRaises(ValidationError):
                self.check()
            setattr(self.source, field, old)
        self.move.origin_returned_move_id = False
        with self.assertRaises(ValidationError):
            self.check()

    def test_mismatched_line_company_product_location_blocked(self):
        for field, value in [('purchase_line_id', Record(id=99, sab_purchase_requirement_id=self.requirement,
                                                       order_id=self.line.order_id,
                                                       _sab_check_persisted_material_allocations=lambda: True)),
                             ('company_id', Record(id=99)), ('product_id', Record(id=99)),
                             ('location_id', Record(id=99, usage='internal'))]:
            old = getattr(self.move, field)
            setattr(self.move, field, value)
            with self.subTest(field=field), self.assertRaises(ValidationError):
                self.check()
            setattr(self.move, field, old)

    def test_unrelated_or_free_stock_return_untouched(self):
        self.line.sab_purchase_requirement_id = False
        for name in self.fields:
            setattr(self.move, name, False)
            setattr(self.source, name, False)
        self.assertIsNone(self.check(check_existing=True))

    def test_missing_persisted_evidence_cannot_become_free_stock(self):
        def fail():
            raise ValidationError('persistierte Materialzuordnung')
        self.line._sab_check_persisted_material_allocations = fail
        self.line.sab_purchase_requirement_id = False
        for name in self.fields:
            setattr(self.move, name, False)
            setattr(self.source, name, False)
        with self.assertRaisesRegex(ValidationError, 'persistierte'):
            self.check(check_existing=True)

    def test_internal_move_untouched(self):
        self.move.location_dest_id = self.stock
        self.move._is_purchase_return = lambda: False
        self.assertIsNone(self.check(check_existing=True))


if __name__ == '__main__':
    unittest.main()
