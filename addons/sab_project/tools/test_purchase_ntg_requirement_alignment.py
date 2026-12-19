"""Isolated checks of the actual NTG requirement alignment helper."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_approval.py'
node = next(n for n in ast.parse(path.read_text(encoding='utf-8')).body
            if isinstance(n, ast.FunctionDef) and n.name == '_purchase_ntg_requirement_matches')
ctx = {}
helper = next(n for n in ast.parse(path.with_name('sab_purchase_ntg_calculation.py').read_text(encoding='utf-8')).body
              if isinstance(n, ast.FunctionDef) and n.name == '_ntg_requirement_source_matches')
exec(compile(ast.Module(body=[helper, node], type_ignores=[]), str(path), 'exec'), ctx)
_purchase_ntg_requirement_matches = ctx['_purchase_ntg_requirement_matches']

class Records(list):
    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))
    def __getattr__(self, key):
        if len(self) != 1:
            raise AssertionError('Expected singleton')
        return getattr(self[0], key)

class Record(NS):
    def __eq__(self, other):
        return self is other

class RequirementCheck(unittest.TestCase):
    def setUp(self):
        self.product = Record(id=1)
        self.bom = Record(purchase_requirement_ids=Records())
        self.source = Record(bom_id=self.bom, quantity=2, unit='pcs', unit_purchase_price=19)
        self.req = Record(bom_id=self.bom, bom_line_id=self.source, state='open', optional=False,
                          odoo_product_id=self.product, quantity=2, unit='pcs', unit_purchase_price=19)
        self.bom.purchase_requirement_ids.append(self.req)
    def matches(self):
        return _purchase_ntg_requirement_matches(self.source, self.product)
    def test_open_ordered_received(self):
        for state in ('open', 'ordered', 'received'):
            with self.subTest(state=state):
                self.req.state=state
                self.assertTrue(self.matches())
    def test_changed_values(self):
        for key, value in [('quantity',3), ('unit','m'), ('unit_purchase_price',20),
                           ('odoo_product_id',Record(id=2)), ('optional',True), ('bom_id',Record())]:
            with self.subTest(key=key):
                old=getattr(self.req,key)
                setattr(self.req,key,value)
                self.assertFalse(self.matches())
                setattr(self.req,key,old)
    def test_cancelled(self):
        self.req.state='cancel'
        self.assertFalse(self.matches())
    def test_duplicate(self):
        self.bom.purchase_requirement_ids.append(self.req)
        self.assertFalse(self.matches())
    def test_missing(self):
        self.bom.purchase_requirement_ids.clear()
        self.assertFalse(self.matches())
    def test_unrelated(self):
        self.req.bom_line_id=Record()
        self.assertFalse(self.matches())
    def test_ignore_unrelated(self):
        self.bom.purchase_requirement_ids.append(Record(bom_line_id=Record(),state='open'))
        self.assertTrue(self.matches())

if __name__ == '__main__': unittest.main()
