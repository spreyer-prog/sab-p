import unittest
from types import SimpleNamespace as NS
import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_cabinet_delivery.py'
tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SabCabinetDeliveryWizard')
names = {'_cabinet_delivery_type_eligible', '_eligible_delivery_picking_types', '_sab_select_delivery_picking_type'}
methods = [n for n in tree.body + cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), 'exec'), globals())

class Records(list):
    def filtered(self, f):
        return Records([v for v in self if f(v)])

class Model(Records):
    def __init__(self, candidates):
        super().__init__()
        self.candidates = Records(candidates)
        self.searches = []
    def search(self, domain):
        self.searches.append(domain)
        return self.candidates

class Wizard:
    _eligible_delivery_picking_types = _eligible_delivery_picking_types
    _sab_select_delivery_picking_type = _sab_select_delivery_picking_type
    def ensure_one(self): pass

class DeliverySelection(unittest.TestCase):
    def setUp(self):
        self.company = NS(id=1)
        self.other = NS(id=2)
        self.project = NS(id=3)
        self.loc = NS(company_id=self.company, usage='internal')
        self.wh = NS(company_id=self.company, delivery_steps='ship_only', lot_stock_id=self.loc)
        self.ptype = NS(active=True, code='outgoing', company_id=self.company, warehouse_id=self.wh, default_location_src_id=self.loc)
        self.wizard = Wizard()
        self.wizard.project_id = self.project
        self.wizard.order_id = NS(company_id=self.company, sab_project_id=self.project, state='sale', sab_purchase_ntg_review=False)
        class Env(dict): pass
        self.wizard.env = Env({'stock.picking.type': Model([self.ptype])})
        self.wizard.env.company = self.company
        self.wizard.picking_type_id = False
    def test_exact(self):
        self.assertTrue(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_foreign_source(self):
        self.loc.company_id = self.other
        self.assertFalse(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_noninternal_source(self):
        self.loc.usage = 'view'
        self.assertFalse(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_wrong_source(self):
        self.ptype.default_location_src_id = NS(company_id=self.company, usage='internal', id=4)
        self.assertFalse(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_multistep(self):
        self.wh.delivery_steps = 'pick_ship'
        self.assertFalse(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_foreign_warehouse(self):
        self.wh.company_id = self.other
        self.assertFalse(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_not_outgoing(self):
        self.ptype.code = 'incoming'
        self.assertFalse(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_archived(self):
        self.ptype.active = False
        self.assertFalse(_cabinet_delivery_type_eligible(self.ptype,self.company))
    def test_unique_default(self):
        self.wizard._sab_select_delivery_picking_type()
        self.assertEqual(self.wizard.picking_type_id, [self.ptype])
    def test_no_guess_multiple(self):
        other = NS(**vars(self.ptype)); other.id=2
        self.wizard.env['stock.picking.type'].candidates.append(other)
        self.wizard._sab_select_delivery_picking_type()
        self.assertFalse(self.wizard.picking_type_id)
        self.wizard.picking_type_id = other
        self.wizard._sab_select_delivery_picking_type(preserve=True)
        self.assertEqual(self.wizard.picking_type_id, other)
    def test_stale_selection_cleared(self):
        self.wizard.picking_type_id = NS(id=99)
        self.wizard._sab_select_delivery_picking_type(preserve=True)
        self.assertFalse(self.wizard.picking_type_id)
    def test_no_order(self):
        self.wizard.order_id = False
        self.wizard._sab_select_delivery_picking_type()
        self.assertFalse(self.wizard.picking_type_id)
        self.assertFalse(self.wizard.env['stock.picking.type'].searches)
    def test_cross_company_and_ntg(self):
        for field,value in [('company_id',self.other),('sab_purchase_ntg_review',True),('state','draft'),('sab_project_id',NS(id=55))]:
            with self.subTest(field=field):
                original = getattr(self.wizard.order_id,field)
                setattr(self.wizard.order_id,field,value)
                self.assertFalse(self.wizard._eligible_delivery_picking_types())
                self.assertFalse(self.wizard.env['stock.picking.type'].searches)
                setattr(self.wizard.order_id,field,original)
if __name__ == '__main__': unittest.main()
