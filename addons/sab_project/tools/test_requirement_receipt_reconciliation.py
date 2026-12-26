"""Exercise the actual display paths with synthetic stock history (no Odoo runtime)."""
import ast
import unittest
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from math import isfinite
from types import SimpleNamespace as N

class ValidationError(Exception): pass
class AccessError(Exception): pass

def rounded(q, precision_rounding):
    precision=Decimal(str(precision_rounding))
    return float((Decimal(str(q))/precision).quantize(Decimal(1),rounding=ROUND_HALF_UP)*precision)

class Unit:
    def __init__(self,factor,rounding=.01,dimension='pcs'):
        self.factor,self.rounding,self.dimension=factor,rounding,dimension
    def _has_common_reference(self,target): return self.dimension==target.dimension
    def _compute_quantity(self,q,target,rounding_method='HALF-UP',round=True):
        result=float(Decimal(str(q))*Decimal(str(self.factor))/Decimal(str(target.factor)))
        return rounded(result,target.rounding) if round else result
    def compare(self,a,b):
        a,b=rounded(a,self.rounding),rounded(b,self.rounding)
        return (a>b)-(a<b)

# Execute the actual origin guard instead of bypassing it with a no-op mock.
origin_path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_requirement.py'
origin_tree = ast.parse(origin_path.read_text(encoding='utf-8'))
origin_class, = [node for node in origin_tree.body
                 if isinstance(node, ast.ClassDef) and node.name == 'SabPurchaseRequirement']
origin_guard, = [node for node in origin_class.body
                 if isinstance(node, ast.FunctionDef) and node.name == '_sab_check_bom_source']
origin_ns = {'ValidationError': ValidationError, '_': lambda message: message}
exec(compile(ast.Module(body=[origin_guard], type_ignores=[]), str(origin_path), 'exec'), origin_ns)


class Requirement:
    def __init__(self,product,unit):
        self.odoo_product_id,self.unit=product,unit
        self.bom_id=N(id=10)
        self.bom_line_id=N(id=20,bom_id=self.bom_id)
    def __iter__(self): return iter((self,))
    def check_access(self,operation): assert operation=='read'
    _sab_check_bom_source=origin_ns['_sab_check_bom_source']
    def _sab_check_stock_uoms(self,*units):
        if any(u.dimension!=self.unit.dimension or u.factor<=0 for u in units): raise ValidationError('Incompatible unit')
        return self.unit

class Move:
    def __init__(self,product,unit,quantity,*,state='done',origin=None,returned=False,refund=True,count=True):
        self.product_id,self.product_uom,self.quantity,self.state=product,unit,quantity,state
        self.origin_returned_move_id,self.returned,self.to_refund,self.count=origin,returned,refund,count
    def _is_purchase_return(self): return self.returned
    def _should_count_for_quantity_received(self): return self.count
    def _is_dropshipped(self): return False
    def _is_dropshipped_returned(self): return False

class Line:
    def __init__(self,req,unit,ordered,reported,moves=(),method='stock_moves'):
        self.sab_purchase_requirement_id=req;self.display_type=False;self.product_id=req.odoo_product_id
        self.product_uom_id=unit;self.product_qty=ordered;self.qty_received=reported;self.moves=moves;self.qty_received_method=method
        self.order_id=N(state='purchase',check_access=lambda op: None, sab_is_suite_order=True,
                        sab_order_dispatch_state='sent', sab_order_sent_at=True);req.odoo_purchase_line_id=self
        req.odoo_purchase_state='purchase'
    def check_access(self,operation): assert operation=='read'
    def _sab_check_current_material_identity(self):
        if getattr(self, 'identity_error', False):
            raise ValidationError('Keine eindeutige Materialzuordnung')
    def with_context(self,**kw): assert kw=={'accrual_entry_date':False};return self
    def _get_po_line_moves(self): return self.moves

source=Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_project_status.py'
names={'_native_line_quantities_in_uom','_entry_stock_quantities','_check_entry_unit','_entry_rounded_quantity',
       '_native_requirement_quantities','_verified_native_requirement_quantities','_native_requirement_receipt_status',
       '_native_requirement_display_receipt_status','_project_native_purchase_progress','_readable_native_purchase_order',
       '_reconciled_native_requirement_quantities'}
nodes=[node for node in ast.parse(source.read_text(encoding='utf-8')).body
       if isinstance(node,ast.FunctionDef) and node.name in names]
assert {node.name for node in nodes} == names
validation=source.with_name('sab_native_purchase_material_validation.py')
display_nodes=[node for node in ast.parse(validation.read_text(encoding='utf-8')).body
               if isinstance(node,ast.FunctionDef) and node.name in ('_assert_bound_material_line','_requirement_display_quantities')]
assert {node.name for node in display_nodes} == {'_assert_bound_material_line','_requirement_display_quantities'}
nodes.extend(display_nodes)
ns={'ValidationError':ValidationError,'AccessError':AccessError,'_':lambda x:x,'float_round':rounded,'isfinite':isfinite}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),ns)
check=ns['_reconciled_native_requirement_quantities']
status=ns['_native_requirement_display_receipt_status']

class VerifiedHistory(unittest.TestCase):
    def setUp(self):
        self.unit=Unit(1);self.pack=Unit(250);self.product=N(id=1,uom_id=self.unit);self.req=Requirement(self.product,self.unit)
    def move(self,qty,unit=None,**kw): return Move(self.product,unit or self.unit,qty,**kw)
    def line(self,ordered,reported,moves=(),unit=None,method='stock_moves'): return Line(self.req,unit or self.unit,ordered,reported,moves,method)
    def test_missing_history_same_unit(self):
        line=self.line(6,6)
        with self.assertRaises(ValidationError): check(self.req,line)
        self.assertEqual(status(self.req,line),'ordered')
    def test_wrong_reported_pack(self):
        line=self.line(1,1,[self.move(10)],self.pack)
        with self.assertRaises(ValidationError): check(self.req,line)
    def test_two_small_receipts(self): self.assertEqual(check(self.req,self.line(1,0,[self.move(1),self.move(1)],self.pack)),(250,2))
    def test_same_unit_correct(self): self.assertEqual(check(self.req,self.line(6,2,[self.move(2)])),(6,2))
    def test_bad_same_unit_move(self):
        bad=self.move(2);bad.product_id=N(id=99,uom_id=self.unit)
        with self.assertRaises(ValidationError): check(self.req,self.line(6,2,[bad]))
    def test_return_and_replacement(self):
        receipt=self.move(250); returned=self.move(1,origin=receipt,returned=True)
        self.assertEqual(check(self.req,self.line(1,1,[receipt,returned],self.pack)),(250,249))
        self.assertEqual(status(self.req,self.line(1,1,[receipt,returned],self.pack)),'partial_received')
        self.assertEqual(check(self.req,self.line(1,1,[receipt,returned,self.move(1)],self.pack)),(250,250))
    def test_pending_moves_ignored(self): self.assertEqual(check(self.req,self.line(6,2,[self.move(2),self.move(4,state='assigned')])),(6,2))
    def test_negative_manual_rejected(self):
        with self.assertRaises(ValidationError): check(self.req,self.line(6,-1,method='manual'))
    def test_invalid_raw_quantities(self):
        for ordered, reported in ((float('nan'),0),(6,float('inf')),(6,-.001),(-.001,0)):
            with self.subTest(ordered=ordered,reported=reported),self.assertRaises(ValidationError):
                check(self.req,self.line(ordered,reported,method='manual'))
    def test_manual_valid(self): self.assertEqual(check(self.req,self.line(6,2,method='manual')),(6,2))
    def test_fractional_round_once(self):
        fine=Unit(1,.001);self.product.uom_id=fine
        self.assertEqual(check(self.req,self.line(1,.02,[self.move(.005,fine),self.move(.005,fine)])),(1,.01))
    def test_foreign_requirement_rejected(self):
        line=self.line(6,0);line.sab_purchase_requirement_id=object()
        with self.assertRaises(ValidationError): check(self.req,line)
    def test_restricted_stock_history(self):
        line=self.line(6,0)
        def deny(): raise AccessError('restricted')
        line._get_po_line_moves=deny
        with self.assertRaises(ValidationError): check(self.req,line)
        self.assertEqual(status(self.req,line),'ordered')
    def test_operational_status_unchanged(self):
        line=self.line(6,6,[self.move(2)])
        self.assertEqual(ns['_native_requirement_receipt_status'](self.req,line),'partial_received')
    def test_project_dashboard_and_requirement_share_issue(self):
        line=self.line(6,6)
        ordered,received,issue=ns['_project_native_purchase_progress'](self.req,line,6)
        self.assertEqual((ordered,received),(0,0));self.assertTrue(issue)
        ordered,received,issue=ns['_requirement_display_quantities'](self.req)
        self.assertEqual((ordered,received),(0,0));self.assertTrue(issue)
    def test_project_dashboard_and_requirement_share_exact_progress(self):
        line=self.line(1,1,[self.move(249)],self.pack)
        self.assertEqual(ns['_project_native_purchase_progress'](self.req,line,250),(1,249,False))
        self.assertEqual(ns['_requirement_display_quantities'](self.req),(250,249,False))
    def test_dashboard_and_display_reject_nonreciprocal_purchase(self):
        line=self.line(6,2,[self.move(2)])
        line.identity_error=True
        expected=(0,0,'Keine eindeutige Materialzuordnung')
        self.assertEqual(ns['_project_native_purchase_progress'](self.req,line,6),expected)
        self.assertEqual(ns['_requirement_display_quantities'](self.req),expected)
        line.identity_error=False
        self.assertEqual(ns['_project_native_purchase_progress'](self.req,line,6),(4,2,False))
        self.assertEqual(ns['_requirement_display_quantities'](self.req),(6,2,False))

    def test_dashboard_and_display_reject_foreign_bom(self):
        line=self.line(6,2,[self.move(2)])
        self.req.bom_line_id.bom_id=N(id=11)
        result=ns['_requirement_display_quantities'](self.req)
        self.assertEqual(result[:2],(0,0))
        self.assertIn('Stücklistenposition',result[2])
        self.assertEqual(ns['_project_native_purchase_progress'](self.req,line,6),result)

    def test_restricted_order_is_excluded_from_both_displays(self):
        line=self.line(6,2,[self.move(2)])
        def deny(operation): raise AccessError('restricted')
        line.order_id.check_access=deny
        progress=ns['_project_native_purchase_progress'](self.req,line,6)
        self.assertEqual(progress[:2],(0,0))
        self.assertIn('nicht vollständig einsehbar',progress[2])
        self.assertEqual(ns['_requirement_display_quantities'](self.req),progress)

    def test_nonrefundable_return_excluded(self):
        receipt=self.move(6);ret=self.move(2,origin=receipt,returned=True,refund=False)
        self.assertEqual(check(self.req,self.line(6,6,[receipt,ret])),(6,6))

if __name__=='__main__': unittest.main()
