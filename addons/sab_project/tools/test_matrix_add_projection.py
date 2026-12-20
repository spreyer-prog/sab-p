"""Isolated checks of the actual multi-add projection helper (no ORM)."""
import ast
import math
from decimal import Decimal
from pathlib import Path
import unittest
from copy import deepcopy

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_add.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
NAMES = {'_matrix_add_amounts', '_matrix_add_projected_rows'}
NS = {'math': math, 'Decimal': Decimal}
exec(compile(ast.Module(body=[node for node in TREE.body if isinstance(node, ast.FunctionDef)
                            and node.name in NAMES], type_ignores=[]), str(SOURCE), 'exec'), NS)
project = NS['_matrix_add_projected_rows']


def costs(rows):
    return {cid: sum(Decimal(str(row['quantity'])) * Decimal(str(row['unit_purchase_price']))
                    for row in rows if row['cabinet_id'] == cid and not row.get('removed')
                    and not row.get('optional')) for cid in (1, 2, 3)}


class MatrixAddProjectionTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(cabinet_id=1, odoo_product_id=10, quantity=6, unit_purchase_price=14),
                     dict(cabinet_id=3, odoo_product_id=10, quantity=8, unit_purchase_price=10)]

    def test_exact_projected_scope_and_immutable_inputs(self):
        before = deepcopy(self.rows)
        result = project(self.rows, [2, 1], [1, 2, 3], 20, 'pcs', 2, 13)
        self.assertEqual(self.rows, before)
        self.assertEqual(result[:2], before)
        self.assertEqual(costs(result), {1: Decimal(110), 2: Decimal(26), 3: Decimal(80)})
        self.assertEqual(sum(costs(result).values()), 216)
        self.assertEqual([row['cabinet_id'] for row in result[2:]], [1, 2])
        self.assertTrue(all(not row['optional'] and not row['removed'] for row in result[2:]))

    def test_invalid_selection_rejected(self):
        for selected in ([], [1, 1], [1, 4]):
            with self.subTest(selected=selected), self.assertRaises(ValueError):
                project(self.rows, selected, [1, 2, 3], 20, 'pcs', 2, 13)

    def test_unknown_or_invalid_price_quantity_rejected(self):
        for qty, price in ((0, 13), (-1, 13), (2, 0), (2, -1), (float('nan'), 13), (2, float('inf'))):
            with self.subTest(qty=qty, price=price), self.assertRaises(ValueError):
                project(self.rows, [1], [1, 2, 3], 20, 'pcs', qty, price)

    def test_existing_article_same_cabinet_rejected(self):
        with self.assertRaises(ValueError):
            project(self.rows, [1, 2], [1, 2, 3], 10, 'pcs', 2, 13)
        self.assertEqual(costs(project(self.rows, [2], [1, 2, 3], 10, 'pcs', 2, 13))[2], 26)

    def test_removed_material_does_not_prevent_new_allocation(self):
        self.rows.append(dict(cabinet_id=2, odoo_product_id=20, quantity=2, unit_purchase_price=9, removed=True))
        self.assertEqual(costs(project(self.rows, [2], [1, 2, 3], 20, 'pcs', 2, 13))[2], 26)

    def test_optional_and_unknown_existing_rows_not_rewritten(self):
        self.rows.extend([dict(cabinet_id=2, odoo_product_id=30, quantity=1, unit_purchase_price=0),
                          dict(cabinet_id=3, odoo_product_id=40, quantity=2, unit_purchase_price=7, optional=True)])
        before = deepcopy(self.rows)
        result = project(self.rows, [1, 2], [1, 2, 3], 20, 'm', 2, 13)
        self.assertEqual(result[:len(before)], before)
        self.assertEqual(self.rows, before)
        self.assertEqual(result[-1]['unit'], 'm')


if __name__ == '__main__':
    unittest.main()
