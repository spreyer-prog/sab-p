"""Exercise the actual preflight method without an Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class ValidationError(Exception):
    pass


SOURCE = Path(__file__).resolve().parents[1] / "models" / "sab_odoo_purchase_bridge.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
METHOD, = [node for node in ast.walk(TREE)
           if isinstance(node, ast.FunctionDef) and node.name == "_sab_check_native_purchase_company"]
SCOPE = {"ValidationError": ValidationError, "_": lambda value: value}
exec(compile(ast.Module(body=[METHOD], type_ignores=[]), str(SOURCE), "exec"), SCOPE)
preflight = SCOPE[METHOD.name]


def records(company_ids, default=None):
    boms = [SimpleNamespace(_sab_purchase_workflow_order=Mock(return_value=(
        SimpleNamespace(company_id=SimpleNamespace(id=identity)) if identity is not None else False
    ))) for identity in company_ids]
    return SimpleNamespace(env=SimpleNamespace(company=SimpleNamespace(id=1),
                           context={"default_company_id": default}),
                           mapped=Mock(return_value=boms),
                           _sab_check_bom_source=Mock(return_value=True)), boms


class TestNativePurchaseCompanyScope(unittest.TestCase):
    def test_multiple_projects_same_company(self):
        selection, boms = records([1, 1])
        self.assertTrue(preflight(selection))
        selection._sab_check_bom_source.assert_called_once_with()
        selection.mapped.assert_called_once_with("bom_id")
        for bom in boms:
            bom._sab_purchase_workflow_order.assert_called_once_with()

    def test_mixed_company_rejected(self):
        selection, _ = records([1, 2])
        with self.assertRaises(ValidationError):
            preflight(selection)

    def test_single_foreign_company_rejected(self):
        selection, _ = records([2])
        with self.assertRaises(ValidationError):
            preflight(selection)

    def test_missing_order_rejected(self):
        selection, _ = records([None])
        with self.assertRaises(ValidationError):
            preflight(selection)

    def test_foreign_context_default_rejected_before_bom_read(self):
        selection, _ = records([1], default=2)
        with self.assertRaises(ValidationError):
            preflight(selection)
        selection.mapped.assert_not_called()
        selection._sab_check_bom_source.assert_not_called()

    def test_same_context_default_allowed(self):
        selection, _ = records([1], default=1)
        self.assertTrue(preflight(selection))

    def test_foreign_requirement_origin_rejected_before_bom_scope(self):
        selection, _ = records([1])
        selection._sab_check_bom_source.side_effect = ValidationError("foreign source")
        with self.assertRaisesRegex(ValidationError, "foreign source"):
            preflight(selection)
        selection.mapped.assert_not_called()
