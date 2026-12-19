"""Chromium layout of the actual matrix stylesheet with a synthetic form DOM.

This does not start Odoo or exercise ORM/OWL, roles or the server actions.
"""
import importlib.util
from pathlib import Path
import shutil
import unittest

MODULE = Path(__file__).resolve().parents[1]
CSS = (MODULE / 'static/src/scss/sab_overview_lists.scss').read_text(encoding='utf-8')
CHROMIUM = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')


@unittest.skipUnless(CHROMIUM and importlib.util.find_spec('playwright'), 'Chromium and Playwright required')
class TestMatrixContainerLayout(unittest.TestCase):
    def test_sticky_columns_follow_available_width_and_keep_actions_reachable(self):
        from playwright.sync_api import sync_playwright

        headers = ['Pos.', 'Artikel', 'LV / NTG', 'Optional', 'Einheit', 'Gesamtmenge',
                   'Angebots-EK', 'Aktueller EK', 'Δ Angebot', 'Technik-EK', 'Δ Technik',
                   'Bemerkung', 'Artikelnummer', 'Lieferant', 'Voraussichtlicher Liefertermin',
                   'Fehlmenge', 'Bestellung', 'Artikel-Ampel', 'Angebotsmenge',
                   'Ø Angebots-EK/Einheit', 'Ø aktueller EK/Einheit', 'Technikmenge',
                   'Ø Technik-EK/Einheit', 'Δ Angebot (%)', 'Δ Technik (%)', 'BMK',
                   'NSHV', 'UV1', 'UV3']
        cells = ['1', '<a href="#sab-matrix/purchase/0/odoo:11:pcs:0">'
                 + 'SehrLangeArtikelbezeichnung' * 8 + '</a>'] + ['Testwert'] * 24 + [
                    '1', '2', '<a href="#sab-matrix/technical/3/odoo:11:pcs:0" id="uv3">3</a>']
        head = ''.join(f'<th>{x}</th>' for x in headers)
        row = ''.join(f'<td>{x}</td>' for x in cells)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=['--no-sandbox'])
            try:
                for viewport, available in ((1600, 1000), (1200, 700), (1200, 280),
                                            (900, 600), (390, 390)):
                    with self.subTest(viewport=viewport, available=available):
                        page = browser.new_page(viewport={'width': viewport, 'height': 800})
                        try:
                            page.set_content(f'''<style>
                                *{{box-sizing:border-box}} body{{margin:0}}
                                .o_form_renderer{{display:flex;width:100%;}}
                                .o_form_sheet_bg{{width:{available}px;min-width:0;flex:0 0 auto}}
                                .o_sab_offer_reuse_aside{{flex:1;min-width:0}}
                                .table{{width:100%;margin-bottom:1rem}}
                                .table>:not(caption)>*>*{{padding:.25rem .25rem}}
                                .table-responsive{{overflow-x:auto}}
                                </style><div class="o_form_renderer"><div class="o_form_sheet_bg">
                                <div class="o_field_html"><div class="table-responsive sab_material_matrix_scroll">
                                <table class="table table-sm table-striped sab_material_matrix_table">
                                <thead><tr>{head}</tr></thead><tbody><tr>{row}</tr></tbody></table>
                                </div></div></div><div class="o_sab_offer_reuse_aside"></div></div>''')
                            page.add_style_tag(content=CSS)
                            scroll = page.locator('.sab_material_matrix_scroll')
                            self.assertAlmostEqual(scroll.bounding_box()['width'], available, delta=1)
                            self.assertTrue(scroll.evaluate('el => el.scrollWidth > el.clientWidth'))
                            scroll.evaluate('el => el.scrollLeft = el.scrollWidth')
                            cells_locator = page.locator('tbody td')
                            for cell in (cells_locator.nth(0), cells_locator.nth(1)):
                                self.assertEqual(cell.evaluate('el => getComputedStyle(el).position'),
                                                 'sticky' if available > 600 else 'static')
                            if available > 600:
                                first, second = [cells_locator.nth(i).bounding_box() for i in (0, 1)]
                                self.assertAlmostEqual(first['x'], 0, delta=1)
                                self.assertAlmostEqual(first['width'], 56, delta=1)
                                self.assertAlmostEqual(second['x'], 56, delta=1)
                                self.assertAlmostEqual(second['width'], 240, delta=1)
                            page.locator('#uv3').click(timeout=1500)
                            self.assertTrue(page.url.endswith('#sab-matrix/technical/3/odoo:11:pcs:0'))
                            # Resize within the same desktop viewport: no reload required.
                            if viewport == 1200 and available == 700:
                                page.locator('.o_form_sheet_bg').evaluate('el => el.style.width = "280px"')
                                self.assertEqual(cells_locator.nth(0).evaluate('el => getComputedStyle(el).position'), 'static')
                                page.locator('.o_form_sheet_bg').evaluate('el => el.style.width = "700px"')
                                self.assertEqual(cells_locator.nth(0).evaluate('el => getComputedStyle(el).position'), 'sticky')
                        finally:
                            page.close()
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
