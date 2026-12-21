"""Exercise the actual project-origin method without importing the Odoo runtime."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


def _load_method():
    source = Path(__file__).resolve().parents[1] / "models" / "sab_odoo_purchase_bridge.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == "SabPurchaseRequirementOdooBridge")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_sab_native_project_refs")
    ns = {}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), "exec"), ns)
    return ns["_sab_native_project_refs"]


class Selection:
    def __init__(self, *projects):
        self.projects = projects

    def mapped(self, field):
        assert field == "project_id"
        return self.projects


def project(ref=False, name=False):
    return SimpleNamespace(sab_project_reference=ref, display_name=name)


class TestNativePurchaseProjectOrigin(unittest.TestCase):
    def setUp(self):
        self.resolve = _load_method()

    def test_mixed_legacy(self):
        selection = Selection(project("A26.0001", "A26.0001 – Neu"), project(False, "Altprojekt"))
        self.assertEqual(self.resolve(selection), ["A26.0001", "Altprojekt"])

    def test_number_only(self):
        self.assertEqual(self.resolve(Selection(project("A26.0002", "B"),
                                               project("A26.0001", "A"))),
                         ["A26.0001", "A26.0002"])

    def test_legacy_only(self):
        self.assertEqual(self.resolve(Selection(project(False, "B"), project(False, "A"))), ["A", "B"])

    def test_duplicate(self):
        record = project("A26.0001", "A")
        self.assertEqual(self.resolve(Selection(record, record)), ["A26.0001"])

    def test_blank(self):
        self.assertEqual(self.resolve(Selection(project("  ", "Alt"),
                                               project(False, False),
                                               project("  A26.0002 ", "B"))),
                         ["A26.0002", "Alt"])

    def test_empty(self):
        self.assertEqual(self.resolve(Selection()), [])


if __name__ == "__main__":
    unittest.main()
