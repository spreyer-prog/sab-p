import unittest
from io import BytesIO
from pathlib import Path
import sys
from openpyxl import load_workbook
from markupsafe import escape
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'models'))
from sab_material_matrix_export import ARTICLE_HEADER, COST_HEADER, matrix_workbook


def markup(headers, rows):
    return '<div><table><thead><tr>' + ''.join('<th>%s</th>' % escape(h) for h in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join('<td>%s</td>' % escape(x) for x in row) + '</tr>' for row in rows) + '</tbody></table></div>'


class MatrixExportTests(unittest.TestCase):
    def test_numeric_quantities_unknown_prices_and_exact_text(self):
        article = ['1', '=HYPERLINK("https://example.test")', '001.1', '', 'pcs', '4.25', '10.00 EUR', 'Nicht erfasst', 'Nicht erfasst', '9.00 EUR', 'Nicht erfasst', '+1+1', '000123', 'https://example.test', 'P01: 2026-12-11', '2.25', 'P01', 'Gelb – Bestellgrenze 5 Stück', '4', '2.5000 EUR', 'Nicht erfasst', '3', '3.0000 EUR', 'Nicht erfasst', 'Nicht erfasst', '0001', '1.25', '3']
        cost = ['Gesamt', 'Verbindlich', '10.00 EUR', '12.00 EUR', '+2.00 EUR', '9.00 EUR', '+3.00 EUR', '+20.00 %', '+33.33 %']
        source = '<div>' + markup(ARTICLE_HEADER + ('UV1', 'UV3'), [article]) + markup(COST_HEADER, [cost]) + '</div>'
        book = load_workbook(BytesIO(matrix_workbook(source, 'EUR')))
        self.assertEqual(book.sheetnames, ['Material', 'Verteiler-EK'])
        sheet = book['Material']
        self.assertEqual(sheet['B2'].data_type, 's')
        self.assertEqual(sheet['M2'].value, '000123')
        self.assertIsNone(sheet['N2'].hyperlink)
        self.assertEqual(sheet['F2'].value, 4.25)
        self.assertEqual(sheet['G2'].value, 10)
        self.assertEqual(sheet['H2'].value, 'Nicht erfasst')
        self.assertEqual(sheet['P2'].value, 2.25)
        self.assertEqual(sheet['R2'].value, 'Gelb – Bestellgrenze 5 Stück')
        self.assertEqual(sheet['S2'].value, 4)
        self.assertEqual(sheet['T2'].value, 2.5)
        self.assertEqual(sheet['T2'].number_format, '0.0000 "EUR"')
        self.assertEqual(sheet['U2'].value, 'Nicht erfasst')
        self.assertEqual(sheet['V2'].value, 3)
        self.assertEqual(sheet['W2'].value, 3)
        self.assertEqual(sheet['X2'].value, 'Nicht erfasst')
        rules = [r for cf in sheet.conditional_formatting for r in sheet.conditional_formatting[cf]]
        self.assertTrue(all(r.type == 'expression' for r in rules))
        self.assertEqual({r.formula[0] for r in rules}, {
            'AND(ISNUMBER($%s2),$%s2%s0)' % (col, col, op)
            for col in ('I', 'K', 'X', 'Y') for op in ('>', '<')
        })
        self.assertEqual(sheet['Y2'].value, 'Nicht erfasst')
        self.assertEqual(sheet['Z2'].value, '0001')
        self.assertEqual(sheet['Z2'].data_type, 's')
        self.assertEqual(sheet['AA2'].value, 1.25)
        self.assertEqual(sheet['AB2'].value, 3)
        self.assertEqual(sheet.freeze_panes, 'C2')
        self.assertEqual(sheet.print_title_rows, '$1:$1')
        self.assertEqual(book['Verteiler-EK']['E2'].value, 2)
        self.assertAlmostEqual(book['Verteiler-EK']['H2'].value, .2)
        self.assertAlmostEqual(book['Verteiler-EK']['I2'].value, .3333)
        self.assertEqual(book['Verteiler-EK']['H2'].number_format, '+0.00%;-0.00%;0.00%')

    def test_technical_bulk_action_is_not_article_text(self):
        article = ['1', 'Material', '001.1', '', 'pcs', '4', '10.00 EUR',
                   'Nicht erfasst', 'Nicht erfasst', '9.00 EUR', 'Nicht erfasst',
                   'Technik: alle bearbeitbaren Zuordnungen', '000123', 'L',
                   'P01: 2026-12-11', '2', 'P01', 'Grün', '4', '2.5000 EUR',
                   'Nicht erfasst', '3', '3.0000 EUR', 'Nicht erfasst', 'Nicht erfasst', '=1+1', '1', '3']
        action = ('<a href="#sab-matrix/purchase/0/odoo:11:pcs:0">Material</a><br/>'
                  '<a href="#sab-matrix/technical-all/0/odoo:11:pcs:0">'
                  'Technik: alle bearbeitbaren Zuordnungen</a>')
        source = markup(ARTICLE_HEADER + ('UV1', 'UV3'), [article]).replace(
            '<td>Material</td>', '<td>' + action + '</td>', 1) + markup(COST_HEADER, [])
        sheet = load_workbook(BytesIO(matrix_workbook(source, 'EUR')))['Material']
        self.assertEqual(sheet['B2'].value, 'Material')
        self.assertEqual(sheet['L2'].value, 'Technik: alle bearbeitbaren Zuordnungen')
        self.assertEqual(sheet['M2'].value, '000123')
        self.assertEqual(sheet['Z2'].value, '=1+1')
        self.assertEqual(sheet['Z2'].data_type, 's')
        self.assertEqual((sheet['AA2'].value, sheet['AB2'].value), (1, 3))
        self.assertIsNone(sheet['B2'].hyperlink)

    def test_wide_matrix_prints_at_readable_scale_with_repeated_identity(self):
        columns = tuple('UV%s' % i for i in range(1, 41))
        row = ['1', 'Material'] + [''] * (len(ARTICLE_HEADER) - 2) + ['1'] * len(columns)
        book = load_workbook(BytesIO(matrix_workbook(
            markup(ARTICLE_HEADER + columns, [row]) + markup(COST_HEADER, []), 'EUR')))
        sheet = book['Material']
        self.assertEqual(sheet.page_setup.scale or 100, 100)
        self.assertFalse(sheet.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(sheet.page_setup.pageOrder, 'overThenDown')
        self.assertEqual(sheet.print_title_rows, '$1:$1')
        self.assertEqual(sheet.print_title_cols, '$A:$B')
        self.assertEqual(sheet.cell(1, len(ARTICLE_HEADER) + len(columns)).value, 'UV40')
        self.assertEqual(sheet.cell(2, len(ARTICLE_HEADER) + len(columns)).value, 1)
        cost = book['Verteiler-EK']
        self.assertTrue(cost.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(cost.page_setup.fitToWidth or 1, 1)

    def test_invalid_or_legacy_matrix_fails(self):
        for source in ('', '<p>Warnung</p>', markup(('Produkt',), [('X',)]), markup(ARTICLE_HEADER, [('bad',)]) + markup(COST_HEADER, [])):
            with self.subTest(source=source), self.assertRaises(ValueError):
                matrix_workbook(source, 'EUR')

    def test_invalid_currency_fails(self):
        with self.assertRaises(ValueError):
            matrix_workbook(markup(ARTICLE_HEADER, []) + markup(COST_HEADER, []), '€')

    def test_overlong_text_fails(self):
        with self.assertRaises(ValueError):
            matrix_workbook(markup(ARTICLE_HEADER, [('a' * 32768,) + ('',) * (len(ARTICLE_HEADER) - 1)]) + markup(COST_HEADER, []), 'EUR')


if __name__ == '__main__':
    unittest.main()
