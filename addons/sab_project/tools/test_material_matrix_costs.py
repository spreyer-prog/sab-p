"""Isolated checks of the cabinet and overall material cost matrix."""
import sys
import types
from pathlib import Path
import unittest
from lxml import html

package = types.ModuleType('matrix_cost_test_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from matrix_cost_test_package.sab_material_matrix_costs import cabinet_costs, render_cabinet_costs


def row(cid, qty=6, price=10, **extra):
    return dict(cabinet_id=cid, quantity=qty, unit_purchase_price=price, **extra)


class MatrixCostsTests(unittest.TestCase):
    columns = [(1, 'UV1'), (2, 'UV2'), (3, 'UV3')]

    def test_cabinet_and_total_after_technical_and_purchase_changes(self):
        base = [row(1), row(2), row(3)]
        tech = [row(1, 9), row(2), row(3, price=17)]
        current = [row(1, 9), row(2, 8), row(3, price=17)]
        refs = {cid: ([base[cid-1]], [tech[cid-1]]) for cid, _ in self.columns}
        result = cabinet_costs(self.columns, current, base, tech, refs)
        self.assertEqual(result[:4], [('Gesamt', False, (272, 180, 252)),
            ('UV1', False, (90, 60, 90)), ('UV2', False, (80, 60, 60)), ('UV3', False, (102, 60, 102))])

    def test_missing_reference_does_not_hide_known_cabinet(self):
        base = [row(1), row(2), row(3)]
        refs = {1: ([base[0]], None), 2: ([base[1]], [base[1]]), 3: ([base[2]], [])}
        result = cabinet_costs(self.columns, base, base, None, refs)
        self.assertEqual(result[:4], [('Gesamt', False, (180, 180, None)),
            ('UV1', False, (60, 60, None)), ('UV2', False, (60, 60, 60)), ('UV3', False, (60, 60, 0))])

    def test_removed_optional_and_unassigned(self):
        base = [row(1), row(1, 1, 20, optional=True)]
        current = [row(1, removed=True), row(1, 2, 20, optional=True), row(None, 1, 7)]
        refs = {1: (base, base), 2: ([], []), 3: ([], [])}
        result = cabinet_costs(self.columns, current, base, base, refs)
        self.assertEqual(result[0], ('Gesamt', False, (7, 60, 60)))
        self.assertEqual(result[4], ('Nicht zugeordnet', False, (7, 0, 0)))
        self.assertEqual(result[5], ('Gesamt', True, (40, 20, 20)))

    def test_missing_price_and_wrong_reference_identity(self):
        refs = {1: ([row(2)], []), 2: ([], []), 3: ([], [])}
        result = cabinet_costs(self.columns, [row(1, price=0)], [], [], refs)
        self.assertEqual(result[0][2], (None, None, 0))
        self.assertEqual(result[2][2], (0, 0, 0))

    def test_escaped_names_and_signed_deltas(self):
        columns = [(1, '<UV>'), (2, '<UV>')]
        refs = {1: ([row(1)], [row(1)]), 2: ([row(2)], [row(2)])}
        tree = html.fromstring(str(render_cabinet_costs(columns, [row(1, 7), row(2, 5)],
            [row(1), row(2)], [row(1), row(2)], refs)))
        self.assertIn('<UV> (#1)', tree.xpath('//td/text()'))
        self.assertEqual(len(tree.xpath('//span[@class="text-danger"]')), 2)
        self.assertEqual(len(tree.xpath('//span[@class="text-success"]')), 2)
        self.assertFalse(tree.xpath('//uv'))
        self.assertTrue(all(len(r.xpath('td')) == 9 for r in tree.xpath('//tbody/tr')))

    def test_direct_review_links_keep_cost_table_unchanged(self):
        columns = [(1, '<UV>'), (2, '<UV>'), (3, 'UV3')]
        current = [row(1), row(2), row(3, 9)]
        refs = {cid: ([row(cid)], None) for cid, _ in columns}
        before = html.fromstring(str(render_cabinet_costs(columns, current, current, None, refs)))
        after = html.fromstring(str(render_cabinet_costs(
            columns, current, current, None, refs, review_cabinet_ids=[1, 3, 99])))
        self.assertFalse(before.xpath('//a'))
        self.assertEqual(after.xpath('//a/@href'), ['#sab-matrix/review/1', '#sab-matrix/review/3'])
        self.assertIn('<UV> (#1)', after.xpath('//a/text()')[0])
        self.assertFalse(after.xpath('//uv'))
        self.assertEqual(before.xpath('//table//text()'), after.xpath('//table//text()'))

    def test_handover_links_only_for_explicit_eligible_cabinets(self):
        columns = [(1, '<UV>'), (2, '<UV>'), (3, 'UV3')]
        current = [row(1), row(2), row(3)]
        refs = {cid: ([row(cid)], None) for cid, _ in columns}
        tree = html.fromstring(str(render_cabinet_costs(
            columns, current, current, None, refs,
            review_cabinet_ids=[1], handover_cabinet_ids=[1, 2, 99])))
        self.assertEqual(tree.xpath('//a/@href'), ['#sab-matrix/review/1', '#sab-matrix/handover/2'])
        self.assertIn('<UV> (#2)', tree.xpath('//a/text()')[1])
        self.assertFalse(tree.xpath('//uv'))
        self.assertEqual(len(tree.xpath('//table/tbody/tr')), 8)

    def test_duplicate_scope_identity(self):
        with self.assertRaises(ValueError):
            cabinet_costs([(1, 'UV'), (1, 'UV')], [], [], [], {})


if __name__ == '__main__':
    unittest.main()
