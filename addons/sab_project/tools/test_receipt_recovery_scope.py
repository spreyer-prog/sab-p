"""Isolated checks of the actual recovery scope; no Odoo runtime."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as N


class ValidationError(Exception):
    pass


class Records(list):
    def filtered(self, f):
        return Records(x for x in self if f(x))

    def __getattr__(self, attr):
        return Records(v for x in self for v in getattr(x, attr))


class Unit:
    def compare(self, a, b):
        return (round(a, 2) > round(b, 2)) - (round(a, 2) < round(b, 2))


SOURCE = Path(__file__).resolve().parents[1] / "models" / "sab_receipt_line_delete_fix.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
CLS = next(n for n in TREE.body if isinstance(n, ast.ClassDef)
           and n.name == "PurchaseOrderSabReceiptRecovery")
METHODS = {n.name: n for n in CLS.body if isinstance(n, ast.FunctionDef)}
namespace = {"ValidationError": ValidationError}
for name in ("_sab_receipt_stock_lines", "_sab_receipt_recovery_quantities", "_compute_sab_receipt_recovery_needed"):
    node = METHODS[name]
    node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec"), namespace)


class Order(N):
    _sab_receipt_stock_lines = namespace["_sab_receipt_stock_lines"]
    _sab_receipt_recovery_quantities = namespace["_sab_receipt_recovery_quantities"]

    def ensure_one(self):
        pass


def order(qty=4, received=1):
    source = N(usage="supplier")
    dest = N(usage="internal")
    line = N(id=1, display_type=False, product_id=N(type="consu"),
             product_qty=qty, qty_received=received, product_uom_id=Unit(),
             qty_received_method="stock_moves", move_ids=Records(), move_dest_ids=Records(),
             _get_qty_procurement=lambda: received)
    return Order(sab_is_suite_order=True, state="purchase", picking_ids=Records([N(state="done")]),
                 company_id=1, dest_address_id=False, partner_id=N(property_stock_supplier=source),
                 picking_type_id=N(code="incoming", warehouse_id=N(reception_steps="one_step", lot_stock_id=dest),
                                   default_location_dest_id=dest), order_line=Records([line]))


class TestReceiptRecoveryScope(unittest.TestCase):
    def test_exact_remainder(self):
        self.assertEqual(order()._sab_receipt_recovery_quantities(), {1: 3})

    def test_already_fulfilled(self):
        with self.assertRaises(ValidationError):
            order(received=4)._sab_receipt_recovery_quantities()

    def test_overdelivered(self):
        with self.assertRaises(ValidationError):
            order(received=5)._sab_receipt_recovery_quantities()

    def test_negative_net(self):
        with self.assertRaises(ValidationError):
            order(received=-1)._sab_receipt_recovery_quantities()

    def test_procurement_mismatch(self):
        rec = order()
        rec.order_line[0]._get_qty_procurement = lambda: 2
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_multistep(self):
        rec = order()
        rec.picking_type_id.warehouse_id.reception_steps = "two_steps"
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_open_move(self):
        rec = order()
        rec.order_line[0].move_ids.append(N(state="assigned", move_orig_ids=[], move_dest_ids=[]))
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_return_move(self):
        rec = order()
        rec.order_line[0].move_ids.append(N(state="done", origin_returned_move_id=1,
                                            move_orig_ids=[], move_dest_ids=[]))
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_gap_is_not_native_picking_status(self):
        rec = order()
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertTrue(rec.sab_receipt_recovery_needed)
        rec.picking_ids.append(N(state="assigned"))
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertFalse(rec.sab_receipt_recovery_needed)

    def test_completed_and_non_suite(self):
        a, b = order(received=4), order()
        b.sab_is_suite_order = False
        namespace["_compute_sab_receipt_recovery_needed"]([a, b])
        self.assertFalse(a.sab_receipt_recovery_needed)
        self.assertFalse(b.sab_receipt_recovery_needed)

    def test_rounding(self):
        rec = order(qty=4, received=3.999)
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertFalse(rec.sab_receipt_recovery_needed)


if __name__ == "__main__":
    unittest.main()
