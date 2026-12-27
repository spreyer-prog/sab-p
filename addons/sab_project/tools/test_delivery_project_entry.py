"""Isolated UI/role contract for the cabinet delivery draft entry."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class DeliveryProjectEntry(unittest.TestCase):
    def test_role_visibility_requires_both_groups(self):
        path = ROOT / 'models/sab_cabinet_delivery.py'
        original = next(node for node in ast.parse(path.read_text(encoding='utf-8')).body
                        if isinstance(node, ast.ClassDef) and node.name == 'ProjectCabinetDelivery')
        names = {'_sab_has_cabinet_delivery_role', '_compute_sab_can_create_cabinet_delivery'}
        methods = [node for node in original.body if isinstance(node, ast.FunctionDef) and node.name in names]
        self.assertEqual(len(methods), 2)
        for method in methods:
            method.decorator_list = []
        cls = ast.ClassDef(name='Candidate', bases=[ast.Name(id='list', ctx=ast.Load())], keywords=[], decorator_list=[], body=methods)
        ns = {}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(path), 'exec'), ns)
        for manager in (False, True):
            for stock in (False, True):
                with self.subTest(manager=manager, stock=stock):
                    records = ns['Candidate']([SimpleNamespace(), SimpleNamespace()])
                    groups = {'project.group_project_manager': manager, 'stock.group_stock_user': stock}
                    records.env = SimpleNamespace(user=SimpleNamespace(has_group=groups.__getitem__))
                    records._compute_sab_can_create_cabinet_delivery()
                    self.assertEqual([r.sab_can_create_cabinet_delivery for r in records], [manager and stock] * 2)

    def test_project_selector_limits_delivery_to_released_cabinets(self):
        source = (ROOT / 'models/sab_dispatch_booking.py').read_text(encoding='utf-8')
        cls = next(node for node in ast.parse(source).body
                   if isinstance(node, ast.ClassDef) and node.name == 'ProjectDispatchSelection')
        action = next(node for node in cls.body if isinstance(node, ast.FunctionDef)
                      and node.name == 'action_sab_choose_dispatch')
        ns = {'_': lambda value: value}
        exec(compile(ast.Module(body=[action], type_ignores=[]), 'selection.py', 'exec'), ns)
        project = SimpleNamespace(action_view_sab_dispatch_releases=lambda: {'domain': [('project_id', '=', 13)]})
        domain = ns[action.name](project)['domain']
        self.assertIn(('project_id', '=', 13), domain)
        self.assertIn(('state', '=', 'done'), domain)
        self.assertIn(('sab_dispatch_approved_at', '!=', False), domain)

    def test_both_project_views_bind_real_action_and_role_field(self):
        for filename in ('sab_project_overview_views.xml', 'project_project_views.xml'):
            with self.subTest(filename=filename):
                root = ET.parse(ROOT / 'views' / filename)
                buttons = root.findall(".//button[@name='action_sab_choose_dispatch']")
                self.assertEqual(len(buttons), 1)
                self.assertEqual(buttons[0].get('type'), 'object')
                self.assertIn('not sab_can_create_cabinet_delivery', buttons[0].get('invisible', ''))
                self.assertIsNotNone(root.find(".//field[@name='sab_can_create_cabinet_delivery']"))
                if filename == 'sab_project_overview_views.xml':
                    self.assertEqual(buttons[0].get('icon'), 'fa-file-text-o')
                    self.assertIn('sab_switchboard_count == 0', buttons[0].get('invisible', ''))


if __name__ == '__main__':
    unittest.main()
