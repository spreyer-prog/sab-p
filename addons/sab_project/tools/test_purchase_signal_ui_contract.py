"""Source and XML contracts only, not a substitute for Odoo access tests."""
import ast
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
METHODS = {node.name: ast.unparse(node) for node in ast.walk(ast.parse(
    (ROOT / 'models/sab_purchase_signal_ui.py').read_text(encoding='utf-8')))
    if isinstance(node, ast.FunctionDef)}
XML = ET.parse(ROOT / 'views/sab_purchase_signal_ui_views.xml')


class TestSignalUIContract(unittest.TestCase):
    def test_submit_delegates_to_server_and_checks_wizard_access(self):
        body = METHODS['action_submit']
        for token in ("check_access('write')", 'group_sab_purchasing',
                      "check_access('read')", '_sab_create_signal_request(',
                      'expected_order_id=self.order_id.id'):
            self.assertIn(token, body)
        self.assertNotIn('.sudo()', body)

    def test_public_decisions_check_read_before_private_transition(self):
        for method, decision in (('action_approve', 'approved'), ('action_deny', 'denied')):
            body = METHODS[method]
            self.assertLess(body.index("check_access('read')"), body.index(
                f"_sab_decide_signal_request('{decision}')"))
            self.assertNotIn('.sudo()', body)

    def test_company_rule_global_and_own_rule_group_bound(self):
        rule = XML.find(".//record[@id='rule_signal_request_company']")
        self.assertIsNone(rule.find("field[@name='groups']"))
        self.assertEqual(ast.literal_eval(rule.find("field[@name='domain_force']").text
            .replace('company_ids', '[1]')), [('company_snapshot_id', 'in', [1])])
        own = XML.find(".//record[@id='rule_signal_request_own']")
        self.assertIn('requested_by_uid', own.find("field[@name='domain_force']").text)
        self.assertIn('group_sab_purchasing', own.find("field[@name='groups']").get('eval'))

    def test_audit_views_are_not_editable_and_buttons_use_real_groups(self):
        for tag in ('list', 'form'):
            node = XML.find(f".//record[@id='view_signal_request_{tag}']//{tag}")
            self.assertTrue(all(node.get(attr) == '0' for attr in ('create', 'edit', 'delete')))
        buttons = XML.findall(".//record[@id='view_signal_request_form']//button")
        self.assertEqual(len(buttons), 4)
        for button in buttons:
            self.assertIn('group_sab_management', button.get('groups'))
            if 'group_sab_purchasing_manager' in button.get('groups'):
                self.assertIn("required_role != 'purchasing_manager'", button.get('invisible'))


if __name__ == '__main__':
    unittest.main()
