"""Exercise the actual overview action methods with isolated recordset doubles."""
import ast
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as N

SOURCE = Path(__file__).resolve().parents[1] / "models/sab_receipt_line_delete_fix.py"


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


def load_methods(source):
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == "PurchaseOrderLineReceiptOverview")
    names = {"_sab_check_receipt_overview_action", "_sab_receipt_overview_picking_action",
             "action_sab_open_receipt_from_overview", "action_sab_recover_receipt_from_overview"}
    methods = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in methods} == names
    def overview(line):
        comparison = line.product_uom_id.compare(line.qty_received, line.product_qty)
        state = "full" if comparison == 0 else ("over" if comparison > 0 else "partial")
        return line.product_uom_id, line.product_qty, line.qty_received, max(line.product_qty-line.qty_received, 0), state
    namespace = {"ValidationError": ValidationError, "_receipt_overview_values": overview}
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), "exec"), namespace)
    return {name: namespace[name] for name in names}


class Recordset(list):
    @property
    def ids(self):
        return [r.id for r in self]

    @property
    def id(self):
        return self[0].id

    @property
    def picking_id(self):
        by_id = {r.picking_id.id: r.picking_id for r in self if r.picking_id}
        return Recordset(by_id.values())

    def filtered(self, predicate):
        return Recordset(r for r in self if predicate(r))

    def check_access(self, mode):
        if any(mode in getattr(r, "denied", ()) for r in self):
            raise AccessError(mode)


class Environment:
    def __init__(self):
        self.company = object()
        self.picks = Recordset()
        self.cr = N(savepoint=nullcontext)

    def ref(self, xmlid):
        assert xmlid == "sab_project.view_sab_standard_receipt_list"
        return N(id=17)

    def __getitem__(self, model):
        assert model == "stock.picking"
        return N(browse=lambda rid: self.picks.filtered(lambda p: p.id == rid))


class Line:
    def ensure_one(self):
        pass

    def check_access(self, mode):
        if getattr(self, "denied", False):
            raise AccessError(mode)


for name, method in load_methods(SOURCE.read_text(encoding="utf-8")).items():
    setattr(Line, name, method)


class TestReceiptOverviewActions(unittest.TestCase):
    def setUp(self):
        self.line = line = Line()
        line.env = Environment()
        self.recovery_calls = 0
        self.role_denied = False
        self.order = line.order_id = N(
            sab_is_suite_order=True, state="purchase", company_id=line.env.company,
            check_access=lambda mode: None, _sab_check_purchase_action_user=self.check_role,
            action_sab_recover_receipt=self.recover,
        )
        line.product_id = N(type="consu")
        line.product_qty = 4
        line.qty_received = 2
        line.display_type = False
        line.product_uom_id = N(compare=lambda a, b: (a > b) - (a < b))
        line.move_ids = Recordset()

    def check_role(self):
        if self.role_denied:
            raise AccessError("role")

    def recover(self):
        self.recovery_calls += 1
        return {"res_id": 9}

    def move(self, rid, **overrides):
        line = self.line
        picking = N(id=rid, state="assigned", company_id=line.env.company,
                    picking_type_id=N(code="incoming"), sab_is_suite_receipt=True, return_id=False)
        move = N(state="assigned", purchase_line_id=line, product_id=line.product_id,
                 company_id=line.env.company, origin_returned_move_id=False,
                 picking_id=picking, location_id=N(usage="supplier"))
        move.__dict__.update(overrides)
        line.move_ids.append(move)
        line.env.picks.append(picking)
        return move

    def test_single_open_picking_and_edit_context(self):
        self.move(1)
        action = self.line.action_sab_open_receipt_from_overview()
        self.assertEqual((action["res_id"], action["view_mode"]), (1, "form"))
        self.assertTrue(action["context"]["edit"])
        self.assertFalse(action["context"]["create"])
        self.assertEqual(self.recovery_calls, 0)

    def test_multiple_pickings_and_duplicate_moves(self):
        first = self.move(1)
        self.move(1, picking_id=first.picking_id)
        self.move(2)
        action = self.line.action_sab_open_receipt_from_overview()
        self.assertEqual(action["domain"], [("id", "in", [1, 2])])
        self.assertEqual(action["view_mode"], "list,form")
        self.assertNotIn("res_id", action)

    def test_excludes_wrong_and_closed_moves(self):
        self.move(1, state="done")
        self.move(2).picking_id.state = "cancel"
        self.move(3, origin_returned_move_id=True)
        self.move(4).picking_id.return_id = True
        self.move(5).picking_id.picking_type_id.code = "outgoing"
        self.move(6, purchase_line_id=object())
        self.move(7, company_id=object())
        self.move(8, location_id=N(usage="internal"))
        self.move(9).picking_id.sab_is_suite_receipt = False
        self.move(10)
        self.assertEqual(self.line.action_sab_open_receipt_from_overview()["res_id"], 10)

    def test_missing_does_not_recover_implicitly(self):
        with self.assertRaises(ValidationError):
            self.line.action_sab_open_receipt_from_overview()
        self.assertEqual(self.recovery_calls, 0)

    def test_explicit_recovery_delegates_once(self):
        self.move(9)
        action = self.line.action_sab_recover_receipt_from_overview()
        self.assertEqual(action["res_id"], 9)
        self.assertEqual(self.recovery_calls, 1)

    def test_closed_line_denied(self):
        self.line.qty_received = 4
        for method in (self.line.action_sab_open_receipt_from_overview,
                       self.line.action_sab_recover_receipt_from_overview):
            with self.assertRaises(ValidationError):
                method()
        self.assertEqual(self.recovery_calls, 0)

    def test_foreign_company_denied(self):
        self.order.company_id = object()
        with self.assertRaises(ValidationError):
            self.line.action_sab_open_receipt_from_overview()

    def test_role_denied_before_recovery(self):
        self.role_denied = True
        with self.assertRaises(AccessError):
            self.line.action_sab_recover_receipt_from_overview()
        self.assertEqual(self.recovery_calls, 0)

    def test_no_write_access_to_picking(self):
        self.move(1).picking_id.denied = {"write"}
        with self.assertRaises(AccessError):
            self.line.action_sab_open_receipt_from_overview()

    def test_not_confirmed_or_not_suite(self):
        self.order.state = "draft"
        with self.assertRaises(ValidationError):
            self.line.action_sab_open_receipt_from_overview()
        self.order.state = "purchase"
        self.order.sab_is_suite_order = False
        with self.assertRaises(ValidationError):
            self.line.action_sab_open_receipt_from_overview()
