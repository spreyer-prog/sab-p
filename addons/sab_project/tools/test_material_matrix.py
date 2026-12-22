"""Isolated checks of the actual matrix renderer, no Odoo runtime."""
import sys
import types
from pathlib import Path
import unittest
from decimal import Decimal
from lxml import html

package = types.ModuleType('matrix_test_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from matrix_test_package.sab_material_matrix import matrix_data, render_matrix


def row(cabinet=1, product=11, qty=1, price=10, **extra):
    return dict(cabinet_id=cabinet, odoo_product_id=product, product='Material %s' % product,
                quantity=qty, unit_purchase_price=price, **extra)


class MatrixTests(unittest.TestCase):
    columns = [(1, 'UV1'), (2, 'UV2'), (3, 'UV3')]

    def test_grouping(self):
        current = [row(1), row(3), row(3), row(3), row(2, 12), row(1, 13), row(3, 13)]
        result = matrix_data(self.columns, current, current, current)
        self.assertEqual([r['quantity'] for r in result], [4, 1, 2])
        self.assertEqual(result[0]['quantities'], {1: 1, 2: 0, 3: 3})

    def test_replacement_and_removed(self):
        data = matrix_data(self.columns, [row(product=12, qty=2, price=17), row(2, removed=True)],
                           [row(qty=2)], [row(qty=2)])
        self.assertEqual([(r['quantity'], r['costs']) for r in data], [(2, [34, 0, 0]), (0, [0, 20, 20])])

    def test_unknown_price_and_reference(self):
        result = matrix_data(self.columns, [row(price=0)], None, [])
        self.assertEqual(result[0]['costs'], [None, None, 0])
        self.assertIn('Nicht erfasst', render_matrix(self.columns, [row(price=0)]))

    def test_units_optional_and_unassigned(self):
        data = matrix_data(self.columns, [row(qty=.25), row(qty=.5), row(cabinet=99, qty=.25),
                                          row(unit='m'), row(optional=True)])
        self.assertEqual(data[0]['quantity'], Decimal('1.00'))
        self.assertEqual(data[0]['unassigned'], Decimal('.25'))
        self.assertEqual(len(data), 3)

    def test_escaped_labels_and_deltas(self):
        current = [row(1, qty=2, note='<script>x</script>'), row(3, 12, qty=1)]
        base = [row(1), row(3, 12, qty=2)]
        tree = html.fromstring(str(render_matrix([(1, '<UV>'), (3, '<UV>')], current, base, base)))
        self.assertEqual(len(tree.xpath('//script')), 0)
        self.assertIn('<UV> (#1)', tree.xpath('//th/text()'))
        self.assertEqual(len(tree.xpath('//span[@class="text-danger"]')), 2)
        self.assertEqual(len(tree.xpath('//span[@class="text-success"]')), 2)
        self.assertTrue(all(len(r.xpath('td')) == len(tree.xpath('//th')) for r in tree.xpath('//tbody/tr')))

    def test_matrix_has_scoped_scroll_and_sticky_column_hooks(self):
        tree = html.fromstring(str(render_matrix(self.columns, [row()])))
        self.assertIn('sab_material_matrix_scroll', tree.get('class').split())
        table = tree.xpath('./table')[0]
        self.assertIn('sab_material_matrix_table', table.get('class').split())
        self.assertEqual(table.xpath('./thead/tr/th/text()')[:2], ['Pos.', 'Artikel'])
        self.assertEqual(len(table.xpath('./tbody/tr/td')), len(table.xpath('./thead/tr/th')))
        css = (Path(__file__).resolve().parents[1] / 'static/src/scss/sab_overview_lists.scss').read_text()
        self.assertIn('.sab_material_matrix_table :is(th, td):nth-child(2)', css)
        self.assertIn('left: 56px;', css)
        self.assertIn('overflow-x: auto;', css)


    def test_direct_matrix_links_are_scoped_and_preserve_cell_text(self):
        rows = [row(1, id=1, qty=4), row(2, id=2, qty=2), row(3, id=3, product=12)]
        tree = html.fromstring(str(render_matrix(self.columns, rows, edit_cabinets=(1, 3))))
        self.assertEqual(tree.xpath('//a/@href'), [
            '#sab-matrix/technical/1/odoo:11:pcs:0',
            '#sab-matrix/technical-quantity/1/odoo:11:pcs:0',
            '#sab-matrix/technical-replace/1/odoo:11:pcs:0',
            '#sab-matrix/technical-remove/1/odoo:11:pcs:0',
            '#sab-matrix/technical-add/3/odoo:11:pcs:0',
            '#sab-matrix/technical-add/1/odoo:12:pcs:0',
            '#sab-matrix/technical/3/odoo:12:pcs:0',
            '#sab-matrix/technical-quantity/3/odoo:12:pcs:0',
            '#sab-matrix/technical-replace/3/odoo:12:pcs:0',
            '#sab-matrix/technical-remove/3/odoo:12:pcs:0'])
        self.assertEqual(tree.xpath('//a/text()'), ['4', 'Menge je Zuordnung', 'Tauschen', 'Entfernen', '0', '0', '1', 'Menge je Zuordnung', 'Tauschen', 'Entfernen'])
        historical = html.fromstring(str(render_matrix(
            self.columns, rows, [row(1, product=99)], edit_cabinets=(1, 3))))
        self.assertFalse(historical.xpath('//a[contains(@href, "odoo:99:")]'))
        self.assertFalse(historical.xpath('//a[contains(@href, "/2/")]'))
        self.assertEqual(tree.xpath('//tbody/tr[1]/td[last()-2]/a/text()'), ['4'])
        self.assertEqual(tree.xpath('//tbody/tr[1]/td[last()-2]/small/a/text()'), ['Menge je Zuordnung', 'Tauschen', 'Entfernen'])
        purchase = html.fromstring(str(render_matrix(self.columns, rows, procurement={}, purchase_edit=True)))
        self.assertEqual(purchase.xpath('//a/@href'), [
            '#sab-matrix/purchase/0/odoo:11:pcs:0', '#sab-matrix/supplier/0/odoo:11:pcs:0',
            '#sab-matrix/purchase-details/0/odoo:11:pcs:0',
            '#sab-matrix/purchase-cabinet/1/odoo:11:pcs:0', '#sab-matrix/purchase-cabinet/2/odoo:11:pcs:0',
            '#sab-matrix/purchase/0/odoo:12:pcs:0', '#sab-matrix/supplier/0/odoo:12:pcs:0',
            '#sab-matrix/purchase-details/0/odoo:12:pcs:0',
            '#sab-matrix/purchase-cabinet/3/odoo:12:pcs:0'])
        details = purchase.xpath('//a[contains(@href, "/purchase-details/")]')
        self.assertEqual([a.get('title') for a in details], ['Bedarf / Bestellstatus'] * 2)
        self.assertTrue(all(a.xpath('./span[@aria-hidden="true"]') for a in details))
        self.assertEqual(purchase.xpath('//tbody/tr[1]/td[2]')[0].text_content(), 'Material 11')
        self.assertEqual(purchase.xpath('//tbody/tr[1]/td[14]')[0].text_content(), 'Nicht erfasst')
        plain = html.fromstring(str(render_matrix(self.columns, rows, procurement={})))
        self.assertEqual([x.text_content() for x in purchase.xpath('//td')],
                         [x.text_content() for x in plain.xpath('//td')])

    def test_order_purchase_links_only_for_current_eligible_groups(self):
        rows = [row(1, id=1), row(2, id=2, product=12)]
        tree = html.fromstring(str(render_matrix(
            self.columns, rows, [row(product=99)], procurement={},
            purchase_keys={'odoo:11:pcs:0', 'odoo:99:pcs:0'})))
        self.assertEqual(tree.xpath('//a/@href'), [
            '#sab-matrix/purchase/0/odoo:11:pcs:0',
            '#sab-matrix/supplier/0/odoo:11:pcs:0',
            '#sab-matrix/purchase-details/0/odoo:11:pcs:0'])
        plain = html.fromstring(str(render_matrix(
            self.columns, rows, [row(product=99)], procurement={})))
        self.assertEqual([x.text_content() for x in tree.xpath('//td')],
                         [x.text_content() for x in plain.xpath('//td')])

    def test_technical_bulk_link_requires_multiple_editable_cabinets(self):
        rows = [row(1, id=1), row(2, id=2), row(3, id=3), row(1, id=4)]
        tree = html.fromstring(str(render_matrix(self.columns, rows, edit_cabinets=(1, 3))))
        href = '#sab-matrix/technical-all/0/odoo:11:pcs:0'
        self.assertEqual(tree.xpath('//a[@href=$href]/text()', href=href),
                         ['Technik: alle bearbeitbaren Zuordnungen'])
        self.assertEqual(tree.xpath('//tbody/tr/td[6]/text()'), ['4'])
        for operation, label in (('quantity', 'Menge je Zuordnung'), ('replace', 'Tauschen'), ('remove', 'Entfernen')):
            direct = '#sab-matrix/technical-%s-all/0/odoo:11:pcs:0' % operation
            self.assertEqual(tree.xpath('//a[@href=$href]/text()', href=direct), [label])
        self.assertIn('Alle 2 bearbeitbaren Verteiler', tree.xpath('//tbody/tr/td[2]')[0].text_content())
        for scope in ((), (1,), (2,)):
            plain = html.fromstring(str(render_matrix(self.columns, rows, edit_cabinets=scope)))
            self.assertFalse(plain.xpath('//a[@href=$href]', href=href))
            self.assertFalse(plain.xpath('//a[contains(@href, "/technical-replace-all/") or contains(@href, "/technical-remove-all/") or contains(@href, "/technical-quantity-all/")]'))
        historical = html.fromstring(str(render_matrix(
            self.columns, [], rows, edit_cabinets=(1, 3))))
        self.assertFalse(historical.xpath('//a[@href=$href]', href=href))

    def test_purchase_cabinet_links_are_exact_and_do_not_shadow_technical_cells(self):
        rows = [row(1, id=1), row(2, id=2), row(3, id=3), row(2, id=4, product=12)]
        tree = html.fromstring(str(render_matrix(
            self.columns, rows, [row(1, product=99)], edit_cabinets=(1,),
            purchase_keys={'odoo:11:pcs:0', 'odoo:12:pcs:0'},
            purchase_scopes={(1, 'odoo:11:pcs:0'), (2, 'odoo:11:pcs:0'),
                             (3, 'odoo:12:pcs:0'), (1, 'odoo:99:pcs:0')})))
        self.assertEqual(tree.xpath('//a[contains(@href, "/purchase-cabinet/")]/@href'),
                         ['#sab-matrix/purchase-cabinet/2/odoo:11:pcs:0'])
        self.assertTrue(tree.xpath('//a[@href="#sab-matrix/technical/1/odoo:11:pcs:0"]'))

    def test_direct_replace_is_only_for_active_native_material_in_editable_cabinet(self):
        rows = [row(1, id=1), row(2, id=2), row(3, id=3, qty=0),
                dict(cabinet_id=1, product_id=42, product='Legacy', quantity=1, unit_purchase_price=5)]
        tree = html.fromstring(str(render_matrix(
            self.columns, rows, [row(1, product=99)], edit_cabinets=(1, 3))))
        self.assertEqual(tree.xpath('//a[contains(@href, "/technical-replace/")]/@href'),
                         ['#sab-matrix/technical-replace/1/odoo:11:pcs:0'])
        self.assertEqual(tree.xpath('//a[contains(@href, "/technical-remove/")]/@href'),
                         ['#sab-matrix/technical-remove/1/odoo:11:pcs:0'])
        self.assertEqual(tree.xpath('//a[contains(@href, "/technical-quantity/")]/@href'),
                         ['#sab-matrix/technical-quantity/1/odoo:11:pcs:0'])
        self.assertTrue(tree.xpath('//a[@href="#sab-matrix/technical/1/sab:42:pcs:0"]'))

    def test_duplicate_column_ids_rejected(self):
        with self.assertRaises(ValueError):
            matrix_data([(1, 'UV1'), (1, 'UV2')], [row()])


if __name__ == '__main__':
    unittest.main()
