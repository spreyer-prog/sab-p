"""One rollback-only Odoo case. All records originate from the same synthetic quotation."""
import logging

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import ValidationError

from .material_xrechnung import assert_xrechnung, prepare_xrechnung


def check_seed_vendor_bill(self, purchase, *, expected_net):
    """Explicit native vendor bill after receipts, in the rollback-only DEV seed case."""
    self.assertTrue(self.env['sab.batch.import']._sab_is_test_database())
    self.assertEqual(purchase.currency_id.name, 'EUR')
    self.assertFalse(purchase.invoice_ids)
    lines = purchase.order_line.filtered(lambda line: not line.display_type)
    quantities = [(line.id, line.product_qty, line.qty_received) for line in lines]
    purchase.action_create_invoice()
    bill = purchase.invoice_ids.ensure_one()
    bill.write({'invoice_date': fields.Date.today(), 'ref': 'SYN EINGANGSRECHNUNG EUR'})
    self.assertEqual((bill.state, bill.move_type, bill.currency_id.name), ('draft', 'in_invoice', 'EUR'))
    self.assertEqual(bill.invoice_line_ids.purchase_line_id, lines)
    self.assertEqual(bill.company_id, purchase.company_id)
    self.assertEqual(bill.journal_id.type, 'purchase')
    self.assertEqual(bill.journal_id.company_id, purchase.company_id)
    self.assertAlmostEqual(bill.amount_untaxed, bill.currency_id.round(expected_net), places=2)
    for field in ('amount_untaxed', 'amount_tax', 'amount_total'):
        self.assertAlmostEqual(bill[field], purchase[field], places=2)
    if purchase.company_id.name == 'SAB-P Test EUR':
        self.assertGreater(bill.amount_tax, 0)
        self.assertAlmostEqual(bill.amount_tax, bill.currency_id.round(expected_net * 0.19), places=2)
        self.assertAlmostEqual(bill.amount_total, bill.amount_untaxed + bill.amount_tax, places=2)
        self.assertTrue(all(t.type_tax_use == 'purchase' and t.amount == 19
                            for t in bill.invoice_line_ids.tax_ids))
    self.assertEqual(bill.sab_three_way_match_state, 'matched')
    bill.action_post()
    self.assertEqual(bill.state, 'posted')
    self.assertEqual(purchase.invoice_ids, bill)
    if purchase.company_id.name == 'SAB-P Test EUR':
        payable = bill.line_ids.filtered(lambda line: line.account_id.account_type == 'liability_payable')
        tax_lines = bill.line_ids.filtered('tax_line_id')
        self.assertTrue(payable)
        self.assertTrue(tax_lines)
        self.assertAlmostEqual(sum(payable.mapped('balance')), -bill.amount_total, places=2)
        self.assertAlmostEqual(sum(tax_lines.mapped('balance')), bill.amount_tax, places=2)
    self.assertEqual([(line.id, line.product_qty, line.qty_received) for line in lines], quantities)
    logging.getLogger(__name__).info(
        'SAB_DEV_VENDOR_BILL_OK EUR net=%.2f tax=%.2f gross=%.2f posted=%s',
        bill.amount_untaxed, bill.amount_tax, bill.amount_total, bill.state == 'posted')


def run_quote_to_commissioned_output_xrechnung(self, *, direct_dispatch=False, seed=None):
    """The first UV gets an extra. Both go through receiving and production."""
    for xmlid in ('project.group_project_manager', 'stock.group_stock_manager', 'account.group_account_invoice'):
        self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
    prepare_xrechnung(self, self.partner)

    first_name, second_name = ('UV 5', 'UV 7') if direct_dispatch else ('UV1', 'UV2')
    if seed:
        lv, order, main = seed
        # The two pre-existing drafts were created before prepare_xrechnung()
        # provided German company/customer addresses inside this transaction.
        (lv | order)._compute_fiscal_position_id()
        lv.action_sab_release_offer()
        self.assertEqual(lv.sab_offer_release_state, 'released')
        # Both drafts predate the first LV release. Apply the now established position.
        for line in order.sab_calculation_line_ids.filtered('calculation_item_id'):
            if not line.lv_position:
                line.write({'lv_position': lv.sab_calculation_line_ids.lv_position})
            self.assertEqual(line.lv_position, '01.01.03')
        order.write({'client_order_ref': 'SYN-AUTOMATISCHER-IMPORT'})
    else:
        if direct_dispatch:
            lv = self.env['sale.order'].create({
                'partner_id': self.partner.id, 'sab_project_id': self.project.id, 'sab_calculation_source': 'lv',
                'sab_calculation_line_ids': [Command.create({
                    'calculation_item_id': self.item.id, 'quantity': 6, 'lv_position': '01.01.03'})],
            })
            lv.action_sab_release_offer()
            self.assertEqual(lv.sab_offer_release_state, 'released')

        # 2 cabinets, each with 3 assemblies of 2 parts. Confirm through the sales action.
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'sab_project_id': self.project.id,
            'sab_calculation_source': 'schematic', 'sab_additional_order_factor': 1.2,
            'client_order_ref': f'SYN-KUNDENAUFTRAG-{first_name}-{second_name}',
        })
        for offset, label in ((0, first_name), (100, second_name)):
            self.env['sab.offer.calculation.line'].create([
                {'order_id': order.id, 'line_type': 'cabinet', 'description': label, 'sequence': offset + 10},
                {'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 3, 'sequence': offset + 20},
                {'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': offset + 30},
            ])
    order.action_sab_release_offer()
    order.action_confirm()
    self.assertEqual(order.state, 'sale')
    original_net = order.amount_untaxed
    cabinets = self.cabinets(order)
    self.assertEqual(len(cabinets), 2)
    self.assertEqual({b.cabinet_line_id.description: b.line_ids.quantity for b in cabinets},
                     {first_name: 6, second_name: 6})
    if direct_dispatch:
        self.assertEqual(set(cabinets.mapped('line_ids.sab_lv_position')), {'01.01.03'})
    first = cabinets.filtered(lambda b: b.cabinet_line_id.description == first_name)
    if seed:
        self.assertEqual(cabinets.line_ids.odoo_product_id, main.odoo_product_id)
    else:
        main = self.supplier_product(self.product)
    unit_cost = main.net_purchase_price
    if not seed:
        self.assertEqual(unit_cost, 10)
    addition = self.env['sab.supplier.product'].create({
        'supplier_id': main.supplier_id.id, 'product_id': self.replacement.id,
        'supplier_article_number': f'SYN-{first_name}-NTG', 'purchase_price': 17,
    })
    cabinets.line_ids.write({'supplier_product_id': main.id, 'unit_purchase_price': unit_cost})
    package = self.package(order, cabinets)
    package.action_release_for_purchase()
    baseline = (package.sab_material_calculated_ek, package.sab_material_technical_ek)
    self.assertEqual(baseline, (12 * unit_cost, 12 * unit_cost))

    # Additional material belongs to the first cabinet and one accepted revision.
    extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
    extra.write({'package_usage': 'project_ntg', 'cabinet_id': first.id,
                 'article_id': addition.id, 'quantity': 2, 'price_unit': 17,
                 'reason': f'SYN zusätzlicher Bedarf {first_name}'})
    extra.action_add()
    source = extra.result_requirement_id.bom_line_id
    self.assertEqual(source.source_cabinet_bom_id, first)
    review = order.sab_purchase_ntg_open_review_id
    manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
    manual.write({'description': f'SYN Nachtrag {first_name}', 'work_minutes': 15})
    manual.action_apply()
    # The invoice account setup may update the customer's write date, part of the proof.
    if direct_dispatch:
        income = self._ntg_invoice_accounts(order)
        external = self.env['sab.ntg.offer.external'].browse(review.action_sab_ntg_external()['res_id'])
        external.reference = 'SYN externer Versandnachweis, kein echter Versand'
        external.action_record()
    review.write({'sab_purchase_ntg_approval_reference': f'SYN schriftlich beauftragter Nachtrag {first_name}'})
    review.action_sab_purchase_ntg_approve_customer()
    self.assertEqual(order.amount_untaxed, original_net)
    self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
    self.assertEqual(package.sab_material_current_ek, 12 * unit_cost + 34)

    demands = package.purchase_requirement_ids
    self.assertEqual(sorted(demands.mapped('quantity')), [2, 6, 6])
    demands.action_create_standard_purchase_orders()
    purchase = demands.odoo_purchase_order_id.ensure_one()
    self.assertEqual(sorted(purchase.order_line.mapped('product_qty')), [2, 12])
    purchase.button_confirm()
    if purchase.state == 'to approve':
        purchase.button_approve()
    self.assertEqual(purchase.state, 'purchase')
    # Never contact a vendor in a rollback test. Only the dispatch acknowledgement is synthetic.
    purchase._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
    for sequence, qty in enumerate((4, 8), 1):
        entry = self.env['sab.receipt.entry'].browse(purchase.action_sab_receipt_entry()['res_id'])
        entry.delivery_note = 'SYN-TEILLIEFERUNG-%s' % sequence
        for line in entry.line_ids.filtered(lambda l: l.open_qty > 0):
            line.delivery_qty = qty if line.product_id == main.odoo_product_id else line.open_qty
        entry.action_book()
        self.env.invalidate_all()
        self.assertAlmostEqual(sum(demands.mapped('project_reserved_quantity')), 6 if sequence == 1 else 14)
    self.assertFalse(purchase.invoice_ids)
    if seed:
        check_seed_vendor_bill(self, purchase, expected_net=12 * unit_cost + 34)
    batch = self.env['sab.commission.batch'].browse(demands.action_sab_prepare_commission_batch()['res_id'])
    self.assertEqual((batch.cabinet_count, batch.line_count), (2, 3))
    batch.action_print()
    self.assertFalse(any(demands.mapped('commissioned_quantity')))
    batch.action_book()
    self.assertEqual(batch.state, 'done')
    issues = batch.picking_ids.move_ids
    for requirement in demands:
        move = issues.filtered(lambda m: m.sab_purchase_requirement_id == requirement).ensure_one()
        self.assertEqual((move.sab_source_cabinet_bom_id, move.quantity),
                         (requirement.source_cabinet_bom_id, requirement.quantity))
        self.assertEqual(requirement.commissioned_quantity, requirement.quantity)

    if not direct_dispatch:
        category = self.env['product.category'].create({
            'name': 'SYN Fertigprodukt', 'property_cost_method': 'average', 'property_valuation': 'periodic'})
    outputs = self.env['stock.move']
    for cabinet in cabinets:
        job = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
        steps = job.step_ids.sorted('sequence')
        for step in steps:
            step.action_done()
        time = self.env['sab.time.entry'].create({
            'production_step_id': steps[0].id, 'name': 'SYN Fertigungszeit',
            'activity_type': 'mechanical', 'hours': 1, 'hourly_cost': 80,
        })
        time.action_confirm()
        if direct_dispatch:
            job.action_mark_done()
            job.action_sab_release_for_dispatch()
            self.assertFalse(job._sab_finished_output_move())
            continue
        action = job.action_sab_finish_and_open_output()
        Wizard = self.env[action['res_model']].with_context(**action['context'])
        defaults = Wizard.default_get(['production_id', 'direct_value', 'direct_known', 'cost_status'])
        self.assertTrue(defaults['direct_known'], defaults.get('cost_status'))
        direct = sum(issues.filtered(lambda m: m.sab_source_cabinet_bom_id == cabinet).mapped('value')) + 80
        self.assertAlmostEqual(defaults['direct_value'], direct, places=2)
        wizard = Wizard.create(dict(defaults, category_id=category.id, auxiliary_value=5,
                                    reason='SYN belegtes Hilfsmaterial, keine sonstigen Kosten',
                                    confirmed=True, costs_confirmed=True))
        wizard.action_book()
        output = job._sab_finished_output_move()
        self.assertEqual((output.state, output.quantity, output.is_inventory), ('done', 1, False))
        self.assertAlmostEqual(output.value, direct + 5, places=2)
        wizard.action_book()
        self.assertEqual(job._sab_finished_output_move(), output)
        outputs |= output
        job.action_sab_release_for_dispatch()
    self.assertEqual(len(outputs), 0 if direct_dispatch else 2)
    self.assertEqual(sum(demands.mapped('commissioned_quantity')), 14)

    jobs = self.env['sab.production.order'].search([('order_id', '=', order.id)])
    self.assertEqual(len(jobs), 2)
    if direct_dispatch:
        picking = self.env['stock.picking'].browse(jobs.action_sab_direct_delivery()['res_id'])
        self.assertTrue(picking.sab_direct_dispatch)
        self.assertEqual(picking.state, 'draft')
        self.assertCountEqual([(m.sab_dispatch_production_id.id, m.product_uom_qty) for m in picking.move_ids],
                              [(job.id, 1) for job in jobs])
        self.assertFalse(any(picking.move_ids.product_id.mapped('is_storable')))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.action_sab_dispatch_proposal()
        picking.action_sab_confirm_direct_delivery()
        if not seed:
            self.assertEqual(picking.sab_trip_number, 1)
            self.assertEqual(order._sab_trip_extra_net(), 0)
            self.assertFalse(picking._sab_delivery_charge(order))
        for job in jobs:
            self.assertFalse(job._sab_finished_output_move())
    else:
        single = self.env['sab.cabinet.delivery.wizard'].browse(jobs[:1].action_sab_prepare_selected_cabinets()['res_id'])
        self.assertEqual(single.line_ids.filtered('quantity').production_id, jobs[:1])
        action = jobs.action_sab_prepare_selected_cabinets()
        delivery = self.env[action['res_model']].browse(action['res_id'])
        delivery.picking_type_id = order.warehouse_id.out_type_id
        self.assertEqual(delivery.line_ids.product_id, outputs.product_id)
        self.assertEqual(delivery.line_ids.mapped('quantity'), [1, 1])
        picking = self.env['stock.picking'].browse(delivery.action_create_delivery_draft()['res_id'])
        self.assertEqual(picking.move_ids.product_id, outputs.product_id)
        picking.action_sab_reserve_cabinets()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.action_sab_invoice_delivered_order()
        picking.action_sab_book_cabinets()
    self.assertEqual(picking.state, 'done')
    self.assertFalse(order.invoice_ids or review.invoice_ids)
    with self.assertRaises(ValidationError), self.env.cr.savepoint():
        if direct_dispatch:
            jobs.action_sab_direct_delivery()
        else:
            jobs.action_sab_prepare_selected_cabinets()
    contract = order.order_line.filtered(lambda r: not r.display_type)
    supplement = review.order_line.filtered(
        lambda r: r.sab_calculation_source_line_id == source.sab_purchase_ntg_selected_line_id)
    self.assertEqual(len(supplement), 1)
    if not direct_dispatch:
        income = self._ntg_invoice_accounts(order)
    (contract | supplement).product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
        'property_account_income_id': income.id, 'invoice_policy': 'order'})
    if direct_dispatch:
        proposal = self.env['sab.dispatch.proposal'].browse(picking.action_sab_final_proposal()['res_id'])
        self.assertFalse(proposal.blocked, proposal.blocked)
        self.assertTrue(proposal.final)
        self.assertAlmostEqual(proposal.contract_net, original_net + review.sab_purchase_ntg_approved_net, places=2)
        self.assertAlmostEqual(proposal.proposal_net, proposal.contract_net, places=2)
        proposal.write({'confirmed': True, 'reason': 'SYN beauftragten Umfang geprüft'})
        action = proposal.action_prepare()
    else:
        action = picking.action_sab_invoice_delivered_order()
    final = self.env['account.move'].browse(action['res_id'])
    self.assertEqual(final.invoice_line_ids.sale_line_ids, contract | supplement)
    self.assertAlmostEqual(final.amount_untaxed, original_net + review.sab_purchase_ntg_approved_net, places=2)
    if seed:
        self.assertEqual(final.fiscal_position_id, order.fiscal_position_id)
    final.action_sab_book_ntg_final()
    self.assertEqual(final.state, 'posted')
    self.assertEqual(final.action_sab_book_ntg_final()['res_id'], final.id)
    self.assertEqual((order | review).invoice_ids, final)
    attachment = assert_xrechnung(self, final)
    root = etree.fromstring(attachment.raw, parser=etree.XMLParser(resolve_entities=False, no_network=True))
    labels = root.xpath('./cac:InvoiceLine/cac:Item/cbc:Description/text()', namespaces={
        'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
        'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
    })
    if direct_dispatch:
        self.assertEqual(len(labels), 3)
        self.assertEqual(sum(first_name in label for label in labels), 2)
        self.assertEqual(sum(second_name in label for label in labels), 1)
        self.assertTrue(any(f'SYN Nachtrag {first_name}' in label for label in labels))
        logging.getLogger(__name__).info(
            'SAB_DIRECT_XML_OK UV5+UV7 LV=01.01.03 WE=6+8 commissioned=14 shipped=1+1 lines=%d '
            'net=%.2f tax=%.2f gross=%.2f %s xml_bytes=%d sent=%s',
            len(labels), final.amount_untaxed, final.amount_tax, final.amount_total,
            final.currency_id.name, len(attachment.raw), final.is_move_sent)
    else:
        self.assertCountEqual(labels, ['UV1 – Material', 'UV2 – Material', 'UV1 – NTG 1 – SYN Nachtrag UV1'])
