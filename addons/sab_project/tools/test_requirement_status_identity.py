"""Exercise the stock-status display with the actual reciprocal/source guards."""
import ast
from pathlib import Path
from types import SimpleNamespace as N
import unittest
from unittest.mock import Mock


class ValidationError(Exception):
    pass


MODELS = Path(__file__).resolve().parents[1] / 'models'


def load_functions(filename, names, *, cls=None):
    tree = ast.parse((MODELS / filename).read_text(encoding='utf-8'))
    body = tree.body
    if cls:
        body = next(node.body for node in body if isinstance(node, ast.ClassDef) and node.name == cls)
    nodes = [node for node in body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in nodes} == set(names)
    return nodes


ns = {'ValidationError': ValidationError, '_': lambda message: message}
nodes = load_functions('sab_odoo_purchase_project_status.py', {
    '_native_requirement_receipt_status', '_native_requirement_display_receipt_status'})
nodes += load_functions('sab_purchase_requirement.py', {'_sab_check_bom_source'}, cls='SabPurchaseRequirement')
nodes += load_functions('sab_native_purchase_material_validation.py', {'_assert_reciprocal_purchase_links'})
exec(compile(ast.Module(body=nodes, type_ignores=[]), '<repository methods>', 'exec'), ns)
status = ns['_native_requirement_display_receipt_status']


class Requirement(N):
    _sab_check_bom_source = ns['_sab_check_bom_source']

    def __iter__(self):
        return iter((self,))


class RequirementStatusIdentity(unittest.TestCase):
    def setUp(self):
        self.bom = N(id=10)
        self.req = Requirement(id=1, bom_id=self.bom, bom_line_id=N(bom_id=self.bom), check_access=Mock())
        self.line = N(id=2, sab_purchase_requirement_id=self.req)
        self.req.odoo_purchase_line_id = self.line
        self.reverse = [self.req]
        self.forward = [self.line]
        self.line._sab_check_current_material_identity = Mock(side_effect=lambda:
            ns['_assert_reciprocal_purchase_links']([self.line], self.reverse, self.forward))
        self.history = Mock(return_value=(6, 6))
        ns['_reconciled_native_requirement_quantities'] = self.history

    def assert_invalid(self):
        self.assertEqual(status(self.req, self.line), 'ordered')
        self.history.assert_not_called()

    def test_valid_full_partial_and_open(self):
        for quantities, expected in (((6, 6), 'received'), ((6, 2), 'partial_received'), ((6, 0), 'ordered')):
            with self.subTest(quantities=quantities):
                self.history.return_value = quantities
                self.assertEqual(status(self.req, self.line), expected)
        self.history.assert_called_with(self.req, self.line, round_quantity=False)

    def test_extra_reverse_link_blocks_full_status(self):
        self.reverse.append(N(id=3, odoo_purchase_line_id=self.line))
        self.assert_invalid()
        self.reverse.pop()
        self.assertEqual(status(self.req, self.line), 'received')

    def test_missing_reverse_link_blocks_partial_status(self):
        self.history.return_value = (6, 2)
        self.reverse.clear()
        self.assert_invalid()

    def test_duplicate_active_forward_blocks_full_status(self):
        self.forward.append(N(id=4, sab_purchase_requirement_id=self.req))
        self.assert_invalid()

    def test_foreign_bom_blocks_partial_status(self):
        self.history.return_value = (6, 2)
        self.req.bom_line_id.bom_id = N(id=11)
        self.assert_invalid()

    def test_missing_bom_blocks_full_status(self):
        self.req.bom_id = False
        self.assert_invalid()

    def test_access_denial_not_swallowed(self):
        self.req.check_access.side_effect = PermissionError('not visible')
        with self.assertRaises(PermissionError):
            status(self.req, self.line)
        self.history.assert_not_called()

    def test_history_validation_error_still_falls_back(self):
        self.history.side_effect = ValidationError('invalid history')
        self.assertEqual(status(self.req, self.line), 'ordered')


if __name__ == '__main__':
    unittest.main()
