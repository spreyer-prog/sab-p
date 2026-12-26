"""Direct ORM window actions must provide the Odoo 19 client view sequence."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest


ROOT = Path(__file__).resolve().parents[1]


def load_function(relative, name, class_name=None):
    path = ROOT / relative
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    scope = tree.body
    if class_name:
        scope = next(n.body for n in scope if isinstance(n, ast.ClassDef) and n.name == class_name)
    node = next(n for n in scope if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    ns = {'_': lambda value: value}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), ns)
    return ns[name]


class DirectMaterialDialogActionTests(unittest.TestCase):
    def setUp(self):
        self.refs = {
            'sab_project.sab_material_cost_review_form': 101,
            'sab_project.sab_material_edit_form': 102,
            'sab_project.view_sab_supplier_assignment_wizard_form': 103,
        }
        self.env = SimpleNamespace(ref=lambda key: SimpleNamespace(id=self.refs[key]))
        self.record = SimpleNamespace(id=42, env=self.env)
        self.window = load_function('models/sab_bom_material_control.py', '_window')

    def assert_form_action(self, action, model, view_id):
        # JSON serialization is the actual ORM boundary: tuples become lists.
        action = json.loads(json.dumps(action))
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], model)
        self.assertEqual(action['res_id'], 42)
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['views'], [[view_id, 'form']])

    def test_default_form_still_has_client_view_sequence(self):
        self.assert_form_action(self.window('example.model', self.record, 'Example'), 'example.model', False)

    def test_technical_and_purchase_review_select_same_explicit_form(self):
        for title in ('Technical', 'Purchase'):
            with self.subTest(title=title):
                self.assert_form_action(self.window('sab.bom.material.review', self.record, title,
                    'sab_project.sab_material_cost_review_form'), 'sab.bom.material.review', 101)

    def test_group_and_scoped_edit_select_existing_form(self):
        self.assert_form_action(self.window('sab.bom.material.edit', self.record, 'Edit',
            'sab_project.sab_material_edit_form'), 'sab.bom.material.edit', 102)

    def test_supplier_confirm_and_immediate_assignment_select_custom_form(self):
        action = load_function('wizard/sab_supplier_assignment_wizard.py', '_action', 'SabSupplierAssignmentWizard')
        self.record._name = 'sab.supplier.assignment.wizard'
        self.record.ensure_one = lambda: None
        for state in ('confirm', 'assign'):
            with self.subTest(state=state):
                self.record.state = state
                self.assert_form_action(action(self.record), self.record._name, 103)


if __name__ == '__main__':
    unittest.main()
