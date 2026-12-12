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
        article = ['1', '=HYPERLINK("https://example.test")', '001.1', '', 'pcs', '4.25', '10.00 EUR', 'Nicht erfasst', 'Nicht erfasst', '9.00 EUR', 'Nicht erfasst', '+1+1', '000123', 'https://example.test', 'P01: 2026-12-11', '2.25', 'P01', 'Gelb – Bestellgrenze 5 Stück', '4', '2.5000 EUR', 'Nicht erfasst', '3', '3.0000 EUR', '1.25', '3']
        cost = ['Gesamt', 'Verbindlich', '10.00 EUR', '12.00 EUR', '+2.00 EUR', '9.00 EUR', '+3.00 EUR']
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
        self.assertEqual(sheet['X2'].value, 1.25)
        self.assertEqual(sheet['Y2'].value, 3)
        self.assertEqual(sheet.freeze_panes, 'C2')
        self.assertEqual(sheet.print_title_rows, '$1:$1')
        self.assertEqual(book['Verteiler-EK']['E2'].value, 2)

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
