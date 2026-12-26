"""Source-contract tests for private audit persistence, not Odoo permissions."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_request.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
METHODS = {node.name: node for node in ast.walk(TREE) if isinstance(node, ast.FunctionDef)}


class TestSignalRequestContract(unittest.TestCase):
    def test_generic_crud_cannot_forge_audit(self):
        for name in ('create', 'write', '_unlink_signal_audit'):
            self.assertEqual(len(METHODS[name].body), 1)
            self.assertIsInstance(METHODS[name].body[0], ast.Raise)
            self.assertIn('AccessError', ast.unparse(METHODS[name]))

    def test_creation_uses_locked_server_key_and_actor(self):
        body = ast.unparse(METHODS['_sab_create_signal_request'])
        self.assertIn('group_sab_purchasing', body)
        self.assertIn("_sab_open_signal_line(line_id, 'write')", body)
        self.assertIn('prepare_request(key, reason)', body)
        self.assertIn('requested_by_uid=self.env.uid', body)
        self.assertLess(body.index('prepare_request('), body.index('.sudo()'))
        self.assertIn('UNIQUE(key_digest)', SOURCE.read_text(encoding='utf-8'))

    def test_decision_is_locked_and_role_checked_before_write(self):
        body = ast.unparse(METHODS['_sab_decide_signal_request'])
        for token in ('group_sab_purchasing_manager', 'group_sab_management', 'FOR UPDATE NOWAIT',
                      'authorize_decision(', 'self.env.uid', 'fields.Datetime.now()'):
            self.assertIn(token, body)
        self.assertLess(body.index('FOR UPDATE NOWAIT'), body.index('authorize_decision('))
        self.assertLess(body.index('authorize_decision('), body.index('.write('))

    def test_scope_read_checks_and_company(self):
        body = ast.unparse(METHODS['_sab_open_signal_line'])
        self.assertIn('_sab_locked_signal_scopes()', body)
        self.assertIn('order.company_id not in self.env.companies', body)
        self.assertIn('line.check_access(access)', body)
        self.assertNotIn('.sudo()', body)


if __name__ == '__main__':
    unittest.main(verbosity=2)
