"""Run the actual allocation evidence guard without an Odoo runtime."""
import ast
import math
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class ValidationError(Exception):
    pass


path = Path(__file__).resolve().parents[1] / "models" / "sab_receipt_assignment_list.py"
source = ast.parse(path.read_text(encoding="utf-8"))
model = next(node for node in source.body if isinstance(node, ast.ClassDef)
             and node.name == "StockPickingSabReceiptAssignment")
method = next(node for node in model.body if isinstance(node, ast.FunctionDef)
              and node.name == "_sab_receipt_project_assignment")
namespace = {"math": math, "ValidationError": ValidationError, "_": lambda message: message}
exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), namespace)
check = namespace[method.name]


class Rows(list):
    def __getattr__(self, key):
        assert len(self) == 1
        return getattr(self[0], key)


class Search:
    def __init__(self, rows):
        self.rows = rows

    def sudo(self):
        return self

    def search(self, domain, limit):
        def matches(row):
            for field, op, expected in domain:
                assert op == "="
                value = getattr(row, field)
                if getattr(value, "id", value) != expected:
                    return False
            return True
        return Rows([row for row in self.rows if matches(row)][:limit])


class TestReceiptAssignmentEvidence(unittest.TestCase):
    def setUp(self):
        self.req = NS(id=10, unit="pcs")
        self.other = NS(id=20, unit="pcs")
        self.move = NS(id=1, product_id=7)

    def row(self, **kw):
        vals = dict(odoo_stock_move_id=1, odoo_bridge_event="receipt",
                    purchase_requirement_id=self.req, sab_receipt_allocation_known=True,
                    sab_receipt_project_quantity=3, movement_type="receipt",
                    odoo_product_id=7, unit="pcs", quantity=4)
        vals.update(kw)
        return NS(**vals)

    def run_check(self, rows, *, required=False, received=4):
        picking = NS(env={"sab.stock.movement": Search(rows)})
        return check(picking, self.move, self.req, received, require_known=required)

    def test_valid(self):
        self.assertEqual(self.run_check([self.row()], required=True), 3)

    def test_known_zero(self):
        self.assertEqual(self.run_check([self.row(sab_receipt_project_quantity=0)], required=True), 0)

    def test_legacy_missing(self):
        self.assertIsNone(self.run_check([]))

    def test_legacy_unknown(self):
        self.assertIsNone(self.run_check([self.row(sab_receipt_allocation_known=False)]))

    def test_new_missing(self):
        with self.assertRaises(ValidationError):
            self.run_check([], required=True)

    def test_new_unknown(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row(sab_receipt_allocation_known=False)], required=True)

    def test_foreign_requirement(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row(purchase_requirement_id=self.other)], required=True)

    def test_extra_foreign_event(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row(), self.row(purchase_requirement_id=self.other)], required=True)

    def test_duplicate(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row(), self.row()], required=True)

    def test_nonfinite_ledger(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row(quantity=float("nan"))], required=True)

    def test_nonfinite_native(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row()], required=True, received=float("nan"))

    def test_other_move_unaffected(self):
        self.assertEqual(self.run_check([self.row(), self.row(odoo_stock_move_id=2)], required=True), 3)

    def test_quantity_mismatch(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row(quantity=5)], required=True)

    def test_wrong_unit(self):
        with self.assertRaises(ValidationError):
            self.run_check([self.row(unit="m")], required=True)


if __name__ == "__main__":
    unittest.main()
