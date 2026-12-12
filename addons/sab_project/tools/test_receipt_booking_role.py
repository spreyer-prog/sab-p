"""Exercise the actual security override without requiring an Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


class AccessError(Exception):
    pass


class Base:
    def __init__(self, rows, groups=(), sudo=False):
        self.rows = rows
        self.env = SimpleNamespace(is_superuser=lambda: sudo,
                                   user=SimpleNamespace(has_group=lambda group: group in groups))
        self.calls = []

    def filtered(self, predicate):
        return [row for row in self.rows if predicate(row)]

    def button_validate(self):
        self.calls.append("button")
        return "button"

    def _action_done(self):
        self.calls.append("done")
        return "done"


path = Path(__file__).resolve().parents[1] / "models" / "sab_odoo_receipt_security_fix.py"
source = ast.parse(path.read_text(encoding="utf-8"))
source.body = [node for node in source.body if isinstance(node, ast.ClassDef)]
namespace = {"models": SimpleNamespace(Model=Base), "AccessError": AccessError}
exec(compile(source, str(path), "exec"), namespace)
Picking = namespace["StockPickingSabReceiptSecurityFix"]


class TestReceiptBookingRole(unittest.TestCase):
    def test_denied_at_both_boundaries_before_super(self):
        for method in ("button_validate", "_action_done"):
            for state in ("draft", "assigned", "waiting"):
                with self.subTest(method=method, state=state):
                    row = SimpleNamespace(sab_is_suite_receipt=True, state=state)
                    picking = Picking([row], ("sab_project.group_sab_purchase_approval",))
                    with self.assertRaises(AccessError):
                        getattr(picking, method)()
                    self.assertEqual(picking.calls, [])

    def test_allowed_roles_and_sudo_preserve_native_result(self):
        for groups, sudo in [((), True), (("sab_project.group_sab_warehouse",), False),
                             (("sab_project.group_sab_purchasing",), False)]:
            with self.subTest(groups=groups, sudo=sudo):
                picking = Picking([SimpleNamespace(sab_is_suite_receipt=True, state="assigned")], groups, sudo)
                self.assertEqual(picking.button_validate(), "button")
                self.assertEqual(picking._action_done(), "done")
                self.assertEqual(picking.calls, ["button", "done"])

    def test_ordinary_and_completed_records_keep_native_behavior(self):
        picking = Picking([SimpleNamespace(sab_is_suite_receipt=False, state="assigned"),
                           SimpleNamespace(sab_is_suite_receipt=True, state="done"),
                           SimpleNamespace(sab_is_suite_receipt=True, state="cancel")])
        self.assertEqual(picking.button_validate(), "button")
        self.assertEqual(picking._action_done(), "done")

    def test_mixed_recordset_denied_atomically(self):
        picking = Picking([SimpleNamespace(sab_is_suite_receipt=False, state="assigned"),
                           SimpleNamespace(sab_is_suite_receipt=True, state="assigned")])
        with self.assertRaises(AccessError):
            picking._action_done()
        self.assertEqual(picking.calls, [])


if __name__ == "__main__":
    unittest.main()
