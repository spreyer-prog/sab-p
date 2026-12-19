"""Exercise the actual matrix action builder without importing Odoo."""
import ast
import itertools
from pathlib import Path
from types import SimpleNamespace
import unittest


def load_action():
    source = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_edit.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == 'MatrixTechnicalEdit')
    method = next(node for node in cls.body
                  if isinstance(node, ast.FunctionDef) and node.name == '_sab_matrix_technical_action')
    namespace = {'_': lambda value: value}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(source), 'exec'), namespace)
    return namespace[method.name]


class Records:
    def __init__(self, ids, denied=False):
        self.ids = list(ids)
        self.denied = denied
        self.checked = []

    def __len__(self):
        return len(self.ids)

    @property
    def id(self):
        if len(self.ids) != 1:
            raise AssertionError('not a singleton')
        return self.ids[0]

    def check_access(self, mode):
        self.checked.append(mode)
        if self.denied:
            raise PermissionError(mode)


class MatrixActionScopeTests(unittest.TestCase):
    def setUp(self):
        views = {'sab_project.sab_matrix_technical_line_form': 11,
                 'sab_project.sab_matrix_technical_line_list': 12}
        self.order = SimpleNamespace(ensure_one=lambda: None,
            env=SimpleNamespace(ref=lambda name: SimpleNamespace(id=views[name])))
        self.action = load_action()

    def test_domain_is_stable_and_exact_across_recordset_permutations(self):
        for ids in itertools.permutations((296, 298, 301)):
            with self.subTest(ids=ids):
                lines = Records(ids)
                action = self.action(self.order, Records([3, 1]), lines)
                self.assertEqual(action['domain'], [('id', 'in', [296, 298, 301])])
                self.assertEqual(action['context']['sab_matrix_cabinet_ids'], [1, 3])
                self.assertFalse(action['context']['create'])
                self.assertEqual(action['target'], 'current')
                self.assertEqual(lines.checked, ['write'])

    def test_native_ci_reversed_ids(self):
        action = self.action(self.order, Records([3, 1]), Records([298, 296]))
        self.assertEqual(action['domain'], [('id', 'in', [296, 298])])
        self.assertNotIn('res_id', action)

    def test_single_line_stays_modal_and_exact(self):
        lines = Records([298])
        action = self.action(self.order, Records([3]), lines)
        self.assertEqual(action['res_id'], 298)
        self.assertEqual(action['target'], 'new')
        self.assertNotIn('domain', action)
        self.assertEqual(lines.checked, ['write'])

    def test_denied_records_remain_denied(self):
        for ids in ([296], [298, 296]):
            with self.assertRaises(PermissionError):
                self.action(self.order, Records([1, 3]), Records(ids, denied=True))

    def test_add_requires_explicit_cabinet(self):
        action = self.action(self.order, Records([3, 1]))
        self.assertFalse(action['context']['default_bom_id'])
        self.assertNotIn('res_id', action)
        self.assertNotIn('domain', action)


if __name__ == '__main__':
    unittest.main()
