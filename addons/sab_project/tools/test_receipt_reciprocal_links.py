"""Execute the actual direct receipt gate and reciprocal resolver without Odoo."""
import ast
import unittest
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as N
from unittest.mock import Mock


class ValidationError(Exception):
    pass


MODELS = Path(__file__).resolve().parents[1] / 'models'
scope = {'ValidationError': ValidationError, '_': lambda message: message,
         'check_direct_receipt_assignment': run_path(str(MODELS / 'sab_direct_receipt_assignment.py'))['check_direct_receipt_assignment']}
for file, names in (
        ('sab_native_purchase_material_validation.py', {'_assert_reciprocal_purchase_links', '_check_current_purchase_links'}),
        ('sab_odoo_stock_bridge.py', {'_sab_check_direct_purchase_assignment'})):
    tree = ast.parse((MODELS / file).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in names:
            # The actual resolver is loaded above from its source file.
            node.body = [statement for statement in node.body if not isinstance(statement, ast.ImportFrom)]
            exec(compile(ast.Module(body=[node], type_ignores=[]), file, 'exec'), scope)
check = scope['_sab_check_direct_purchase_assignment']


class Records(list):
    def __init__(self, rows=(), env=None):
        super().__init__(rows)
        self.env = env

    @property
    def ids(self):
        return [row.id for row in self]

    def mapped(self, field):
        rows = []
        for row in self:
            value = getattr(row, field)
            if value and not any(value is other for other in rows):
                rows.append(value)
        return Records(rows, self.env)

    def _sab_material_requirements(self):
        return self.mapped('sab_purchase_requirement_id')

    def with_env(self, env):
        return Records(self, env)

    def __or__(self, other):
        return Records([*self, *(line for line in other if line not in self)], self.env)

    def check_access(self, mode):
        self.env['access'](mode)

    def _sab_check_persisted_material_allocations(self):
        return self.env['allocation_check']()


class ReceiptReciprocalLinkTests(unittest.TestCase):
    def setUp(self):
        company, product, project, package, cabinet = (object() for _ in range(5))
        self.order = N(sab_is_suite_order=True, company_id=company)
        self.line = N(id=21, order_id=self.order, product_id=product)
        self.req = N(id=11, odoo_purchase_line_id=self.line, odoo_product_id=product,
                     project_id=project, bom_id=package, source_cabinet_bom_id=cabinet,
                     _sab_check_bom_source=Mock())
        self.line.sab_purchase_requirement_id = self.req
        self.move = N(purchase_line_id=self.line, company_id=company, product_id=product,
                      sab_purchase_requirement_id=self.req, sab_project_id=project,
                      sab_procurement_bom_id=package, sab_source_cabinet_bom_id=cabinet)
        self.requirement_model = Mock()
        self.line_model = Mock()
        self.reverse = self.requirement_model.sudo.return_value.with_context.return_value.search
        self.forward = self.line_model.sudo.return_value.with_context.return_value.search
        self.reverse.return_value = [self.req]
        self.access = Mock()
        self.allocation_check = Mock(return_value=True)
        self.env = {'sab.purchase.requirement': self.requirement_model,
                    'purchase.order.line': self.line_model, 'access': self.access,
                    'allocation_check': self.allocation_check}
        self.forward.return_value = Records([self.line], self.env)
        self.allocated = Mock(return_value=N(purchase_line_id=Records([self.line], self.env)))
        self.env['sab.purchase.material.allocation'] = N(sudo=lambda: N(search=self.allocated))
        # For an unbound line the resolver uses the empty model recordset.
        self.moves = Records([self.move], self.env)

    def clear_assignment(self):
        self.line.sab_purchase_requirement_id = False
        for name in ('sab_purchase_requirement_id', 'sab_project_id', 'sab_procurement_bom_id', 'sab_source_cabinet_bom_id'):
            setattr(self.move, name, False)
        self.env['purchase.order.line'] = Records([], self.env)

    def test_correct_link_and_source(self):
        check(self.moves)
        self.access.assert_called_once_with('read')
        self.assertEqual(self.allocation_check.call_count, 2)
        self.allocated.assert_called_once_with([
            ('requirement_id', 'in', [11]), ('purchase_line_id.order_id.state', '!=', 'cancel'),
        ])
        self.req._sab_check_bom_source.assert_called_once_with()
        self.reverse.assert_called_once_with([('odoo_purchase_line_id', 'in', [21])])
        self.forward.assert_called_once_with([('sab_purchase_requirement_id', 'in', [11]), ('order_id.state', '!=', 'cancel')])

    def test_all_forward_metadata_missing_but_inverse_present(self):
        self.clear_assignment()
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'):
            check(self.moves)

    def test_duplicate_inverse(self):
        self.reverse.return_value = [self.req, N(id=12, odoo_purchase_line_id=self.line)]
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'):
            check(self.moves)

    def test_duplicate_active_forward(self):
        self.forward.return_value = Records([self.line, N(id=22, sab_purchase_requirement_id=self.req)], self.env)
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'):
            check(self.moves)

    def test_wrong_bom_source(self):
        self.req._sab_check_bom_source.side_effect = ValidationError('Stücklistenposition')
        with self.assertRaisesRegex(ValidationError, 'Stücklistenposition'):
            check(self.moves)

    def test_genuine_unbound_stock_unchanged(self):
        self.clear_assignment()
        self.reverse.return_value = []
        check(self.moves)
        self.req._sab_check_bom_source.assert_not_called()

    def test_missing_move_identity_still_rejected(self):
        self.move.sab_purchase_requirement_id = False
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'):
            check(self.moves)

    def test_no_purchase_line_and_no_assignment_unchanged(self):
        self.clear_assignment()
        self.move.purchase_line_id = False
        check(self.moves)
        self.reverse.assert_not_called()


if __name__ == '__main__':
    unittest.main()
