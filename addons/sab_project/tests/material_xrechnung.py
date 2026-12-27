"""XRechnung integration checks for synthetic SAB-P TransactionCase fixtures only."""
from decimal import Decimal

from lxml import etree


_NS = {
    'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
    'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
}
_PROFILE = 'urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0'
_REFERENCE = 'SYN-UV-PRUEFUNG'


def prepare_xrechnung(case, customer):
    """Provide domestic test addresses and a sales tax before SAB-P builds order lines."""
    env = case.env
    case.assertIn('account.edi.xml.ubl_de', env.registry)
    company = env.company
    address = {'country_id': env.ref('base.de').id, 'state_id': False, 'city': 'Bonn', 'zip': '53111'}
    company.partner_id.write({
        **address, 'street': 'Prüfstraße 1', 'email': 'sender@example.invalid',
        'phone': '+49 228 000000', 'vat': 'DE123456788',
    })
    customer.write({
        **address, 'street': 'Prüfstraße 2', 'email': 'buyer@example.invalid',
        'ref': _REFERENCE, 'invoice_edi_format': 'xrechnung',
    })
    tax = env['account.tax'].search([
        ('company_id', '=', company.id), ('amount_type', '=', 'percent'),
        ('type_tax_use', '=', 'sale'), ('amount', '=', 19),
    ], limit=1)
    if not tax:
        group = env['account.tax.group'].create({'name': 'SYN USt 19 %', 'company_id': company.id})
        env['account.tax'].create({
            'name': 'SYN USt 19 %', 'company_id': company.id, 'tax_group_id': group.id,
            'amount_type': 'percent', 'type_tax_use': 'sale', 'amount': 19,
        })


def assert_xrechnung(case, invoice):
    """Generate and attach native XML only, without invoking a mail or Peppol transport."""
    invoice.ensure_one()
    case.assertEqual((invoice.move_type, invoice.state), ('out_invoice', 'posted'))
    case.assertFalse(invoice.ubl_cii_xml_id)
    case.assertFalse(invoice.is_move_sent)
    sender = invoice.env['account.move.send']
    edi_format = sender._get_default_invoice_edi_format(invoice)
    case.assertEqual(edi_format, 'xrechnung')
    data = {'sending_methods': {'manual'}, 'invoice_edi_format': edi_format}
    sender._hook_invoice_document_before_pdf_report_render(invoice, data)
    case.assertFalse(data.get('error'), str(data.get('error')))
    case.assertIn('ubl_cii_xml_attachment_values', data)
    sender._link_invoice_documents({invoice: data})
    attachment = invoice.ubl_cii_xml_id
    case.assertTrue(attachment)
    case.assertEqual((attachment.res_model, attachment.res_id), ('account.move', invoice.id))
    case.assertTrue(attachment.name.endswith('_xrechnung.xml'))
    case.assertFalse(invoice.is_move_sent)
    root = etree.fromstring(attachment.raw, parser=etree.XMLParser(resolve_entities=False, no_network=True))
    case.assertEqual(root.tag, '{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice')

    def read(node, path):
        parts = node.findall(path, _NS)
        case.assertEqual(len(parts), 1, path)
        case.assertTrue(parts[0].text, path)
        return parts[0].text

    case.assertEqual(read(root, 'cbc:CustomizationID'), _PROFILE)
    case.assertEqual(read(root, 'cbc:ID'), invoice.name)
    case.assertEqual(read(root, 'cbc:IssueDate'), invoice.invoice_date.isoformat())
    case.assertTrue(invoice.delivery_date)
    case.assertEqual(read(root, 'cac:Delivery/cbc:ActualDeliveryDate'), invoice.delivery_date.isoformat())
    case.assertEqual(read(root, 'cbc:BuyerReference'), _REFERENCE)
    case.assertEqual(read(root, 'cbc:DocumentCurrencyCode'), invoice.currency_id.name)
    for role in ('Supplier', 'Customer'):
        party = f'cac:Accounting{role}Party/cac:Party/'
        case.assertEqual(read(root, party + 'cac:PostalAddress/cac:Country/cbc:IdentificationCode'), 'DE')
        read(root, party + 'cbc:EndpointID')
        # UBL-SR-53 forbids a buyer or seller tax scheme without an identifier.
        for scheme in root.findall(party + 'cac:PartyTaxScheme', _NS):
            read(scheme, 'cbc:CompanyID')
    case.assertEqual(read(root, 'cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID'),
                     invoice.company_id.partner_id.vat)
    if invoice.commercial_partner_id.vat:
        case.assertEqual(read(root, 'cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID'),
                         invoice.commercial_partner_id.vat)
    currency = invoice.currency_id
    case.assertGreater(invoice.amount_tax, 0)
    for path, amount in (
        ('cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount', invoice.amount_untaxed),
        ('cac:TaxTotal/cbc:TaxAmount', invoice.amount_tax),
        ('cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount', invoice.amount_total),
        ('cac:LegalMonetaryTotal/cbc:PayableAmount', invoice.amount_residual),
    ):
        case.assertEqual(Decimal(read(root, path)), Decimal(str(currency.round(amount))), path)
        case.assertEqual(root.find(path, _NS).get('currencyID'), currency.name)
    # Compare multiplicities, not just totals. Equal article lines may occur in multiple cabinets.
    expected = invoice.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
    actual = []
    for line in root.findall('cac:InvoiceLine', _NS):
        read(line, 'cac:Item/cbc:Name')
        case.assertEqual(Decimal(read(line, 'cac:Item/cac:ClassifiedTaxCategory/cbc:Percent')), 19)
        actual.append((Decimal(read(line, 'cbc:InvoicedQuantity')), Decimal(read(line, 'cbc:LineExtensionAmount'))))
    case.assertCountEqual(actual, [
        (Decimal(str(line.quantity)), Decimal(str(currency.round(line.price_subtotal))))
        for line in expected
    ])
    return attachment
