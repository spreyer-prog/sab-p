"""Isolated action/role delegation regression; does not replace native Odoo."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "sab_purchase_bulk_and_merge.py"
VIEW = ROOT / "views" / "sab_purchase_bulk_and_merge_views.xml"


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


def load_action():
    tree = ast.parse(MODEL.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == "PurchaseOrderSabBulkAndMerge")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == "action_sab_direct_order")
    ns = {"ValidationError": ValidationError, "_": lambda value: value}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(MODEL), "exec"), ns)
    return ns["action_sab_direct_order"]


class Orders(list):
    def __init__(self, *states, suite=True, allowed=True, stale=None, deny=False):
        super().__init__(SimpleNamespace(id=i + 1, state=state,
                                        sab_is_suite_order=suite)
                         for i, state in enumerate(states))
        self.events = []
        self.allowed = allowed
        self.stale = stale
        self.deny = deny

    def exists(self):
        return self

    @property
    def ids(self):
        return [r.id for r in self]

    def check_access(self, mode):
        self.events.append(("access", mode))
        if self.deny:
            raise AccessError()

    def _sab_lock_membership_heads(self):
        self.events.append("lock")

    def invalidate_recordset(self, fields):
        self.events.append(("refresh", fields))
        if self.stale:
            self[-1].state = self.stale

    def button_approve(self):
        self.events.append(("approve", self.ids))
        if not self.allowed:
            raise AccessError()

    def _sab_merge_by_supplier(self):
        raise AssertionError("Approval must not merge orders")

    def button_confirm(self):
        raise AssertionError("Approval must not submit orders")


class TestDirectBulkApproval(unittest.TestCase):
    def test_batch(self):
        orders = Orders("draft", "sent", "to approve", "purchase")
        action = load_action()(orders)
        self.assertEqual(action["domain"], [("id", "in", [1, 2, 3, 4])])
        self.assertEqual(orders.events[-1], ("approve", [1, 2, 3, 4]))

    def test_lock_before_refresh(self):
        orders = Orders("draft")
        load_action()(orders)
        self.assertEqual(orders.events[:3], [
            ("access", "write"), "lock", ("refresh", ["state", "sab_is_suite_order"])])

    def test_empty(self):
        with self.assertRaises(ValidationError):
            load_action()(Orders())

    def test_cancelled(self):
        orders = Orders("draft", "cancel")
        self.assertRaises(ValidationError, load_action(), orders)
        self.assertEqual(len(orders.events), 3)

    def test_regular(self):
        orders = Orders("draft", suite=False)
        self.assertRaises(ValidationError, load_action(), orders)
        self.assertEqual(len(orders.events), 3)

    def test_stale(self):
        orders = Orders("draft", "sent", stale="cancel")
        self.assertRaises(ValidationError, load_action(), orders)
        self.assertEqual(len(orders.events), 3)

    def test_access_denied(self):
        orders = Orders("draft", deny=True)
        self.assertRaises(AccessError, load_action(), orders)
        self.assertEqual(orders.events, [("access", "write")])

    def test_approval_denied(self):
        orders = Orders("purchase", allowed=False)
        self.assertRaises(AccessError, load_action(), orders)
        self.assertEqual(orders.events[-1], ("approve", [1]))

    def test_list_action_requires_selection_and_separate_approval_or_dispatch(self):
        arch = ElementTree.parse(VIEW)
        self.assertFalse(arch.findall(".//header/button[@name='action_sab_direct_order']"))
        buttons = arch.findall(".//header/button[@name='action_sab_choose_order']")
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].get("type"), "object")
        self.assertEqual(buttons[0].get("string"), "Bestellen")
        self.assertEqual(buttons[0].get("groups"),
                         "sab_project.group_sab_purchasing,sab_project.group_sab_purchase_approver,base.group_system")
        self.assertNotEqual(buttons[0].get("display"), "always")
        dashboard = ElementTree.parse(ROOT / "views" / "sab_order_dashboard_views.xml")
        manual, = dashboard.findall(".//footer/button[@name='action_manual']")
        self.assertEqual(manual.get("groups"), "sab_project.group_sab_purchase_approver,base.group_system")
        self.assertEqual(manual.get("invisible"), "not can_manual")
        mail, = dashboard.findall(".//footer/button[@name='action_mail']")
        self.assertEqual(mail.get("groups"), "sab_project.group_sab_purchasing,base.group_system")
        self.assertEqual(mail.get("invisible"), "not can_mail")
        self.assertTrue(mail.get("confirm"))

    def test_optional_inquiry_is_direct_form_action(self):
        bulk = ElementTree.parse(VIEW)
        dashboard = ElementTree.parse(ROOT / "views" / "sab_order_dashboard_views.xml")
        for arch in (bulk, dashboard):
            self.assertFalse(arch.findall(".//header/button[@name='action_sab_prepare_supplier_inquiries']"))
            self.assertTrue(arch.findall(".//header/button[@name='action_sab_choose_order']"))
            self.assertTrue(arch.findall(".//header/button[@name='action_sab_merge_selected_orders']"))
        inquiry, = bulk.findall(".//button[@name='action_sab_send_supplier_inquiry']")
        self.assertEqual(inquiry.get("type"), "object")
        self.assertEqual(inquiry.get("class"), "btn-secondary")
        self.assertEqual(inquiry.get("string"), "Angebotsanfrage (optional)")
        self.assertEqual(inquiry.get("groups"), "sab_project.group_sab_purchasing,base.group_system")
        self.assertEqual(inquiry.get("invisible"),
                         "not sab_is_suite_order or not (context.get('sab_order_dashboard') or context.get('sab_supplier_inquiry_mode')) or state not in ('draft','sent')")
