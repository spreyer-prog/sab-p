import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as N


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


class Records(list):
    @property
    def ids(self):
        return [r.id for r in self]

    def check_access(self, mode):
        for r in self:
            if getattr(r, 'denied', False):
                raise AccessError(mode)

    def filtered(self, predicate):
        return Records(r for r in self if predicate(r))

    def sorted(self, field):
        return Records(sorted(self, key=lambda r: getattr(r, field)))

    def mapped(self, field):
        result = [getattr(r, field) for r in self]
        if result and isinstance(result[0], Records):
            return Records(x for group in result for x in group)
        return result

    @property
    def line_ids(self):
        return Records(x for r in self for x in r.line_ids)


class ProjectMatrixTest(unittest.TestCase):
    def setUp(self):
        # Execute the actual candidate function, not a second implementation.
        source = Path(__file__).with_name('project_matrix.py')
        if not source.exists():
            source = Path(__file__).resolve().parents[1] / 'models/sab_sale_order_bom_navigation.py'
        tree = ast.parse(source.read_text())
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                  and node.name == '_project_matrix_members')
        ns = {'ValidationError': ValidationError, '_': lambda s: s}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), 'exec'), ns)
        self.members = ns[fn.name]
        self.project = object()
        self.company = object()

    def order(self, i, predecessor=False):
        order = N(id=i, name=f'A{i}', sab_project_id=self.project, company_id=self.company,
                  sab_purchase_ntg_review=False, sab_revision_of_id=predecessor,
                  check_access=lambda _: None, sab_bom_cabinet_first=True)
        line = N(id=i * 10, line_type='cabinet', description='UV1')
        order.sab_calculation_line_ids = Records([line])
        order.sab_matrix_cabinet_ids = Records([N(id=i * 100, cabinet_line_id=line,
                                                    order_id=order, project_id=self.project)])
        return order

    def test_independent_orders(self):
        a, b = self.order(1), self.order(2)
        self.assertEqual([(o.id, c.id) for o, c in self.members([a,b], self.project,self.company)], [(1,100),(2,200)])

    def test_missing_cabinet(self):
        a = self.order(1)
        a.sab_matrix_cabinet_ids = Records()
        with self.assertRaises(ValidationError):
            self.members([a], self.project,self.company)

    def test_duplicate_cabinet(self):
        a = self.order(1)
        a.sab_matrix_cabinet_ids.append(a.sab_matrix_cabinet_ids[0])
        with self.assertRaises(ValidationError):
            self.members([a], self.project,self.company)

    def test_confirmed_revision_overlap(self):
        a = self.order(1)
        with self.assertRaises(ValidationError):
            self.members([a,self.order(2,a)], self.project,self.company)
        with self.assertRaises(ValidationError):
            self.members([self.order(2,a),self.order(3,a)], self.project,self.company)

    def test_revision_cycle(self):
        a = self.order(1)
        a.sab_revision_of_id = a
        with self.assertRaises(ValidationError):
            self.members([a], self.project,self.company)

    def test_foreign_revision(self):
        a = self.order(1)
        a.company_id = object()
        with self.assertRaises(ValidationError):
            self.members([self.order(2,a)], self.project,self.company)

    def test_no_read_access(self):
        a = self.order(1)
        a.sab_calculation_line_ids[0].denied = True
        with self.assertRaises(AccessError):
            self.members([a], self.project,self.company)


if __name__ == '__main__':
    unittest.main()
