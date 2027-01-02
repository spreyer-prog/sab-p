"""Real Community browser gate. Only for the disposable sab_ci database."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

LOGIN = 'sab_gui_ci_engineer'
BUYER_LOGIN = 'sab_gui_ci_buyer'
APPROVER_LOGIN = 'sab_gui_ci_approver'
DISPATCH_LOGIN = 'sab_gui_ci_dispatch'
SUPPLIER_NAME = 'SAB GUI synthetic supplier'
REPLACEMENT_NAME = 'SAB GUI replacement B'
ADDITION_NAME = 'SAB GUI additional C'
EXTRA_NAME = 'SAB GUI catalog D'
EXTRA_CODE = 'SAB-GUI-SUP-D'
MARKER = 'SAB_GUI_FIXTURE='
HISTORY_ORDER_NOTE = 'SAB GUI synthetic order history note'
HISTORY_PROJECT_NOTE = 'SAB GUI synthetic project history note'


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


def prepare_fixture(env, partner):
    # Match the existing native XRechnung fixture, but only in the disposable GUI DB.
    address = {'country_id': env.ref('base.de').id, 'state_id': False, 'city': 'Bonn', 'zip': '53111'}
    env.company.partner_id.write({**address, 'street': 'Prüfstraße 1',
        'email': 'sender@example.invalid', 'phone': '+49 228 000000', 'vat': 'DE123456788'})
    partner.write({**address, 'street': 'Prüfstraße 2', 'email': 'buyer@example.invalid',
        'ref': 'SYN-GUI-UV-STORED', 'invoice_edi_format': 'xrechnung', 'invoice_sending_method': 'manual'})
    tax = env['account.tax'].search([('company_id', '=', env.company.id),
        ('amount_type', '=', 'percent'), ('type_tax_use', '=', 'sale'), ('amount', '=', 19)], limit=1)
    if not tax:
        group = env['account.tax.group'].create({'name': 'SYN GUI USt 19 %', 'company_id': env.company.id})
        env['account.tax'].create({'name': 'SYN GUI USt 19 %', 'company_id': env.company.id,
            'tax_group_id': group.id, 'amount_type': 'percent', 'type_tax_use': 'sale', 'amount': 19})

def exercise_xrechnung(page, request, expect, evidence, invoice_id):
    """Use native Generate with no delivery channel, then read the exact generated XML."""
    from decimal import Decimal
    from xml.etree import ElementTree as ET

    fields = ['state', 'name', 'invoice_date', 'delivery_date', 'amount_untaxed', 'amount_tax',
              'amount_total', 'amount_residual', 'ubl_cii_xml_id']
    before = read(request, 'account.move', [invoice_id], fields)[invoice_id]
    assert before['state'] == 'posted' and not before['ubl_cii_xml_id']
    send = page.locator('button[name="action_invoice_sent"]:visible')
    expect(send).to_have_count(1)
    send.click()
    dialog = page.locator('.modal:visible').last
    generate = dialog.locator('button[name="action_send_and_print"]:visible')
    # The partner preference is manual, not e-mail. Fail closed if any channel is selected.
    expect(dialog.locator('.o_field_widget[name="sending_method_checkboxes"] input:checked')).to_have_count(0)
    expect(dialog.locator('.o_field_widget[name="extra_edi_checkboxes"] input:checked')).to_have_count(0)
    expect(generate).to_have_text('Generate')
    page.screenshot(path=str(evidence / 'stored-delivery-xrechnung-generate.png'), full_page=True)
    generate.click()
    expect(dialog).to_have_count(0, timeout=60000)
    after = read(request, 'account.move', [invoice_id], fields)[invoice_id]
    assert after['ubl_cii_xml_id'] and after['state'] == 'posted'
    assert all(after[key] == before[key] for key in fields if key != 'ubl_cii_xml_id')
    attachment_id = after['ubl_cii_xml_id'][0]
    attachment = read(request, 'ir.attachment', [attachment_id], ['name', 'res_model', 'res_id'])[attachment_id]
    assert attachment['res_model'] == 'account.move' and attachment['res_id'] == invoice_id
    assert attachment['name'].endswith('_xrechnung.xml')
    response = request.get(f'/web/content/{attachment_id}?download=true')
    assert response.ok
    raw = response.body()
    root = ET.fromstring(raw)
    ns = {'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
          'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2'}
    assert root.tag == '{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice'
    def value(path):
        node = root.find(path, ns)
        assert node is not None and node.text, path
        return node.text
    assert value('cbc:CustomizationID') == 'urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0'
    assert value('cbc:ID') == before['name']
    assert value('cbc:IssueDate') == before['invoice_date']
    assert value('cac:Delivery/cbc:ActualDeliveryDate') == before['delivery_date']
    assert value('cbc:BuyerReference') == 'SYN-GUI-UV-STORED'
    assert before['amount_tax'] > 0
    for path, key in [('cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount', 'amount_untaxed'),
                      ('cac:TaxTotal/cbc:TaxAmount', 'amount_tax'),
                      ('cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount', 'amount_total'),
                      ('cac:LegalMonetaryTotal/cbc:PayableAmount', 'amount_residual')]:
        assert Decimal(value(path)) == Decimal(str(before[key])), (path, before[key])
    assert len(root.findall('cac:InvoiceLine', ns)) == 1
    assert 'UV-STORED-GUI' in value('cac:InvoiceLine/cac:Item/cbc:Description')
    (evidence / 'stored-delivery-xrechnung.xml').write_bytes(raw)
    page.screenshot(path=str(evidence / 'stored-delivery-xrechnung-generated.png'), full_page=True)
    print('LIVE_STORED_DELIVERY_XRECHNUNG_PASS: native GUI generation, linked XML and invoice totals')


def seed_stored_delivery(env, engineer, dispatch):
    """Independent, priced native fixture. No synthetic cost overrides or mail."""
    require_disposable()
    assert env.cr.dbname == 'sab_ci'
    from odoo import fields
    from odoo.fields import Command
    for group in ('project.group_project_manager', 'sab_project.group_sab_purchasing',
                  'sab_project.group_sab_purchase_approver', 'sab_project.group_sab_warehouse',
                  'stock.group_stock_manager', 'stock.group_stock_user'):
        env.ref(group).write({'user_ids': [Command.link(env.user.id)]})
    worker = env['res.users'].sudo().with_context(no_reset_password=True).create({
        'name': 'SAB GUI synthetic procurement fixture',
        'login': 'sab_gui_ci_output_procurement@example.invalid',
        'email': 'sab_gui_ci_output_procurement@example.invalid',
        'group_ids': [Command.link(env.ref('base.group_user').id)],
    })
    env['sab.employee.profile'].create({
        'name': worker.name, 'login': worker.login, 'email': worker.email, 'user_id': worker.id,
        'mobile_access': False, 'purchasing_access': True,
        'purchase_approval_access': True, 'warehouse_access': True,
    }).action_apply_permissions()
    billing = env['res.users'].create({
        'name': 'SAB GUI synthetic billing clerk', 'login': 'sab_gui_ci_output_billing',
        'password': os.environ['SAB_GUI_TEST_PASSWORD'], 'lang': 'en_US',
        'group_ids': [Command.set([env.ref(x).id for x in (
            'base.group_user', 'project.group_project_manager', 'sales_team.group_sale_manager',
            'stock.group_stock_user', 'account.group_account_invoice')])],
    })
    assert not billing.has_group('base.group_system')
    assert not dispatch.has_group('account.group_account_invoice')
    from odoo.exceptions import AccessError
    try:
        env['product.product'].with_user(dispatch).check_access('create')
    except AccessError:
        pass
    else:
        raise AssertionError('The stored-output operator must not have general product-create rights')
    category = env['product.category'].create({
        'name': 'SAB GUI synthetic valued output', 'property_cost_method': 'average',
        'property_valuation': 'periodic'})
    partner = env['res.partner'].create({'name': 'SAB GUI synthetic output customer'})
    prepare_fixture(env, partner)
    supplier = env['sab.supplier'].create({'name': 'SAB GUI synthetic output vendor'})
    project = env['project.project'].create({'name': 'SAB GUI synthetic stored delivery',
        'partner_id': partner.id, 'user_id': engineer.id})
    order = env['sale.order'].create({'partner_id': partner.id, 'sab_project_id': project.id,
        'sab_calculation_source': 'schematic', 'user_id': engineer.id})
    product = env['sab.product'].create({'name': 'SAB GUI synthetic valued material',
        'manufacturer_article_number': 'SAB-GUI-OUTPUT-MAT', 'product_type': 'material',
        'price_mode': 'fixed', 'fixed_purchase_price': 15.0})
    product.odoo_product_id.product_tmpl_id.categ_id = category
    supplier_product = env['sab.supplier.product'].create({'supplier_id': supplier.id,
        'product_id': product.id, 'supplier_article_number': 'SAB-GUI-OUTPUT-SUP',
        'purchase_price': 15.0, 'unit': 'pcs', 'packaging_quantity': 1.0,
        'minimum_order_quantity': 1.0, 'preferred': True})
    calc = env['sab.calculation.item'].create({'name': 'SAB GUI stored UV calculation',
        'quotation_text': 'SAB GUI stored UV', 'product_line_ids': [Command.create({
            'product_id': product.id, 'quantity': 6, 'unit': 'pcs'})]})
    Line = env['sab.offer.calculation.line']
    header = Line.create({'order_id': order.id, 'line_type': 'cabinet',
        'description': 'UV-STORED-GUI', 'quantity': 1, 'sequence': 10})
    Line.create({'order_id': order.id, 'calculation_item_id': calc.id, 'quantity': 1, 'sequence': 20})
    Line.create({'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': 30})
    order.action_sab_release_offer()
    assert order.amount_untaxed > 0
    line = {'sequence': 10, 'product_id': product.id, 'odoo_product_id': product.odoo_product_id.id,
            'quantity': 6.0, 'unit': 'pcs', 'supplier_product_id': supplier_product.id,
            'unit_purchase_price': 15.0}
    Bom = env['sab.project.bom']
    cabinet = Bom.create({'name': 'SAB GUI stored cabinet BOM', 'order_id': order.id,
        'project_id': project.id, 'bom_scope': 'cabinet', 'cabinet_line_id': header.id,
        'line_ids': [Command.create(line)]})
    total = Bom.create({'name': 'SAB GUI stored total BOM', 'order_id': order.id,
        'project_id': project.id, 'bom_scope': 'total', 'line_ids': [Command.create(line)]})
    total.action_release()
    order.write({'state': 'sale'})
    handover = env['sab.procurement.package.wizard'].create({'order_id': order.id,
        'cabinet_bom_ids': [Command.set(cabinet.ids)]})
    package = Bom.browse(handover.action_create_procurement_package()['res_id'])
    package.action_release_for_purchase()
    requirement = package.purchase_requirement_ids
    requirement._sab_prepare_order_quantities(force=True)
    purchase = env['purchase.order'].browse(requirement.action_create_standard_purchase_orders()['domain'][0][2])
    purchase.button_confirm()
    if purchase.state == 'to approve':
        purchase.button_approve()
    # Synthetic vendor dispatch evidence only; never send an email.
    purchase._sab_dispatch_write({'sab_order_dispatch_state': 'sent',
        'sab_order_sent_at': fields.Datetime.now()})
    receipt = purchase.picking_ids.filtered(lambda p: p.picking_type_id.code == 'incoming' and p.state != 'cancel')
    receipt.write({'sab_supplier_delivery_note_number': 'SAB-GUI-OUTPUT-LS',
                   'sab_supplier_delivery_note_date': fields.Date.today()})
    receipt.move_ids.quantity = purchase.order_line.product_qty
    receipt.button_validate()
    requirement.invalidate_recordset()
    assert receipt.state == 'done' and requirement.project_reserved_quantity == 6.0
    package.write({'picking_user_id': env.user.id})
    commission = env['stock.picking'].search([('id', 'in', package.action_complete_picking()['domain'][0][2])])
    assert commission.state == 'done' and requirement.commissioned_quantity == 6.0
    if cabinet.state != 'released':
        cabinet.action_release()
    production = env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
    env['sab.time.entry'].create({'project_id': project.id, 'production_step_id': production.step_ids[0].id,
        'name': 'SAB GUI synthetic confirmed labor', 'hours': 2.0, 'hourly_cost': 80.0, 'state': 'confirmed'})
    production.step_ids.sorted('sequence')[0].action_done()
    production.step_ids.filtered(lambda step: step.state != 'done').action_skip()
    production.action_sab_finish_and_open_output()
    production.action_sab_release_for_dispatch()
    source, direct = production._sab_finished_output_material_source()
    assert source == commission.move_ids.location_dest_id and direct > 160.0
    assert abs(direct - (commission.move_ids.value + 160.0)) < 0.01
    assert not production._sab_finished_output_move() and not order.invoice_ids
    company = order.company_id
    Account = env['account.account'].sudo().with_company(company)
    income = Account.search([('company_ids', 'in', company.ids), ('account_type', '=', 'income')], limit=1)
    if not income:
        income = Account.create({'name': 'SAB GUI synthetic income', 'code': 'SBPG8401',
            'account_type': 'income', 'company_ids': [Command.set(company.ids)]})
    receivable = Account.search([('company_ids', 'in', company.ids), ('account_type', '=', 'asset_receivable')], limit=1)
    if not receivable:
        receivable = Account.create({'name': 'SAB GUI synthetic receivable', 'code': 'SBPG1411',
            'account_type': 'asset_receivable', 'reconcile': True, 'company_ids': [Command.set(company.ids)]})
    Journal = env['account.journal'].sudo().with_company(company)
    if not Journal.search([('company_id', '=', company.id), ('type', '=', 'sale')], limit=1):
        Journal.create({'name': 'SAB GUI synthetic invoices', 'code': 'SBPG', 'type': 'sale',
            'company_id': company.id, 'default_account_id': income.id})
    order.partner_invoice_id.sudo().with_company(company).property_account_receivable_id = receivable
    contract = order.order_line.filtered(lambda row: not row.display_type)
    assert contract
    contract.product_id.product_tmpl_id.sudo().with_company(company).write({
        'property_account_income_id': income.id, 'invoice_policy': 'order'})
    return {'production': production.id, 'order': order.id, 'category': category.name,
            'direct': direct, 'net': order.amount_untaxed, 'billing_uid': billing.id,
            'commission_move': commission.move_ids.id, 'material_quantity': 6.0}


def seed_receipt_workflow(env):
    """Independent two-article receipt, only in the disposable GUI fixture."""
    require_disposable()
    assert env.cr.dbname == 'sab_ci'
    from odoo import fields
    from odoo.fields import Command
    vendor = env['res.partner'].create({'name': 'SAB GUI synthetic receipt vendor',
        'email': 'receipt-vendor@example.invalid', 'supplier_rank': 1})
    products = env['product.product'].create([
        {'name': name, 'type': 'consu', 'is_storable': True, 'purchase_ok': True,
         'sale_ok': False, 'purchase_method': 'receive'}
        for name in ('SAB GUI receipt article A', 'SAB GUI receipt article B')])
    order = env['purchase.order'].create({'partner_id': vendor.id, 'sab_is_suite_order': True,
        'order_line': [Command.create({'product_id': product.id, 'name': product.name,
            'product_qty': quantity, 'product_uom_id': product.uom_id.id,
            'price_unit': 20, 'date_planned': fields.Datetime.now()})
            for product, quantity in zip(products, (2, 3))]})
    order.button_confirm()
    if order.state == 'to approve':
        order.button_approve()
    # Only the test fixture simulates vendor dispatch. No SMTP or customer mail.
    order._sab_dispatch_write({'sab_order_dispatch_state': 'sent',
        'sab_order_sent_at': fields.Datetime.now()})
    picking = order.picking_ids.filtered(lambda p: p.picking_type_id.code == 'incoming' and p.state != 'cancel')
    assert order.state == 'purchase' and len(picking) == 1 and not order.invoice_ids
    lines = [order.order_line.filtered(lambda line: line.product_id == p).id for p in products]
    return {'order': order.id, 'name': order.name, 'picking': picking.name,
        'lines': lines, 'products': products.mapped('name'),
        'dashboard': env.ref('sab_project.action_sab_order_dashboard').id,
        'receipts': env.ref('sab_project.action_sab_standard_receipts').id}


def exercise_receipt_workflow(browser, base, expect, evidence, fixture):
    """Read-only buyer and separate warehouse: real partial and remaining receipt."""
    require_disposable()
    data = fixture['receipt_workflow']
    buyer = browser.new_context(base_url=local_url(base), viewport={'width': 1600, 'height': 1000})
    warehouse = browser.new_context(base_url=local_url(base), viewport={'width': 1600, 'height': 1000})
    buyer_page, page = buyer.new_page(), warehouse.new_page()
    buyer_page.set_default_timeout(30000)
    page.set_default_timeout(30000)
    try:
        for ctx, login, uid in ((buyer, BUYER_LOGIN, fixture['buyer_uid']),
                                (warehouse, DISPATCH_LOGIN, fixture['dispatch_uid'])):
            session = rpc(ctx.request, '/web/session/authenticate', {
                'db': 'sab_ci', 'login': login, 'password': os.environ['SAB_GUI_TEST_PASSWORD']})
            assert session['uid'] == uid

        def quantities(received, opened, status):
            rows = read(buyer.request, 'purchase.order.line', data['lines'],
                ['product_qty', 'qty_received', 'sab_receipt_open_qty', 'sab_receipt_line_status'])
            assert [rows[i]['product_qty'] for i in data['lines']] == [2, 3]
            assert [rows[i]['qty_received'] for i in data['lines']] == received
            assert [rows[i]['sab_receipt_open_qty'] for i in data['lines']] == opened
            order = read(buyer.request, 'purchase.order', [data['order']],
                ['state', 'invoice_ids', 'sab_dashboard_status_code'])[data['order']]
            assert order['state'] == 'purchase' and not order['invoice_ids']
            assert order['sab_dashboard_status_code'] == status

        def dashboard_row():
            return buyer_page.locator('tr.o_data_row').filter(
                has=buyer_page.get_by_text(data['name'], exact=True))

        def refresh_dashboard():
            refresh = buyer_page.get_by_role('button', name='Alles aktualisieren', exact=True)
            expect(refresh).to_be_enabled()
            refresh.click()
            expect(refresh).to_be_enabled()
            expect(buyer_page.get_by_role('button', name='Offene Vorgänge', exact=True)).to_have_attribute('aria-pressed', 'true')
            expect(buyer_page.locator('#sab_worklist_query')).to_have_value('SYN-GUI-KEEP')

        def open_overview():
            row = dashboard_row()
            expect(row).to_have_count(1)
            row.locator('button[name="action_sab_receipt_overview"]:visible').click()
            for product in data['products']:
                expect(buyer_page.locator('tr.o_data_row').filter(has_text=product)).to_have_count(1)
            expect(buyer_page.locator('button[name="action_sab_receipt_entry"]:visible')).to_have_count(0)

        def open_receipt(name):
            page.goto(f'/odoo/action-{data["receipts"]}')
            row = page.locator('tr.o_data_row').filter(has=page.get_by_text(name, exact=True))
            expect(row).to_have_count(1)
            row.locator('td[name="name"]').click()
            dialog = page.locator('.modal:visible').last
            expect(dialog.locator('button[name="action_book_full"]:visible')).to_have_count(1)
            return dialog

        def book(dialog, method):
            message = {
                'action_book_partial': 'Tatsächlich gelieferte Mengen jetzt buchen? Nicht gelieferte Mengen bleiben offen.',
                'action_book_full': 'Alle offenen Mengen laut Lieferschein tatsächlich geliefert? Jetzt buchen.',
            }[method]
            dialog.locator(f'button[name="{method}"]:visible').click()
            # Wait for the specific confirmation, not the disabled underlying wizard.
            confirm = page.locator('.modal:visible').filter(has_text=message)
            expect(confirm).to_have_count(1)
            expect(confirm.locator('button.btn-primary:visible')).to_be_enabled()
            confirm.locator('button.btn-primary:visible').click()
            expect(page.locator('.modal:visible')).to_have_count(0)

        quantities([0, 0], [2, 3], 'ordered')
        buyer_page.goto(f'/odoo/action-{data["dashboard"]}')
        open_overview()
        buyer_page.screenshot(path=str(evidence / 'receipt-buyer-overview.png'), full_page=True)
        buyer_page.goto(f'/odoo/action-{data["dashboard"]}')
        expect(dashboard_row()).to_have_count(1)
        buyer_page.locator('#sab_worklist_query').fill('SYN-GUI-KEEP')
        buyer_page.locator('.o_sab_procurement_worklist form').get_by_role('button', name='Suchen', exact=True).click()
        expect(buyer_page.locator('.o_sab_procurement_worklist')).to_contain_text('Keine Treffer im offenen Arbeitsvorrat')
        dialog = open_receipt(data['picking'])
        expect(dialog.locator('tr.o_data_row')).to_have_count(2)
        dialog.locator('.o_field_widget[name="delivery_note"] input').fill('SYN-GUI-RECEIPT-1')
        row = dialog.locator('tr.o_data_row').filter(has_text=data['products'][1])
        cell = row.locator('td[name="delivery_qty"]')
        cell.click()
        cell.locator('input').fill('1')
        cell.locator('input').press('Tab')
        expect(dialog.locator('button[name="action_book_partial"]:visible')).to_have_count(1)
        expect(dialog.locator('button[name="action_book_full"]:visible')).to_have_count(0)
        page.screenshot(path=str(evidence / 'receipt-partial-before-booking.png'), full_page=True)
        book(dialog, 'action_book_partial')
        quantities([2, 1], [0, 2], 'partial')
        refresh_dashboard()
        expect(dashboard_row().locator('td[name="sab_dashboard_full_lines"]')).to_have_text('1')
        expect(dashboard_row().locator('td[name="sab_dashboard_open_lines"]')).to_have_text('1')
        buyer_page.screenshot(path=str(evidence / 'receipt-buyer-refreshed-partial.png'), full_page=True)
        remaining = rpc(warehouse.request, '/web/dataset/call_kw/stock.picking/search_read', {
            'model': 'stock.picking', 'method': 'search_read',
            'args': [[['origin', '=', data['name']], ['picking_type_code', '=', 'incoming'],
                      ['state', 'not in', ['done', 'cancel']]]], 'kwargs': {'fields': ['name']}})
        assert len(remaining) == 1 and remaining[0]['name'] != data['picking']
        dialog = open_receipt(remaining[0]['name'])
        expect(dialog.locator('tr.o_data_row')).to_have_count(1)
        expect(dialog).not_to_contain_text(data['products'][0])
        expect(dialog.locator('tr.o_data_row').filter(has_text=data['products'][1])).to_have_count(1)
        dialog.locator('.o_field_widget[name="delivery_note"] input').fill('SYN-GUI-RECEIPT-2')
        page.screenshot(path=str(evidence / 'receipt-rest-before-booking.png'), full_page=True)
        book(dialog, 'action_book_full')
        quantities([2, 3], [0, 0], 'completed')
        refresh_dashboard()
        expect(dashboard_row()).to_have_count(0)
        buyer_page.get_by_role('button', name='Vollständig geliefert', exact=True).click()
        expect(buyer_page.locator('#sab_worklist_query')).to_have_value('SYN-GUI-KEEP')
        print('LIVE_ORDER_DASHBOARD_REFRESH_PASS: separate warehouse bookings update native order list without clearing the upper search')
        open_overview()
        buyer_page.screenshot(path=str(evidence / 'receipt-buyer-completed-overview.png'), full_page=True)
        print('LIVE_RECEIPT_WORKFLOW_PASS: buyer overview, separate warehouse partial and rest, closed row excluded, no invoice')
    except Exception:
        page.screenshot(path=str(evidence / 'receipt-warehouse-failure.png'), full_page=True)
        buyer_page.screenshot(path=str(evidence / 'receipt-buyer-failure.png'), full_page=True)
        raise
    finally:
        buyer.close()
        warehouse.close()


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
    dispatch = env['res.users'].create({
        'name': 'SAB GUI synthetic dispatch manager', 'login': DISPATCH_LOGIN,
        'password': os.environ['SAB_GUI_TEST_PASSWORD'], 'lang': 'en_US',
        'group_ids': [Command.set([env.ref(x).id for x in (
            'base.group_user', 'project.group_project_manager', 'sales_team.group_sale_manager',
            'stock.group_stock_manager', 'sab_project.group_sab_warehouse')])],
    })
    assert not dispatch.has_group('base.group_system')
    buyer = env['res.users'].create({
        'name': 'SAB GUI synthetic buyer', 'login': BUYER_LOGIN,
        'password': os.environ['SAB_GUI_TEST_PASSWORD'], 'lang': 'en_US',
        'group_ids': [Command.set([env.ref(x).id for x in (
            'base.group_user', 'sab_project.group_sab_purchasing')])],
    })
    assert not buyer.has_group('base.group_system')
    assert not buyer.has_group('sales_team.group_sale_manager')
    assert not buyer.has_group('project.group_project_manager')
    assert not buyer.has_group('sab_project.group_sab_employee')
    assert not buyer.has_group('sab_project.group_sab_purchase_approver')
    approver = env['res.users'].create({
        'name': 'SAB GUI synthetic approver', 'login': APPROVER_LOGIN,
        'password': os.environ['SAB_GUI_TEST_PASSWORD'], 'lang': 'en_US',
        'group_ids': [Command.set([env.ref(x).id for x in (
            'base.group_user', 'sab_project.group_sab_purchase_approver')])],
    })
    assert not approver.has_group('base.group_system')
    assert not approver.has_group('project.group_project_manager')
    assert not approver.has_group('sab_project.group_sab_purchasing')
    # Keep material A unassigned for the supplier picker. Only D has a catalog
    # entry so purchasing can search for it in the unlocked material matrix.
    vendor_contact = env['res.partner'].create({'name': SUPPLIER_NAME})
    supplier = env['sab.supplier'].create({'name': SUPPLIER_NAME, 'partner_id': vendor_contact.id})
    extra = env['sab.product'].create({'name': EXTRA_NAME, 'price_mode': 'fixed', 'fixed_purchase_price': 17})
    env['sab.supplier.product'].create({'supplier_id': supplier.id, 'product_id': extra.id,
                                        'supplier_article_number': EXTRA_CODE, 'purchase_price': 17})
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
    source = cabinets[0].line_ids.odoo_product_id
    assert source
    replacement = env['product.product'].create({
        'name': REPLACEMENT_NAME, 'type': 'consu', 'uom_id': source.uom_id.id,
        'standard_price': 14, 'purchase_ok': True,
    })
    replacement_key = material_key(dict(cabinets[0].line_ids._sab_material_row(),
                                        odoo_product_id=replacement.id, product_id=False))
    addition = env['product.product'].create({
        'name': ADDITION_NAME, 'type': 'consu', 'uom_id': source.uom_id.id,
        'standard_price': 13, 'purchase_ok': True,
    })
    addition_key = material_key(dict(cabinets[0].line_ids._sab_material_row(),
                                     odoo_product_id=addition.id, product_id=False))
    order.with_user(engineer).action_open_sab_material_matrix()
    # Synthetic internal notes only. Never send a customer message.
    for record, marker in ((order, HISTORY_ORDER_NOTE), (project, HISTORY_PROJECT_NOTE)):
        record.with_context(mail_notify_force_send=False).message_post(
            body=marker, message_type='comment', subtype_xmlid='mail.mt_note', partner_ids=[])
    draft_project = env['project.project'].create({'name': 'SAB GUI draft', 'partner_id': partner.id,
                                                  'user_id': engineer.id})
    draft_item = env['sab.calculation.item'].create({
        'name': 'Synthetischer Kalkulationsartikel mit besonders langer Bezeichnung für den Einbau in einen Schaltschrank mit zusätzlicher Befestigung',
        'quotation_text': 'Individueller Angebotstext für die Druckausgabe', 'legacy_time_minutes': 10,
    })
    draft = env['sale.order'].create({'partner_id': partner.id, 'sab_project_id': draft_project.id,
                                     'sab_calculation_source': 'schematic', 'user_id': engineer.id})
    line.create({'order_id': draft.id, 'line_type': 'cabinet', 'description': 'UV Test',
                 'lv_position': '01.02.03', 'sequence': 10})
    line.create({'order_id': draft.id, 'calculation_item_id': draft_item.id, 'quantity': 1, 'sequence': 20})
    line.create({'order_id': draft.id, 'line_type': 'cabinet_end', 'sequence': 30})
    stored_delivery = seed_stored_delivery(env, engineer, dispatch)
    receipt_workflow = seed_receipt_workflow(env)
    env.cr.commit()  # only the isolated fixture, never a business database
    print(MARKER + json.dumps({'uid': engineer.id, 'buyer_uid': buyer.id, 'order': order.id, 'project': project.id, 'rows': rows,
        'approver_uid': approver.id, 'dispatch_uid': dispatch.id, 'quote_draft': draft.id, 'stored_delivery': stored_delivery,
        'receipt_workflow': receipt_workflow,
        'technical_queue': env.ref('sab_project.action_sab_technical_queue').id,
        'wallboard': env.ref('sab_project.action_sab_production_wallboard').id,
        'replacement': replacement.id, 'replacement_key': replacement_key,
        'addition': addition.id, 'addition_key': addition_key}), flush=True)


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


def approve_handover(browser, base, fixture, buyer_request, package_id, expect, evidence):
    """The technical package is private until a separate approver releases it."""
    def visible_to_buyer():
        return rpc(buyer_request, '/web/dataset/call_kw/sab.project.bom/search_read', {
            'model': 'sab.project.bom', 'method': 'search_read',
            'args': [[['id', '=', package_id]], ['id']], 'kwargs': {}})

    assert visible_to_buyer() == []
    context = browser.new_context(base_url=base, viewport={'width': 1440, 'height': 1000})
    page = context.new_page()
    try:
        approver = rpc(context.request, '/web/session/authenticate', {
            'db': 'sab_ci', 'login': APPROVER_LOGIN, 'password': os.environ['SAB_GUI_TEST_PASSWORD']})
        assert approver['uid'] == fixture['approver_uid']
        # Approvers work in Technik > Stücklistenübersicht. Select the exact
        # material request even if other packages are waiting for approval.
        pending = read(context.request, 'sab.project.bom', [package_id], [
            'procurement_reference', 'sab_handed_over', 'purchase_release_state'])[package_id]
        reference = pending['procurement_reference']
        assert reference and not pending['sab_handed_over']
        assert pending['purchase_release_state'] == 'not_released'
        page.goto(f'/odoo/action-{fixture["technical_queue"]}')
        reference_cell = page.locator('td[name="procurement_reference"]').filter(
            has_text=re.compile(r'^\s*' + re.escape(reference) + r'\s*$'))
        package_row = page.locator('tr.o_data_row:not(.o_sab_bom_child)').filter(has=reference_cell)
        expect(package_row).to_have_count(1, timeout=30000)
        expect(page.locator('.o_searchview_facet').filter(has_text='Kompakt')).to_be_visible()
        # Scope the check to the freshly created package. Other packages may
        # exist in the queue, but only UV3 was selected for this handover.
        toggle = package_row.locator('button.o_sab_bom_toggle')
        child = package_row.locator("xpath=following-sibling::tr[1][contains(@class, 'o_sab_bom_child')]")
        expect(toggle).to_have_attribute('aria-expanded', 'false')
        expect(child).to_have_count(0)
        toggle.click()
        expect(toggle).to_have_attribute('aria-expanded', 'true')
        expect(child).to_be_visible()
        expect(child).to_contain_text('UV3')
        expect(child).not_to_contain_text('UV1')
        expect(child).not_to_contain_text('UV2')
        page.screenshot(path=str(evidence / 'matrix-gui-bom-overview.png'), full_page=True)
        toggle.click()
        expect(toggle).to_have_attribute('aria-expanded', 'false')
        expect(child).to_have_count(0)
        print('LIVE_MATRIX_GUI_BOM_OVERVIEW_PASS: Kompakt, UV3 expanded and collapsed')
        reference_cell.click()
        summary = page.locator('.o_field_widget[name="sab_technical_summary"]')
        expect(summary.locator('.sab_technical_summary')).to_be_visible()
        expect(summary).to_contain_text('UV3')
        expect(summary).not_to_contain_text('Angebots-EK')
        expect(summary).not_to_contain_text('Aktueller EK')
        page.set_viewport_size({'width': 1024, 'height': 768})
        assert summary.locator('.sab_material_matrix_scroll').evaluate("""scroll => {
            const sheet = scroll.closest('.o_form_sheet');
            const css = getComputedStyle(sheet);
            const available = sheet.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
            const [pos, article] = Array.from(scroll.querySelector('tbody tr').cells, cell => getComputedStyle(cell));
            return Math.abs(scroll.clientWidth - available) <= 2 && scroll.scrollWidth <= scroll.clientWidth + 1
                && pos.backgroundColor === article.backgroundColor && pos.color === article.color;
        }"""), 'The technical summary must fill the sheet and use matching sticky column colors'
        page.set_viewport_size({'width': 1440, 'height': 1000})
        page.locator('button[name="action_review_purchase_costs"]:visible').click()
        review = page.locator('.modal:visible').last
        for field, amount in [('calculated_ek', 60), ('current_ek', 90), ('delta', 30)]:
            expect(review.locator(f'.o_field_widget[name="{field}"]:visible')).to_contain_text(
                re.compile(rf'{amount}[.,]00'))
        page.screenshot(path=str(evidence / 'matrix-gui-purchase-review.png'), full_page=True)
        review.locator('button[name="action_confirm"]:visible').click()
        expect(review).to_have_count(0)
        released = read(context.request, 'sab.project.bom', [package_id], [
            'purchase_release_state', 'purchase_released_by_id', 'sab_handed_over',
            'purchase_requirement_ids', 'sab_material_handover_ek'])[package_id]
        assert released['purchase_release_state'] == 'released' and released['sab_handed_over']
        assert released['purchase_released_by_id'][0] == fixture['approver_uid']
        assert len(released['purchase_requirement_ids']) == 1
        assert released['sab_material_handover_ek'] == 90
        assert visible_to_buyer() == [{'id': package_id}]
        return released
    except Exception:
        page.screenshot(path=str(evidence / 'matrix-gui-purchase-review-failure.png'), full_page=True)
        raise
    finally:
        context.close()


def exercise_buyer_matrix(page, expect, evidence):
    """Review the extra quantity on UV3 without persisting an order or offer change."""
    entry = page.locator('button[name="action_sab_open_buyer_matrix"]:visible')
    entry.click()
    matrix = page.locator('.sab_buyer_matrix')
    grid = matrix.locator('.sab_tm_grid')
    expect(grid.locator('thead th:not(.sab_tm_cabinet)')).to_have_text([
        'Artikel', 'Gesamtmenge', 'Artikelnummer', 'Lieferant',
        'Kalk. EK/Einheit', 'EK/Einheit', 'EK gesamt'])
    expect(grid.locator('thead .sab_tm_cabinet')).to_have_count(1)
    lock = grid.locator('thead .sab_hold_to_unlock')
    expect(lock).to_contain_text('UV3')
    row = grid.locator('tbody tr').filter(has_text='SAB GUI material A')
    expect(row.locator('.sab_tm_locked')).to_have_text('9')
    costs = row.locator('.sab_bm_money')
    expected_prices = [re.compile(rf'^{amount}[.,]00\s*\S+') for amount in (10, 10, 90)]
    expect(costs).to_have_text(expected_prices)
    inputs = row.locator('.sab_tm_quantity input, .sab_bm_line input')
    expect(inputs).to_have_count(0)

    def add_catalog_article():
        matrix.locator('#sab_tm_search').fill(EXTRA_CODE)
        matrix.locator('.sab_tm_results button').filter(has_text=EXTRA_NAME).click()
        expect(added).to_have_count(1)
        expect(added).to_contain_text(EXTRA_CODE)
        added.locator('.sab_tm_quantity input').fill('2')
        expect(extra_usage).to_have_value('')
        expect(added.locator('.sab_bm_money').last).to_contain_text(re.compile(r'^34[.,]00'))

    def discard_edits():
        page.once('dialog', lambda dialog: dialog.accept() if dialog.type == 'confirm'
                  and 'verwerfen' in dialog.message.lower() else dialog.dismiss())
        matrix.get_by_role('button', name='Verwerfen', exact=True).click()
        expect(added).to_have_count(0)
        expect(inputs).to_have_count(0)
        expect(costs).to_have_text(expected_prices)
        expect(lock).to_be_visible()

    # Adding a supplier article must work without releasing the original lines.
    added = grid.locator('tbody tr').filter(has_text=EXTRA_NAME)
    extra_usage = added.locator('select[aria-label="Verwendung des Zusatzmaterials"]')
    matrix.locator('select[aria-label="Artikel ergänzen"]').select_option(label='UV3')
    expect(matrix.locator('.sab_tm_toolbar')).to_contain_text(re.compile(r'Artikel ergänzen\s*·\s*UV3'))
    expect(inputs).to_have_count(0)
    add_catalog_article()
    extra_usage.select_option('project_ntg')
    expect(extra_usage).to_have_value('project_ntg')
    expect(inputs).to_have_count(0)
    discard_edits()

    # A short tap must leave the cabinet locked. Hold the actual pointer down
    # until the component's 700 ms timer unlocks the selected cabinet.
    lock.click()
    expect(inputs).to_have_count(0)
    lock.hover()
    page.mouse.down()
    try:
        expect(inputs).to_have_count(2)
    finally:
        page.mouse.up()
    expect(row.locator('.sab_tm_quantity input')).to_have_value('9')
    price = row.locator('input[aria-label^="EK je Einheit"]')
    expect(price).to_have_value('10')
    expect(price).to_be_editable()
    page.screenshot(path=str(evidence / 'matrix-gui-buyer-unlocked.png'), full_page=True)
    price.fill('11')
    expect(costs.last).to_contain_text(re.compile(r'^99[.,]00'))
    add_catalog_article()
    extra_usage.select_option('project_internal')
    row.locator('.sab_tm_quantity input').fill('10')
    matrix.get_by_role('button', name='Änderungen und Kosten prüfen', exact=True).click()
    reviewed = matrix.locator('tbody tr').filter(has_text=EXTRA_NAME)
    expect(reviewed).to_contain_text('Interne Mehrkosten')
    expect(reviewed).to_contain_text(re.compile(r'34[.,]00'))
    decision = matrix.locator('.sab_tm_decision')
    expect(decision).to_contain_text('Mehrmenge · 1 Stk.')
    expect(decision).to_contain_text('ohne NTG-Aufschlag')
    usage = decision.locator('select')
    expect(usage.locator('option')).to_have_count(3)
    expect(usage.locator('option[value="project_ntg"]')).to_have_count(0)
    matrix.locator('#sab_bm_reason').fill('SYN Lieferantenpreis und Menge prüfen')
    matrix.locator('input[type="checkbox"]').check()
    approve = matrix.get_by_role('button', name='Kosten freigeben', exact=True)
    expect(approve).to_be_disabled()
    usage.select_option('project_quantity')
    expect(approve).to_be_enabled()
    usage.select_option('project_internal')
    expect(approve).to_be_enabled()
    matrix.get_by_role('button', name='Zurück', exact=True).click()
    expect(row.locator('.sab_tm_quantity input')).to_have_value('10')
    expect(extra_usage).to_have_value('project_internal')
    discard_edits()
    matrix.get_by_role('button', name='Details', exact=True).click()
    expect(entry).to_be_visible()
    expect(page.locator('.o_field_widget[name="sab_material_summary"]')).to_be_visible()


def exercise_supplier_picker(page, expect, evidence, *, discard=True):
    """Verify the actual nested selector, not only its underlying assignment."""
    picker = page.locator('.o_select_create_dialog_content:visible')
    expect(picker).to_have_count(1)
    expect(picker.locator('.modal-title')).to_contain_text('SAB GUI material A')
    # The supplier list also shows partner_id, often with the identical label.
    # Select the actual supplier name cell, never an arbitrary first text match.
    vendor = picker.locator('tr.o_data_row td[name="name"]').filter(
        has_text=re.compile(r'^\s*' + re.escape(SUPPLIER_NAME) + r'\s*$'))
    expect(vendor).to_have_count(1)
    expect(vendor).to_be_visible()
    page.screenshot(path=str(evidence / 'matrix-gui-buyer-supplier-picker.png'), full_page=True)
    picker.locator('button.o_form_button_cancel:visible').click()
    expect(picker).to_have_count(0)

    assignment = page.locator('.modal:visible:not(.o_inactive_modal)').filter(
        has=page.locator('.o_field_widget[name="line_ids"]'))
    expect(assignment).to_have_count(1)
    rows = assignment.locator('.o_field_widget[name="line_ids"] tbody tr.o_data_row')
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text('SAB GUI material A')
    supplier_cell = rows.locator('td[name="supplier_id"]')
    expect(supplier_cell).not_to_contain_text(SUPPLIER_NAME)
    # The explicit next-supplier action must reopen the selector, without
    # saving an unfinished assignment or silently changing the material.
    assignment.locator('button[name="action_start_assignment"]:visible').click()
    expect(picker).to_have_count(1)
    expect(vendor).to_have_count(1)
    expect(vendor).to_be_visible()
    vendor.click()
    expect(picker).to_have_count(0)
    expect(supplier_cell).to_contain_text(SUPPLIER_NAME)
    page.screenshot(path=str(evidence / 'matrix-gui-buyer-supplier.png'), full_page=True)
    if discard:
        assignment.locator('button[special="cancel"]:visible').click()
        expect(assignment).to_have_count(0)
        expect(picker).to_have_count(0)
    return assignment


def apply_supplier_from_matrix(page, expect, evidence):
    assignment = exercise_supplier_picker(page, expect, evidence, discard=False)
    row = assignment.locator('.o_field_widget[name="line_ids"] tbody tr.o_data_row')
    code = row.locator('td[name="supplier_article_number"]')
    code.click()
    code.locator('input').fill('SAB-GUI-SUP-A')
    code.locator('input').press('Tab')
    price = row.locator('td[name="purchase_price"]')
    price.click()
    price.locator('input').fill('8')
    price.locator('input').press('Tab')
    assignment.locator('button[name="action_apply_and_review_material"]:visible').click()
    review = page.locator('.modal:visible:not(.o_inactive_modal)').filter(
        has=page.locator('.o_field_widget[name="technical_ek"]'))
    # The real assignment RPC alone took 4.970 s in CI job 163874240350;
    # the review view must then load. Wait for the exact dialog, not a sleep.
    expect(review).to_have_count(1, timeout=20000)
    expect(review.locator('.o_field_widget[name="base_ek"]:visible')).to_contain_text(re.compile(r'60[.,]00'))
    expect(review.locator('.o_field_widget[name="technical_ek"]:visible')).to_contain_text(re.compile(r'90[.,]00'))
    expect(review.locator('.o_field_widget[name="offer_delta_ek"]:visible')).to_contain_text(re.compile(r'20[.,]00'))
    expect(review.locator('.o_field_widget[name="technical_delta_ek"]:visible')).to_contain_text(re.compile(r'10[.,]00'))
    review.locator('.o_field_widget[name="confirm_allocation"] input[type="checkbox"]').check()
    page.screenshot(path=str(evidence / 'matrix-gui-buyer-supplier-review.png'), full_page=True)
    review.locator('button[name="action_apply"]:visible').click()
    expect(review).to_have_count(0)


def exercise_technical_replacement(page, context, expect, evidence, fixture, package):
    """Replace only UV1 after the independent UV3 engineering/buyer path."""
    rows = fixture['rows']
    page.reload()
    matrix_button = page.locator('button[name="action_open_sab_material_matrix"]:visible')
    order_button = page.locator('button[name="action_sab_matrix_open_order"]:visible')
    expect(matrix_button.or_(order_button)).to_have_count(1)
    if matrix_button.is_visible():
        matrix_button.click()
    matrix = page.locator('.sab_material_matrix_table:visible')
    expect(matrix).to_have_count(1)
    old_key = rows[0]['href'].split('/')[-1]
    direct = matrix.locator(f'a[href="#sab-matrix/technical-replace/{rows[0]["bom"]}/{old_key}"]')
    expect(direct).to_have_text('Tauschen')
    expect(matrix.locator(f'a[href^="#sab-matrix/technical-replace/{rows[2]["bom"]}/"]')).to_have_count(0)
    material_ids = [r['line'] for r in rows] + package['line_ids']
    bom_ids = [r['bom'] for r in rows]
    fields = ['odoo_product_id', 'product_id', 'quantity', 'supplier_product_id', 'unit_purchase_price']
    cost_fields = ['state', 'sab_material_calculated_ek', 'sab_material_current_ek',
                   'sab_material_release_ek', 'sab_material_revision', 'sab_material_baseline']
    before = read(context.request, 'sab.project.bom.line', material_ids, fields)
    before_boms = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
    direct.click()
    dialog = page.locator('.modal:visible:not(.o_inactive_modal)').filter(
        has=page.locator('.o_field_widget[name="selected_cost_before"]'))
    expect(dialog).to_have_count(1)
    selected = dialog.locator('.o_field_widget[name="line_ids"] tbody tr.o_data_row')
    expect(selected).to_have_count(1)
    expect(selected).to_contain_text('UV1')
    chooser = dialog.locator('.o_field_widget[name="product_id"] input')
    chooser.fill(REPLACEMENT_NAME)
    page.get_by_role('option', name=REPLACEMENT_NAME, exact=True).click()
    price = dialog.locator('.o_field_widget[name="unit_purchase_price"] input')
    expect(price).to_be_editable()
    price.fill('14')
    price.press('Tab')
    dialog.locator('.o_field_widget[name="reason"] input').fill('Synthetic UV1 replacement')
    for field, value in (('selected_cost_before', 60), ('selected_cost_after', 84), ('selected_cost_delta', 24)):
        expect(dialog.locator(f'.o_field_widget[name="{field}"]:visible')).to_contain_text(
            re.compile(rf'{value}[.,]00'))
    preview = dialog.locator('.o_field_widget[name="selected_cabinet_cost_preview"]')
    expect(preview).to_contain_text('UV1')
    expect(preview).not_to_contain_text('UV2')
    expect(preview).not_to_contain_text('UV3')
    page.screenshot(path=str(evidence / 'matrix-gui-technical-replacement-preview.png'), full_page=True)
    dialog.locator('button[name="action_apply"]:visible').click()
    expect(dialog).to_have_count(0)
    expect(direct).to_have_count(0)
    new_link = matrix.locator(f'a[href="#sab-matrix/technical/{rows[0]["bom"]}/{fixture["replacement_key"]}"]')
    expect(new_link).to_have_text(re.compile(r'^\s*6(?:[.,]0+)?\s*$'))
    new_row = new_link.locator('xpath=ancestor::tr')
    old_row = matrix.locator(f'a[href="{rows[1]["href"]}"]').locator('xpath=ancestor::tr')
    expect(new_row.locator('td').nth(8).locator('span.text-danger')).to_contain_text('+84.00')
    expect(old_row.locator('td').nth(8).locator('span.text-success')).to_contain_text('-40.00')
    after = read(context.request, 'sab.project.bom.line', material_ids, fields)
    uv1 = after[rows[0]['line']]
    assert uv1['odoo_product_id'][0] == fixture['replacement']
    assert uv1['quantity'] == 6 and uv1['unit_purchase_price'] == 14
    assert not uv1['product_id'] and not uv1['supplier_product_id']
    assert all(after[mid] == before[mid] for mid in material_ids if mid != rows[0]['line'])
    after_boms = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
    assert [after_boms[r['bom']]['sab_material_current_ek'] for r in rows] == [84, 60, 80]
    assert sum(after_boms[r['bom']]['sab_material_current_ek'] for r in rows) == 224
    for i, row in enumerate(rows):
        b = after_boms[row['bom']]
        previous = before_boms[row['bom']]
        assert b['sab_material_baseline'] == previous['sab_material_baseline']
        assert b['sab_material_calculated_ek'] == previous['sab_material_calculated_ek'] == 60
        assert b['sab_material_revision'] == previous['sab_material_revision'] + (1 if i == 0 else 0)
        assert b['sab_material_release_ek'] == previous['sab_material_release_ek']
        assert b['state'] == previous['state']
    page.screenshot(path=str(evidence / 'matrix-gui-technical-replacement.png'), full_page=True)
    print('LIVE_MATRIX_GUI_REPLACEMENT_PASS: UV1 6 x 14 = 84, UV2=60 UV3=80, offer=180 current=224, UV3 technical=90')


def exercise_direct_all_scope(page, context, expect, evidence, fixture, package):
    """Check both explicit all-draft dialogs without altering the following scenarios."""
    rows = fixture['rows']
    matrix = page.locator('.sab_material_matrix_table:visible')
    key = rows[0]['href'].split('/')[-1]
    line_ids = [r['line'] for r in rows] + package['line_ids']
    fields = ['odoo_product_id', 'quantity', 'supplier_product_id', 'unit_purchase_price']
    before = read(context.request, 'sab.project.bom.line', line_ids, fields)
    for operation, label in (('replace', 'Tauschen'), ('remove', 'Entfernen')):
        link = matrix.locator(f'a[href="#sab-matrix/technical-{operation}-all/0/{key}"]')
        expect(link).to_have_text(label)
        link.click()
        dialog = page.locator('.modal:visible:not(.o_inactive_modal)').filter(
            has=page.locator('.o_field_widget[name="selected_cabinet_cost_preview"]:visible'))
        expect(dialog).to_have_count(1)
        selected = dialog.locator('.o_field_widget[name="line_ids"] tbody tr.o_data_row')
        expect(selected).to_have_count(2)
        expect(selected.filter(has_text='UV1')).to_have_count(1)
        expect(selected.filter(has_text='UV2')).to_have_count(1)
        expect(selected.filter(has_text='UV3')).to_have_count(0)
        expect(dialog.locator('.o_field_widget[name="selected_cost_before"]:visible')).to_contain_text(
            re.compile(r'(?<![0-9])120[.,]00'))
        page.screenshot(path=str(evidence / f'matrix-gui-all-{operation}.png'), full_page=True)
        dialog.locator('button[special="cancel"]:visible').click()
        expect(dialog).to_have_count(0)
    assert read(context.request, 'sab.project.bom.line', line_ids, fields) == before
    print('LIVE_MATRIX_GUI_ALL_SCOPE_PASS: UV1 and UV2 selected, UV3 excluded, both dialogs discarded unchanged')


def exercise_direct_quantity(page, context, expect, evidence, fixture, package):
    """Apply one and then all editable cabinet quantities in the real browser."""
    rows = fixture['rows']
    matrix = page.locator('.sab_material_matrix_table:visible')
    key = rows[0]['href'].split('/')[-1]
    line_ids = [r['line'] for r in rows] + package['line_ids']
    bom_ids = [r['bom'] for r in rows]
    fields = ['odoo_product_id', 'quantity', 'supplier_product_id', 'unit_purchase_price']
    cost_fields = ['state', 'sab_material_calculated_ek', 'sab_material_current_ek',
                   'sab_material_release_ek', 'sab_material_revision', 'sab_material_baseline']
    before = read(context.request, 'sab.project.bom.line', line_ids, fields)
    before_boms = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
    for kind, cabinet_id, quantity, selected_names, old_cost, new_cost, expected_quantities, costs in (
            ('technical-quantity', rows[0]['bom'], 7, ('UV1',), 60, 70, [7, 6, 10], [70, 60, 80]),
            ('technical-quantity-all', 0, 6, ('UV1', 'UV2'), 130, 120, [6, 6, 10], [60, 60, 80])):
        link = matrix.locator(f'a[href="#sab-matrix/{kind}/{cabinet_id}/{key}"]')
        expect(link).to_have_text('Menge je Zuordnung')
        link.click()
        dialog = page.locator('.modal:visible:not(.o_inactive_modal)').filter(
            has=page.locator('.o_field_widget[name="selected_cabinet_cost_preview"]:visible'))
        expect(dialog).to_have_count(1)
        selected = dialog.locator('.o_field_widget[name="line_ids"] tbody tr.o_data_row')
        expect(selected).to_have_count(len(selected_names))
        for name in ('UV1', 'UV2', 'UV3'):
            expect(selected.filter(has_text=name)).to_have_count(int(name in selected_names))
        quantity_field = dialog.locator('.o_field_widget[name="new_quantity"] input')
        quantity_field.fill(str(quantity))
        quantity_field.press('Tab')
        dialog.locator('.o_field_widget[name="reason"] input').fill('Synthetic direct quantity adjustment')
        dialog.locator('.o_field_widget[name="confirm_quantity"] input[type="checkbox"]').check()
        for field, value in (('selected_cost_before', old_cost), ('selected_cost_after', new_cost)):
            expect(dialog.locator(f'.o_field_widget[name="{field}"]:visible')).to_contain_text(
                re.compile(rf'(?<![0-9]){value}[.,]00'))
        page.screenshot(path=str(evidence / f'matrix-gui-{kind}-preview.png'), full_page=True)
        dialog.locator('button[name="action_apply"]:visible').click()
        expect(dialog).to_have_count(0)
        expect(matrix.locator(f'a[href="{rows[0]["href"]}"]')).to_have_text(str(quantity))
        actual = read(context.request, 'sab.project.bom.line', line_ids, fields)
        assert [actual[r['line']]['quantity'] for r in rows] == expected_quantities
        assert all(actual[mid] == before[mid] for mid in [rows[2]['line']] + package['line_ids'])
        for mid in line_ids:
            assert all(actual[mid][field] == before[mid][field] for field in fields if field != 'quantity')
        actual_boms = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
        assert [actual_boms[r['bom']]['sab_material_current_ek'] for r in rows] == costs
        for r in rows:
            for field in ('state', 'sab_material_calculated_ek', 'sab_material_release_ek', 'sab_material_baseline'):
                assert actual_boms[r['bom']][field] == before_boms[r['bom']][field]
        assert actual_boms[rows[2]['bom']] == before_boms[rows[2]['bom']]
    # The second real change restores the quantities for the existing replace/removal scenarios.
    assert read(context.request, 'sab.project.bom.line', line_ids, fields) == before
    print('LIVE_MATRIX_GUI_DIRECT_QUANTITY_PASS: UV1 6 to 7, then UV1/UV2 to 6; UV3 and baseline unchanged')


def exercise_direct_removal(page, context, expect, evidence, fixture, package):
    """Remove only UV2 after the previously verified UV1 replacement."""
    rows = fixture['rows']
    matrix = page.locator('.sab_material_matrix_table:visible')
    key = rows[1]['href'].split('/')[-1]
    direct = matrix.locator(f'a[href="#sab-matrix/technical-remove/{rows[1]["bom"]}/{key}"]')
    expect(direct).to_have_text('Entfernen')
    expect(matrix.locator(f'a[href^="#sab-matrix/technical-remove/{rows[2]["bom"]}/"]')).to_have_count(0)
    remaining = [rows[0]['line'], rows[2]['line']] + package['line_ids']
    bom_ids = [r['bom'] for r in rows]
    fields = ['odoo_product_id', 'product_id', 'quantity', 'supplier_product_id', 'unit_purchase_price']
    cost_fields = ['state', 'line_ids', 'sab_material_calculated_ek', 'sab_material_current_ek',
                   'sab_material_release_ek', 'sab_material_revision', 'sab_material_baseline']
    before = read(context.request, 'sab.project.bom.line', remaining, fields)
    before_boms = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
    direct.click()
    dialog = page.locator('.modal:visible:not(.o_inactive_modal)').filter(
        has=page.locator('.o_field_widget[name="confirm_removal"] input:visible'))
    expect(dialog).to_have_count(1)
    selected = dialog.locator('.o_field_widget[name="line_ids"] tbody tr.o_data_row')
    expect(selected).to_have_count(1)
    expect(selected).to_contain_text('UV2')
    for field, value in (('selected_cost_before', '60'), ('selected_cost_after', '0'), ('selected_cost_delta', '-60')):
        expect(dialog.locator(f'.o_field_widget[name="{field}"]:visible')).to_contain_text(
            re.compile(rf'(?<![0-9]){value}[.,]00'))
    preview = dialog.locator('.o_field_widget[name="selected_cabinet_cost_preview"]')
    expect(preview).to_contain_text('UV2')
    expect(preview).not_to_contain_text('UV1')
    expect(preview).not_to_contain_text('UV3')
    dialog.locator('.o_field_widget[name="reason"] input').fill('Synthetic UV2 removal')
    dialog.locator('.o_field_widget[name="confirm_removal"] input').check()
    page.screenshot(path=str(evidence / 'matrix-gui-technical-removal-preview.png'), full_page=True)
    dialog.locator('button[name="action_apply"]:visible').click()
    expect(dialog).to_have_count(0)
    expect(direct).to_have_count(0)
    zero_cell = matrix.locator(f'a[href="#sab-matrix/technical-add/{rows[1]["bom"]}/{key}"]')
    expect(zero_cell).to_have_text('0')
    assert read(context.request, 'sab.project.bom.line', remaining, fields) == before
    after = read(context.request, 'sab.project.bom', bom_ids, cost_fields)
    assert not after[rows[1]['bom']]['line_ids']
    assert [after[r['bom']]['sab_material_current_ek'] for r in rows] == [84, 0, 80]
    assert sum(after[r['bom']]['sab_material_current_ek'] for r in rows) == 164
    for i, row in enumerate(rows):
        b, previous = after[row['bom']], before_boms[row['bom']]
        assert b['sab_material_baseline'] == previous['sab_material_baseline']
        assert b['sab_material_calculated_ek'] == previous['sab_material_calculated_ek'] == 60
        assert b['sab_material_revision'] == previous['sab_material_revision'] + (1 if i == 1 else 0)
        assert b['sab_material_release_ek'] == previous['sab_material_release_ek']
        assert b['state'] == previous['state']
    page.screenshot(path=str(evidence / 'matrix-gui-technical-removal.png'), full_page=True)
    print('LIVE_MATRIX_GUI_REMOVAL_PASS: UV2 removed, UV1=84 UV3=80, offer=180 current=164, UV3 technical=90')


def exercise_technical_matrix(page, context, expect, evidence, fixture):
    """Use the final disposable fixture. UV3 is already handed over and must stay locked."""
    page.locator('button[name="action_sab_open_technical_matrix"]:visible').click()
    grid = page.locator('.sab_tm_grid')
    expect(grid.locator('thead th')).to_have_count(7)
    expect(grid.locator('thead th').first).to_have_text('Artikel')
    expect(grid).not_to_contain_text('Angebots-EK')
    row = grid.locator('tbody tr').filter(has_text=ADDITION_NAME)
    expect(row.locator('.sab_tm_sum')).to_have_text('4')
    expect(row.locator('.sab_tm_quantity input')).to_have_count(2)
    # B replaces A in UV1. C was added in both UV1 and UV2. Each allocation
    # needs its own decision, even when the article is shown on a single row.
    replacement = grid.locator('tbody tr').filter(has_text=REPLACEMENT_NAME)
    replacement.locator('select.sab_tm_usage').select_option('project_internal')
    cells = row.locator('td.sab_tm_quantity')
    uv1_usage = cells.nth(0).locator('select.sab_tm_usage')
    uv2_usage = cells.nth(1).locator('select.sab_tm_usage')
    uv1_usage.select_option('project_internal')
    uv2_qty = cells.nth(1).locator('input')
    uv2_qty.fill('0')
    expect(uv2_usage).to_have_count(0)
    uv2_qty.fill('3')
    expect(uv2_usage).to_have_value('')
    expect(uv2_usage.locator('option[value="project_quantity"]')).to_have_count(0)
    uv2_usage.select_option('project_internal')
    uv2_usage.select_option('project_ntg')
    expect(uv1_usage).to_have_value('project_internal')
    expect(uv2_usage).to_have_value('project_ntg')
    expect(cells.nth(2).locator('select.sab_tm_usage')).to_have_count(0)
    expect(row.locator('.sab_tm_sum')).to_have_text('5')
    page.locator('#sab_tm_search').fill(ADDITION_NAME)
    page.locator('.sab_tm_results button').filter(has_text=ADDITION_NAME).click()
    expect(row).to_have_count(1)
    # The next search must never be redirected by a deferred duplicate-row focus.
    # This is the exact previously failing rapid selection sequence, without a sleep.
    search = page.locator('#sab_tm_search')
    search.fill(EXTRA_NAME)
    expect(search).to_have_value(EXTRA_NAME)
    expect(cells.nth(0).locator('input')).to_have_value('2')
    expect(uv2_qty).to_have_value('3')
    # Exercise a genuinely empty cell as well as additions from prior steps.
    page.locator('.sab_tm_results button').filter(has_text=EXTRA_NAME).click()
    extra = grid.locator('tbody tr').filter(has_text=EXTRA_NAME)
    extra_usage = extra.locator('select.sab_tm_usage')
    expect(extra_usage).to_have_count(0)
    extra.locator('td.sab_tm_quantity').first.locator('input').fill('2')
    expect(extra_usage).to_have_count(1)
    extra_usage.select_option('project_ntg')
    page.screenshot(path=str(evidence / 'technical-matrix-draft.png'), full_page=True)
    page.locator('.sab_tm_toolbar .btn-primary').click()
    reviews = page.locator('.sab_tm_review')
    expect(reviews).to_have_count(2)
    extra_review = reviews.filter(has_text='UV1').locator('tbody tr').filter(has_text=EXTRA_NAME)
    expect(extra_review.locator('.sab_tm_decision select')).to_have_value('project_ntg')
    uv2 = reviews.filter(has_text='UV2')
    expect(uv2).to_contain_text(ADDITION_NAME)
    expect(uv2).to_contain_text(re.compile(r'39[.,]00'))
    release = page.locator('.sab_tm_toolbar .btn-primary')
    expect(release).to_be_disabled()
    uv2.locator('input[type="checkbox"]').check()
    comparison = page.locator('.sab_tm_comparison')
    expect(comparison).to_contain_text(re.compile(r'Minderkosten von 21[.,]00'))
    usage = uv2.locator('.sab_tm_decision select')
    expect(usage).to_have_value('project_ntg')
    expect(release).to_be_enabled()
    usage.select_option('')
    expect(release).to_be_disabled()
    usage.select_option('project_internal')
    expect(release).to_be_enabled()
    page.screenshot(path=str(evidence / 'technical-matrix-review.png'), full_page=True)
    release.click()
    expect(row.locator('.sab_tm_quantity input')).to_have_count(1)
    page.reload()
    expect(grid.locator('thead th')).to_have_count(7)
    expect(row.locator('.sab_tm_sum')).to_have_text('5')
    expect(row.locator('.sab_tm_quantity input')).to_have_count(1)
    expect(uv1_usage).to_have_value('project_internal')
    expect(extra_usage).to_have_value('project_ntg')
    ids = [r['bom'] for r in fixture['rows']]
    data = read(context.request, 'sab.project.bom', ids,
                ['state', 'sab_material_release_ek', 'sab_material_calculated_ek'])
    assert [data[i]['state'] for i in ids] == ['draft', 'released', 'released']
    assert [data[i]['sab_material_release_ek'] for i in ids[1:]] == [39, 90]
    assert all(data[i]['sab_material_calculated_ek'] == 60 for i in ids)
    print('LIVE_TECHNICAL_MATRIX_PASS: per-cabinet usage saved, UV2 decision revised before release, UV3 locked')


def exercise_wallboard(page, expect, action_id):
    """The disposable order has three cabinets before technical release."""
    page.goto(f'/odoo/action-{action_id}')
    board = page.locator('.o_sab_production_wallboard')
    rows = board.locator('tbody tr').filter(has_text='SAB GUI matrix project')
    expect(rows).to_have_count(3, timeout=30000)
    rows.first.locator('input[aria-label^="Projekt "]').click()
    expect(rows.locator('input[aria-label^="Verteiler "]:checked')).to_have_count(3)
    board.get_by_role('button', name='Auswahl aufheben').click()
    for hide, label in ((True, 'Ausblenden'), (False, 'Einblenden')):
        if not hide:
            board.get_by_role('button', name='Ausgeblendet', exact=True).click()
            expect(rows).to_have_count(1)
        rows.locator('input[aria-label="Verteiler UV2"]').click()
        board.get_by_role('button', name=label + ' (1)', exact=True).click()
        page.locator('.modal:visible').get_by_role('button', name=label, exact=True).click()
        expect(rows).to_have_count(2 if hide else 0)
    board.get_by_role('button', name='Angezeigt', exact=True).click()
    expect(rows).to_have_count(3)
    print('LIVE_WALLBOARD_PASS: project selection, UV2 hidden and restored')


def exercise_quote_layout(page, expect, draft_id):
    """Check actual column sizes and editability on the disposable quotation."""
    for width, key in ((1366, 'Enter'), (1024, 'Tab')):
        page.set_viewport_size({'width': width, 'height': 850})
        page.goto(f'/odoo/sale.order/{draft_id}')
        page.locator('a[name="sab_calculation"]').click()
        table = page.locator('.o_field_widget[name="sab_calculation_line_ids"] table.o_list_table')
        cabinet = table.locator('tr.o_sab_cabinet')
        item = table.locator('tr.o_data_row').nth(1)
        expect(cabinet).to_contain_text('UV Test')
        cabinet.locator('td[name="lv_position"]').click()
        expect(cabinet.locator('td[name="lv_position"] input')).to_have_value('01.02.03')
        expect(cabinet.locator('td[name="description"] textarea.o_input:visible')).to_be_editable()
        item.locator('td[name="quantity"]').click()
        article = item.locator('td[name="calculation_item_id"]')
        article_input = article.locator('input').first
        expect(article_input).to_be_editable()
        caption = article.locator('.o_sab_article_label')
        expect(caption).to_be_visible()
        expect(caption).to_contain_text('zusätzlicher Befestigung')
        expect(item.locator('td[name="is_ntg"] input[type="checkbox"]')).to_be_enabled()
        expect(table.locator('th[data-name="description"]:visible')).to_have_count(0)
        expect(item.locator('td[name="description"]:visible')).to_have_count(0)
        label = table.locator('th[data-name="is_ntg"] .text-truncate')
        expect(label).to_have_text('NTG')
        page.evaluate('document.fonts.ready')
        assert label.evaluate('el => el.scrollWidth <= el.clientWidth && el.clientWidth > 0')
        ntg_px = table.locator('th[data-name="is_ntg"]').evaluate('el => el.offsetWidth')
        article_px = article.evaluate('el => el.offsetWidth')
        print(f'LIVE_QUOTE_LAYOUT {width}px: NTG {ntg_px}px, article {article_px}px', flush=True)
        assert 0 < ntg_px <= 54 and article_px >= 358
        assert caption.evaluate('el => el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1')
        quantity = item.locator('td[name="quantity"] input.o_input:visible')
        # Also exercise Odoo's open autocomplete once. Re-select the fixture
        # article so this check leaves the quotation unchanged for the next one.
        for reselect in ((False, True) if width == 1366 else (False,)):
            article_input.focus()
            expect(caption).to_be_hidden()
            expect(article_input).to_be_focused()
            if reselect:
                article_input.fill('Synthetischer Kalkulationsartikel mit besonders langer')
                option = page.locator('.o-autocomplete--dropdown-menu:visible [role="option"][aria-selected="true"]')
                expect(option).to_contain_text('zusätzlicher Befestigung')
            article_input.press(key)
            expect(quantity).to_be_focused()
            value = quantity.input_value()
            assert value, 'Expected a non-empty quantity to overwrite'
            expect(quantity).to_have_js_property('selectionStart', 0)
            expect(quantity).to_have_js_property('selectionEnd', len(value))
            expect(caption).to_be_visible()
            print(f'LIVE_QUOTE_KEYBOARD_PASS {width}px: {key}, reselect={reselect}, quantity selected')

    # Exercise the actual OWL bindings and re-open the row before saving the quotation.
    table.get_by_role('button', name='Freie Position', exact=True).click()
    dialog = page.locator('.modal:visible').filter(has=page.locator('.o_sab_free_position'))
    expect(dialog.locator('input[value="standard"]')).to_be_checked()
    values = {'description': 'SYN Sonderleistung', 'quantity': '2', 'sab_free_ek': '80',
              'sab_free_minutes': '5,25', 'sab_free_space': '1,5'}
    for field, value in values.items():
        dialog.locator(f'[name="{field}"]').fill(value)
    trade = dialog.locator('input[name="sab_free_mode"][value="H2"]')
    trade.check()
    expect(dialog.locator('input[value="standard"]')).not_to_be_checked()
    expect(dialog).to_contain_text('Nur Netto-EK × H2')
    dialog.get_by_role('button', name='Übernehmen', exact=True).click()
    expect(dialog).to_have_count(0)
    editor = table.locator('.o_sab_free_editor_button')
    expect(editor).to_contain_text('SYN Sonderleistung')
    expect(editor).to_contain_text('Frei · H2')
    editor.click()
    expect(trade).to_be_checked()
    for field, value in values.items():
        expect(dialog.locator(f'[name="{field}"]')).to_have_value(value)
    dialog.get_by_role('button', name='Abbrechen', exact=True).click()
    expect(dialog).to_have_count(0)
    expect(editor).to_have_count(1)
    print('LIVE_FREE_POSITION_PASS: H2 selection, description, quantity, EK, minutes and space restored')


def exercise_production_from_evaluation(page, context, expect, evidence, fixture):
    """Follow the actual order -> evaluation -> released UV -> production UI."""
    def open_evaluation():
        page.goto(f'/odoo/sale.order/{fixture["order"]}')
        page.locator('a[name="sab_calculation"]').click()
        page.locator('button[name="action_sab_cabinet_evaluation"]:visible').click()
        dialog = page.locator('.modal:visible').last
        html = dialog.locator('.o_field_widget[name="sab_cabinet_evaluation_html"]')
        for name in ('UV1', 'UV2', 'UV3'):
            expect(html).to_contain_text(name)
        return dialog

    page.set_viewport_size({'width': 1440, 'height': 1000})
    dialog = open_evaluation()
    page.screenshot(path=str(evidence / 'cabinet-evaluation.png'), full_page=True)
    dialog.locator('button[name="action_sab_cabinet_evaluation_boms"]').click()
    rows = page.locator('.o_list_view tr.o_data_row')
    expect(rows).to_have_count(3)
    uv3 = rows.filter(has_text='UV3')
    expect(uv3).to_have_count(1)
    uv3.locator('td[name="name"]').click()
    page.locator('button[name="action_create_production_order"]:visible').click()
    # Work-step rows also expose action_start; require the actual production header.
    start = page.get_by_role('button', name='Fertigung starten', exact=True)
    expect(start).to_have_count(1)
    expect(start).to_be_visible()
    material_status = page.locator('.o_field_widget[name="sab_material_availability_label"]:visible')
    expect(material_status).to_have_text('0 %')
    start.click()
    expect(start).to_be_hidden()
    expect(material_status).to_have_text('0 %')
    page.screenshot(path=str(evidence / 'cabinet-production-started.png'), full_page=True)
    dialog = open_evaluation()
    dialog.locator('button[name="action_sab_cabinet_evaluation_productions"]').click()
    production = page.locator('.o_list_view tr.o_data_row').filter(has_text='UV3')
    expect(production).to_have_count(1)
    expect(production.locator('td[name="sab_material_availability_label"]')).to_have_text('0 %')
    production_id = rpc(context.request, '/web/dataset/call_kw/sab.production.order/search_read', {
        'model': 'sab.production.order', 'method': 'search_read',
        'args': [[['bom_id', '=', fixture['rows'][2]['bom']]]],
        'kwargs': {'fields': ['state', 'sab_material_availability_known', 'sab_material_availability_percent']}})
    assert len(production_id) == 1 and production_id[0]['state'] == 'in_progress'
    assert production_id[0]['sab_material_availability_known']
    assert production_id[0]['sab_material_availability_percent'] == 0
    page.screenshot(path=str(evidence / 'cabinet-production-from-evaluation.png'), full_page=True)
    print('LIVE_CABINET_PRODUCTION_FROM_EVALUATION_PASS: UV3 created and started via released BOM, no stock booked, 0% material')
    # Complete the same synthetic production through the real work-step and
    # header buttons. No receipt, delivery or time booking is implied by this.
    page.goto(f'/odoo/sab.production.order/{production_id[0]["id"]}')
    finish = page.get_by_role('button', name='Fertigungsauftrag abschließen', exact=True)
    expect(finish).to_be_visible()
    steps = page.locator('.o_field_widget[name="step_ids"] button[name="action_done"]:visible')
    expect(steps.first).to_be_visible()
    count = steps.count()
    for remaining in range(count, 0, -1):
        expect(steps).to_have_count(remaining)
        steps.first.click()
        expect(steps).to_have_count(remaining - 1)
    finish.click()
    expect(finish).to_be_hidden()
    release = page.get_by_role('button', name='Zur Auslieferung freigeben', exact=True)
    expect(release).to_be_visible()
    expect(page.locator('.o_field_widget[name="sab_material_availability_label"]:visible')).to_have_text('0 %')
    finished = read(context.request, 'sab.production.order', [production_id[0]['id']],
                    ['state', 'finished_at', 'sab_dispatch_state', 'sab_dispatch_approved_at'])[production_id[0]['id']]
    assert finished['state'] == 'done' and finished['finished_at']
    assert finished['sab_dispatch_state'] == 'ready' and not finished['sab_dispatch_approved_at']
    page.screenshot(path=str(evidence / 'cabinet-production-finished.png'), full_page=True)
    release.click()
    confirmation = page.locator('.modal:visible').last
    expect(confirmation).to_contain_text('tatsächliche Auslieferung separat bestätigen')
    confirmation.locator('button.btn-primary:visible').click()
    expect(release).to_be_hidden()
    released = read(context.request, 'sab.production.order', [production_id[0]['id']],
                    ['state', 'sab_dispatch_state', 'sab_dispatch_approved_at', 'sab_dispatch_approved_quantity'])[production_id[0]['id']]
    assert released['state'] == 'done' and released['sab_dispatch_state'] == 'released'
    assert released['sab_dispatch_approved_at'] and released['sab_dispatch_approved_quantity'] == 1
    page.screenshot(path=str(evidence / 'cabinet-production-released.png'), full_page=True)
    print('LIVE_CABINET_PRODUCTION_FINISH_RELEASE_PASS: actual steps, completion and explicit physical release')
    return production_id[0]['id']


def exercise_direct_delivery_after_release(browser, base, expect, evidence, fixture, production_id):
    """Use a separate, non-administrative logistics role on the disposable fixture."""
    require_disposable()
    context = browser.new_context(base_url=local_url(base), viewport={'width': 1440, 'height': 1000})
    page = context.new_page()
    page.set_default_timeout(30000)
    try:
        session = rpc(context.request, '/web/session/authenticate', {
            'db': 'sab_ci', 'login': DISPATCH_LOGIN, 'password': os.environ['SAB_GUI_TEST_PASSWORD']})
        assert session['uid'] == fixture['dispatch_uid']
        request = context.request
        def deliveries():
            return rpc(request, '/web/dataset/call_kw/stock.picking/search_read', {
                'model': 'stock.picking', 'method': 'search_read',
                'args': [[['sab_dispatch_order_id', '=', fixture['order']]]],
                'kwargs': {'fields': ['state', 'sab_direct_dispatch', 'sab_dispatch_booked_at', 'move_ids']}})
        def output_moves():
            return rpc(request, '/web/dataset/call_kw/stock.move/search_read', {
                'model': 'stock.move', 'method': 'search_read',
                'args': [[['sab_finished_production_id', '=', production_id]]],
                'kwargs': {'fields': ['id']}})
        assert not deliveries() and not output_moves()
        page.goto(f'/odoo/sab.production.order/{production_id}')
        store = page.locator('button[name="action_sab_open_finished_output"]:visible')
        expect(store).to_have_count(1)
        store.click()
        dialog = page.locator('.modal:visible').last
        expect(dialog.locator('.o_field_widget[name="cost_status"]:visible')).not_to_be_empty()
        expect(dialog.locator('button[name="action_book"]:visible')).to_have_count(0)
        expect(dialog.locator('button[name="action_sab_open_cost_material"]:visible')).to_have_count(1)
        expect(dialog.locator('button[name="action_sab_open_cost_times"]:visible')).to_have_count(1)
        page.screenshot(path=str(evidence / 'cabinet-output-cost-hold.png'), full_page=True)
        dialog.get_by_role('button', name='Abbrechen', exact=True).click()
        expect(dialog).to_have_count(0)
        assert not deliveries() and not output_moves()
        # A single released cabinet opens an actual direct note, but does not
        # confirm physical delivery and does not create an invoice.
        page.locator('button[name="action_sab_dispatch_document"]:visible').click()
        confirm = page.locator('button[name="action_sab_confirm_direct_delivery"]:visible')
        expect(confirm).to_have_count(1)
        notes = deliveries()
        assert len(notes) == 1 and notes[0]['state'] == 'draft'
        assert notes[0]['sab_direct_dispatch'] and not notes[0]['sab_dispatch_booked_at']
        assert not output_moves()
        assert not read(request, 'sale.order', [fixture['order']], ['invoice_ids'])[fixture['order']]['invoice_ids']
        page.screenshot(path=str(evidence / 'cabinet-direct-note-draft.png'), full_page=True)
        confirm.click()
        confirmation = page.locator('.modal:visible').last
        expect(confirmation).to_contain_text('Wurden alle aufgeführten Verteiler in diesen Mengen tatsächlich übergeben?')
        assert deliveries() == notes and not output_moves()
        confirmation.locator('button.btn-secondary:visible').click()
        expect(confirmation).to_have_count(0)
        expect(confirm).to_have_count(1)
        assert deliveries() == notes and not output_moves()
        confirm.click()
        confirmation = page.locator('.modal:visible').last
        expect(confirmation).to_contain_text('Wurden alle aufgeführten Verteiler in diesen Mengen tatsächlich übergeben?')
        assert deliveries() == notes and not output_moves()
        confirmation.locator('button.btn-primary:visible').click()
        expect(confirmation).to_have_count(0)
        expect(confirm).to_have_count(0)
        after = deliveries()
        assert len(after) == 1 and after[0]['id'] == notes[0]['id']
        assert after[0]['state'] == 'done' and after[0]['sab_dispatch_booked_at']
        moves = read(request, 'stock.move', after[0]['move_ids'],
                     ['state', 'sab_dispatch_production_id', 'product_uom_qty', 'quantity', 'product_id'])
        assert len(moves) == 1
        move = next(iter(moves.values()))
        assert move['state'] == 'done' and move['sab_dispatch_production_id'][0] == production_id
        assert move['quantity'] == move['product_uom_qty'] == 1
        product_id = move['product_id'][0]
        product = read(request, 'product.product', [product_id], ['is_storable'])[product_id]
        assert not product['is_storable'] and not output_moves()
        assert not read(request, 'sale.order', [fixture['order']], ['invoice_ids'])[fixture['order']]['invoice_ids']
        page.screenshot(path=str(evidence / 'cabinet-direct-note-confirmed.png'), full_page=True)
        page.goto(f'/odoo/sab.production.order/{production_id}')
        expect(page.locator('.o_field_widget[name="sab_booking_output"]:visible')).to_contain_text('Geliefert')
        expect(page.locator('button[name="action_sab_open_finished_output"]:visible')).to_have_count(0)
        print('LIVE_CABINET_DIRECT_DELIVERY_PASS: cost hold, draft, explicit dispatch, no stock output or invoice')
    except Exception:
        page.screenshot(path=str(evidence / 'cabinet-direct-delivery-failure.png'), full_page=True)
        raise
    finally:
        context.close()


def exercise_customer_confirmation(page, request, expect, evidence, data):
    """Render and download the actual frozen AB in the isolated live server."""
    require_disposable()
    from base64 import b64decode
    from datetime import date

    model = 'sab.customer.confirmation'
    action = rpc(request, '/web/dataset/call_kw/sale.order/action_sab_customer_confirmation', {
        'model': 'sale.order', 'method': 'action_sab_customer_confirmation',
        'args': [[data['order']]], 'kwargs': {}})
    doc_id = action['res_id']
    draft = read(request, model, [doc_id], ['source', 'state'])[doc_id]
    assert draft['state'] == 'draft'
    source = draft['source']
    assert abs(source['net'] - data['net']) < 0.01
    assert rpc(request, f'/web/dataset/call_kw/{model}/write', {
        'model': model, 'method': 'write', 'args': [[doc_id], {
            'customer_reference': source['source_ref'] or 'SYN-GUI-AB',
            'customer_order_date': date.today().isoformat(),
            'customer_order_net': source['net'], 'customer_order_net_checked': True,
            'comparison': 'match', 'comparison_note': 'Synthetic CI contract checked'}], 'kwargs': {}})
    page.goto(f'/odoo/{model}/{doc_id}')
    approve = page.locator('button[name="action_approve"]:visible')
    download = page.locator('button[name="action_download_pdf"]:visible')
    expect(approve).to_have_count(1)
    expect(download).to_have_count(0)
    approve.click()
    expect(download).to_have_count(1, timeout=60000)
    expect(approve).to_have_count(0)
    names = ['state', 'pdf', 'pdf_filename', 'approved_by', 'dispatch_mail_id', 'sent_at']
    frozen = read(request, model, [doc_id], names)[doc_id]
    raw = b64decode(frozen['pdf'], validate=True)
    assert frozen['state'] == 'approved' and frozen['approved_by'][0] == data['billing_uid']
    assert raw.startswith(b'%PDF-') and b'%%EOF' in raw[-1024:] and len(raw) > 1024
    assert not frozen['dispatch_mail_id'] and not frozen['sent_at']
    action = rpc(request, f'/web/dataset/call_kw/{model}/action_download_pdf', {
        'model': model, 'method': 'action_download_pdf', 'args': [[doc_id]], 'kwargs': {}})
    assert action['target'] == 'download' and action['url'].startswith('/web/content/')
    response = request.get(action['url'])
    assert response.ok and response.body() == raw
    assert 'attachment' in response.headers.get('content-disposition', '').lower()
    assert read(request, model, [doc_id], names)[doc_id] == frozen
    page.screenshot(path=str(evidence / 'customer-confirmation-pdf.png'), full_page=True)
    print('LIVE_CUSTOMER_CONFIRMATION_PDF_PASS: actual render, exact archive download, no mail')


def exercise_stored_delivery_and_invoice(browser, base, expect, evidence, fixture):
    """Real role-separated browser proof, not an RPC simulation of booking."""
    require_disposable()
    data = fixture['stored_delivery']
    production_url = f'/odoo/sab.production.order/{data["production"]}'
    context = browser.new_context(base_url=local_url(base), viewport={'width': 1440, 'height': 1000})
    page = context.new_page()
    page.set_default_timeout(30000)
    def search(request, model, domain, fields):
        return rpc(request, f'/web/dataset/call_kw/{model}/search_read', {
            'model': model, 'method': 'search_read', 'args': [domain], 'kwargs': {'fields': fields}})
    def outputs(request):
        return search(request, 'stock.move', [['sab_finished_production_id', '=', data['production']]],
                      ['state', 'quantity', 'value', 'product_id', 'sab_finished_booked_by_id', 'create_uid'])
    def deliveries(request):
        return search(request, 'stock.picking', [['sab_dispatch_order_id', '=', data['order']]],
                      ['state', 'sab_direct_dispatch', 'sab_dispatch_booked_at', 'move_ids'])
    def invoices(request):
        return read(request, 'sale.order', [data['order']], ['invoice_ids'])[data['order']]['invoice_ids']
    try:
        session = rpc(context.request, '/web/session/authenticate', {
            'db': 'sab_ci', 'login': DISPATCH_LOGIN, 'password': os.environ['SAB_GUI_TEST_PASSWORD']})
        assert session['uid'] == fixture['dispatch_uid']
        request = context.request
        assert not outputs(request) and not deliveries(request) and not invoices(request)
        page.goto(production_url)
        store = page.locator('button[name="action_sab_open_finished_output"]:visible')
        expect(store).to_have_count(1)
        store.click()
        dialog = page.locator('.modal:visible').last
        expect(dialog.locator('.o_field_widget[name="cost_status"]')).to_contain_text('vollständig geprüft')
        expect(dialog.locator('.o_field_widget[name="direct_value"]:visible')).to_have_count(1)
        category = dialog.locator('.o_field_widget[name="category_id"] input')
        category.fill(data['category'])
        dialog.locator('.o-autocomplete--dropdown-item').filter(has_text=data['category']).click()
        dialog.locator('.o_field_widget[name="reason"] textarea').fill('Synthetic CI: no additional proven costs')
        dialog.locator('.o_field_widget[name="costs_confirmed"] input[type="checkbox"]').check()
        dialog.locator('.o_field_widget[name="confirmed"] input[type="checkbox"]').check()
        button = dialog.locator('button[name="action_book"]:visible')
        expect(button).to_have_count(1)
        page.screenshot(path=str(evidence / 'stored-output-cost-confirmation.png'), full_page=True)
        button.click()
        expect(dialog).to_have_count(0)
        expect(page.locator('.o_list_view tr.o_data_row')).to_have_count(1)
        receipt = outputs(request)
        assert len(receipt) == 1 and receipt[0]['state'] == 'done' and receipt[0]['quantity'] == 1.0
        assert abs(receipt[0]['value'] - data['direct']) < 0.01
        assert receipt[0]['sab_finished_booked_by_id'][0] == fixture['dispatch_uid']
        assert receipt[0]['create_uid'][0] == fixture['dispatch_uid']
        assert not deliveries(request) and not invoices(request)
        page.goto(production_url)
        expect(store).to_have_count(0)
        page.locator('button[name="action_sab_dispatch_document"]:visible').click()
        dialog = page.locator('.modal:visible').last
        expect(dialog.locator('.o_field_widget[name="picking_type_id"] input')).not_to_have_value('')
        row = dialog.locator('.o_field_widget[name="line_ids"] tr.o_data_row').filter(has_text='UV-STORED-GUI')
        expect(row).to_have_count(1)
        expect(row.locator('td[name="product_id"]')).not_to_be_empty()
        cell = row.locator('td[name="quantity"]')
        cell.click()
        cell.locator('input').fill('1')
        cell.locator('input').press('Tab')
        dialog.locator('button[name="action_create_and_reserve_delivery"]:visible').click()
        confirmation = page.locator('.modal:visible').last
        expect(confirmation).to_contain_text('jetzt nativ reservieren')
        confirmation.locator('button.btn-primary:visible').click()
        book = page.locator('button[name="action_sab_book_cabinets"]:visible')
        expect(book).to_have_count(1)
        prepared = deliveries(request)
        assert len(prepared) == 1 and prepared[0]['state'] == 'assigned'
        assert not prepared[0]['sab_direct_dispatch'] and not prepared[0]['sab_dispatch_booked_at']
        assert outputs(request) == receipt and not invoices(request)
        page.screenshot(path=str(evidence / 'stored-delivery-reserved.png'), full_page=True)
        book.click()
        confirmation = page.locator('.modal:visible').last
        expect(confirmation).to_contain_text('tatsächlich ausgeliefert')
        confirmation.locator('button.btn-primary:visible').click()
        expect(book).to_have_count(0)
        delivered = deliveries(request)
        assert len(delivered) == 1 and delivered[0]['id'] == prepared[0]['id']
        assert delivered[0]['state'] == 'done' and delivered[0]['sab_dispatch_booked_at']
        moves = read(request, 'stock.move', delivered[0]['move_ids'], ['state', 'quantity', 'value', 'product_id'])
        assert len(moves) == 1
        move = next(iter(moves.values()))
        assert move['state'] == 'done' and move['quantity'] == 1.0 and move['product_id'] == receipt[0]['product_id']
        assert abs(move['value'] - receipt[0]['value']) < 0.01
        assert outputs(request) == receipt and not invoices(request)
        commission = read(request, 'stock.move', [data['commission_move']], ['state', 'quantity'])[data['commission_move']]
        assert commission['state'] == 'done' and commission['quantity'] == data['material_quantity']
        expect(page.locator('button[name="action_sab_invoice_picking"]:visible')).to_have_count(0)
        expect(page.locator('button[name="action_sab_bill_delivery"]:visible')).to_have_count(0)
        expect(page.locator('button[name="action_sab_dispatch_proposal"]:visible')).to_have_count(0)
        page.screenshot(path=str(evidence / 'stored-delivery-booked.png'), full_page=True)
        print('LIVE_STORED_DELIVERY_PASS: material and labor value, one native receipt, reserve and deliver, no automatic invoice')
    except Exception:
        page.screenshot(path=str(evidence / 'stored-delivery-failure.png'), full_page=True)
        raise
    finally:
        context.close()
    context = browser.new_context(base_url=local_url(base), viewport={'width': 1440, 'height': 1000})
    page = context.new_page()
    page.set_default_timeout(30000)
    try:
        session = rpc(context.request, '/web/session/authenticate', {'db': 'sab_ci',
            'login': 'sab_gui_ci_output_billing', 'password': os.environ['SAB_GUI_TEST_PASSWORD']})
        assert session['uid'] == data['billing_uid']
        request = context.request
        exercise_customer_confirmation(page, request, expect, evidence, data)
        page.goto(production_url)
        page.locator('button[name="action_sab_dispatch_document"]:visible').click()
        create = page.locator('button[name="action_sab_bill_delivery"]:visible')
        expect(create).to_have_count(1)
        expect(page.locator('button[name="action_sab_dispatch_proposal"]:visible')).to_have_count(0)
        assert not invoices(request)
        create.click()
        proposal = page.locator('.modal:visible').filter(has=page.locator('.o_field_widget[name="delivery_names"]'))
        expect(proposal).to_have_count(1)
        assert not invoices(request)
        # No real customer email was sent by this disposable fixture.
        # The new proposal must explicitly require commercial confirmation.
        reason = 'Synthetic CI: no customer dispatch; contractual delivery amount verified'
        reason_field = proposal.locator('.o_field_widget[name="reason"] textarea:visible')
        expect(reason_field).to_have_count(1)
        prepare = proposal.locator('button[name="action_prepare"]:visible')
        # The current view keeps Prepare visible; the server must reject
        # submission without a reason and explicit confirmation.
        expect(prepare).to_have_count(1)
        prepare.click()
        rejection = page.locator('.modal:visible').filter(has_text='Bitte Abweichungen prüfen, begründen und bestätigen.')
        expect(rejection).to_have_count(1)
        assert not invoices(request)
        rejection.locator('button.btn-primary:visible').click()
        expect(rejection).to_have_count(0)
        expect(proposal).to_have_count(1)
        reason_field.fill(reason)
        proposal.locator('.o_field_widget[name="confirmed"] input[type="checkbox"]').check()
        expect(prepare).to_have_count(1)
        page.screenshot(path=str(evidence / 'stored-delivery-invoice-proposal.png'), full_page=True)
        prepare.click()
        expect(proposal).to_have_count(0)
        post = page.locator('button[name="action_post"]:visible')
        expect(post).to_have_count(1)
        ids = invoices(request)
        assert len(ids) == 1
        fields = ['state', 'amount_untaxed', 'sab_invoice_cabinet_picking_id', 'delivery_date',
                  'sab_dispatch_proposal_proof']
        draft = read(request, 'account.move', ids, fields)[ids[0]]
        assert draft['state'] == 'draft' and draft['sab_invoice_cabinet_picking_id'][0] == delivered[0]['id']
        assert draft['delivery_date'] and abs(draft['amount_untaxed'] - data['net']) < 0.01
        proof = draft['sab_dispatch_proposal_proof']
        assert proof['picking_id'] == delivered[0]['id'] and proof['uid'] == data['billing_uid']
        assert proof['reason'] == reason and proof['scope']
        assert abs(proof['net'] - data['net']) < 0.01 and not proof['final']
        page.screenshot(path=str(evidence / 'stored-delivery-invoice-draft.png'), full_page=True)
        post.click()
        expect(post).to_have_count(0)
        posted = read(request, 'account.move', ids, fields)[ids[0]]
        assert posted['state'] == 'posted' and posted['amount_untaxed'] == draft['amount_untaxed']
        assert posted['sab_dispatch_proposal_proof'] == proof
        page.screenshot(path=str(evidence / 'stored-delivery-invoice-posted.png'), full_page=True)
        page.goto(production_url)
        page.locator('button[name="action_sab_dispatch_document"]:visible').click()
        expect(create).to_have_count(0)
        expect(page.locator('button[name="action_sab_dispatch_proposal"]:visible')).to_have_count(0)
        page.locator('button[name="action_sab_open_existing_delivery_invoice"]:visible').click()
        expect(page.locator('.o_form_view:visible')).to_have_count(1)
        assert invoices(request) == ids
        print('LIVE_STORED_DELIVERY_INVOICE_PASS: explicit draft and post, same document reopened, no duplicate invoice')
        exercise_xrechnung(page, request, expect, evidence, ids[0])
        assert invoices(request) == ids
    except Exception:
        page.screenshot(path=str(evidence / 'stored-delivery-invoice-failure.png'), full_page=True)
        raise
    finally:
        context.close()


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
            exercise_wallboard(page, expect, fixture['wallboard'])
            from check_live_form_history import exercise_form_history
            page.goto(f'/odoo/project.project/{fixture["project"]}')
            exercise_form_history(page, expect, evidence, HISTORY_PROJECT_NOTE, 'project')
            page.locator('a[name="sab_project_cabinet_delivery_schedule"]').click()
            schedule = page.locator('.o_field_widget[name="sab_schedule_cabinet_ids"]:visible')
            expect(schedule.locator('tr.o_data_row')).to_have_count(3)
            for uv in ('UV1', 'UV2', 'UV3'):
                expect(schedule.locator('td[name="description"]').filter(has_text=uv)).to_have_count(1)
            expect(schedule.locator('.o_progressbar')).to_have_count(3)
            print('LIVE_CABINET_SCHEDULE_PASS: three cabinets on project before first release')
            page.goto(f'/odoo/sale.order/{fixture["order"]}')
            exercise_form_history(page, expect, evidence, HISTORY_ORDER_NOTE, 'sale-order')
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

            # Real handover from the released cabinet, not an administrative RPC write.
            def handover_link(row):
                return page.locator(f'a[href="#sab-matrix/handover/{row["bom"]}"]')
            for row in rows[:2]:
                expect(handover_link(row)).to_have_count(0)
            expect(handover_link(rows[2])).to_be_visible()
            handover_link(rows[2]).click()
            handover = page.locator('.modal:visible').last
            tags = handover.locator('.o_field_widget[name="cabinet_bom_ids"]')
            expect(tags).to_contain_text('UV3')
            expect(tags).not_to_contain_text('UV1')
            expect(tags).not_to_contain_text('UV2')
            page.screenshot(path=str(evidence / 'matrix-gui-handover.png'), full_page=True)
            handover.locator('button[name="action_create_procurement_package"]:visible').click()
            expect(handover).to_have_count(0)
            expect(page.locator('body.modal-open')).to_have_count(0)
            expect(page.locator('.sab_technical_summary:visible')).to_contain_text('UV3')
            after = read(context.request, 'sab.project.bom', [r['bom'] for r in rows],
                         ['state', 'sab_handover_package_id', 'sab_material_release_ek'])
            assert not after[rows[0]['bom']]['sab_handover_package_id']
            assert not after[rows[1]['bom']]['sab_handover_package_id']
            package_id = after[rows[2]['bom']]['sab_handover_package_id'][0]
            package = read(context.request, 'sab.project.bom', [package_id], [
                'source_cabinet_bom_ids', 'line_ids', 'state', 'purchase_release_state'])[package_id]
            assert package['source_cabinet_bom_ids'] == [rows[2]['bom']]
            assert package['state'] == 'released'
            assert package['purchase_release_state'] == 'not_released'
            assert len(package['line_ids']) == 1
            assert after[rows[2]['bom']]['sab_material_release_ek'] == 90
            # The normal order and the matrix share model and record ID.
            # Start a new browser page to avoid restoring an old SPA action
            # stack after the wizard navigated to the procurement package.
            page.close()
            page = context.new_page()
            page.set_default_timeout(30000)
            page.goto(f'/odoo/sale.order/{fixture["order"]}')
            open_matrix = page.locator('button[name="action_open_sab_material_matrix"]:visible')
            open_order = page.locator('button[name="action_sab_matrix_open_order"]:visible')
            expect(open_matrix.or_(open_order)).to_have_count(1)
            if open_order.is_visible():
                open_order.click()
            expect(open_matrix).to_be_visible()
            open_matrix.click()
            expect(page.locator('.sab_material_matrix_table:visible')).to_have_count(1)
            # Exercise the new explicit round trip; do not skip the durable
            # post-handover check if a different form was initially restored.
            expect(open_order).to_be_visible()
            open_order.click()
            expect(open_matrix).to_be_visible()
            open_matrix.click()
            expect(page.locator('.sab_material_matrix_table:visible')).to_have_count(1)
            for row in rows[:2]:
                expect(review_link(row)).to_be_visible()
            expect(review_link(rows[2])).to_have_count(0)
            expect(handover_link(rows[2])).to_have_count(0)
            print('LIVE_MATRIX_GUI_HANDOVER_PASS: UV3 only, quantity=9, immutable technical EK=90')

            # Separate non-administrative purchaser, without engineering or
            # purchase-approval role. Do not book stock or confirm an order.
            buyer_context = browser.new_context(base_url=base, viewport={'width': 1440, 'height': 1000})
            buyer_page = buyer_context.new_page()
            try:
                buyer = rpc(buyer_context.request, '/web/session/authenticate', {
                    'db': 'sab_ci', 'login': BUYER_LOGIN, 'password': os.environ['SAB_GUI_TEST_PASSWORD']})
                assert buyer['uid'] == fixture['buyer_uid']
                buyer_page.set_default_timeout(30000)
                package.update(approve_handover(
                    browser, base, fixture, buyer_context.request, package_id, expect, evidence))
                buyer_page.goto(f'/odoo/sab.project.bom/{package_id}')
                # The actual purchasing form must expose the same live widget,
                # not just compute hidden HTML in web_read.
                expect(buyer_page.locator('.o_field_widget[name="sab_material_summary"]')).to_be_visible(timeout=30000)
                expect(buyer_page.locator('.sab_material_matrix_table:visible')).to_have_count(1)
                key = rows[2]['href'].split('/')[-1]
                expect(buyer_page.locator('a[href^="#sab-matrix/review/"]')).to_have_count(0)
                expect(buyer_page.locator('a[href^="#sab-matrix/handover/"]')).to_have_count(0)
                supplier_link = buyer_page.locator(f'a[href="#sab-matrix/supplier/0/{key}"]')
                expect(supplier_link).to_be_visible()
                expect(supplier_link).to_contain_text('Lieferant zuordnen')
                expect(buyer_page.locator('.o_field_widget[name="production_order_count"]')).to_have_count(0)
                expect(buyer_page.locator('button[name="action_create_production_order"]')).to_have_count(0)
                # Read durable material state before opening the two nested dialogs.
                # Choosing a vendor is only a transient input, not a master-data apply.
                material_ids = [rows[2]['line']] + package['line_ids']
                material_fields = ['quantity', 'supplier_product_id', 'unit_purchase_price']
                before_supplier = read(context.request, 'sab.project.bom.line', material_ids, material_fields)
                exercise_buyer_matrix(buyer_page, expect, evidence)
                assert read(context.request, 'sab.project.bom.line', material_ids, material_fields) == before_supplier
                requirements = read(
                    buyer_context.request, 'sab.purchase.requirement', package['purchase_requirement_ids'],
                    ['quantity', 'unit_purchase_price', 'odoo_purchase_line_id'])
                assert len(requirements) == 1
                demand = requirements[package['purchase_requirement_ids'][0]]
                assert demand['quantity'] == 9 and demand['unit_purchase_price'] == 10
                assert not demand['odoo_purchase_line_id']
                print('LIVE_BUYER_MATRIX_PASS: UV3 unlocked by hold, supplier article added and reviewed, '
                      'discard restored unit EK=10, total=90')
                # The actual filter must hide/show rows without dirtying the
                # form or changing any durable material identity.
                filters = buyer_page.locator('.sab_matrix_filters:visible')
                expect(filters).to_have_count(1)
                search = filters.locator('input[type="search"]')
                modes = filters.locator('select')
                search.fill('SAB-GUI-NONEXISTENT-ARTICLE')
                expect(buyer_page.locator('.sab_material_matrix_table tbody tr:visible')).to_have_count(0)
                expect(filters.locator('[role="status"]')).to_contain_text('0 von 1')
                expect(supplier_link).not_to_be_visible()
                filters.locator('button').click()
                expect(supplier_link).to_be_visible()
                search.fill('SAB GUI material A')
                expect(supplier_link).to_be_visible()
                modes.select_option('supplier')
                expect(supplier_link).to_be_visible()
                expect(filters.locator('[role="status"]')).to_contain_text('1 von 1')
                assert read(context.request, 'sab.project.bom.line', material_ids, material_fields) == before_supplier
                filters.locator('button').click()
                print('LIVE_MATRIX_GUI_FILTER_PASS: visible row count, missing supplier, reset, material unchanged')
                supplier_link.click()
                exercise_supplier_picker(buyer_page, expect, evidence)
                assert read(context.request, 'sab.project.bom.line', material_ids, material_fields) == before_supplier
                print('LIVE_MATRIX_GUI_SUPPLIER_PICKER_PASS: immediate selection, cancel, reopen, choose and discard; material unchanged')
                # Scoped editing of the only released cabinet; both other
                # cabinets still have their original quantity and no release.
                cell = buyer_page.locator(f'a[href="#sab-matrix/purchase-cabinet/{rows[2]["bom"]}/{key}"]')
                expect(cell).to_have_text(re.compile(r'^\s*9(?:[.,]0+)?\s*$'))
                cell.click()
                edit = buyer_page.locator('.modal:visible').last
                edit_rows = edit.locator('.o_field_widget[name="line_ids"] tbody tr.o_data_row')
                expect(edit_rows).to_have_count(1)
                quantity_cell = edit_rows.locator('td[name="quantity"]')
                quantity_cell.click()
                input_qty = quantity_cell.locator('input')
                expect(input_qty).to_be_editable()
                input_qty.fill('10')
                input_qty.press('Tab')
                expect(edit.locator('.o_field_widget[name="base_ek"]:visible')).to_contain_text(re.compile(r'60[.,]00'))
                expect(edit.locator('.o_field_widget[name="technical_ek"]:visible')).to_contain_text(re.compile(r'90[.,]00'))
                expect(edit.locator('.o_field_widget[name="offer_delta_ek"]:visible')).to_contain_text(re.compile(r'40[.,]00'))
                expect(edit.locator('.o_field_widget[name="technical_delta_ek"]:visible')).to_contain_text(re.compile(r'10[.,]00'))
                edit.locator('.o_field_widget[name="reason"] textarea').fill('Synthetic purchasing quantity correction')
                edit.locator('.o_field_widget[name="confirm_allocation"] input[type="checkbox"]').check()
                buyer_page.screenshot(path=str(evidence / 'matrix-gui-buyer-edit.png'), full_page=True)
                edit.locator('button[name="action_apply"]:visible').click()
                expect(edit).to_have_count(0)
                expect(cell).to_have_text(re.compile(r'^\s*10(?:[.,]0+)?\s*$'))
                final_lines = read(context.request, 'sab.project.bom.line',
                                   [r['line'] for r in rows] + package['line_ids'], ['quantity'])
                assert [final_lines[r['line']]['quantity'] for r in rows] == [6, 6, 10]
                assert final_lines[package['line_ids'][0]]['quantity'] == 10
                final_boms = read(context.request, 'sab.project.bom', [r['bom'] for r in rows],
                    ['state', 'sab_material_calculated_ek', 'sab_material_current_ek', 'sab_material_release_ek'])
                assert [final_boms[r['bom']]['sab_material_calculated_ek'] for r in rows] == [60, 60, 60]
                assert [final_boms[r['bom']]['sab_material_current_ek'] for r in rows] == [60, 60, 100]
                assert final_boms[rows[2]['bom']]['state'] == 'released'
                assert final_boms[rows[2]['bom']]['sab_material_release_ek'] == 90
                current_package = read(buyer_context.request, 'sab.project.bom', [package_id],
                    ['purchase_release_state', 'purchase_requirement_ids'])[package_id]
                assert current_package['purchase_release_state'] == package['purchase_release_state']
                print('LIVE_MATRIX_GUI_BUYER_PASS: supplier dialog, UV3=10, offer=60 technical=90 current=100, no second technical release')

                # Finish the previously untested positive assignment: persist the
                # supplier article, apply its reviewed price and reload the matrix.
                supplier_link.click()
                apply_supplier_from_matrix(buyer_page, expect, evidence)
                persisted = read(context.request, 'sab.project.bom.line',
                                 [r['line'] for r in rows] + package['line_ids'], material_fields)
                uv3 = persisted[rows[2]['line']]
                assigned = uv3['supplier_product_id']
                assert assigned and uv3['quantity'] == 10 and uv3['unit_purchase_price'] == 8
                for field in material_fields:
                    assert persisted[package['line_ids'][0]][field] == uv3[field]
                for r in rows[:2]:
                    assert not persisted[r['line']]['supplier_product_id']
                    assert persisted[r['line']]['quantity'] == 6
                    assert persisted[r['line']]['unit_purchase_price'] == 10
                master = read(buyer_context.request, 'sab.supplier.product', [assigned[0]],
                              ['supplier_article_number', 'purchase_price', 'supplier_id'])[assigned[0]]
                assert master['supplier_article_number'] == 'SAB-GUI-SUP-A' and master['purchase_price'] == 8
                assert master['supplier_id'][1] == SUPPLIER_NAME
                revised = read(context.request, 'sab.project.bom', [r['bom'] for r in rows],
                    ['state', 'sab_material_calculated_ek', 'sab_material_current_ek', 'sab_material_release_ek'])
                assert [revised[r['bom']]['sab_material_calculated_ek'] for r in rows] == [60, 60, 60]
                assert [revised[r['bom']]['sab_material_current_ek'] for r in rows] == [60, 60, 80]
                assert revised[rows[2]['bom']]['state'] == 'released'
                assert revised[rows[2]['bom']]['sab_material_release_ek'] == 90
                current = read(buyer_context.request, 'sab.project.bom', [package_id],
                    ['purchase_release_state', 'purchase_requirement_ids'])[package_id]
                assert current['purchase_release_state'] == package['purchase_release_state']
                assert current['purchase_requirement_ids'] == package['purchase_requirement_ids']
                demands = read(buyer_context.request, 'sab.purchase.requirement',
                    current['purchase_requirement_ids'],
                    ['supplier_product_id', 'quantity', 'unit_purchase_price', 'odoo_purchase_line_id'])
                assert len(demands) == 1
                for demand in demands.values():
                    assert demand['supplier_product_id'][0] == assigned[0]
                    assert demand['quantity'] == 10
                    assert demand['unit_purchase_price'] == 8 and not demand['odoo_purchase_line_id']
                buyer_page.reload()
                expect(supplier_link).to_contain_text(SUPPLIER_NAME)
                expect(supplier_link).not_to_contain_text('Lieferant zuordnen')
                expect(supplier_link).not_to_contain_text('Lieferant nicht auswählbar')
                expect(supplier_link).not_to_contain_text('Gültigkeit nicht erfasst')
                buyer_page.screenshot(path=str(evidence / 'matrix-gui-buyer-supplier-persisted.png'), full_page=True)
                print('LIVE_MATRIX_GUI_SUPPLIER_APPLY_PASS: supplier article persisted, UV3=10, offer=60 technical=90 current=80; other cabinets unchanged')
            except Exception:
                buyer_page.screenshot(path=str(evidence / 'matrix-gui-buyer-failure.png'), full_page=True)
                raise
            finally:
                buyer_context.close()
            exercise_direct_all_scope(page, context, expect, evidence, fixture, package)
            exercise_direct_quantity(page, context, expect, evidence, fixture, package)
            exercise_technical_replacement(page, context, expect, evidence, fixture, package)
            exercise_direct_removal(page, context, expect, evidence, fixture, package)
            from check_live_matrix_multi_add import exercise_multi_add
            exercise_multi_add(page, context, expect, evidence, fixture, package, read, ADDITION_NAME)
            exercise_technical_matrix(page, context, expect, evidence, fixture)
            exercise_quote_layout(page, expect, fixture['quote_draft'])
            production_id = exercise_production_from_evaluation(page, context, expect, evidence, fixture)
            exercise_direct_delivery_after_release(browser, base, expect, evidence, fixture, production_id)
            exercise_stored_delivery_and_invoice(browser, base, expect, evidence, fixture)
            exercise_receipt_workflow(browser, base, expect, evidence, fixture)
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
