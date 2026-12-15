import ast
import unittest
from types import SimpleNamespace as N
from pathlib import Path
class ValidationError(Exception): pass
class Records(list):
    @property
    def ids(self): return [r.id for r in self]
    def filtered(self, name): return Records(r for r in self if getattr(r,name))
    def __sub__(self, other): return Records(r for r in self if r not in other)
    def __and__(self, other): return Records(r for r in self if r in other)
    def __getattr__(self, key):
        result=Records()
        for r in self:
            value=getattr(r,key)
            if isinstance(value,Records): result.extend(value)
            elif value: result.append(value)
        return result
class Count:
    def __init__(self,n): self.n=n
    def with_context(self,**kw): return self
    def sudo(self): return self
    def search_count(self,domain):
        assert domain[0][0]=='origin_returned_move_id'; return self.n
calls=[]
def read_bound_native_receipt_history(wh,line, *, exact_stock_quantity=False):
    calls.append((wh,line.id,exact_stock_quantity))
    return N(moves=[N(move_id=x.id) for x in line.move_ids])
ns=dict(ValidationError=ValidationError,read_bound_native_receipt_history=read_bound_native_receipt_history)
source = Path(__file__).resolve().parents[1] / "models" / "sab_receipt_line_delete_fix.py"
module = ast.parse(source.read_text())
method = next(node for node in ast.walk(module) if isinstance(node, ast.FunctionDef)
              and node.name == "_sab_validate_recovery_moves")
exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), "exec"), ns)
class RecoveryCandidate:
    _sab_validate_recovery_moves = ns['_sab_validate_recovery_moves']
ns['RecoveryCandidate'] = RecoveryCandidate
class T(unittest.TestCase):
    def setUp(self):
        calls.clear(); self.c=ns['RecoveryCandidate'](); self.c.company_id=1; self.c.env={'stock.move':Count(1)}
        self.line=N(id=1,product_id=7,move_dest_ids=Records()); self.c.order_line=Records([self.line]); self.source=3; self.dest=4; self.wh=5
        self.p=N(id=11,return_id=False); self.rp=N(id=12,return_id=True)
        self.m=N(id=21,purchase_line_id=self.line,picking_id=self.p,company_id=1,product_id=7,origin_returned_move_id=False,state='done',location_id=3,location_dest_id=4,picked=True,move_orig_ids=Records(),move_dest_ids=Records())
        self.r=N(id=22,purchase_line_id=self.line,picking_id=self.rp,company_id=1,product_id=7,origin_returned_move_id=self.m,state='done',to_refund=True,location_id=4,location_dest_id=3,picked=True,move_orig_ids=Records([self.m]),move_dest_ids=Records())
        self.line.move_ids=Records([self.m,self.r])
    def check(self, *, exact_stock_quantity=False):
        self.c._sab_validate_recovery_moves(self.c.order_line,self.line.move_ids,Records(),self.source,self.dest,self.wh,exact_stock_quantity=exact_stock_quantity)
    def test_return(self): self.check(); self.assertEqual(calls,[(5,1,False)])
    def test_exact_return(self):
        self.check(exact_stock_quantity=True)
        self.assertEqual(calls,[(5,1,True)])
    def test_exact_direct_receipt_requires_complete_history(self):
        self.line.move_ids=Records([self.m]); self.c.env['stock.move'].n=0
        self.check(exact_stock_quantity=True)
        self.assertEqual(calls,[(5,1,True)])
    def test_exact_empty_history_does_not_invent_receipts(self):
        self.line.move_ids=Records(); self.c.env['stock.move'].n=0
        self.check(exact_stock_quantity=True)
        self.assertFalse(calls)
    def test_exact_unadjusted_return_stays_blocked(self):
        self.r.to_refund=False
        with self.assertRaises(ValidationError): self.check(exact_stock_quantity=True)
        self.assertFalse(calls)
    def test_open_return(self): self.r.state='assigned'; self.assertRaises(ValidationError,self.check)
    def test_not_refund(self): self.r.to_refund=False; self.assertRaises(ValidationError,self.check)
    def test_unlinked(self): self.c.env['stock.move'].n=2; self.assertRaises(ValidationError,self.check)
    def test_wrong_direction(self): self.r.location_dest_id=99; self.assertRaises(ValidationError,self.check)
    def test_wrong_product(self): self.r.product_id=9; self.assertRaises(ValidationError,self.check)
    def test_normal(self): self.line.move_ids=Records([self.m]); self.c.env['stock.move'].n=0; self.check(); self.assertFalse(calls)
    def test_route(self): self.line.move_ids=Records([self.m]); self.c.env['stock.move'].n=0; self.m.move_dest_ids=Records([self.r]); self.assertRaises(ValidationError,self.check)
    def test_incomplete_evidence(self):
        old=ns['read_bound_native_receipt_history']
        def incomplete(wh,line, *, exact_stock_quantity=False):
            calls.append((wh,line.id,exact_stock_quantity))
            return N(moves=[N(move_id=21)])
        ns['read_bound_native_receipt_history']=incomplete
        try:
            for exact in (False,True):
                with self.subTest(exact=exact), self.assertRaises(ValidationError):
                    self.check(exact_stock_quantity=exact)
            self.assertEqual(calls,[(5,1,False),(5,1,True)])
        finally: ns['read_bound_native_receipt_history']=old
    def test_exact_direct_incomplete_evidence_blocks(self):
        self.line.move_ids=Records([self.m]); self.c.env['stock.move'].n=0
        old=ns['read_bound_native_receipt_history']
        ns['read_bound_native_receipt_history']=lambda wh,line, *, exact_stock_quantity: N(moves=[])
        try:
            with self.assertRaises(ValidationError): self.check(exact_stock_quantity=True)
        finally: ns['read_bound_native_receipt_history']=old
    def test_history_adapter_error_is_not_swallowed(self):
        old=ns['read_bound_native_receipt_history']
        def reject(wh,line, *, exact_stock_quantity):
            raise ValueError('inconsistent history')
        ns['read_bound_native_receipt_history']=reject
        try:
            for exact in (False,True):
                with self.subTest(exact=exact), self.assertRaisesRegex(ValueError,'inconsistent history'):
                    self.check(exact_stock_quantity=exact)
        finally: ns['read_bound_native_receipt_history']=old
if __name__=='__main__': unittest.main(verbosity=2)
