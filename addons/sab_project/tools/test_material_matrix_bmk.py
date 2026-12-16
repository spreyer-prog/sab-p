import sys
import unittest
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main()
