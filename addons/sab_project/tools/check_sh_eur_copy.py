"""One-off comparison in the isolated EUR demo. Never save a second invoice.

Supply the historical posted test invoice as source_invoice and the corresponding
unapproved EUR quotation as euro_copy. The result is a watermarked preview only.
This script never commits. The caller decides whether to attach the preview.
"""
from odoo import Command
from markupsafe import Markup
from odoo.addons.sab_project.models.sab_offer_amount_check import _money


def check_eur_copy(source, copy):
    source.ensure_one()
    copy.ensure_one()
    data = copy.env
    company = data.company
    currency = company.currency_id
    if (not data['sab.batch.import']._can_load_test_data()
            or data.uid != data.ref('base.user_admin').id or data.companies != company
            or source.env.cr is not data.cr or company.name != 'SAB-P Test EUR'
            or copy.company_id != company or copy.state != 'draft' or copy.invoice_ids
            or copy.currency_id != currency or currency != data.ref('base.EUR')
            or source.state != 'posted' or source.currency_id.name != 'USD'
            or source.move_type != 'out_invoice' or source.company_id == company
            or source.partner_id.commercial_partner_id != copy.partner_invoice_id.commercial_partner_id):
        raise RuntimeError('Expected one historical test invoice and its independent EUR draft quotation')
    layout = source._sab_offer_invoice_layout()
    if not layout or not layout['delivery'] or copy.origin != f"EUR-Testkopie 1:1 aus {layout['offer']} (USD)":
        raise RuntimeError('Unexpected source or delivery')
    cabinet, = [r['description'] for r in layout['rows'] if r['kind'] == 'cabinet']
    items = [r for r in layout['rows'] if r['kind'] == 'item']
    sales = copy.order_line.filtered(lambda line: not line.display_type and
        line.sab_calculation_source_line_id.parent_cabinet_id.description == cabinet)
    sales = sales.sorted(lambda line: (line.sab_calculation_source_line_id.sequence, line.id))
    if not sales or copy.sab_vat_rate != 19 or layout['offer_vat'] != copy.sab_vat_rate:
        raise RuntimeError('Unexpected quotation tax or empty delivery')
    commands = []
    for line, row in zip(sales, items, strict=True):
        calc = line.sab_calculation_source_line_id
        if (line.product_uom_qty != row['quantity'] or line.price_unit != row['unit_price']
                or currency.compare_amounts(line.price_subtotal, row['amount'])
                or line.tax_ids.mapped('amount') != [copy.sab_vat_rate] or calc.is_ntg != row['ntg']):
            raise RuntimeError('An invoice position differs from the copied offer')
        row['taxes'] = ''
        commands.append(Command.create({
            'name': row['description'], 'product_id': line.product_id.id, 'product_uom_id': line.product_uom_id.id,
            'quantity': line.product_uom_qty, 'price_unit': line.price_unit, 'discount': line.discount,
            'tax_ids': [Command.set(line.tax_ids.ids)],
        }))
    checkpoint = data.cr.savepoint()
    try:
        # Exercise the native draft/tax computation. No delivery link, posting, email or transport.
        invoice = data['account.move'].with_context(default_move_type='out_invoice').create({
            'move_type': 'out_invoice', 'company_id': company.id, 'currency_id': currency.id,
            'partner_id': copy.partner_invoice_id.id, 'invoice_line_ids': commands,
        })
        data.flush_all()
        net, tax, gross = invoice.amount_untaxed, invoice.amount_tax, invoice.amount_total
        if (invoice.state != 'draft' or invoice.currency_id != currency or invoice.is_move_sent
                or invoice.journal_id.company_id != company or any(not line.account_id for line in invoice.line_ids)
                or currency.compare_amounts(net, source.amount_untaxed)
                or currency.compare_amounts(tax, net * copy.sab_vat_rate / 100)
                or currency.compare_amounts(gross, net + tax)
                or currency.compare_amounts(gross, invoice.amount_residual)
                or [(r.quantity, r.price_unit) for r in invoice.invoice_line_ids]
                != [(line.product_uom_qty, line.price_unit) for line in sales]):
            raise RuntimeError(f'Native EUR totals do not reconcile: {net}, {tax}, {gross}')
    finally:
        checkpoint.close(rollback=True)
    table = data['ir.qweb'].with_context(lang='de_DE')._render(
        'sab_project.sab_invoice_offer_positions', {'o': copy, 'layout': layout, 'sab_preview': False})
    summary = Markup('').join(Markup('<tr><td>%s</td><td class="price">%s</td></tr>') %
        (label, _money(value, currency)) for label, value in (
            ('Hauptauftrag', layout['base_net']), ('Mehrmenge und Nachtrag', layout['extra_net']),
            ('Netto', net), ('Umsatzsteuer im Test (19 %)', tax), ('Gesamtbetrag im Test', gross)))
    html = Markup("""<!doctype html><html lang="de"><head><meta charset="utf-8"/>
    <style>body{font-family:Arial,sans-serif;color:#142c39;margin:4mm;font-size:11pt}
    h1{font-size:20pt;margin-bottom:2mm}p{line-height:1.55}.label{color:#086a6e;font-weight:bold}
    .sum{width:63%%;margin:8mm 0 7mm auto;border-collapse:collapse}.sum td{padding:1.5mm 1mm}
    .sum tr:nth-child(3),.sum tr:last-child{border-top:1pt solid #086a6e;font-weight:bold}
    .price{text-align:right} .note{background:#e8f4f4;padding:4mm;font-size:10pt}</style></head>
    <body><p class="label">SAB-P TEST EUR &nbsp; / &nbsp; PRÜFKOPIE &nbsp; / &nbsp; KEINE RECHNUNG</p>
    <h1>Abrechnung %s</h1><p>Lieferschein %s &nbsp; · &nbsp; Angebotsstand %s &nbsp; · &nbsp; Euro-Kopie %s</p>
    %s<table class="sum">%s</table>
    <p class="note">Interne Prüfansicht ohne Zahlungsaufforderung. Die Testwerte wurden ohne Umrechnung
    übernommen. Mehrmengen und Nachträge sind im Nettobetrag enthalten. Der ursprüngliche Testbeleg %s
    bleibt unverändert. Es wurde keine zweite Rechnung gebucht.</p></body></html>""") % (
        cabinet, layout['delivery'], layout['offer'], copy.name, table, summary, source.name)
    pdf = data['ir.actions.report']._run_wkhtmltopdf([str(html)])
    print('SAB_EUR_PREVIEW', copy.name, cabinet, len(items), net, tax, gross, currency.name, len(pdf))
    return pdf


preview_pdf = check_eur_copy(source_invoice, euro_copy)
