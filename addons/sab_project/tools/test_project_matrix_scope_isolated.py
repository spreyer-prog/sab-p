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

    def action_open_sab_material_matrix(self):
        return self[0].action_open_sab_material_matrix()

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
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in ('_order_matrix_cabinets', '_project_matrix_members')]
        classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
        functions += [node for node in classes['SabMaterialMatrixProjectNavigation'].body
                      if isinstance(node, ast.FunctionDef) and node.name == 'action_open_sab_material_matrix']
        functions += [node for node in classes['SaleOrderSabBomNavigation'].body
                      if isinstance(node, ast.FunctionDef) and node.name == '_sab_check_order_matrix_scope']
        ns = {'ValidationError': ValidationError, 'AccessError': AccessError, '_': lambda s: s}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), ns)
        self.members = ns['_project_matrix_members']
        self.open_project = ns['action_open_sab_material_matrix']
        self.check_order = ns['_sab_check_order_matrix_scope']
        self.company = object()
        self.project = N(id=100, env=N(company=self.company, ref=lambda _: N(id=5)))

    def order(self, i, predecessor=False):
        order = N(id=i, name=f'A{i}', sab_project_id=self.project, company_id=self.company,
                  sab_purchase_ntg_review=False, sab_revision_of_id=predecessor,
                  check_access=lambda _: None, sab_bom_cabinet_first=True,
                  state='sale', ensure_one=lambda: None,
                  action_open_sab_material_matrix=lambda: {'res_model': 'sale.order'})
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


    def test_single_complete_order_still_opens_editable_matrix(self):
        a = self.order(1)
        self.project._sab_project_matrix_orders = lambda: Records([a])
        self.assertEqual(self.open_project(self.project)['res_model'], 'sale.order')
        self.check_order(a)

    def test_single_incomplete_order_opens_project_warning(self):
        a = self.order(1)
        a.sab_calculation_line_ids.append(N(id=11, line_type='cabinet'))
        self.project._sab_project_matrix_orders = lambda: Records([a])
        self.assertEqual(self.open_project(self.project)['res_model'], 'project.project')
        with self.assertRaises(ValidationError):
            self.check_order(a)

    def test_single_denied_order_does_not_redirect(self):
        a = self.order(1)
        a.sab_matrix_cabinet_ids[0].denied = True
        self.project._sab_project_matrix_orders = lambda: Records([a])
        self.assertEqual(self.open_project(self.project)['res_model'], 'project.project')
        with self.assertRaises(AccessError):
            self.check_order(a)

    def test_single_foreign_revision_does_not_redirect(self):
        predecessor = self.order(1)
        predecessor.company_id = object()
        a = self.order(2, predecessor)
        self.project._sab_project_matrix_orders = lambda: Records([a])
        self.assertEqual(self.open_project(self.project)['res_model'], 'project.project')

    def test_draft_order_scope_unchanged(self):
        a = self.order(1)
        a.state = 'draft'
        a.sab_matrix_cabinet_ids.clear()
        self.check_order(a)


if __name__ == '__main__':
    unittest.main()
