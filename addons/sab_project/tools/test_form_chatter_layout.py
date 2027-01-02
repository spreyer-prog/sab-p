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



class TestCalculationHeadingLayout(unittest.TestCase):
    def test_calculation_list_is_not_inside_a_label_grid(self):
        from lxml import etree

        arch = etree.parse(str(MODULE / "views/sale_order_views.xml"))
        pages = arch.xpath("//page[@name='sab_calculation']")
        self.assertEqual(len(pages), 1)
        self._assert_calculation_layout(pages[0])

    def _assert_calculation_layout(self, page):
        fields = page.xpath("./field[@name='sab_calculation_line_ids']")
        self.assertEqual(len(fields), 1)
        field = fields[0]
        self.assertEqual(field.get("nolabel"), "1")
        self.assertEqual(field.getprevious().tag, "separator")
        self.assertEqual(field.getprevious().get("name"), "sab_calculation_heading")
        # Other inherited views insert the LV upload and Verteiler auswerten
        # before the heading. The factor must precede the heading, not be
        # its immediate sibling in the combined view.
        factor_blocks = page.xpath("./div[field[@id='sab_ntg_factor_in_calculation']]")
        self.assertEqual(len(factor_blocks), 1)
        factor_block = factor_blocks[0]
        self.assertLess(page.index(factor_block), page.index(field.getprevious()))
        self.assertEqual(factor_block.get("invisible"), "not sab_project_id")
        self.assertEqual(len(factor_block.xpath("./field[@name='sab_additional_order_factor'][@readonly='1']")), 1)
        self.assertTrue(factor_block.xpath("./label[@for='sab_ntg_factor_in_calculation']"))
        self.assertTrue(field.xpath("./list[@editable='bottom']/control/create"))
        self.assertIn("sab_offer_release_state", field.get("readonly", ""))
        self.assertFalse(page.xpath("./group/field[@name='sab_calculation_line_ids']"))

    def test_layout_with_lv_upload_and_cabinet_evaluation_inheritance(self):
        from copy import deepcopy
        from lxml import etree

        base = etree.parse(str(MODULE / "views/sale_order_views.xml"))
        anchor = "//page[@name='sab_calculation']/separator[@name='sab_calculation_heading']"
        patches = []
        for filename in ("sab_offer_lv_views.xml", "sab_cabinet_evaluation_views.xml"):
            extension = etree.parse(str(MODULE / "views" / filename))
            before = extension.xpath("//xpath[@expr=$anchor][@position='before']", anchor=anchor)
            self.assertEqual(len(before), 1, filename)
            patches.append(before[0])

        # Simulate the two actual before-heading insertions in either order.
        # This is deliberately not a replacement for Odoo's combined-view test.
        for order in (patches, list(reversed(patches))):
            with self.subTest(order=[p[0].tag for p in order]):
                arch = deepcopy(base)
                heading = arch.xpath(anchor)[0]
                for patch in order:
                    for child in patch:
                        heading.addprevious(deepcopy(child))
                page = heading.getparent()
                self.assertEqual(len(page.xpath("./group/field[@name='sab_original_lv_file']")), 1)
                self.assertEqual(len(page.xpath("./button[@name='action_sab_cabinet_evaluation']")), 1)
                self._assert_calculation_layout(page)

    def test_switchboard_widget_inheritance_targets_the_new_direct_field(self):
        from lxml import etree

        base = etree.parse(str(MODULE / "views/sale_order_views.xml"))
        extension = etree.parse(str(MODULE / "views/sab_offer_switchboard_views.xml"))
        patches = extension.xpath("//xpath[attribute[@name='widget']='sab_calculation_lines']")
        self.assertEqual(len(patches), 1)
        targets = base.xpath(patches[0].get("expr"))
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0].get("name"), "sab_calculation_line_ids")
        reuse = etree.parse(str(MODULE / "views/sab_offer_reuse_panel_views.xml"))
        self.assertEqual(len(reuse.xpath("//widget[@name='sab_offer_reuse_panel']")), 1)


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
