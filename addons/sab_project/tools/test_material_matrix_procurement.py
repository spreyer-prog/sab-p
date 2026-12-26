"""Isolated matrix-procurement cells, including incomplete allocations."""
import sys
import types
from pathlib import Path
import unittest
from lxml import html

package = types.ModuleType('matrix_procurement_test_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from matrix_procurement_test_package.sab_material_matrix_procurement import procurement_cells
from matrix_procurement_test_package.sab_material_matrix import render_matrix


class MatrixProcurementTests(unittest.TestCase):
    def test_rendered_matrix_keeps_dynamic_column_alignment_and_escaping(self):
        rows = [dict(id=1, cabinet_id=1, odoo_product_id=11, product='Material',
                     quantity=2, unit_purchase_price=10, bmk='<Q1>'),
                dict(id=2, cabinet_id=2, odoo_product_id=11, product='Material',
                     quantity=3, unit_purchase_price=10, bmk='<Q1>'),
                dict(id=3, cabinet_id=99, odoo_product_id=12, product='Rest',
                     quantity=1, unit_purchase_price=10)]
        details = {1: {'article_numbers': ['A'], 'suppliers': ['<script>x</script>'],
                       'orders': [('P001', '2026-12-11')], 'shortage': 1},
                   2: {'article_numbers': ['A'], 'suppliers': ['L'],
                       'orders': [('P002', '2026-12-12')], 'shortage': 2}}
        tree = html.fromstring(str(render_matrix([(1, 'UV1'), (2, 'UV2')], rows,
                                                  rows, rows, procurement=details)))
        headers = tree.xpath('//th/text()')
        self.assertEqual(headers[-17:], ['Artikelnummer', 'Lieferant', 'Voraussichtlicher Liefertermin',
                                        'Fehlmenge', 'Bestellung', 'Artikel-Ampel', 'Angebotsmenge',
                                        'Ø Angebots-EK/Einheit', 'Ø aktueller EK/Einheit', 'Technikmenge',
                                        'Ø Technik-EK/Einheit', 'Δ Angebot (%)', 'Δ Technik (%)', 'BMK', 'UV1', 'UV2', 'Nicht zugeordnet'])
        cells = [td.text_content() for td in tree.xpath('//tbody/tr[1]/td')]
        self.assertEqual(cells[-17:], ['A', '<script>x</script>; L',
                                       'P001: 2026-12-11; P002: 2026-12-12',
                                       '3', 'P001; P002', 'Nicht erfasst', '5', '10.0000 EUR',
                                       '10.0000 EUR', '5', '10.0000 EUR', '+0.00 %', '+0.00 %', '<Q1>', '2', '3', '0'])
        self.assertFalse(tree.xpath('//script | //q1'))
        self.assertTrue(all(len(r.xpath('td')) == len(headers) for r in tree.xpath('//tbody/tr')))

    def test_live_rule_and_weighted_unit_cost_in_rendered_columns(self):
        current = [dict(id=1, cabinet_id=1, odoo_product_id=11, product='Material',
                        quantity=1, unit_purchase_price=10),
                   dict(id=2, cabinet_id=2, odoo_product_id=11, product='Material',
                        quantity=3, unit_purchase_price=20)]
        offer = [dict(current[0], quantity=2), dict(current[1], quantity=2)]
        technical = [dict(current[0], quantity=2), dict(current[1], quantity=1, unit_purchase_price=0)]
        rule = ('yellow', 5, '<Pack>')
        details = {1: {'signal_rule': rule}, 2: {'signal_rule': rule}}
        tree = html.fromstring(str(render_matrix([(1, 'UV1'), (2, 'UV2')], current,
                                                 offer, technical, procurement=details)))
        headers = tree.xpath('//th/text()')
        cells = [td.text_content() for td in tree.xpath('//tbody/tr[1]/td')]
        row = dict(zip(headers, cells))
        self.assertEqual(row['Artikel-Ampel'], 'Gelb – Bestellgrenze 5 <Pack>')
        self.assertEqual(row['Gesamtmenge'], '4')
        self.assertEqual(row['Angebotsmenge'], '4')
        self.assertEqual(row['Ø Angebots-EK/Einheit'], '15.0000 EUR')
        self.assertEqual(row['Ø aktueller EK/Einheit'], '17.5000 EUR')
        self.assertEqual(row['Technikmenge'], '3')
        self.assertEqual(row['Ø Technik-EK/Einheit'], 'Nicht erfasst')
        self.assertEqual(row['UV1'], '1')
        self.assertEqual(row['UV2'], '3')
        self.assertTrue(tree.xpath('//span[@class="text-warning"]'))
        self.assertFalse(tree.xpath('//pack'))
        unknown = html.fromstring(str(render_matrix([(1, 'UV1'), (2, 'UV2')], current,
                                                    None, None, procurement=details)))
        unknown_row = dict(zip(unknown.xpath('//th/text()'),
                               [td.text_content() for td in unknown.xpath('//tbody/tr[1]/td')]))
        self.assertEqual(unknown_row['Angebotsmenge'], 'Nicht erfasst')
        self.assertEqual(unknown_row['Technikmenge'], 'Nicht erfasst')

    def test_actionable_supplier_statuses_are_scoped_to_eligible_matrix_rows(self):
        rows = [dict(id=1, cabinet_id=1, odoo_product_id=11, product='Material',
                     quantity=2, unit_purchase_price=10),
                dict(id=2, cabinet_id=2, odoo_product_id=11, product='Material',
                     quantity=3, unit_purchase_price=10),
                dict(id=3, cabinet_id=1, odoo_product_id=12, product='Other',
                     quantity=1, unit_purchase_price=10)]
        details = {1: {'suppliers': ['Nicht zugeordnet'], 'supplier_statuses': ['missing']},
                   2: {'suppliers': ['<script>Vendor</script>'], 'supplier_statuses': ['invalid']},
                   3: {'suppliers': ['Supplier B'], 'supplier_statuses': ['unknown']}}
        tree = html.fromstring(str(render_matrix([(1, 'UV1'), (2, 'UV2')], rows,
            rows, rows, procurement=details, purchase_edit=True)))
        links = tree.xpath('//a[contains(@href, "/supplier/")]')
        self.assertEqual(len(links), 2)
        self.assertIn('Lieferant zuordnen', links[0].text_content())
        self.assertIn('Lieferant nicht auswählbar – prüfen', links[0].text_content())
        self.assertIn('<script>Vendor</script>', links[0].text_content())
        self.assertFalse(tree.xpath('//script'))
        self.assertIn('Gültigkeit nicht erfasst', links[1].text_content())
        self.assertNotIn('Lieferant zuordnen', links[1].text_content())
        plain = html.fromstring(str(render_matrix([(1, 'UV1'), (2, 'UV2')], rows,
            rows, rows, procurement=details)))
        self.assertFalse(plain.xpath('//a[contains(@href, "/supplier/")]'))
        self.assertNotIn('Lieferant zuordnen', plain.text_content())

    def test_multiple_allocations_keep_all_order_date_pairs(self):
        details = {
            1: {'article_numbers': ['A'], 'suppliers': ['Lieferant A'],
                'orders': [('P001', '2026-12-11')], 'shortage': 1.25},
            2: {'article_numbers': ['A'], 'suppliers': ['Lieferant B'],
                'orders': [('P002', '2026-12-14'), ('P001', '2026-12-12')], 'shortage': 2.5},
        }
        self.assertEqual(procurement_cells([1, 2], details), [
            'A', 'Lieferant A; Lieferant B',
            'P001: 2026-12-11; P001: 2026-12-12; P002: 2026-12-14',
            '3.75', 'P001; P002'])

    def test_partial_visibility_not_zero_shortage(self):
        details = {1: {'article_numbers': ['A'], 'suppliers': ['L'],
                       'orders': [('P001', '')], 'shortage': 0}}
        result = procurement_cells([1, 2], details)
        self.assertEqual(result[0], 'A; Nicht erfasst')
        self.assertEqual(result[2], 'P001: Nicht erfasst; Nicht erfasst')
        self.assertEqual(result[3], 'Nicht erfasst')
        self.assertIn('P001', result[4])

    def test_incomplete_order_links_keep_known_references(self):
        result = procurement_cells([1], {1: {'orders': [('P001', '2026-12-11')],
                                             'orders_incomplete': True}})
        self.assertEqual(result[2:], ['P001: 2026-12-11; Nicht erfasst',
                                      'Nicht erfasst', 'P001; Nicht erfasst'])

    def test_optional_not_dispatched(self):
        self.assertEqual(procurement_cells([1], {1: {'orders': []}}, optional=True)[3],
                         'Nicht disponiert')

    def test_reference_only_article(self):
        self.assertEqual(procurement_cells([], {}), ['–'] * 5)

    def test_verified_zero(self):
        result = procurement_cells([1, 2], {1: {'orders': [], 'shortage': 0},
                                           2: {'orders': [], 'shortage': 0}})
        self.assertEqual(result[2:], ['–', '0', '–'])

    def test_order_deduplicated_but_date_not_lost(self):
        result = procurement_cells([1, 2], {1: {'orders': [('P001', '2026-12-11')], 'shortage': .1},
                                           2: {'orders': [('P001', '2026-12-11')], 'shortage': .2}})
        self.assertEqual(result[2:], ['P001: 2026-12-11', '0.3', 'P001'])


if __name__ == '__main__':
    unittest.main()
