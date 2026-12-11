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


class Records(list):
    @property
    def ids(self):
        return [row.id for row in self]

    def mapped(self, field):
        values = [getattr(row, field) for row in self]
        return Records(values) if field == "stock_move_id" else values


class Search:
    def __init__(self, past):
        self.past = past
        self.calls = []

    def search(self, domain):
        self.calls.append(domain)
        ident = domain[0][2]
        return Records(SimpleNamespace(quantity_project=qty,
                                       stock_move_id=SimpleNamespace(id=ident * 100 + i))
                       for i, qty in enumerate(self.past.get(ident, [])))


class ReleaseSearch:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def sudo(self):
        return self

    def search(self, domain):
        self.calls.append(domain)
        def matches(row):
            for field, op, expected in domain:
                actual = row[field]
                if op == "=" and actual != expected:
                    return False
                if op == "in" and actual not in expected:
                    return False
            return True
        return Records(SimpleNamespace(quantity=row["quantity"])
                       for row in self.rows if matches(row))


def release(qty, **overrides):
    row = {"purchase_requirement_id": 1, "odoo_product_id": 7,
           "unit": "pcs", "odoo_bridge_event": "return_release",
           "movement_type": "release", "odoo_stock_move_id.state": "done",
           "odoo_stock_move_id.location_dest_id.usage": "supplier",
           "odoo_stock_move_id.origin_returned_move_id": 100, "quantity": qty}
    row.update(overrides)
    return row


class Tests(unittest.TestCase):
    def run_case(self, past, receipts, releases=()):
        rows = Search(past)
        movements = ReleaseSearch(releases)
        picking = SimpleNamespace(id=12, env={"sab.stock.movement": movements})
        remaining = {}
        result = []
        for ident, need, received in receipts:
            requirement = SimpleNamespace(id=ident, quantity=need, unit="pcs",
                                          odoo_product_id=SimpleNamespace(id=7))
            project = allocate(picking, requirement, received, rows, remaining)
            result.append((project, received-project))
        self.release_calls = movements.calls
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
    def test_replacement_is_project_material(self):
        result,_=self.run_case({1:[6]},[(1,6,2)],[release(2)])
        self.assertEqual(result,[(2,0)])
    def test_release_is_consumed_once_per_picking(self):
        result,_=self.run_case({1:[6]},[(1,6,1),(1,6,2)],[release(2)])
        self.assertEqual(result,[(1,0),(1,1)])
        self.assertEqual(len(self.release_calls),1)
    def test_only_linked_posted_project_release_counts(self):
        invalid = [release(3, **{field: value}) for field,value in (
            ("purchase_requirement_id", 2), ("odoo_product_id", 8), ("unit", "m"),
            ("odoo_bridge_event", "commission_release"), ("movement_type", "issue"),
            ("odoo_stock_move_id.state", "cancel"),
            ("odoo_stock_move_id.location_dest_id.usage", "internal"),
            ("odoo_stock_move_id.origin_returned_move_id", 999))]
        result,_=self.run_case({1:[6]},[(1,6,3)],[release(1),*invalid])
        self.assertEqual(result,[(1,2)])
    def test_repeated_returns_and_replacements(self):
        result,_=self.run_case({1:[6,1]},[(1,6,3)],[release(2),release(1,**{"odoo_stock_move_id.origin_returned_move_id":101})])
        self.assertEqual(result,[(2,1)])
    def test_excess_releases_cannot_expand_requirement(self):
        result,_=self.run_case({1:[2]},[(1,6,8)],[release(10)])
        self.assertEqual(result,[(6,2)])
    def test_missing_receipt_history_does_not_consume_release(self):
        result,_=self.run_case({},[(1,6,8)],[release(3)])
        self.assertEqual(result,[(6,2)])
        self.assertFalse(self.release_calls)


if __name__=='__main__': unittest.main(verbosity=2)
