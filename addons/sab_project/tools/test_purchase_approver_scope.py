"""Exercise the actual guard methods against small recordset doubles.

This is not an Odoo ACL, database or purchase integration test.
"""
from pathlib import Path
from importlib import import_module
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


class AccessError(Exception):
    pass


class Env:
    def __init__(self, *, uid=7, cr=None, context=None, purchasing=False):
        self.uid = uid
        self.cr = cr if cr is not None else object()
        self.context = context or {}
        self.user = SimpleNamespace(has_group=lambda group: group ==
            "sab_project.group_sab_purchase_approver" or (
            purchasing and group == "sab_project.group_sab_purchasing"))
        self.orders = {1: True, 2: True, 3: False}
        self.calls = []
        self.approve_hook = None

    def is_superuser(self):
        return False

    def __getitem__(self, name):
        assert name == "purchase.order"
        return Order(self, [])


class Model:
    def __init__(self, env, ids=(), order_ids=()):
        self.env = env
        self.ids = list(ids)
        self.order_ids = list(order_ids)

    def __bool__(self):
        return bool(self.ids)

    def filtered(self, field):
        assert field == "sab_is_suite_order"
        return Order(self.env, [i for i in self.ids if self.env.orders[i]])

    def mapped(self, field):
        assert field == "order_id"
        return Order(self.env, self.order_ids)

    def browse(self, ids):
        return Order(self.env, [ids] if isinstance(ids, int) else ids)

    def __or__(self, other):
        return Order(self.env, sorted(set(self.ids) | set(other.ids)))

    def default_get(self, fields):
        return {f: self.env.context.get("default_" + f) for f in fields}

    def check_access(self, mode):
        self.env.calls.append(("access", mode))

    def write(self, vals):
        self.env.calls.append(("write", self.ids, vals))
        return True

    def create(self, vals_list):
        self.env.calls.append(("create", vals_list))
        return True

    def unlink(self):
        self.env.calls.append(("unlink", self.ids))
        return True

    def button_approve(self, force=False):
        self.write({"state": "purchase"})
        if self.env.approve_hook:
            self.env.approve_hook()
        return True

    def with_context(self, **context):
        self.env.context.update(context)
        return self


# Load the actual sibling modules without importing the Odoo add-on package.
_fixture_package = ModuleType("_sab_purchase_approver_fixture")
_fixture_package.__path__ = [str(Path(__file__).resolve().parents[1] / "models")]
with patch.dict(sys.modules, {
    _fixture_package.__name__: _fixture_package,
    "odoo": SimpleNamespace(api=SimpleNamespace(model_create_multi=lambda f: f),
                            models=SimpleNamespace(Model=Model)),
    "odoo.exceptions": SimpleNamespace(AccessError=AccessError),
}):
    namespace = vars(import_module(
        _fixture_package.__name__ + ".sab_odoo_purchase_approver_edit_security"
    ))
Order = namespace["PurchaseOrderSabApproverEditSecurity"]
Line = namespace["PurchaseOrderLineSabApproverEditSecurity"]


class TestPurchaseApproverScope(unittest.TestCase):
    def setUp(self):
        self.env = Env(context={"sab_purchase_approval_transition": True})
        self.order = Order(self.env, [1])

    def test_client_context_does_not_authorize_write(self):
        with self.assertRaises(AccessError):
            self.order.write({"partner_ref": "unauthorized"})
        self.assertFalse(self.env.calls)

    def test_legitimate_approval_and_scope_reset(self):
        self.assertTrue(self.order.button_approve())
        self.assertIn(("write", [1], {"state": "purchase"}), self.env.calls)
        with self.assertRaises(AccessError):
            self.order.write({"partner_ref": "unauthorized"})

    def test_scope_is_reset_after_exception(self):
        def fail():
            raise RuntimeError("failed approval")
        self.env.approve_hook = fail
        with self.assertRaises(RuntimeError):
            self.order.button_approve()
        with self.assertRaises(AccessError):
            self.order.write({"state": "purchase"})

    def test_scope_cannot_authorize_other_order(self):
        self.env.approve_hook = lambda: Order(self.env, [2]).write({"state": "purchase"})
        with self.assertRaises(AccessError):
            self.order.button_approve()

    def test_scope_cannot_authorize_other_user_or_cursor(self):
        for env in (Env(uid=8, cr=self.env.cr), Env(uid=self.env.uid)):
            with self.subTest(uid=env.uid, same_cursor=env.cr is self.env.cr):
                self.env.approve_hook = lambda: Order(env, [1]).write({"state": "purchase"})
                with self.assertRaises(AccessError):
                    self.order.button_approve()

    def test_suite_marker_cannot_be_added_or_removed(self):
        with self.assertRaises(AccessError):
            Order(self.env, [3]).write({"sab_is_suite_order": True})
        with self.assertRaises(AccessError):
            self.order.write({"sab_is_suite_order": False})

    def test_create_cannot_use_suite_marker_default(self):
        self.env.context["default_sab_is_suite_order"] = True
        with self.assertRaises(AccessError):
            Order(self.env).create([{}])
        self.assertTrue(Order(self.env).create([{"sab_is_suite_order": False}]))

    def test_pure_approver_cannot_delete_suite_order(self):
        with self.assertRaises(AccessError):
            self.order.unlink()

    def test_line_create_cannot_use_protected_order_default(self):
        self.env.context["default_order_id"] = 1
        with self.assertRaises(AccessError):
            Line(self.env).create([{}])
        self.assertTrue(Line(self.env).create([{"order_id": 3}]))

    def test_line_reparent_checks_source_and_destination(self):
        for source, target in ((1, 3), (3, 1)):
            with self.subTest(source=source, target=target):
                with self.assertRaises(AccessError):
                    Line(self.env, [9], [source]).write({"order_id": target})
        self.assertTrue(Line(self.env, [9], [3]).write({"product_qty": 2}))

    def test_ordinary_order_and_operational_buyer_unchanged(self):
        self.assertTrue(Order(self.env, [3]).write({"partner_ref": "normal"}))
        buyer = Env(purchasing=True)
        self.assertTrue(Order(buyer, [1]).write({"partner_ref": "buyer"}))
        self.assertTrue(Line(buyer, [9], [1]).write({"product_qty": 2}))


if __name__ == "__main__":
    unittest.main()
