"""Real Community browser gate. Only for the disposable sab_ci database."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

LOGIN = 'sab_gui_ci_engineer'
MARKER = 'SAB_GUI_FIXTURE='


def require_disposable():
    if os.environ.get('SAB_GUI_DISPOSABLE_CI') != 'yes':
        raise RuntimeError('Disposable CI environment required')


def local_url(raw):
    parsed = urlsplit(raw)
    if (parsed.scheme != 'http' or parsed.hostname != '127.0.0.1'
            or not parsed.port or parsed.username or parsed.password
            or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
        raise ValueError('Only a published loopback test server is permitted')
    return raw.rstrip('/')


def seed(env):
    require_disposable()
    if env.cr.dbname != 'sab_ci':
        raise RuntimeError('Unexpected database')
    from odoo.fields import Command
    from odoo.addons.sab_project.models.sab_material_logic import material_key

    engineer = env['res.users'].create({
        'name': 'SAB GUI synthetic engineer', 'login': LOGIN,
        'password': os.environ['SAB_GUI_TEST_PASSWORD'], 'lang': 'en_US',
        'group_ids': [Command.set([env.ref(x).id for x in (
            'base.group_user', 'project.group_project_manager', 'sales_team.group_sale_manager')])],
    })
    assert not engineer.has_group('base.group_system')
    partner = env['res.partner'].create({'name': 'SAB GUI synthetic customer'})
    project = env['project.project'].create({'name': 'SAB GUI matrix project', 'partner_id': partner.id,
                                             'user_id': engineer.id})
    product = env['sab.product'].create({'name': 'SAB GUI material A', 'price_mode': 'fixed',
                                        'fixed_purchase_price': 10})
    item = env['sab.calculation.item'].create({'name': 'SAB GUI material calc', 'quotation_text': 'SAB GUI material',
        'product_line_ids': [Command.create({'product_id': product.id, 'quantity': 2, 'unit': 'pcs'})]})
    order = env['sale.order'].create({'partner_id': partner.id, 'sab_project_id': project.id,
                                     'sab_calculation_source': 'schematic', 'user_id': engineer.id})
    line = env['sab.offer.calculation.line']
    for i, name in enumerate(('UV1', 'UV2', 'UV3')):
        line.create({'order_id': order.id, 'line_type': 'cabinet', 'description': name, 'sequence': i*100+10})
        line.create({'order_id': order.id, 'calculation_item_id': item.id, 'quantity': 3, 'sequence': i*100+20})
        line.create({'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': i*100+30})
    order.action_sab_release_offer()
    order.write({'state': 'sale'})
    order.action_generate_sab_cabinet_boms()
    cabinets = order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet').sorted('id')
    assert len(cabinets) == 3
    rows = []
    for bom in cabinets:
        row = bom.line_ids
        assert len(row) == 1 and row.quantity == 6 and bom.sab_material_calculated_ek == 60
        key = material_key(row._sab_material_row())
        rows.append({'bom': bom.id, 'line': row.id, 'href': f'#sab-matrix/technical/{bom.id}/{key}',
                     'revision': bom.sab_material_revision})
    order.with_user(engineer).action_open_sab_material_matrix()
    env.cr.commit()  # only the isolated fixture, never a business database
    print(MARKER + json.dumps({'uid': engineer.id, 'order': order.id, 'rows': rows}), flush=True)


def rpc(request, endpoint, params):
    response = request.post(endpoint, data={'jsonrpc': '2.0', 'method': 'call', 'params': params})
    if not response.ok:
        raise RuntimeError(f'HTTP {response.status} on {endpoint}')
    payload = response.json()
    if 'error' in payload:
        raise RuntimeError(f'RPC {endpoint}: {payload["error"].get("message")}')
    return payload['result']


def read(request, model, ids, fields):
    result = rpc(request, f'/web/dataset/call_kw/{model}/read', {
        'model': model, 'method': 'read', 'args': [ids, fields], 'kwargs': {}})
    return {row['id']: row for row in result}


def run_browser(base, fixture_path, evidence):
    require_disposable()
    base = local_url(base)
    from playwright.sync_api import sync_playwright, expect
    fixture = json.loads(Path(fixture_path).read_text())
    evidence = Path(evidence)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(base_url=base, viewport={'width': 1440, 'height': 1000})
        page = context.new_page()
        page.set_default_timeout(30000)
        try:
            session = rpc(context.request, '/web/session/authenticate', {
                'db': 'sab_ci', 'login': LOGIN, 'password': os.environ['SAB_GUI_TEST_PASSWORD']})
            assert session['uid'] == fixture['uid']
            rows = fixture['rows']
            page.goto(f'/odoo/sale.order/{fixture["order"]}')
            page.locator('button[name="action_open_sab_material_matrix"]:visible').click()
            links = [page.locator(f'a[href="{r["href"]}"]') for r in rows]
            for link in links:
                expect(link).to_have_text(re.compile(r'^\s*6(?:[.,]0+)?\s*$'))
            links[2].click()
            dialog = page.locator('.modal:visible').last
            qty = dialog.locator('.o_field_widget[name="quantity"] input')
            expect(qty).to_be_editable()
            qty.fill('9')
            qty.press('Tab')
            dialog.locator('button.o_form_button_save:visible').click()
            expect(dialog).to_have_count(0)
            expect(links[2]).to_have_text(re.compile(r'^\s*9(?:[.,]0+)?\s*$'))
            for link in links[:2]:
                expect(link).to_have_text(re.compile(r'^\s*6(?:[.,]0+)?\s*$'))
            lines = read(context.request, 'sab.project.bom.line', [r['line'] for r in rows], ['quantity'])
            boms = read(context.request, 'sab.project.bom', [r['bom'] for r in rows],
                        ['sab_material_calculated_ek', 'sab_material_current_ek', 'sab_material_revision'])
            for i, r in enumerate(rows):
                assert lines[r['line']]['quantity'] == (9 if i == 2 else 6)
                bom = boms[r['bom']]
                assert bom['sab_material_calculated_ek'] == 60
                assert bom['sab_material_current_ek'] == (90 if i == 2 else 60)
                assert bom['sab_material_revision'] == r['revision'] + (1 if i == 2 else 0)
            page.screenshot(path=str(evidence / 'matrix-gui-quantity.png'), full_page=True)
            print('LIVE_MATRIX_GUI_QUANTITY_PASS: UV1=6 UV2=6 UV3=9, baseline=180 current=210, audit revision +1')
            # Release only UV3 from the real cabinet-cost section of the matrix.
            def review_link(row):
                return page.locator(f'a[href="#sab-matrix/review/{row["bom"]}"]')
            for row in rows:
                expect(review_link(row)).to_be_visible()
            expect(review_link(rows[2])).to_contain_text('UV3')
            review_link(rows[2]).click()
            review = page.locator('.modal:visible').last
            expect(review.locator('.o_field_widget[name="calculated_ek"]:visible')).to_contain_text(re.compile(r'60[.,]00'))
            expect(review.locator('.o_field_widget[name="current_ek"]:visible')).to_contain_text(re.compile(r'90[.,]00'))
            expect(review.locator('.o_field_widget[name="delta"]:visible')).to_contain_text(re.compile(r'30[.,]00'))
            page.screenshot(path=str(evidence / 'matrix-gui-review.png'), full_page=True)
            review.locator('button[name="action_confirm"]:visible').click()
            expect(review).to_have_count(0)
            released = read(context.request, 'sab.project.bom', [r['bom'] for r in rows], [
                'state', 'sab_material_calculated_ek', 'sab_material_release_ek',
                'sab_material_release_rows_known', 'sab_material_reviewed_by_id'])
            for i, r in enumerate(rows):
                bom = released[r['bom']]
                assert bom['state'] == ('released' if i == 2 else 'draft')
                assert bom['sab_material_calculated_ek'] == 60
                if i == 2:
                    assert bom['sab_material_release_ek'] == 90
                    assert bom['sab_material_release_rows_known']
                    assert bom['sab_material_reviewed_by_id'][0] == fixture['uid']
                else:
                    assert not bom['sab_material_release_rows_known']
            expect(review_link(rows[2])).to_have_count(0)
            for row in rows[:2]:
                expect(review_link(row)).to_be_visible()
            page.screenshot(path=str(evidence / 'matrix-gui-success.png'), full_page=True)
            print('LIVE_MATRIX_GUI_PASS: UV1=6 UV2=6 UV3=9, baseline=180 current=210, UV3 technical release=90, UV1/UV2 draft')
        except Exception:
            page.screenshot(path=str(evidence / 'matrix-gui-failure.png'), full_page=True)
            raise
        finally:
            context.close()
            browser.close()


if 'env' in globals():
    seed(env)
elif __name__ == '__main__':
    run_browser(*sys.argv[1:])
