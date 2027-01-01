"""Synthetic DEV regression only. Fresh odoo-bin shell on the dedicated branch. No commit, no mail."""
import os
import re
from odoo import Command

if (os.environ.get('ODOO_STAGE') not in ('dev', 'development')
        or not re.fullmatch(r'spreyer-prog-sab-p-agent-leitfaden-gesamtstand-[0-9]+', env.cr.dbname)
        or not env['sab.batch.import']._sab_is_test_database() or not __debug__):
    raise RuntimeError('Only dedicated SAB development builds, Python assertions enabled')
company = env['res.company'].sudo().search([('name', '=', 'SAB-P Test EUR')]).ensure_one()
E = env(user=env.ref('base.user_admin').id, context=dict(
    allowed_company_ids=company.ids, lang='de_DE', tracking_disable=True,
    mail_create_nosubscribe=True, mail_notify_force_send=False, mail_auto_subscribe_no_notify=True,
    no_reset_password=True))
C = E.company
assert C.name == 'SAB-P Test EUR' and C.currency_id.name == 'EUR' and C.tax_calculation_rounding_method == 'round_globally'
assert C.partner_id.email == 'sender@example.invalid' and C.country_id == E.ref('base.de')
# A saved demonstration must not prevent a later rollback-only regression.
tag = 'SYN-UV5-UV66-EUR'
if E['project.project'].search_count([('company_id','=',C.id),('name','=',tag)]):
    tag += '-PRUEFUNG'
assert not E['sale.order'].search_count([('company_id','=',C.id),('client_order_ref','=',tag)])
assert not E['project.project'].search_count([('company_id','=',C.id),('name','=',tag)])

assert not E['sale.order'].search_count([('client_order_ref','=',tag)])
def new(model,**vals): return E[model].create(vals)
def party(s,**vals):
    return new('res.partner',name=tag+' '+s,is_company=True,company_id=C.id,country_id=E.ref('base.de').id,street='Prüfstraße 2',zip='53111',city='Bonn',email=s+'@example.invalid',phone='+49228000000',**vals)
b=party('kunde',ref='SYN-UV-PRUEFUNG',invoice_edi_format='xrechnung')
v=party('lieferant',property_supplier_payment_term_id=E.ref('account.account_payment_term_immediate').id)
s=new('sab.supplier',name=v.name,partner_id=v.id)
def art(label,cost):
    p=new('sab.product',name=tag+' '+label,price_mode='fixed',fixed_purchase_price=cost)
    return new('sab.supplier.product',supplier_id=s.id,product_id=p.id,supplier_article_number=tag+'-'+label,purchase_price=cost)
a=art('Klemme',10)
x=art('Zusatz',17)
item=new('sab.calculation.item',name=tag+' Baugruppe',quotation_text='Testbaugruppe',product_line_ids=[Command.create(dict(product_id=a.product_id.id,quantity=2,unit='pcs'))])
P=new('project.project',name=tag,company_id=C.id,partner_id=b.id)
pr=E['product.pricelist'].search([('company_id','=',C.id),('currency_id','=',C.currency_id.id)],limit=1)
assert pr
O=new('sale.order',company_id=C.id,pricelist_id=pr.id,partner_id=b.id,sab_project_id=P.id,client_order_ref=tag,sab_calculation_source='schematic',sab_hourly_rate=94.95,sab_vat_rate=19,sab_additional_order_factor=1.15,sab_extra_delivery_price=200)
for i,n in enumerate(['UV 5','UV 66']):
    for j,d in enumerate([dict(line_type='cabinet',description=n),dict(calculation_item_id=item.id,quantity=3),dict(line_type='cabinet_end')]):
        new('sab.offer.calculation.line',order_id=O.id,sequence=100*i+10*j+10,**d)
O.action_sab_release_offer()
O.action_confirm()
assert O.state=='sale' and O.currency_id==C.currency_id
O.action_generate_sab_cabinet_boms()
B=O.sab_bom_ids.filtered(lambda b:b.bom_scope=='cabinet').sorted('id')
assert len(B)==2
B.line_ids.write(dict(supplier_product_id=a.id,unit_purchase_price=10))
B.action_release()
w=new('sab.procurement.package.wizard',order_id=O.id,sab_cabinet_first=True,cabinet_bom_ids=[Command.set(B.ids)])
M=E['sab.project.bom'].browse(w.action_create_procurement_package()['res_id'])
M.action_release_for_purchase()
for c in B:
    n=c.cabinet_line_id.description
    t=E['sab.native.stock.extra'].browse(M.action_open_extra_line_wizard()['res_id'])
    t.write(dict(package_usage='project_ntg',cabinet_id=c.id,article_id=x.id,quantity=2 if n=='UV 66' else 1,price_unit=17,reason=tag+' '+n))
    t.action_add()
    r=t.result_requirement_id.bom_line_id
    u=E['sab.purchase.ntg.manual'].browse(r.action_sab_manual_purchase_ntg()['res_id'])
    u.write(dict(description=tag+' Zusatz '+n,work_minutes=525 if n=='UV 66' else 15))
    u.action_apply()
R=O.sab_purchase_ntg_open_review_id.ensure_one()
assert len(R._sab_ntg_offer_data()['line_ids'])==2 and not R.sab_offer_amount_check
assert all(l.tax_ids.mapped('amount')==[19] for l in R.order_line if not l.display_type)
print('PROJECT MAIN REV SUPPLIER BOM',P.id,O.id,R.id,s.id,M.id,O.name,R.name,O.amount_untaxed,R.sab_offer_net_total)

from odoo import fields
from odoo.exceptions import ValidationError
from lxml import etree

assert E.company == C == O.company_id == R.company_id and C.name == 'SAB-P Test EUR'
assert E.companies == C and C.currency_id == O.currency_id == R.currency_id == E.ref('base.EUR')
assert O.sab_project_id == P == R.sab_project_id and P.name == O.client_order_ref == tag
assert tag.startswith('SYN-') and O.partner_id.email == 'kunde@example.invalid'
assert O.state == 'sale' and R.sab_revision_of_id == O and R.sab_purchase_ntg_review
assert not R.sab_purchase_ntg_approved_at and not (O | R).invoice_ids
assert not E['sab.production.order'].search_count([('order_id', '=', O.id)])
assert B.order_id == M.order_id == O and len(B) == 2 and M.bom_scope == 'procurement'
# net, extra, actual material, actual hours
uv = {'UV 5': (183.14, 86.48, 77, 1), 'UV 66': (4008.24, 3911.58, 94, 2)}
assert set(B.mapped('cabinet_line_id.description')) == set(uv)
def check(got, expected, label):
    if got is None or C.currency_id.compare_amounts(got, expected):
        raise AssertionError((label, got, expected))

check(O.amount_untaxed, 193.32, 'Hauptauftrag')
check(R.sab_offer_net_total, 4191.38, 'Gesamtangebot')
for header in R.sab_calculation_line_ids.filtered(lambda l: l.line_type == 'cabinet'):
    check(header.cabinet_total, uv[header.description][0], header.description)
proof = E['sab.ntg.offer.external'].browse(R.action_sab_ntg_external()['res_id'])
proof.reference = tag + ' simulierte Übergabe, kein Versand'
proof.action_record()
R.write({'sab_purchase_ntg_approval_reference': tag + ' simulierte Freigabe UV 5 und UV 66'})
R.action_sab_purchase_ntg_approve_customer()
assert R.sab_purchase_ntg_approved_at and R.sab_overview_dispatch == 'external'
entries = R.sab_purchase_ntg_approved_snapshot['lines']
assert len(entries) == 2
for cab in B:
    label = cab.cabinet_line_id.description
    line, = [val for val in entries if val['cabinet_origin_id'] == cab.cabinet_line_id.id]
    check(line['net'], uv[label][1], label + ' NTG')
check(R.sab_purchase_ntg_approved_net, 3998.06, 'Nachträge')
print('NTG OK', O.name, R.name, P.id, O.id, R.id, flush=True)

demands = M.purchase_requirement_ids
assert sorted(demands.mapped('quantity')) == [1,2,6,6] and not demands.odoo_purchase_order_id
assert set(demands.source_cabinet_bom_id.ids) == set(B.ids)
demands.action_create_standard_purchase_orders()
po = demands.odoo_purchase_order_id.ensure_one()
assert po.company_id == C and po.currency_id == C.currency_id and po.partner_id.email == 'lieferant@example.invalid'
assert po.partner_id == v and po.state == 'draft' and po.sab_is_suite_order
pl = po.order_line.filtered(lambda l: not l.display_type)
assert sorted((l.product_qty, l.price_unit) for l in pl) == [(3,17),(12,10)]
check(po.amount_untaxed, 171, po.name)
po.button_confirm()
if po.state == 'to approve':
    po.button_approve()
assert po.state == 'purchase' and not po.sab_order_sent_at and not po.sab_order_mail_id
# Exactly the synthetic acknowledgement used by tests/quote_to_xrechnung.py.
# There is no supplier transport and no mail in the queue.
po._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
for seq, expected in [(1,7),(2,15)]:
    receipt = E['sab.receipt.entry'].browse(po.action_sab_receipt_entry()['res_id'])
    receipt.delivery_note = tag + '-WE-' + str(seq)
    for row in receipt.line_ids.filtered(lambda l: l.open_qty > 0):
        row.delivery_qty = 4 if seq == 1 and row.product_id == a.odoo_product_id else row.open_qty
    receipt.action_book()
    E.invalidate_all()
    assert sum(demands.mapped('project_reserved_quantity')) == expected, demands.mapped('project_reserved_quantity')
    assert sum(pl.mapped('qty_received')) == expected
assert not po.invoice_ids
print('WE OK', po.name, po.id, po.picking_ids.mapped('name'), flush=True)

batch = E['sab.commission.batch'].browse(demands.action_sab_prepare_commission_batch()['res_id'])
assert (batch.cabinet_count, batch.line_count) == (2,4)
batch.action_print()
batch.action_book()
assert batch.state == 'done' and sum(demands.mapped('commissioned_quantity')) == 15
issues = batch.picking_ids.move_ids
for req in demands:
    move = issues.filtered(lambda m: m.sab_purchase_requirement_id == req).ensure_one()
    assert move.state == 'done' and move.sab_source_cabinet_bom_id == req.source_cabinet_bom_id
    assert move.quantity == req.quantity == req.commissioned_quantity
print('ENTNAHME OK', batch.id, batch.picking_ids.mapped('name'), flush=True)

jobs = {}
notes = E['stock.picking']
for cab in B:
    label = cab.cabinet_line_id.description
    net, ntg, material, hours = uv[label]
    job = E['sab.production.order'].browse(cab.action_create_production_order()['res_id'])
    jobs[label] = job
    steps = job.step_ids.sorted('sequence')
    for step in steps:
        step.action_done()
    entry = E['sab.time.entry'].create(dict(production_step_id=steps[0].id,
        name=tag + ' Fertigung ' + label, activity_type='mechanical', hours=hours, hourly_cost=80))
    entry.action_confirm()
    job.action_mark_done()
    job.action_sab_release_for_dispatch()
    assert not job._sab_finished_output_move()
    note = E['stock.picking'].browse(job.action_sab_dispatch_document()['res_id'])
    assert note.sab_direct_dispatch and note.state == 'draft' and not note.move_ids.product_id.is_storable
    note.action_sab_confirm_direct_delivery()
    assert note.state == 'done' and note.sab_billing_status == 'open' and not note.sab_billing_document_id
    assert not job._sab_finished_output_move()
    notes |= note
    # In this synthetic case all costs are represented by issues and labor.
    action = job.action_sab_open_direct_costs()
    E[action['res_model']].with_context(**action['context']).create(dict(
        auxiliary=0, other=0, confirmed=True, reason=tag + ' ' + label + ' keine weiteren Kosten')).action_book()
    data = job._sab_production_cost_review()
    print('IST', label, job.id, len(steps), entry.id, note.name, note.id, data, flush=True)
    check(data['native'], material, label+' Material')
    check(data['labor'], hours*80, label+' Lohn')
    assert not data['review'] and not data['coverage'] and not data['open'] and not data['draft']
assert len(notes) == 2

proposal = E['sab.dispatch.proposal'].browse(notes.action_sab_invoice_selection()['res_id'])
assert not proposal.blocked and not proposal.final, proposal.blocked
check(proposal.contract_net, 4191.38, 'Auftragsstand')
check(proposal.proposal_net, 4191.38, 'Versandstand')
proposal.write(dict(confirmed=True, reason=tag+' geprüfte Lieferscheine und freigegebene Nachträge'))
invoice = E['account.move'].browse(proposal.action_prepare()['res_id'])
assert invoice.state == 'draft' and invoice.company_id == C and invoice.currency_id == C.currency_id
assert invoice.move_type == 'out_invoice' and invoice.partner_id == O.partner_invoice_id
items = invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
assert len(items) == 4 and len(items.sale_line_ids) == 4
layout = invoice._sab_offer_invoice_layout()
check(layout['base_net'], 193.32, 'Hauptauftrag')
check(layout['extra_net'], 3998.06, 'Nachträge')
headers = [r for r in layout['rows'] if r['kind']=='cabinet']
assert [r['description'] for r in headers] == list(uv)
for r in headers:
    check(r['amount'], uv[r['description']][0], 'Verteiler auf Rechnung')
for key, expected in [('amount_untaxed',4191.38),('amount_tax',796.36),('amount_total',4987.74)]:
    check(invoice[key], expected, key)
invoice.action_post()
assert invoice.state == 'posted' and (O | R).invoice_ids == invoice
assert all(d.sab_billing_status == 'posted' and d.sab_billing_document_id == invoice for d in notes)
try:
    with E.cr.savepoint():
        notes.action_sab_invoice_selection()
except ValidationError:
    pass
else:
    raise AssertionError('Zweite Sammelabrechnung nicht gesperrt')
statement = O._sab_settled_delivery_statement()
assert len(statement['rows']) == 1 and statement['rows'][0]['move'] == invoice
check(statement['remaining'], 0, 'Restbetrag')
print('RECHNUNG OK', invoice.id, invoice.name, invoice.amount_untaxed, invoice.amount_tax, invoice.amount_total, flush=True)

sender = E['account.move.send']
assert not invoice.ubl_cii_xml_id and not invoice.is_move_sent
edi = sender._get_default_invoice_edi_format(invoice)
assert edi == 'xrechnung', edi
payload = {'sending_methods': {'manual'}, 'invoice_edi_format': edi}
sender._hook_invoice_document_before_pdf_report_render(invoice, payload)
assert not payload.get('error') and 'ubl_cii_xml_attachment_values' in payload, payload.get('error')
sender._link_invoice_documents({invoice: payload})
xml = invoice.ubl_cii_xml_id.ensure_one()
assert (xml.res_model, xml.res_id) == ('account.move', invoice.id) and not invoice.is_move_sent
root = etree.fromstring(xml.raw, parser=etree.XMLParser(resolve_entities=False,no_network=True))
ns = dict(cac='urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
          cbc='urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2')
assert root.tag == '{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice'
assert root.findtext('cbc:CustomizationID', namespaces=ns) == 'urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0'
for key, target in [('cbc:ID',invoice.name),('cbc:DocumentCurrencyCode','EUR'),
                    ('cbc:IssueDate',invoice.invoice_date.isoformat()),('cbc:BuyerReference','SYN-UV-PRUEFUNG'),
                    ('cac:Delivery/cbc:ActualDeliveryDate', invoice.delivery_date.isoformat())]:
    assert root.findtext(key,namespaces=ns) == target, (key,target,root.findtext(key,namespaces=ns))
for key, target in [('cac:TaxTotal/cbc:TaxAmount',796.36),('cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount',4191.38),
                    ('cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount',4987.74),('cac:LegalMonetaryTotal/cbc:PayableAmount',4987.74)]:
    element = root.find(key, ns)
    assert element.get('currencyID') == 'EUR'
    check(float(element.text), target, key)
pairs = [(float(n.findtext('cbc:InvoicedQuantity', namespaces=ns)),float(n.findtext('cbc:LineExtensionAmount', namespaces=ns)))
         for n in root.findall('cac:InvoiceLine',ns)]
assert sorted(pairs) == sorted((l.quantity,C.currency_id.round(l.price_subtotal)) for l in items), pairs
assert not po.sab_order_mail_id and not E['mail.mail'].sudo().search_count([('sab_ntg_offer_id','=',R.id)])
print('UBL OK', xml.id, xml.name, len(xml.raw), pairs, flush=True)

E.invalidate_all()
rows = O._sab_cabinet_evaluation_rows(O)
assert len(rows) == 2 and {r['name'] for r in rows} == set(uv)
for r in rows:
    label = r['name']
    net, ntg, material, hours = uv[label]
    for key, target in [('issued',material),('actual',hours),('labor',80*hours),
                        ('current_direct',material+80*hours),('current_total',material+80*hours)]:
        check(r[key], target, label+' '+key)
    print('KOSTEN', label, r['issued'], r['labor'], r['current_total'], 'VK', net,
          'DIFFERENZ', C.currency_id.round(net-r['current_total']), flush=True)
check(sum(r['current_total'] for r in rows), 411, 'Gesamtkosten')
assert all(label in O.sab_cabinet_evaluation_html for label in uv)
from odoo.addons.sab_project.models.sab_cabinet_margin import project_results
import hashlib

assert P.action_sab_cabinet_result()['res_id'] == O.id
assert P.sab_contract_overview == '4.191,38 €', P.sab_contract_overview
assert P.sab_contract_hours_display == '17,75 h', P.sab_contract_hours_display
assert O.sab_delivery_clause == R.sab_delivery_clause and 'Eine Anlieferung' in R.sab_delivery_clause
assert not (O | R).order_line.filtered('sab_generated_freight')
gaps = O._sab_cabinet_evaluation_gaps(O)
assert not gaps, gaps
summary = project_results(O, O, rows, gaps, O._sab_cabinet_evaluation_project_time_gaps(rows))
for r, report in zip(rows, summary['rows']):
    name = r['name']
    net, ntg, material, hours = uv[name]
    check(report['contract'], net, name)
    check(report['net'], net, name)
    check(report['result'], net-material-hours*80, name)
    check(report['margin'], (net-material-hours*80)*100/net, name)
    print('UV_RESULT', name, r['planned_with_ntg'], r['actual'], r['ordered'], report, flush=True)
for k, n in [('contract',4191.38),('net',4191.38),('issued',171),('labor',240),
             ('total',411),('result',3780.38),('margin',3780.38*100/4191.38)]:
    check(summary['project'][k], n, k)
assert 'Nachkalkulation nach gebuchtem Umsatz' in O.sab_cabinet_evaluation_html
assert '3.780,38' in O.sab_cabinet_evaluation_html
print('PROJECT_RESULT', summary['project'], flush=True)
# Extra checks belong only to a savepoint. Never keep these modifications.
class _UndoProbe(Exception):
    pass


try:
    with E.cr.savepoint():
        def fresh_result():
            E.invalidate_all()
            current = O._sab_cabinet_evaluation_rows(O)
            return project_results(O, O, current, gaps, O._sab_cabinet_evaluation_project_time_gaps(current))

        notes.action_sab_confirm_trip()
        assert notes.mapped('sab_trip_number') == [1, 1]
        assert fresh_result() == summary
        notes.action_sab_undo_trip()
        for slip in notes:
            slip.action_sab_confirm_trip()
        assert notes.mapped('sab_trip_number') == [1, 2]
        charge = E['account.move'].browse(notes[1].action_sab_bill_trip()['res_id'])
        assert charge.state == 'draft' and charge.amount_untaxed == 200 and charge.amount_tax == 38
        assert notes[1].action_sab_bill_trip()['res_id'] == charge.id
        check(fresh_result()['project']['net'], 4191.38, 'Fahrt im Entwurf')
        charge.action_post()
        assert charge.state == 'posted'
        billed = fresh_result()
        assert billed['rows'] == summary['rows']
        check(billed['project']['net'], 4391.38, 'Zusatzfahrt gebucht')
        check(billed['project']['result'], 3980.38, 'Ergebnis mit Zusatzfahrt')
        assert O._sab_settled_delivery_statement()['remaining'] == 0
        print('SAB_UV_TRIP_PASS shared, separate, draft, posted, project, no duplicate', flush=True)
        raise _UndoProbe()
except _UndoProbe:
    pass
assert fresh_result() == summary
try:
    with E.cr.savepoint():
        general = E['sab.time.entry'].create(dict(project_id=P.id, activity_type='travel', hours=1.5,
                                                   hourly_cost=80, name=tag+' Fahrt'))
        general.action_confirm()
        added = fresh_result()
        check(added['other_labor'], 120, 'Fahrt')
        check(added['project']['result'], 3660.38, 'Projekt inklusive Fahrt')
        assert added['rows'] == summary['rows']
        job = jobs['UV 5']
        action = job.action_sab_open_direct_costs()
        E[action['res_model']].with_context(**action['context']).create(dict(
            auxiliary=30, other=10, confirmed=True, reason=tag+' Probe Zusatzkosten')).action_book()
        changed = fresh_result()
        check(changed['project']['result'], 3620.38, 'Projekt Zusatzkosten')
        check(changed['rows'][0]['result'], -13.86, 'Negatives Ergebnis UV 5')
        assert changed['rows'][0]['margin'] < 0 and changed['rows'][1] == summary['rows'][1]
        missing = E['sab.time.entry'].create(dict(project_id=P.id, activity_type='travel', hours=1,
                                                   hourly_cost=0, name=tag+' Satz fehlt'))
        missing.action_confirm()
        incomplete = fresh_result()
        assert incomplete['project']['result'] is None and incomplete['rows'] == changed['rows']
        raise _UndoProbe()
except _UndoProbe:
    pass
assert fresh_result() == summary
print('SAB_UV_PROBES_PASS project labor, extras, loss, missing proof, rollback', flush=True)
print('SAB_UV_SHA256', hashlib.sha256(xml.raw).hexdigest(), flush=True)
print('SAB_UV_TEST_PASS', P.id, O.id, R.id, po.id, notes.ids, invoice.id, xml.id, flush=True)
