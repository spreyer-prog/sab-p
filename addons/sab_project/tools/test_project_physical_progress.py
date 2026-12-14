"""Exercise the actual shared project progress method without Odoo runtime."""
import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

models = Path(__file__).resolve().parents[1] / 'models'
path = models / 'sab_procurement_progress.py'
spec = importlib.util.spec_from_file_location('sab_procurement_progress', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
source = models / 'project_procurement.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
           and n.name == 'ProjectProjectProcurement')
method = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
              and n.name == '_sab_weighted_material_percent')
method.decorator_list = []
ns = {'procurement_progress_percent': module.procurement_progress_percent}
exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), 'exec'), ns)
calculate = ns[method.name]


class Records(list):
    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))


def row(quantity, reserved, ek):
    return SimpleNamespace(quantity=quantity, project_reserved_quantity=reserved,
                           unit_purchase_price=ek)


class TestProjectPhysicalProgress(unittest.TestCase):
    def test_missing_zero_price_article(self):
        self.assertEqual(calculate(None, Records([row(6, 6, 25), row(1, 0, 0)])), 50.0)

    def test_missing_low_value_article(self):
        self.assertEqual(calculate(None, Records([row(1, 1, 1000000), row(1, 0, 1)])), 99.99)

    def test_complete_zero_price_and_ignored_zero_quantity(self):
        self.assertEqual(calculate(None, Records([row(6, 6, 25), row(1, 1, 0), row(0, 0, 0)])), 100.0)


if __name__ == '__main__':
    unittest.main()
