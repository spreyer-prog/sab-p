"""Native chatter layout restoration: compiled DOM and browser regression.

The native mail compiler shape is reproduced, not a running Odoo/OWL session.
"""
import ast
import importlib.util
from pathlib import Path
import shutil
import unittest

MODULE = Path(__file__).resolve().parents[1]
JS_ASSET = 'sab_project/static/src/js/sab_form_history.js'
CSS_ASSET = 'sab_project/static/src/scss/sab_form_full_width.scss'
JS = (MODULE / 'static/src/js/sab_form_history.js').read_text(encoding='utf-8')
CSS = (MODULE / 'static/src/scss/sab_form_full_width.scss').read_text(encoding='utf-8')
CHROMIUM = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')


class TestHistoryAssets(unittest.TestCase):
    def test_native_patch_registered_once(self):
        manifest = ast.literal_eval((MODULE / '__manifest__.py').read_text(encoding='utf-8'))
        assets = manifest['assets']['web.assets_backend']
        self.assertEqual(assets.count(JS_ASSET), 1)
        self.assertEqual(assets.count(CSS_ASSET), 1)
        self.assertNotIn(JS_ASSET, manifest['assets'].get('web.assets_frontend', []))
        self.assertIn('import "@mail/chatter/web/form_compiler";', JS)
        self.assertIn('placeSabFormHistory(super.compile(node, params))', JS)
        self.assertIn('.o_sab_form_history[open] > .o-mail-Form-chatter', CSS)


@unittest.skipUnless(CHROMIUM and importlib.util.find_spec('playwright'), 'Chromium and Python Playwright required')
class TestHistoryBrowser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        self.browser = self.pw.chromium.launch(executable_path=CHROMIUM, args=['--no-sandbox'])
        self.addCleanup(self.browser.close)
        self.page = self.browser.new_page()
        # Execute the actual exported helper, not a reimplementation. Only
        # imports and the Odoo patch registration require the real runtime.
        helper = JS[JS.index('export function placeSabFormHistory'):JS.index('\npatch(FormCompiler.prototype')]
        self.page.evaluate('() => {' + helper.replace('export function', 'window.placeSabFormHistory = function', 1) + '; }')

    def compile_shape(self, shape):
        return self.page.evaluate('''shape => {
            const root = new DOMParser().parseFromString(shape, 'application/xml').documentElement;
            const result = window.placeSabFormHistory(root);
            window.placeSabFormHistory(result);
            const details = result.querySelector('details');
            const comp = details?.querySelector('t');
            return {
                count: result.querySelectorAll('.o-mail-Form-chatter').length,
                details: result.querySelectorAll('details').length,
                parent: details?.parentElement.getAttribute('class'),
                open: details?.hasAttribute('open'),
                condition: details?.getAttribute('t-if'),
                aside: comp?.getAttribute('isChatterAside'),
                inSheet: comp?.getAttribute('isInFormSheetBg'),
                thread: comp?.getAttribute('threadId'),
                model: comp?.getAttribute('threadModel'),
                save: comp?.getAttribute('saveRecord'),
                activities: comp?.getAttribute('has_activities'),
                reload: comp?.getAttribute('hasParentReloadOnMessagePosted'),
                preview: !!result.querySelector('.o_attachment_preview'),
                originalAside: !!result.querySelector('.o-aside'),
                dynamicClass: details?.querySelector('.o-mail-Form-chatter')?.hasAttribute('t-attf-class'),
            };
        }''', shape)

    @staticmethod
    def hook(extra=''):
        return (f'<div class="o-mail-ChatterContainer o-mail-Form-chatter {extra}" t-if="old" t-attf-class="old">'
                '<t t-component="__comp__.mailComponents.Chatter" threadId="__comp__.props.record.resId" '
                'threadModel="__comp__.props.record.resModel" saveRecord="__comp__.props.saveRecord" '
                'has_activities="__comp__.props.archInfo.has_activities" hasParentReloadOnMessagePosted="true" '
                'isChatterAside="old" isInFormSheetBg="old"/></div>')

    def test_standard_and_combo_compile_to_one_native_component(self):
        for combo in (False, True):
            with self.subTest(combo=combo):
                shape = ('<div class="o_form_renderer"><div class="o_form_sheet_bg"><div class="o_form_sheet"/>'
                         + (self.hook('o-isInFormSheetBg w-auto') if combo else '')
                         + '</div>' + ('<div class="o_attachment_preview"/>' if combo else '')
                         + self.hook('o-aside') + '</div>')
                r = self.compile_shape(shape)
                self.assertEqual((r['count'], r['details']), (1, 1))
                self.assertEqual(r['parent'], 'o_form_sheet_bg')
                self.assertFalse(r['open'])
                self.assertIn('!__comp__.env.inDialog', r['condition'])
                self.assertIn('"NONE"', r['condition'])
                self.assertEqual((r['aside'], r['inSheet']), ('false', 'true'))
                self.assertEqual(r['thread'], '__comp__.props.record.resId')
                self.assertEqual(r['model'], '__comp__.props.record.resModel')
                self.assertEqual(r['save'], '__comp__.props.saveRecord')
                self.assertEqual(r['activities'], '__comp__.props.archInfo.has_activities')
                self.assertEqual(r['reload'], 'true')
                self.assertEqual(r['preview'], combo)
                self.assertFalse(r['originalAside'])
                self.assertFalse(r['dynamicClass'])

    def test_no_sheet_and_unknown_layout(self):
        r = self.compile_shape('<div class="o_form_renderer">' + self.hook() + '</div>')
        self.assertEqual((r['count'], r['details'], r['inSheet']), (1, 1, 'false'))
        r = self.compile_shape('<div>' + self.hook() + self.hook() + '</div>')
        self.assertEqual((r['count'], r['details']), (2, 0))
        r = self.compile_shape('<div><div class="o_form_sheet_bg"/></div>')
        self.assertEqual((r['count'], r['details']), (0, 0))

    def test_open_close_in_browser_keeps_form_and_native_controls(self):
        for width in (1600, 720):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 850})
                self.page.set_content('''<style>*{box-sizing:border-box}body{margin:0}
                    .o_form_renderer{display:flex;width:100%}.o_form_sheet_bg{width:100%;flex:1 1 0}
                    .o_form_sheet{height:100px}.o-mail-Form-chatter{display:flex;width:300px}
                    .o_sab_offer_reuse_aside{width:200px;flex-shrink:0}</style>
                    <div class="o_form_view"><div class="o_form_renderer"><div class="o_form_sheet_bg">
                    <div class="o_form_sheet"><button id="send">Bestellung senden</button></div>
                    <details class="o_sab_form_history"><summary>Historie, Nachrichten und Anhänge</summary>
                    <div class="o-mail-Form-chatter" id="history"><button id="message">Nachricht schreiben</button>
                    <input type="file" id="attachment"/><div id="activity">Aktivität</div></div></details>
                    </div><div class="o_sab_offer_reuse_aside" id="reuse">Projektpositionen</div></div></div>
                    <div class="o-mail-ChatterContainer" id="discuss">Discuss</div>''')
                self.page.add_style_tag(content=CSS)
                sheet = self.page.locator('.o_form_sheet_bg')
                before = sheet.bounding_box()['width']
                self.assertFalse(self.page.locator('#history').is_visible())
                self.page.locator('summary').click()
                for selector in ('#history', '#message', '#attachment', '#activity', '#send', '#reuse', '#discuss'):
                    self.assertTrue(self.page.locator(selector).is_visible(), selector)
                self.assertAlmostEqual(sheet.bounding_box()['width'], before, delta=1)
                self.assertGreater(self.page.locator('#history').bounding_box()['y'], self.page.locator('#send').bounding_box()['y'])
                self.page.emulate_media(media='print')
                self.assertFalse(self.page.locator('details').is_visible())
                self.page.emulate_media(media='screen')
                self.page.locator('summary').click()
                self.assertFalse(self.page.locator('#history').is_visible())


if __name__ == '__main__':
    unittest.main()
