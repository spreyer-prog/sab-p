"""Exercise the actual project requirement selector without Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class Records(list):
    @property
    def ids(self):
        return [row.id for row in self]

    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))

    def mapped(self, field):
        unique = {getattr(row, field).id: getattr(row, field) for row in self}
        return Records(unique.values())

    def __or__(self, other):
        return Records({row.id: row for row in [*self, *other]}.values())


def requirement(identifier, order, scope, *, state='open', optional=False, bom_state='released', purchase_release='released'):
    return NS(id=identifier, order_id=NS(id=order), state=state, optional=optional,
              bom_id=NS(bom_scope=scope, state=bom_state, purchase_release_state=purchase_release))


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_procurement_package.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
           and n.name == 'ProjectProjectProcurementPackageOverview')
method = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
              and n.name == '_sab_current_procurement_requirements')
ns = {}
exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), ns)
select = ns[method.name]


class TestProjectProcurementScope(unittest.TestCase):
    def selected(self, *rows):
        return sorted(select(NS(ensure_one=lambda: None,
                                sab_purchase_requirement_ids=Records(rows))).ids)

    def test_modern_order_does_not_hide_unrelated_legacy_order(self):
        self.assertEqual(self.selected(requirement(1, 10, 'procurement'),
                                       requirement(2, 20, 'total')), [1, 2])

    def test_same_order_total_not_counted_twice(self):
        self.assertEqual(self.selected(requirement(1, 10, 'procurement'),
                                       requirement(2, 10, 'total'),
                                       requirement(3, 10, 'procurement'),
                                       requirement(4, 20, 'total')), [1, 3, 4])

    def test_draft_cancelled_and_optional_package_do_not_hide_legacy(self):
        self.assertEqual(self.selected(requirement(1, 10, 'procurement', bom_state='draft'),
                                       requirement(2, 10, 'total'),
                                       requirement(3, 20, 'procurement', state='cancel'),
                                       requirement(4, 20, 'total'),
                                       requirement(5, 30, 'procurement', optional=True),
                                       requirement(6, 30, 'total')), [2, 4, 6])

    def test_cancelled_optional_and_cabinet_rows_excluded(self):
        self.assertEqual(self.selected(requirement(1, 10, 'total', state='cancel'),
                                       requirement(2, 10, 'total', optional=True),
                                       requirement(3, 10, 'cabinet'),
                                       requirement(4, 20, 'total')), [4])

    def test_not_handed_over_is_not_purchasing_demand(self):
        self.assertEqual(self.selected(requirement(1, 10, 'procurement', purchase_release='draft'),
                                       requirement(2, 10, 'total'),
                                       requirement(3, 20, 'total', purchase_release='draft')), [2])

    def test_empty_and_legacy_only(self):
        self.assertEqual(self.selected(), [])
        self.assertEqual(self.selected(requirement(1, 10, 'total'),
                                       requirement(2, 20, 'total')), [1, 2])


if __name__ == '__main__':
    unittest.main()
