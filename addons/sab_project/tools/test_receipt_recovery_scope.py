"""Isolated checks of the actual recovery scope; no Odoo runtime."""
import ast
import math
from math import isfinite
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import Mock, patch


class ValidationError(Exception):
    pass


class Records(list):
    @property
    def ids(self):
        return [x.id for x in self]

    def filtered(self, f):
        if isinstance(f, str):
            return Records(x for x in self if getattr(x, f))
        return Records(x for x in self if f(x))

    def __sub__(self, other):
        return Records(x for x in self if x not in other)

    def __and__(self, other):
        return Records(x for x in self if x in other)

    def __getattr__(self, attr):
        return Records(v for x in self for v in getattr(x, attr))


class StockMoveCount:
    def __init__(self, order):
        self.order = order

    def with_context(self, **kwargs):
        return self

    def sudo(self):
        return self

    def search_count(self, domain):
        field, operator, ids = domain[0]
        assert (field, operator) == ("origin_returned_move_id", "in")
        return sum(getattr(getattr(move, field, None), "id", None) in ids
                   for move in self.order.order_line.move_ids)


class ReceiptLine(N):
    sab_material_allocation_grouped = False

    def ensure_one(self):
        pass

    @property
    def sab_receipt_open_stock_qty(self):
        return max(self.product_qty - self.qty_received, 0.0)

    @property
    def sab_receipt_line_status(self):
        comparison = self.product_uom_id.compare(self.qty_received, self.product_qty)
        if comparison == 0:
            return "full"
        if comparison > 0:
            return "over"
        return "partial" if self.qty_received > 0 else "open"


class Unit:
    factor = 1.0
    rounding = .01

    def _has_common_reference(self, target):
        return isinstance(target, Unit)

    def compare(self, a, b):
        return (round(a, 2) > round(b, 2)) - (round(a, 2) < round(b, 2))

    def _compute_quantity(self, qty, uom, rounding_method=None, round=True):
        return qty


SOURCE = Path(__file__).resolve().parents[1] / "models" / "sab_receipt_line_delete_fix.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
CLS = next(n for n in TREE.body if isinstance(n, ast.ClassDef)
           and n.name == "PurchaseOrderSabReceiptRecovery")
METHODS = {n.name: n for n in CLS.body if isinstance(n, ast.FunctionDef)}
namespace = {"ValidationError": ValidationError, "isfinite": isfinite, "math": math,
             "_entry_rounded_quantity": lambda qty, uom: round(qty, 2)}
bridge = SOURCE.parent / "sab_odoo_stock_bridge.py"
splitter = next(node for node in ast.walk(ast.parse(bridge.read_text()))
                if isinstance(node, ast.FunctionDef) and node.name == "_sab_split_grouped_receipt_values")
exec(compile(ast.Module(body=[splitter], type_ignores=[]), str(bridge), "exec"), namespace)
ReceiptLine._sab_split_grouped_receipt_values = namespace[splitter.name]
unit_tree = ast.parse((SOURCE.parent / "sab_odoo_purchase_project_status.py").read_text())
unit_check = next(node for node in unit_tree.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_check_entry_unit")
exec(compile(ast.Module(body=[unit_check], type_ignores=[]), str(SOURCE), "exec"), namespace)
for node in TREE.body:
    if isinstance(node, ast.FunctionDef) and node.name in (
            "_pending_receipt_quantities", "_receipt_line_needs_recovery", "_exact_receipt_gap"):
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec"), namespace)
for name in ("_sab_receipt_stock_lines", "_sab_validate_recovery_moves", "_sab_receipt_recovery_quantities", "_compute_sab_receipt_recovery_needed", "_sab_exact_recovery_plan", "_sab_create_exact_recovery_moves"):
    node = METHODS[name]
    node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec"), namespace)


class Order(N):
    _sab_receipt_stock_lines = namespace["_sab_receipt_stock_lines"]
    _sab_validate_recovery_moves = namespace["_sab_validate_recovery_moves"]
    _sab_receipt_recovery_quantities = namespace["_sab_receipt_recovery_quantities"]
    _sab_exact_recovery_plan = namespace["_sab_exact_recovery_plan"]
    _sab_create_exact_recovery_moves = namespace["_sab_create_exact_recovery_moves"]

    def ensure_one(self):
        pass


def order(qty=4, received=1):
    source = N(usage="supplier")
    dest = N(usage="internal")
    line = ReceiptLine(id=1, display_type=False, product_id=N(type="consu"),
             product_qty=qty, qty_received=received, product_uom_id=Unit(),
             qty_received_method="stock_moves", move_ids=Records(), move_dest_ids=Records(),
             _get_qty_procurement=lambda: received)
    rec = Order(sab_is_suite_order=True, state="purchase", picking_ids=Records([N(state="done")]),
                company_id=1, dest_address_id=False, partner_id=N(property_stock_supplier=source),
                picking_type_id=N(code="incoming", warehouse_id=N(reception_steps="one_step", lot_stock_id=dest),
                                  default_location_dest_id=dest), order_line=Records([line]))
    line.product_id.uom_id = line.product_uom_id
    rec.env = {"stock.move": StockMoveCount(rec)}
    return rec


class TestReceiptRecoveryScope(unittest.TestCase):
    def test_exact_native_recovery_keeps_project_and_free_gaps_separate(self):
        rec = order(qty=7, received=3)
        line = rec.order_line[0]
        line.sab_material_allocation_grouped = True
        line.order_id = rec
        line.product_id.id = 10
        line.product_uom_id.id = 11
        rec.company_id = N(id=12)
        rec.partner_id.property_stock_supplier.id = 13
        rec.picking_type_id.warehouse_id.lot_stock_id.id = 14
        requirement = N(id=15, project_id=N(id=16), bom_id=N(id=17), source_cabinet_bom_id=N(id=18))
        empty = N(id=False, project_id=N(id=False), bom_id=N(id=False), source_cabinet_bom_id=N(id=False))
        line._sab_grouped_receipt_gaps = lambda: [(requirement, 1), (empty, 3)]
        line._get_stock_move_price_unit = lambda: 25
        template = dict(product_uom_qty=4, price_unit=25, product_id=10, product_uom=11,
                        purchase_line_id=1, company_id=12, location_id=13, location_dest_id=14)
        line._prepare_stock_move_vals = Mock(return_value=template)
        rec.reference_ids = [100]
        picking, moves = Mock(), Mock()
        moves._action_confirm.return_value = moves
        rec.env["stock.move"] = Mock()
        rec.env["stock.move"].create.return_value = moves
        rec._sab_create_exact_recovery_moves({1: 4}, existing_picking=picking)
        rec.env["stock.move"].create.assert_called_once_with([
            dict(template, product_uom_qty=1, sab_purchase_requirement_id=15, sab_project_id=16,
                 sab_procurement_bom_id=17, sab_source_cabinet_bom_id=18),
            dict(template, product_uom_qty=3, sab_purchase_requirement_id=False, sab_project_id=False,
                 sab_procurement_bom_id=False, sab_source_cabinet_bom_id=False),
        ])
        moves._action_confirm.assert_called_once_with(merge=False)
        self.assertFalse(moves._action_done.called)
        self.assertFalse(picking.button_validate.called)
        template["product_uom_qty"] = 5
        with self.assertRaises(ValidationError):
            rec._sab_create_exact_recovery_moves({1: 5}, existing_picking=picking)
        self.assertEqual(rec.env["stock.move"].create.call_count, 1)

    def test_exact_stock_plan_uses_verified_quantity_not_purchase_remainder(self):
        rec = order(qty=1, received=1)
        line = rec.order_line[0]
        line.product_id.active = line.product_id.is_storable = True
        line.product_id.tracking = "none"
        with patch.dict(namespace, {"_receipt_overview_values": lambda line: (Unit(), 250, 249, 1, "partial")}):
            self.assertEqual(rec._sab_exact_recovery_plan(rec.order_line), {1: 1})
            line._get_qty_procurement = lambda: 2
            with self.assertRaises(ValidationError):
                rec._sab_exact_recovery_plan(rec.order_line)

    def test_exact_stock_plan_refuses_tracking_and_already_complete(self):
        rec = order(qty=1, received=1)
        line = rec.order_line[0]
        line.product_id.active = line.product_id.is_storable = True
        line.product_id.tracking = "lot"
        with patch.dict(namespace, {"_receipt_overview_values": lambda line: (Unit(), 250, 249, 1, "partial")}):
            with self.assertRaises(ValidationError):
                rec._sab_exact_recovery_plan(rec.order_line)
        line.product_id.tracking = "none"
        with patch.dict(namespace, {"_receipt_overview_values": lambda line: (Unit(), 250, 250, 0, "full")}):
            with self.assertRaises(ValidationError):
                rec._sab_exact_recovery_plan(rec.order_line)

    def test_exact_native_creation_uses_stock_unit_and_never_books(self):
        rec = order(qty=1, received=1)
        line = rec.order_line[0]
        unit = Unit()
        line.product_id.uom_id = unit
        line._get_stock_move_price_unit = Mock(return_value=25)
        line._prepare_stock_move_vals = Mock(return_value={"product_uom_qty": 1})
        rec.reference_ids = [100]
        rec._prepare_picking = Mock(return_value={"origin": "SYN"})
        picking, moves = Mock(), Mock()
        moves._action_confirm.return_value = moves
        rec.env["stock.picking"] = Mock()
        rec.env["stock.picking"].create.return_value = picking
        rec.env["stock.move"] = Mock()
        rec.env["stock.move"].create.return_value = moves
        rec._sab_create_exact_recovery_moves({1: 1})
        line._prepare_stock_move_vals.assert_called_once_with(picking, 25, 1, unit)
        rec.env["stock.move"].create.assert_called_once_with([{"product_uom_qty": 1}])
        moves._action_confirm.assert_called_once_with(merge=False)
        moves._action_assign.assert_called_once_with()
        picking.action_confirm.assert_called_once_with()
        self.assertFalse(picking.button_validate.called)
        self.assertFalse(moves._action_done.called)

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

    def add_open(self, rec, qty=2, picked=False):
        line = ReceiptLine(id=2, display_type=False, product_id=N(type="consu", name="other"),
                 product_qty=2, qty_received=0, product_uom_id=Unit(),
                 qty_received_method="stock_moves", move_ids=Records(), move_dest_ids=Records(),
                 _get_qty_procurement=lambda: qty)
        picking = N(state="assigned", picking_type_id=rec.picking_type_id, company_id=rec.company_id,
                    return_id=False, sab_supplier_delivery_note_number=False)
        move = N(id=20+len(rec.order_line), state="assigned", purchase_line_id=line, picking_id=picking, company_id=rec.company_id,
                 product_id=line.product_id, location_id=rec.partner_id.property_stock_supplier,
                 location_dest_id=rec.picking_type_id.default_location_dest_id,
                 origin_returned_move_id=False, picked=picked, move_orig_ids=[], move_dest_ids=[],
                 product_uom=Unit(), product_uom_qty=qty)
        line.product_id.uom_id = line.product_uom_id
        move.product_uom = line.product_uom_id
        line.move_ids.append(move)
        rec.order_line.append(line)
        rec.picking_ids.append(picking)
        return line, picking, move

    def test_other_open_receipt_does_not_hide_missing_line(self):
        rec = order()
        self.add_open(rec)
        self.assertEqual(rec._sab_receipt_recovery_quantities(), {1: 3})
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertTrue(rec.sab_receipt_recovery_needed)

    def test_open_move_with_incomplete_same_line_quantity(self):
        rec = order()
        self.add_open(rec, qty=1)
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_picked_open_move(self):
        rec = order()
        self.add_open(rec, picked=True)
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_open_receipt_with_delivery_note(self):
        rec = order()
        _, picking, _ = self.add_open(rec)
        picking.sab_supplier_delivery_note_number = "LS"
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_multiple_open_pickings(self):
        rec = order()
        self.add_open(rec)
        self.add_open(rec)
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_return_move(self):
        rec = order()
        rec.order_line[0].move_ids.append(N(id=30, state="done", origin_returned_move_id=N(id=99),
                                            move_orig_ids=[], move_dest_ids=[]))
        with self.assertRaises(ValidationError):
            rec._sab_receipt_recovery_quantities()

    def test_gap_is_not_native_picking_status(self):
        rec = order()
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertTrue(rec.sab_receipt_recovery_needed)
        rec.picking_ids.append(N(state="assigned"))
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertTrue(rec.sab_receipt_recovery_needed)
        line = rec.order_line[0]
        line.move_ids.append(N(state="assigned", product_uom=line.product_uom_id,
                               product_id=line.product_id, origin_returned_move_id=False,
                               location_id=N(usage="supplier"), product_uom_qty=3))
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertFalse(rec.sab_receipt_recovery_needed)
        line.move_ids[0].product_uom_qty = 1
        namespace["_compute_sab_receipt_recovery_needed"]([rec])
        self.assertTrue(rec.sab_receipt_recovery_needed)

    def test_exact_gap_and_no_duplicate_pending(self):
        rec = order(qty=6, received=2)
        line = rec.order_line[0]
        line.move_ids.append(N(state="assigned", product_uom=line.product_uom_id,
                               product_id=line.product_id, origin_returned_move_id=False,
                               location_id=N(usage="supplier"), product_uom_qty=2))
        line._get_qty_procurement = lambda: 4
        gap = namespace["_exact_receipt_gap"]
        self.assertEqual(gap(line, line.product_uom_id, 4), 2)
        line.move_ids[0].product_uom_qty = 4
        line._get_qty_procurement = lambda: 6
        self.assertEqual(gap(line, line.product_uom_id, 4), 0)
        line.move_ids[0].product_uom_qty = 5
        line._get_qty_procurement = lambda: 7
        with self.assertRaises(ValidationError):
            gap(line, line.product_uom_id, 4)

    def test_exact_creation_reuses_existing_picking_without_confirming_old_moves(self):
        rec = order()
        line = rec.order_line[0]
        line._get_stock_move_price_unit = Mock(return_value=20)
        line._prepare_stock_move_vals = Mock(return_value={"product_uom_qty": 2})
        rec.reference_ids = [100]
        picking, moves = Mock(), Mock()
        moves._action_confirm.return_value = moves
        rec.env["stock.picking"] = Mock()
        rec.env["stock.move"] = Mock()
        rec.env["stock.move"].create.return_value = moves
        rec._sab_create_exact_recovery_moves({1: 2}, existing_picking=picking)
        self.assertFalse(rec.env["stock.picking"].create.called)
        self.assertFalse(picking.action_confirm.called)
        self.assertFalse(picking.button_validate.called)
        line._prepare_stock_move_vals.assert_called_once_with(picking, 20, 2, line.product_id.uom_id)
        moves._action_confirm.assert_called_once_with(merge=False)
        moves._action_assign.assert_called_once_with()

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
