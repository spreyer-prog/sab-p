"""Isolated checks of the actual receipt snapshot methods, without Odoo."""
import ast
import math
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class ValidationError(Exception):
    pass


class Base:
    def ensure_one(self):
        pass

    def write(self, vals):
        self.__dict__.update(vals)
        return True


def load_method(filename, original_class, method_name, class_name, base=None):
    path = Path(__file__).resolve().parents[1] / "models" / filename
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == original_class)
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == method_name)
    namespace = {"math": math, "ValidationError": ValidationError,
                 "_": lambda message: message, "Base": Base}
    source = "class " + class_name + ("(Base)" if base else "") + ":\n"
    source += "\n".join("    " + line for line in ast.unparse(method).splitlines())
    exec(source, namespace)
    return namespace[class_name]


Receipt = load_method("sab_odoo_stock_bridge.py", "SabStockMovementOdooBridge",
                      "_sab_set_receipt_allocation", "Receipt", base=Base)
Picking = load_method("sab_receipt_assignment_list.py", "StockPickingSabReceiptAssignment",
                      "_sab_receipt_project_assignment", "Picking")


class Records(list):
    def __getattr__(self, attr):
        return getattr(self[0], attr)


class Store:
    def __init__(self, records):
        self.records = Records(records)

    def sudo(self):
        return self

    def search(self, domain, limit):
        assert domain == [("odoo_stock_move_id", "=", 7),
                          ("odoo_bridge_event", "=", "receipt")]
        # Do not filter by requirement: a conflicting receipt on the same
        # native move must be visible to the production identity guard.
        assert limit == 2
        return Records([record for record in self.records
                        if record.odoo_stock_move_id.id == 7
                        and record.odoo_bridge_event == "receipt"][:limit])


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.move = NS(id=7, state="done", product_id=42,
                       company_id=NS(currency_id=NS(id=1)))
        self.req = NS(id=9, unit="pcs")
        self.receipt = Receipt()
        self.receipt.__dict__.update(
            odoo_bridge_event="receipt", movement_type="receipt",
            odoo_stock_move_id=self.move, odoo_product_id=42, unit="pcs",
            purchase_requirement_id=self.req,
            quantity=6, sab_receipt_allocation_known=False,
            sab_receipt_project_quantity=0, sab_receipt_currency_id=False,
        )
        self.picking = Picking()
        self.picking.env = {"sab.stock.movement": Store([self.receipt])}

    def read(self, received=6, *, require_known=False):
        return self.picking._sab_receipt_project_assignment(
            self.move, self.req, received, require_known=require_known)

    def test_partial(self):
        self.receipt._sab_set_receipt_allocation(4)
        self.assertEqual(self.read(), 4)

    def test_booking_currency_snapshot(self):
        self.receipt._sab_set_receipt_allocation(4)
        self.assertEqual(self.receipt.sab_receipt_currency_id, 1)
        self.move.company_id.currency_id = NS(id=2)
        with self.assertRaises(ValidationError):
            self.receipt._sab_set_receipt_allocation(4)
        self.assertEqual(self.receipt.sab_receipt_currency_id, 1)

    def test_missing_currency_rejected_without_snapshot(self):
        self.move.company_id.currency_id = False
        with self.assertRaisesRegex(ValidationError, "Buchungswährung"):
            self.receipt._sab_set_receipt_allocation(4)
        self.assertFalse(self.receipt.sab_receipt_allocation_known)
        self.assertEqual(self.receipt.sab_receipt_project_quantity, 0)
        self.assertFalse(self.receipt.sab_receipt_currency_id)

    def test_zero(self):
        self.receipt._sab_set_receipt_allocation(0)
        self.assertEqual(self.read(), 0)

    def test_legacy(self):
        self.assertIsNone(self.read())

    def test_immutable(self):
        self.receipt._sab_set_receipt_allocation(4)
        with self.assertRaises(ValidationError):
            self.receipt._sab_set_receipt_allocation(6)
        self.assertEqual(self.read(), 4)

    def test_invalid_quantity(self):
        for qty in (-1, 7, float("nan"), float("inf")):
            with self.subTest(qty=qty), self.assertRaises(ValidationError):
                self.receipt._sab_set_receipt_allocation(qty)

    def test_wrong_product(self):
        self.receipt._sab_set_receipt_allocation(4)
        self.receipt.odoo_product_id = 43
        with self.assertRaises(ValidationError):
            self.read()

    def test_ledger_rounding(self):
        self.receipt._sab_set_receipt_allocation(6)
        self.assertAlmostEqual(self.read(5.9996), 5.9996)

    def test_wrong_unit(self):
        self.receipt._sab_set_receipt_allocation(4)
        self.receipt.unit = "m"
        with self.assertRaises(ValidationError):
            self.read()

    def test_wrong_receipt_quantity(self):
        self.receipt._sab_set_receipt_allocation(4)
        with self.assertRaises(ValidationError):
            self.read(5)

    def test_historical_without_event(self):
        self.picking.env = {"sab.stock.movement": Store([])}
        self.assertIsNone(self.read())

    def test_duplicate(self):
        self.picking.env = {"sab.stock.movement": Store([self.receipt, self.receipt])}
        with self.assertRaises(ValidationError):
            self.read()


    def test_new_without_event(self):
        self.picking.env = {"sab.stock.movement": Store([])}
        with self.assertRaisesRegex(ValidationError, "ohne nachgewiesene Lagerzuordnung"):
            self.read(require_known=True)

    def test_new_without_snapshot(self):
        with self.assertRaisesRegex(ValidationError, "ohne nachgewiesene Lagerzuordnung"):
            self.read(require_known=True)

    def test_new_known_zero(self):
        self.receipt._sab_set_receipt_allocation(0)
        self.assertEqual(self.read(require_known=True), 0)

    def test_wrong_requirement_even_for_historical(self):
        self.receipt.purchase_requirement_id = NS(id=10, unit="pcs")
        for strict in (False, True):
            with self.subTest(strict=strict), self.assertRaisesRegex(
                    ValidationError, "Projektzuordnung stimmt nicht"):
                self.read(require_known=strict)

    def test_conflicting_requirement_is_not_hidden(self):
        self.receipt._sab_set_receipt_allocation(4)
        other = NS(**self.receipt.__dict__)
        other.purchase_requirement_id = NS(id=10, unit="pcs")
        self.picking.env = {"sab.stock.movement": Store([self.receipt, other])}
        with self.assertRaisesRegex(ValidationError, "Mehrdeutige Zuordnung"):
            self.read(require_known=True)

    def test_unrelated_move_or_event_is_not_a_duplicate(self):
        self.receipt._sab_set_receipt_allocation(4)
        unrelated_move = NS(**self.receipt.__dict__)
        unrelated_move.odoo_stock_move_id = NS(id=8)
        unrelated_event = NS(**self.receipt.__dict__)
        unrelated_event.odoo_bridge_event = "return_release"
        self.picking.env = {"sab.stock.movement": Store([
            unrelated_move, unrelated_event, self.receipt])}
        self.assertEqual(self.read(require_known=True), 4)


if __name__ == "__main__":
    unittest.main()
