import ast
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'models'))
from sab_material_matrix_bmk import matrix_bmk


class MatrixBMKTests(unittest.TestCase):
    def test_no_rows(self):
        self.assertEqual(matrix_bmk([]), '–')

    def test_missing(self):
        self.assertEqual(matrix_bmk([None, ' ']), '–')

    def test_same(self):
        self.assertEqual(matrix_bmk(['-Q1', ' -Q1 ']), '-Q1')

    def test_mixed(self):
        self.assertEqual(matrix_bmk(['-Q1', '-Q2']), 'Nicht eindeutig')

    def test_partial(self):
        self.assertEqual(matrix_bmk(['-Q1', None]), 'Nicht eindeutig')

    def test_literal(self):
        self.assertEqual(matrix_bmk(['0001']), '0001')

    def test_formula_text(self):
        self.assertEqual(matrix_bmk(['=1+1']), '=1+1')

 
class MatrixBMKAllocationTests(unittest.TestCase):
    def test_purchase_dialog_reads_exact_original_row_and_never_guesses(self):
        path = Path(__file__).resolve().parents[1] / 'models' / 'sab_bom_material_wizards.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        model = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                     and node.name == 'MaterialEditLine')
        method = next(node for node in model.body if isinstance(node, ast.FunctionDef)
                      and node.name == '_compute_bmk')
        method.decorator_list = []
        ns = {}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), ns)
        records = [SimpleNamespace(_original_row=lambda value=row: value) for row in
                   ({'bmk': '-Q1'}, {'bmk': '-Q2'}, {}, {'bmk': False}, {'product': 'same'})]
        ns['_compute_bmk'](records)
        self.assertEqual([line.bmk for line in records], ['-Q1', '-Q2', False, False, False])

    def test_regular_technical_form_and_readonly_purchase_dialog(self):
        path = Path(__file__).resolve().parents[1] / 'views' / 'sab_bom_material_control_views.xml'
        tree = ElementTree.parse(path)
        fields = tree.findall(".//record[@id='sab_bom_material_control_form']//field[@name='sab_bmk']")
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0].get('readonly'), "parent.state != 'draft'")
        self.assertEqual(fields[0].get('column_invisible'), "parent.bom_scope != 'cabinet'")
        fields = tree.findall(".//record[@id='sab_material_edit_form']//field[@name='bmk']")
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0].get('readonly'), '1')


if __name__ == '__main__':
    unittest.main()
