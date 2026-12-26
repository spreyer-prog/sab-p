import unittest
from types import SimpleNamespace as Record
import importlib.util
from pathlib import Path
path = Path(__file__).resolve().parents[1] / "tests" / "native_mixed_allocation_assertions.py"
spec = importlib.util.spec_from_file_location("native_mixed_allocation_assertions", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
check = module.assert_mixed_allocation_snapshot

class Records(list):
    def invalidate_recordset(self): pass
    def _sab_allocation_rows(self): return self.rows
class Requirement(Record):
    def invalidate_recordset(self): pass

def fixture(merged):
    product=Record(id=3); uom=Record(id=4)
    project_line=Record(id=1,product_id=product,product_uom_id=uom,product_qty=7 if merged else 2,sab_material_allocation_tracked=True)
    free_line=project_line if merged else Record(id=2,product_id=product,product_uom_id=uom,product_qty=5,sab_material_allocation_tracked=True)
    requirement=Requirement(id=5,odoo_product_id=product,odoo_purchase_line_id=project_line)
    stock=Record(id=6,odoo_product_id=product)
    lines=Records([project_line] if merged else [project_line,free_line])
    lines.rows=Records([Record(id=i,purchase_line_id=line,requirement_id=req,stock_article_id=article,allocation_key=key,product_id=product,uom_id=uom,initial_uom_id=uom,quantity=q,initial_quantity=q) for i,line,req,article,key,q in [(10,project_line,requirement,False,'requirement:5',2),(11,free_line,False,stock,'stock:6',5)]])
    return lines,requirement,stock

class Mixed(unittest.TestCase):
    def test_target_and_legacy(self):
        for merged in (False,True):
            args=fixture(merged); before=check(self,*args); self.assertEqual(check(self,*args,snapshot=before),before)
    def test_redistribution_rejected(self):
        args=fixture(True); args[0].rows[0].quantity=3; args[0].rows[1].quantity=4
        with self.assertRaises(AssertionError): check(self,*args)
    def test_recreated_row_rejected(self):
        args=fixture(True); before=check(self,*args); args[0].rows[1].id=12
        with self.assertRaises(AssertionError): check(self,*args,snapshot=before)
    def test_extra_project_link_rejected(self):
        args=fixture(True); args[0].rows[1].requirement_id=args[1]
        with self.assertRaises(AssertionError): check(self,*args)
    def test_lost_source_rejected(self):
        args=fixture(True); args[0].rows.pop()
        with self.assertRaises(AssertionError): check(self,*args)
    def test_wrong_commercial_quantity_rejected(self):
        args=fixture(True); args[0][0].product_qty=8
        with self.assertRaises(AssertionError): check(self,*args)
    def test_changed_initial_quantity_rejected(self):
        args=fixture(True); args[0].rows[1].initial_quantity=4
        with self.assertRaises(AssertionError): check(self,*args)

if __name__=='__main__': unittest.main()
