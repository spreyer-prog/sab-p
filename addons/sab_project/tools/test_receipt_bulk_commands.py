"""Isolated checks of the actual receipt bulk command guard (no Odoo runtime)."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as N


class ValidationError(Exception):
    pass


class Command:
    DELETE, UNLINK, CLEAR, SET = 2, 3, 5, 6


class Records(list):
    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))

    @property
    def ids(self):
        return [row.id for row in self]


class Receipt(N):
    def __getitem__(self, field_name):
        return getattr(self, field_name)


SOURCE = Path(__file__).resolve().parents[1] / "models" / "sab_receipt_line_delete_fix.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
CLS = next(node for node in TREE.body if isinstance(node, ast.ClassDef)
           and node.name == "StockPickingSabReceiptLineDeleteFix")
METHOD = next(node for node in CLS.body if isinstance(node, ast.FunctionDef)
              and node.name == "_sab_check_receipt_move_bulk_commands")
NAMESPACE = {"ValidationError": ValidationError, "Command": Command}
exec(compile(ast.Module(body=[METHOD], type_ignores=[]), str(SOURCE), "exec"), NAMESPACE)
check = NAMESPACE[METHOD.name]


def receipt(suite=True, state="assigned", code="incoming"):
    moves = Records([N(id=1, purchase_line_id=N(order_id=N(sab_is_suite_order=True))),
                     N(id=2, purchase_line_id=False)])
    return Receipt(sab_is_suite_receipt=suite, state=state, picking_type_id=N(code=code),
                   move_ids=moves, move_ids_without_package=moves,
                   _fields={"move_ids": True, "move_ids_without_package": True})


class TestReceiptBulkCommands(unittest.TestCase):
    def test_clear(self):
        with self.assertRaises(ValidationError):
            check(Records([receipt()]), {"move_ids": [(5, 0, 0)]})

    def test_set_removes_demand(self):
        with self.assertRaises(ValidationError):
            check(Records([receipt()]), {"move_ids_without_package": [(6, 0, [2])]})

    def test_set_retains_demand(self):
        check(Records([receipt()]), {"move_ids": [(6, 0, [1])]})

    def test_single_delete_preserves_existing_normalization_path(self):
        check(Records([receipt()]), {"move_ids": [(2, 1, 0), (3, 1, 0)]})

    def test_batch_delete_and_unlink(self):
        for operation in (2, 3):
            with self.subTest(operation=operation), self.assertRaises(ValidationError):
                check(Records([receipt(), receipt(False)]), {"move_ids": [(operation, 1, 0)]})

    def test_normal_picking_and_outgoing_unchanged(self):
        for row in (receipt(False), receipt(code="outgoing"), receipt(state="done"), receipt(state="cancel")):
            check(Records([row]), {"move_ids": [(5, 0, 0)]})

    def test_quantity_update_and_unrelated_fields(self):
        check(Records([receipt()]), {"move_ids": [(1, 1, {"quantity": 0.0})]})
        check(Records([receipt()]), {"note": "Test"})

    def test_only_actual_field_membership_protected(self):
        row = receipt()
        row.move_ids_without_package = Records([row.move_ids[1]])
        check(Records([row]), {"move_ids_without_package": [(5, 0, 0)]})

    def test_legacy_field_absent_in_odoo19(self):
        row = receipt()
        del row._fields["move_ids_without_package"]
        del row.move_ids_without_package
        # Native ORM rejects unknown fields; the SAB guard must not dereference them.
        check(Records([row]), {"move_ids_without_package": [(5, 0, 0)]})
        with self.assertRaises(ValidationError):
            check(Records([row]), {"move_ids": [(5, 0, 0)]})

    def test_batch_unrelated_move_not_blocked(self):
        check(Records([receipt(), receipt(False)]), {"move_ids": [(2, 2, 0)]})


if __name__ == "__main__":
    unittest.main()
