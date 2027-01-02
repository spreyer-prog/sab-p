"""Overview action contract and isolated browser layout (not live Odoo)."""
from pathlib import Path
import ast
import importlib.util
import shutil
from types import SimpleNamespace
import unittest
from lxml import etree

MODULE = Path(__file__).resolve().parents[1]
CSS = (MODULE / 'static/src/scss/sab_overview_lists.scss').read_text()
CHROMIUM = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')


class TestOverviewActions(unittest.TestCase):
    def test_dashboard_defaults_and_existing_filters(self):
        tree = etree.parse(str(MODULE / 'views/sab_procurement_dashboard_views.xml'))
        for action in ('action_sab_procurement_dashboard', 'action_sab_procurement_new_boms'):
            record = tree.xpath(f'//record[@id="{action}"]')[0]
            self.assertEqual(record.xpath('field[@name="view_mode"]/text()'), ['list,form'])
            value = record.xpath('field[@name="view_ids"]/@eval')[0]
            self.assertIn("'view_mode': 'list'", value)
            self.assertNotIn("'view_mode': 'kanban'", value)
        self.assertTrue(tree.xpath('//search/filter[@name="purchase_released"]'))
        self.assertTrue(tree.xpath('//search/group/filter[@name="group_project"]'))
        package = etree.parse(str(MODULE / 'views/sab_procurement_package_views.xml'))
        self.assertTrue(package.xpath('//record[@id="view_sab_procurement_dashboard_list_package"]//field[@name="picking_user_id"]'))
        dashboard = package.xpath('//record[@id="view_sab_procurement_dashboard_list_package"]')[0]
        self.assertEqual(dashboard.xpath('.//field[@name="project_id"][@position="before"]/field/@name'),
                         ['sab_dashboard_project_reference', 'sab_dashboard_project_name'])
        self.assertEqual(dashboard.xpath('.//field[@name="project_id"][@position="attributes"]/attribute[@name="optional"]/text()'),
                         ['hide'])
        self.assertTrue(dashboard.xpath('.//field[@name="source_cabinet_count"]'))
        # The base list and its inherited package view must not duplicate
        # the overview columns or the two remaining row actions.
        base = tree.xpath('//record[@id="view_sab_procurement_dashboard_list"]//list')[0]
        self.assertEqual((base.get('action'), base.get('type')), ('action_sab_open_buyer_matrix', 'object'))
        self.assertEqual(base.xpath('./button/@string'), ['Bearbeiten', 'Details'])
        for tag, name in (('field', 'procurement_reference'), ('field', 'sab_order_overview'),
                          ('button', 'action_sab_open_buyer_matrix'), ('button', 'action_open_procurement_workspace')):
            xpath = f'{tag}[@name="{name}"]'
            self.assertEqual(len(base.xpath('./' + xpath)), 1, name)
            self.assertFalse(dashboard.xpath('.//' + xpath + '[not(@position)]'), name)
        details, = base.xpath('./button[@name="action_open_procurement_workspace"]')
        self.assertEqual(ast.literal_eval(details.get('context')), {'sab_open_procurement_matrix': True})

        # The order shortcut moved into Details. It must still be unique
        # and visible only for readable linked orders and the original roles.
        routes = etree.parse(str(MODULE / 'views/sab_area_views.xml'))
        form = routes.xpath('//record[@id="view_sab_material_route_form"]')[0]
        for tag, name in (('field', 'sab_has_orders'), ('button', 'action_sab_open_linked_orders')):
            xpath = f'{tag}[@name="{name}"]'
            self.assertFalse(base.xpath('./' + xpath), name)
            self.assertFalse(dashboard.xpath('.//' + xpath + '[not(@position)]'), name)
            self.assertEqual(len(form.xpath('.//' + xpath)), 1, name)
        linked, = form.xpath('.//button[@name="action_sab_open_linked_orders"]')
        self.assertEqual(linked.get('invisible'), 'not sab_has_orders')
        self.assertEqual(set(linked.get('groups').split(',')), {'sab_project.group_sab_purchasing', 'base.group_system'})

    def test_project_identity_and_action_group(self):
        tree = etree.parse(str(MODULE / 'views/sab_project_overview_views.xml'))
        fields = tree.xpath('//record[@id="sab_project_overview_list"]//list/field/@name')
        self.assertEqual(fields[:3], ['sab_project_reference', 'name', 'partner_id'])
        extension = etree.parse(str(MODULE / 'views/sab_project_material_overview_views.xml'))
        self.assertTrue(extension.xpath('//button[@name="action_view_sab_switchboards"][@position="before"]/button[@name="action_view_sab_material_requirements"][@icon="fa-cubes"]'))
        self.assertTrue(tree.xpath('//button[@name="action_view_sab_purchase_orders"][@icon="fa-shopping-cart"]'))


class TestDashboardProjectAccess(unittest.TestCase):
    def test_visible_restricted_empty_and_mixed_records(self):
        class AccessError(Exception):
            pass

        class Project:
            def __init__(self, allowed=True):
                self.allowed = allowed
                self.checked = False

            def check_access(self, mode):
                self.checked = True
                if mode != "read" or not self.allowed:
                    raise AccessError()

            @property
            def sab_project_reference(self):
                assert self.checked and self.allowed
                return "A26.1234"

            @property
            def name(self):
                assert self.checked and self.allowed
                return "Langes Projekt"

        tree = ast.parse((MODULE / "models/sab_procurement_package.py").read_text())
        model = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                     and n.name == "SabProjectBomProcurementPackage")
        method = next(n for n in model.body if isinstance(n, ast.FunctionDef)
                      and n.name == "_compute_dashboard_project_identity")
        method.decorator_list = []
        ns = {"AccessError": AccessError, "_": lambda s: s}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "<dashboard>", "exec"), ns)
        compute = ns["_compute_dashboard_project_identity"]
        for projects in ([Project()], [Project(False)], [False], [Project(False), Project()]):
            with self.subTest(count=len(projects), allowed=[getattr(p, "allowed", None) for p in projects]):
                packages = [SimpleNamespace(project_id=p) for p in projects]
                compute(packages)
                for package in packages:
                    project = package.project_id
                    expected = ((False, False) if not project else
                                ("A26.1234", "Langes Projekt") if project.allowed else
                                (False, "Projekt nicht lesbar"))
                    self.assertEqual((package.sab_dashboard_project_reference,
                                      package.sab_dashboard_project_name), expected)


@unittest.skipUnless(CHROMIUM and importlib.util.find_spec('playwright'), 'Chromium and Playwright required')
class TestOverviewBrowser(unittest.TestCase):
    def test_long_rows_scroll_without_overlap(self):
        with __import__('playwright.sync_api', fromlist=['sync_playwright']).sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=['--no-sandbox'])
            try:
                for width in (1600, 900):
                    for fields in (['sab_project_reference', 'name', 'partner_id', 'sab_status', 'sab_procurement_state', 'sab_material_available_percent', 'sab_material_procured_percent', 'sab_material_missing_percent'], ['sab_dashboard_project_reference', 'sab_dashboard_project_name', 'procurement_reference', 'source_cabinet_count', 'purchase_release_state', 'sab_material_available_percent', 'sab_material_missing_percent', 'picking_user_id'], ['sab_dashboard_project_reference', 'sab_dashboard_project_name', 'project_id', 'procurement_reference', 'source_cabinet_count', 'purchase_release_state', 'sab_material_available_percent', 'sab_material_missing_percent', 'picking_user_id']):
                        with self.subTest(width=width, fields=fields):
                            page = browser.new_page(viewport={'width': width, 'height': 800})
                            header = ''.join(f'<th data-name="{f}" style="width:45px">{f}</th>' for f in fields)
                            row = ''.join(f'<td name="{f}"><span class="badge">Langer Materialstatus und Projektname</span></td>' for f in fields)
                            page.set_content(f'<style>body{{margin:0}} .o_list_renderer{{width:100%;overflow:hidden}} .o_list_table{{width:100%;table-layout:fixed}} td,th{{padding:4px}} .badge{{white-space:nowrap}}</style><div class="o_list_renderer"><table class="o_list_table"><thead><tr>{header}<th></th></tr></thead><tbody><tr>{row}<td class="o_list_button"><button>Bearbeiten</button></td></tr><tr>{row}<td class="o_list_button"><button>Bearbeiten</button></td></tr></tbody></table></div>')
                            page.add_style_tag(content=CSS)
                            self.assertEqual(page.locator('.o_list_table').evaluate('el => getComputedStyle(el).tableLayout'), 'auto')
                            if 'sab_dashboard_project_name' in fields:
                                name_cell = page.locator('td[name="sab_dashboard_project_name"]').first
                                name_header = page.locator('th[data-name="sab_dashboard_project_name"]')
                                for element in (name_cell, name_header):
                                    self.assertEqual(element.evaluate('el => [getComputedStyle(el).minWidth, getComputedStyle(el).maxWidth]'), ['240px', '340px'])
                                self.assertEqual(page.locator('td[name="procurement_reference"]').first.evaluate('el => getComputedStyle(el).minWidth'), '105px')
                            self.assertTrue(page.locator('.o_list_renderer').evaluate('el => el.scrollWidth >= el.clientWidth'))
                            if width == 900:
                                self.assertTrue(page.locator('.o_list_renderer').evaluate('el => el.scrollWidth > el.clientWidth'))
                            self.assertTrue(page.locator('tbody tr').first.evaluate('tr => Array.from(tr.cells).every((c,i,a) => !i || a[i-1].getBoundingClientRect().right <= c.getBoundingClientRect().left + 1)'))
                            self.assertTrue(page.locator('td .badge').evaluate_all('els => els.every(e => e.getBoundingClientRect().right <= e.closest("td").getBoundingClientRect().right + 1)'))
                            if fields[0] == 'sab_project_reference' and width == 900:
                                first = page.locator('tbody td[name="sab_project_reference"]').first
                                page.locator('.o_list_renderer').evaluate('el => el.scrollLeft = 400')
                                self.assertAlmostEqual(first.bounding_box()['x'], 0, delta=3)
                            page.close()
            finally:
                browser.close()

    def test_project_optional_status_column_and_scope(self):
        """Hiding an optional status must not disable scrolling or sticky ID."""
        fields = ['sab_project_reference', 'name', 'partner_id', 'sab_status',
                  'sab_procurement_state', 'sab_material_missing_percent',
                  'sab_commission', 'user_id', 'sab_offer_amount', 'sab_switchboard_count']
        with __import__('playwright.sync_api', fromlist=['sync_playwright']).sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=['--no-sandbox'])
            try:
                for width in (1600, 900):
                    with self.subTest(width=width):
                        page = browser.new_page(viewport={'width': width, 'height': 800})
                        header = ''.join(f'<th data-name="{f}" style="width:45px">{f}</th>' for f in fields)
                        row = ''.join(f'<td name="{f}"><span class="badge">Langer Materialstatus und Projektname</span></td>' for f in fields)
                        page.set_content(f'<style>body{{margin:0}} .o_list_renderer{{width:100%;overflow:hidden}} .o_list_table{{width:100%;table-layout:fixed}} td,th{{padding:4px}} .badge{{white-space:nowrap}}</style><div class="o_list_renderer"><table class="o_list_table"><thead><tr>{header}<th></th></tr></thead><tbody><tr>{row}<td class="o_list_button"><button>Bearbeiten</button></td></tr><tr>{row}<td class="o_list_button"><button>Bearbeiten</button></td></tr></tbody></table></div>')
                        page.add_style_tag(content=CSS)
                        table = page.locator('.o_list_table')
                        renderer = page.locator('.o_list_renderer')
                        self.assertEqual(table.evaluate('el => getComputedStyle(el).tableLayout'), 'auto')
                        page.locator('th[data-name="sab_status"], td[name="sab_status"]').evaluate_all('els => els.forEach(e => e.remove())')
                        self.assertEqual(table.evaluate('el => getComputedStyle(el).tableLayout'), 'auto')
                        self.assertEqual(renderer.evaluate('el => getComputedStyle(el).overflowX'), 'auto')
                        self.assertTrue(page.locator('td .badge').evaluate_all('els => els.every(e => e.getBoundingClientRect().right <= e.closest("td").getBoundingClientRect().right + 1)'))
                        if width == 900:
                            self.assertTrue(renderer.evaluate('el => el.scrollWidth > el.clientWidth'))
                            renderer.evaluate('el => el.scrollLeft = 400')
                            ref = page.locator('tbody td[name="sab_project_reference"]').first
                            self.assertAlmostEqual(ref.bounding_box()['x'], 0, delta=3)
                        # An ordinary list without the SAB-P identity is unaffected.
                        page.locator('th[data-name="sab_project_reference"], td[name="sab_project_reference"]').evaluate_all('els => els.forEach(e => e.remove())')
                        self.assertEqual(table.evaluate('el => getComputedStyle(el).tableLayout'), 'fixed')
                        self.assertEqual(renderer.evaluate('el => getComputedStyle(el).overflowX'), 'hidden')
                        page.close()
            finally:
                browser.close()
