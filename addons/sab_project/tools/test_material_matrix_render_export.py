import sys
import types
import unittest
from io import BytesIO
from pathlib import Path
from lxml import html
from openpyxl import load_workbook
package = types.ModuleType("matrix_render_export_test_package")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "models")]
sys.modules[package.__name__] = package
from matrix_render_export_test_package.sab_material_matrix import render_matrix
from matrix_render_export_test_package.sab_material_matrix_export import matrix_workbook, COST_HEADER, ARTICLE_HEADER

class MatrixRenderExportTests(unittest.TestCase):
    def setUp(self):
        self.current=[dict(id=1,cabinet_id=1,odoo_product_id=11,product='Material',quantity=1,unit_purchase_price=10),dict(id=2,cabinet_id=2,odoo_product_id=11,product='Material',quantity=3,unit_purchase_price=20)]
        self.offer=[dict(self.current[0],quantity=2),dict(self.current[1],quantity=2)]
        self.tech=[dict(self.current[0],quantity=2),dict(self.current[1],quantity=1,unit_purchase_price=0)]
        self.details={i:{'signal_rule':('yellow',5,'<Pack>'),'article_numbers':['000123'],'suppliers':['L'],'orders': [('P001','2026-12-11')],'shortage':i} for i in [1,2]}
    def render(self, offer, tech):
        return str(render_matrix([(1,'UV1'),(2,'UV2')],self.current,offer,tech,procurement=self.details,purchase_edit=True))
    def row(self, source):
        tree=html.fromstring(source)
        return dict(zip(tree.xpath('//th/text()'),[td.text_content() for td in tree.xpath('//tbody/tr[1]/td')]))
    def test_exact_live_render(self):
        source=self.render(self.offer,self.tech)
        r=self.row(source)
        self.assertEqual(r['Artikel-Ampel'],'Gelb – Bestellgrenze 5 <Pack>')
        self.assertEqual(r['Gesamtmenge'],'4')
        self.assertEqual(r['Angebotsmenge'],'4')
        self.assertEqual(r['Ø Angebots-EK/Einheit'],'15.0000 EUR')
        self.assertEqual(r['Ø aktueller EK/Einheit'],'17.5000 EUR')
        self.assertEqual(r['Technikmenge'],'3')
        self.assertEqual(r['Ø Technik-EK/Einheit'],'Nicht erfasst')
        self.assertEqual([r['UV1'],r['UV2']],['1','3'])
        self.assertFalse(html.fromstring(source).xpath('//pack'))
        self.assertTrue(html.fromstring(source).xpath('//span[@class="text-warning"]'))
        self.assertIn('#sab-matrix/supplier/0/odoo:11:pcs:0',source)
    def test_unknown_reference(self):
        r=self.row(self.render(None,None))
        self.assertEqual([r['Angebotsmenge'],r['Technikmenge']],['Nicht erfasst']*2)
        self.assertEqual(r['Ø aktueller EK/Einheit'],'17.5000 EUR')
    def test_export_actual_render(self):
        source=self.render(self.offer,self.tech)
        summary='<table><thead><tr>'+''.join('<th>%s</th>'%x for x in COST_HEADER)+'</tr></thead><tbody></tbody></table>'
        sheet=load_workbook(BytesIO(matrix_workbook(source+summary,'EUR')))['Material']
        headers=[c.value for c in sheet[1]]
        r=dict(zip(headers,(c.value for c in sheet[2])))
        self.assertEqual(tuple(headers[:len(ARTICLE_HEADER)]),ARTICLE_HEADER)
        self.assertEqual(r['Artikelnummer'],'000123')
        self.assertEqual(r['Artikel-Ampel'],'Gelb – Bestellgrenze 5 <Pack>')
        self.assertEqual(r['Ø aktueller EK/Einheit'],17.5)
        self.assertEqual(r['Ø Technik-EK/Einheit'],'Nicht erfasst')
        self.assertEqual(r['Technikmenge'],3)
        self.assertEqual(r['UV2'],3)
        self.assertAlmostEqual(r['Δ Angebot (%)'], .1667)
        self.assertEqual(r['Δ Technik (%)'], 'Nicht erfasst')
        self.assertEqual(sheet['X2'].number_format, '+0.00%;-0.00%;0.00%')
        self.assertEqual(sheet['U2'].number_format,'0.0000 "EUR"')
        self.assertEqual(sheet.freeze_panes,'C2')
    def test_removed_historical_rule_not_reused(self):
        self.current=[]
        r=self.row(self.render(self.offer,self.tech))
        self.assertEqual(r['Artikel-Ampel'],'–')
        self.assertEqual(r['Ø aktueller EK/Einheit'],'–')
        self.assertEqual(r['Angebotsmenge'],'4')
if __name__=='__main__': unittest.main()
