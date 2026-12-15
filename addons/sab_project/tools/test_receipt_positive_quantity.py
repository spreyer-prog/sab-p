"""Isolated contract for the actual incoming-receipt guard (not an Odoo runtime)."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as N


class ValidationError(Exception):
    pass


SOURCE = Path(__file__).resolve().parents[1] / "models" / "sab_odoo_purchase_bridge_runtime.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
CLASS = next(n for n in TREE.body if isinstance(n, ast.ClassDef)
             and n.name == "StockPickingSabPurchaseRuntime")
METHODS = {n.name: n for n in CLASS.body if isinstance(n, ast.FunctionDef)}
namespace = {"ValidationError": ValidationError}
exec(compile(ast.Module(body=[METHODS["_sab_check_positive_receipt_quantity"]],
                        type_ignores=[]), str(SOURCE), "exec"), namespace)


class Records(list):
    def filtered(self, f):
        return Records(x for x in self if f(x))


class Scope:
    _sab_check_positive_receipt_quantity = namespace["_sab_check_positive_receipt_quantity"]

    def __init__(self, *pickings):
        self.pickings = pickings

    def _sab_purchase_receipts_keep_backorder(self):
        return self.pickings


uom = N(compare=lambda a, b: (round(a, 2) > round(b, 2)) - (round(a, 2) < round(b, 2)))


def line(q, picked):
    return N(quantity=q, picked=picked, product_uom_id=uom)


def move(q, picked=False, state="assigned", lines=None):
    return N(quantity=q, picked=picked, state=state, product_uom=uom,
             move_line_ids=lines if lines is not None else [line(q, picked)])


def picking(*moves):
    return N(move_ids=Records(moves))


class TestReceiptPositiveQuantity(unittest.TestCase):
    def reject(self, *moves, **kw):
        with self.assertRaises(ValidationError):
            Scope(picking(*moves))._sab_check_positive_receipt_quantity(**kw)

    def test_zero(self):
        self.reject(move(0))

    def test_empty(self):
        self.reject()

    def test_done_cancel_not_counted(self):
        self.reject(move(2, state="done"), move(2, state="cancel"), move(0))

    def test_rounding(self):
        self.reject(move(.001))

    def test_positive(self):
        Scope(picking(move(0), move(1)))._sab_check_positive_receipt_quantity()

    def test_selected_zero_unselected_positive(self):
        self.reject(move(0, True), move(1))

    def test_unpicked_line_not_counted(self):
        self.reject(move(1, True, lines=[line(0, True), line(1, False)]), picked_only=True)

    def test_selected_positive(self):
        Scope(picking(move(1, True), move(0)))._sab_check_positive_receipt_quantity(picked_only=True)

    def test_direct_unpicked(self):
        self.reject(move(1), picked_only=True)

    def test_batch(self):
        with self.assertRaises(ValidationError):
            Scope(picking(move(1)), picking(move(0)))._sab_check_positive_receipt_quantity()

    def test_outside_scope(self):
        Scope()._sab_check_positive_receipt_quantity(picked_only=True)

    def test_guard_runs_before_both_native_booking_paths(self):
        # Only the read-only snapshot may precede the mandatory guard.
        expected = {
            "button_validate": "self._sab_check_positive_receipt_quantity()",
            "_action_done": "previously_done = completed_move_ids(self.move_ids)\n"
                            "self._sab_check_positive_receipt_quantity(picked_only=True)",
        }
        for name, prefix in expected.items():
            with self.subTest(entry=name):
                wanted = ast.parse(prefix).body
                actual = METHODS[name].body[:len(wanted)]
                self.assertEqual([ast.dump(node) for node in actual],
                                 [ast.dump(node) for node in wanted])


if __name__ == "__main__":
    unittest.main()
