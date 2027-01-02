"""Preserve valid buyer identifiers on SAB-P XRechnungen (EN 16931 UBL-SR-53)."""
from odoo import models


class SabXRechnungCustomer(models.AbstractModel):
    _inherit = 'account.edi.xml.ubl_de'

    def _ubl_add_accounting_customer_party_tax_scheme_nodes(self, vals):
        super()._ubl_add_accounting_customer_party_tax_scheme_nodes(vals)
        invoice = vals.get('invoice')
        if not invoice or invoice.move_type not in ('out_invoice', 'out_refund'):
            return
        nodes = vals['party_node'].get('cac:PartyTaxScheme')
        # Odoo can emit the buyer's electronic address scheme alone (e.g. 9930),
        # even without a tax identifier. An address scheme is not a VAT number.
        eas = vals['party_vals']['partner'].commercial_partner_id.peppol_eas
        if not eas or not isinstance(nodes, list):
            return
        empty = [
            node for node in nodes
            if (node.get('cac:TaxScheme') or {}).get('cbc:ID', {}).get('_text') == eas
            and not (node.get('cbc:CompanyID') or {}).get('_text')
        ]
        if not empty:
            return
        # The billing role need not have sales access. Only use the existing
        # invoice links to scope this fix. No sales data is added to the XML.
        lines = invoice.sudo().invoice_line_ids.sale_line_ids
        if any(line.company_id == invoice.company_id and line.sab_generated_from_calculation
               for line in lines):
            nodes[:] = [node for node in nodes if node not in empty]

    def _ubl_add_line_price_node(self, vals, in_foreign_currency=True):
        result = super()._ubl_add_line_price_node(vals, in_foreign_currency=in_foreign_currency)
        base = vals['line_vals']['base_line']
        unit = base.get('_sab_contract_unit')
        if unit is not None:
            # UBL otherwise derives a fictitious EP by dividing rounded line
            # amounts by the quantity. Both currencies here are necessarily EUR.
            from odoo.addons.account_edi_ubl_cii.models.account_edi_ubl import FloatFmt
            node = vals['line_node']['cac:Price']['cbc:PriceAmount']
            if node['currencyID'] == 'EUR' and base['currency_id'].name == 'EUR':
                node['_text'] = FloatFmt(unit, min_dp=2, max_dp=10)
        return result
