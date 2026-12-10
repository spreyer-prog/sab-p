"""Asset registration and optional Chromium layout regression (no Odoo runtime)."""
import ast
import importlib.util
from pathlib import Path
import shutil
import unittest

MODULE = Path(__file__).resolve().parents[1]
ASSET = "sab_project/static/src/scss/sab_form_full_width.scss"
CSS = (MODULE / "static/src/scss/sab_form_full_width.scss").read_text(encoding="utf-8")
CHROMIUM = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")


class TestFormChatterAsset(unittest.TestCase):
    def test_registered_once_before_offer_panel(self):
        manifest = ast.literal_eval((MODULE / "__manifest__.py").read_text(encoding="utf-8"))
        assets = manifest["assets"]["web.assets_backend"]
        self.assertEqual(assets.count(ASSET), 1)
        self.assertLess(assets.index(ASSET), assets.index("sab_project/static/src/scss/offer_reuse_panel.scss"))
        self.assertNotIn(ASSET, manifest["assets"].get("web.assets_frontend", []))


@unittest.skipUnless(CHROMIUM and importlib.util.find_spec("playwright"), "Chromium and Python Playwright required")
class TestFormChatterBrowser(unittest.TestCase):
    def test_native_form_layouts(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            try:
                for width, direction in ((1600, "row"), (720, "column")):
                    with self.subTest(width=width):
                        page = browser.new_page(viewport={"width": width, "height": 800})
                        page.set_content(f"""
                            <style>
                            * {{ box-sizing: border-box; }}
                            body {{ margin: 0; }}
                            .o_form_renderer {{ display: flex; flex-direction: {direction}; max-width: 1000px; }}
                            .o_form_sheet_bg {{ width: 100%; max-width: 700px; flex: 1 1 auto; }}
                            .o_form_sheet {{ max-width: 600px; }}
                            .o-mail-Form-chatter, .o-mail-ChatterContainer {{ display: flex; width: 300px; flex-shrink: 0; }}
                            .o_sab_offer_reuse_aside {{ width: 260px; flex-shrink: 0; }}
                            .o_form_sheet_bg:has(+ .o-mail-Form-chatter.o-aside) {{ --formView-sheetBg-padding-right: 4px; }}
                            .o_form_sheet_bg {{ --formView-sheetBg-padding-x: 16px; padding-right: var(--formView-sheetBg-padding-right, 16px); }}
                            </style>
                            <div class="o_form_view">
                              <div class="o_form_renderer" id="renderer">
                                <div class="o_form_sheet_bg" id="bg"><div class="o_form_sheet" id="sheet">
                                  <button id="send">Bestellung per E-Mail senden</button>
                                  <input id="file" type="file" />
                                </div></div>
                                <div class="o-mail-Form-chatter o-aside" id="aside">Nachrichten</div>
                              </div>
                            </div>
                            <div class="o_form_view"><div class="o_form_renderer"><div class="o_form_sheet_bg">
                              <div class="o-mail-ChatterContainer" id="bottom">Nachrichten</div>
                              <div class="o_attachment_preview" id="preview">Anhang</div>
                            </div></div><div class="o_sab_offer_reuse_aside" id="reuse">Kalkulation</div></div>
                            <div class="o-mail-ChatterContainer" id="outside">Discuss</div>
                        """)
                        self.assertTrue(page.locator("#aside").is_visible())
                        self.assertTrue(page.locator("#bottom").is_visible())
                        self.assertLess(page.locator("#bg").bounding_box()["width"], width)
                        page.add_style_tag(content=CSS)
                        self.assertFalse(page.locator("#aside").is_visible())
                        self.assertFalse(page.locator("#bottom").is_visible())
                        self.assertAlmostEqual(page.locator("#renderer").bounding_box()["width"], width, delta=1)
                        self.assertAlmostEqual(page.locator("#bg").bounding_box()["width"], width, delta=1)
                        self.assertEqual(page.locator("#sheet").evaluate("el => getComputedStyle(el).maxWidth"), "none")
                        self.assertEqual(page.locator("#bg").evaluate("el => getComputedStyle(el).paddingRight"), "16px")
                        for selector in ("#outside", "#send", "#file", "#preview", "#reuse"):
                            self.assertTrue(page.locator(selector).is_visible(), selector)
                        page.close()
            finally:
                browser.close()
