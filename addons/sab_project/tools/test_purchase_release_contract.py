"""Isolated source-contract tests, not an Odoo runtime/permission test.

Keep the legacy procurement compatibility shim from silently approving
unreleased material requirements again.
"""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "models"


def function(path, name):
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    matches = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    if len(matches) != 1:
        raise AssertionError(f"Expected one {name} in {path}, got {len(matches)}")
    return matches[0]


class TestPurchaseReleaseContract(unittest.TestCase):
    def test_legacy_compatibility_is_read_only_delegation(self):
        node = function("sab_standard_purchase_release_compat.py",
                        "_sab_standard_purchase_requirements")
        # No writes, sudo(), state changes or indirect helper calls.
        self.assertEqual(len(node.body), 2)  # docstring and return
        self.assertIsInstance(node.body[1], ast.Return)
        self.assertEqual(
            ast.unparse(node.body[1].value),
            "super()._sab_standard_purchase_requirements()",
        )

    def test_standard_purchasing_rejects_missing_release(self):
        node = function("sab_odoo_purchase_bridge.py",
                        "_sab_standard_purchase_requirements")
        body = ast.unparse(node)
        self.assertIn("purchase_release_state", body)
        self.assertIn("'released'", body)
        self.assertIn("raise ValidationError", body)

    def test_runtime_purchase_flow_uses_validated_requirements(self):
        node = function("sab_odoo_purchase_bridge_runtime.py",
                        "action_create_standard_purchase_orders")
        body = ast.unparse(node)
        self.assertIn("self._sab_check_standard_purchase_user()", body)
        self.assertIn("self._sab_standard_purchase_requirements()", body)
        self.assertLess(
            body.index("self._sab_standard_purchase_requirements()"),
            body.index("self.env['purchase.order'].create("),
        )

    def test_release_metadata_write_is_role_protected(self):
        # There are other write() methods in this file. Select the BOM class.
        # Avoid any assumption that regular purchase.order writes are equivalent.
        tree = ast.parse((ROOT / "sab_procurement_transition_security.py").read_text())
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                   and node.name == "SabProjectBomProcurementWriteSecurity")
        write = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                     and node.name == "write")
        body = ast.unparse(write)
        for field in ("purchase_release_state", "purchase_released_at",
                      "purchase_released_by_id"):
            self.assertIn(field, body)
        self.assertIn("group_sab_purchase_approver", body)
        self.assertIn("raise AccessError", body)

    def test_odoo_regression_is_present(self):
        path = ROOT.parent / "tests" / "test_standard_purchase_bridge.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        tests = [n.name for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
        self.assertIn(
            "test_unreleased_legacy_package_does_not_get_automatic_purchase_approval",
            tests,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
