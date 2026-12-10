"""Exercise the actual receipt allocation method without importing Odoo."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

source = Path(__file__).resolve().parents[1] / "models" / "sab_receipt_assignment_list.py"
model = next(node for node in ast.parse(source.read_text(encoding="utf-8")).body
             if isinstance(node, ast.ClassDef) and node.name == "StockPickingSabReceiptAssignment")
method = next(node for node in model.body if isinstance(node, ast.FunctionDef)
              and node.name == "_sab_allocate_receipt_project_quantity")
namespace = {}
exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), "exec"), namespace)
allocate = namespace[method.name]

class Search:
    def __init__(self, past): self.past=past; self.calls=[]
    def search(self, domain):
        self.calls.append(domain)
        ident=domain[0][2]
        return SimpleNamespace(mapped=lambda field: self.past.get(ident, []))

class Tests(unittest.TestCase):
    def setUp(self): self.picking=SimpleNamespace(id=12)
    def run_case(self, past, receipts):
        rows=Search(past); remaining={}; result=[]
        for ident, need, received in receipts:
            project=allocate(self.picking,SimpleNamespace(id=ident,quantity=need),received,rows,remaining)
            result.append((project, received-project))
        return result, rows.calls
    def test_batch(self):
        result,calls=self.run_case({},[(1,6,4),(1,6,4)])
        self.assertEqual(result,[(4,0),(2,2)]); self.assertEqual(len(calls),1)
    def test_partial(self):
        result,calls=self.run_case({1:[2]},[(1,6,3),(1,6,3)])
        self.assertEqual(result,[(3,0),(1,2)]); self.assertEqual(calls,[[('purchase_requirement_id','=',1),('assignment_list_id.picking_id','!=',12)]])
    def test_distinct_requirements(self):
        result,calls=self.run_case({},[(1,6,4),(2,5,4),(1,6,4),(2,5,4)])
        self.assertEqual(result,[(4,0),(4,0),(2,2),(1,3)]); self.assertEqual(len(calls),2)
    def test_completed_requirement(self):
        result,_=self.run_case({1:[7]},[(1,6,4)])
        self.assertEqual(result,[(0,4)])
    def test_fractional(self):
        result,_=self.run_case({1:[12.5]},[(1,20,5.25),(1,20,4.25)])
        self.assertEqual(result,[(5.25,0),(2.25,2)])
    def test_no_overdelivery(self):
        result,_=self.run_case({},[(1,6,2),(1,6,4)])
        self.assertEqual(result,[(2,0),(4,0)])

if __name__=='__main__': unittest.main(verbosity=2)
