"""Exercise the article/cabinet detail renderer and real Excel export."""
import sys
import types
import unittest
from io import BytesIO
from pathlib import Path
from lxml import html
from openpyxl import load_workbook
from markupsafe import escape

package = types.ModuleType('matrix_article_cost_test_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from matrix_article_cost_test_package.sab_material_matrix_article_costs import (
    ARTICLE_CABINET_HEADER, article_cabinet_rows, render_article_cabinet_costs)
from matrix_article_cost_test_package.sab_material_matrix_export import (
    ARTICLE_HEADER, COST_HEADER, matrix_workbook)


def row(cid, product=11, qty=6, price=10, **extra):
    return dict(cabinet_id=cid, odoo_product_id=product, product='Material %s' % product,
                quantity=qty, unit_purchase_price=price, **extra)


def refs(columns, base, tech):
    return {cid: ([r for r in base if r['cabinet_id'] == cid],
                  [r for r in tech if r['cabinet_id'] == cid]) for cid, _ in columns}


def empty_table(headers):
    return '<table><thead><tr>' + ''.join('<th>%s</th>' % escape(h) for h in headers) + '</tr></thead><tbody></tbody></table>'


class MatrixArticleCostsTests(unittest.TestCase):
    columns = [(1, 'UV1'), (2, 'UV2'), (3, 'UV3')]

    def test_replacement_and_purchasing_change(self):
        base = [row(1), row(2), row(3)]
        tech = [row(1, qty=9), row(2), row(3, product=12, price=17)]
        current = [row(1, qty=9), row(2, qty=8), row(3, product=12, price=17)]
        details = article_cabinet_rows(self.columns, current, base, tech, refs(self.columns, base, tech))
        found = {(cab, r['key']): r['costs'] for cab, r in details}
        self.assertEqual(found, {('UV1', 'odoo:11:pcs:0'): [90, 60, 90],
                                 ('UV2', 'odoo:11:pcs:0'): [80, 60, 60],
                                 ('UV3', 'odoo:11:pcs:0'): [0, 60, 0],
                                 ('UV3', 'odoo:12:pcs:0'): [102, 0, 102]})
        self.assertEqual([sum(v[i] for v in found.values()) for i in range(3)], [272, 180, 252])

    def test_partial_reference_is_not_a_zero_or_global_unknown(self):
        base = [row(1), row(2)]
        detail = article_cabinet_rows(self.columns[:2], base, base, None,
                                      {1: ([base[0]], [base[0]]), 2: ([base[1]], None)})
        self.assertEqual([r['costs'] for _, r in detail], [[60, 60, 60], [60, 60, None]])
        self.assertEqual(detail[1][1]['stage_quantities'], [6, 6, None])
        invalid = article_cabinet_rows(self.columns[:2], base, base, base,
                                       {1: ([base[1]], []), 2: ([base[1]], [])})
        self.assertEqual(invalid[0][1]['costs'], [60, None, 0])

    def test_optional_removed_duplicate_names_and_unassigned(self):
        columns = [(1, 'UV'), (2, 'UV')]
        base = [row(1), row(1, qty=1, optional=True), row(None, qty=1, price=7)]
        current = [row(1, removed=True), row(1, qty=2, optional=True), row(2, qty=1), row(99, qty=1, price=7)]
        details = article_cabinet_rows(columns, current, base, base, refs(columns, base, base))
        found = {(cab, r['key']): r['costs'] for cab, r in details}
        self.assertEqual(found, {('UV (#1)', 'odoo:11:pcs:0'): [0, 60, 60],
                                 ('UV (#1)', 'odoo:11:pcs:1'): [20, 10, 10],
                                 ('UV (#2)', 'odoo:11:pcs:0'): [10, 0, 0],
                                 ('Nicht zugeordnet', 'odoo:11:pcs:0'): [7, 7, 7]})

    def test_unknown_price_and_different_units(self):
        rows = [row(1, qty=2, price=0), row(1, qty=0.25, price=40, unit='m')]
        result = article_cabinet_rows(self.columns, rows, [], [], refs(self.columns, [], []))
        self.assertEqual([r['costs'] for _, r in result], [[None, 0, 0], [10, 0, 0]])
        self.assertEqual([r['key'] for _, r in result], ['odoo:11:pcs:0', 'odoo:11:m:0'])

    def test_renderer_and_workbook(self):
        columns = [(1, '<UV>')]
        base = [row(1, qty=2)]
        current = [row(1, qty=3)]
        source = str(render_article_cabinet_costs(columns, current, base, None,
                                                  {1: (base, None)}))
        tree = html.fragment_fromstring(source, create_parent='div')
        self.assertEqual(tuple(tree.xpath('.//th/text()')), ARTICLE_CABINET_HEADER)
        self.assertFalse(tree.xpath('.//uv'))
        self.assertEqual(tree.xpath('.//span[@class="text-danger"]/text()'), ['+10.00 EUR'])
        book = load_workbook(BytesIO(matrix_workbook(empty_table(ARTICLE_HEADER) + empty_table(COST_HEADER) + source, 'EUR', require_article_detail=True)))
        self.assertEqual(book.sheetnames, ['Material', 'Verteiler-EK', 'Artikel-Verteiler-EK'])
        sheet = book['Artikel-Verteiler-EK']
        self.assertEqual([c.value for c in sheet[2]], ['<UV>', 'Material 11', 'pcs', 'Verbindlich',
                         2, 3, 'Nicht erfasst', 20, 30, 10, 'Nicht erfasst', 'Nicht erfasst', 'odoo:11:pcs:0', .5, 'Nicht erfasst'])
        self.assertEqual(sheet.freeze_panes, 'C2')
        self.assertEqual(sheet['J2'].number_format, '0.00 "EUR"')

    def test_duplicate_cabinets_fail(self):
        with self.assertRaises(ValueError):
            article_cabinet_rows([(1, 'UV'), (1, 'UV')], [], [], [], {})

    def test_live_export_requires_detail(self):
        source = empty_table(ARTICLE_HEADER) + empty_table(COST_HEADER)
        self.assertEqual(load_workbook(BytesIO(matrix_workbook(source, 'EUR'))).sheetnames,
                         ['Material', 'Verteiler-EK'])
        with self.assertRaises(ValueError):
            matrix_workbook(source, 'EUR', require_article_detail=True)

    def test_unknown_extra_table_rejected(self):
        with self.assertRaises(ValueError):
            matrix_workbook(empty_table(ARTICLE_HEADER) + empty_table(COST_HEADER) + empty_table(('fremd',)), 'EUR')


if __name__ == '__main__':
    unittest.main()
