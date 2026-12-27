"""One rollback-only Odoo case. All records originate from the same synthetic quotation."""
from lxml import etree

from odoo import Command, fields
from odoo.exceptions import ValidationError

from .material_xrechnung import assert_xrechnung, prepare_xrechnung


def run_quote_to_commissioned_output_xrechnung(self):
    """UV1 gets an extra, UV2 keeps its quote. Only completed output is delivered."""
    for xmlid in ('project.group_project_manager', 'stock.group_stock_manager', 'account.group_account_invoice'):
        self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
    prepare_xrechnung(self, self.partner)

    # 2 cabinets, each with 3 assemblies of 2 parts. Confirm through the sales action.
    order = self.env['sale.order'].create({
        'partner_id': self.partner.id, 'sab_project_id': self.project.id,
        'sab_calculation_source': 'schematic', 'sab_additional_order_factor': 1.2,
        'client_order_ref': 'SYN-KUNDENAUFTRAG-UV1-UV2',
    })
    for offset, label in ((0, 'UV1'), (100, 'UV2')):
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
                     {'UV1': 6, 'UV2': 6})
    first = cabinets.filtered(lambda b: b.cabinet_line_id.description == 'UV1')
    main = self.supplier_product(self.product)
    addition = self.env['sab.supplier.product'].create({
        'supplier_id': main.supplier_id.id, 'product_id': self.replacement.id,
        'supplier_article_number': 'SYN-UV1-NTG', 'purchase_price': 17,
    })
    cabinets.line_ids.write({'supplier_product_id': main.id, 'unit_purchase_price': 10})
    package = self.package(order, cabinets)
    package.action_release_for_purchase()
    baseline = (package.sab_material_calculated_ek, package.sab_material_technical_ek)
    self.assertEqual(baseline, (120, 120))

    # Additional material belongs to the first cabinet and one accepted revision.
    extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
    extra.write({'package_usage': 'project_ntg', 'cabinet_id': first.id,
                 'article_id': addition.id, 'quantity': 2, 'price_unit': 17,
                 'reason': 'SYN zusätzlicher Bedarf UV1'})
    extra.action_add()
    source = extra.result_requirement_id.bom_line_id
    self.assertEqual(source.source_cabinet_bom_id, first)
    review = order.sab_purchase_ntg_open_review_id
    manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
    manual.write({'description': 'SYN Nachtrag UV1', 'work_minutes': 15})
    manual.action_apply()
    review.write({'sab_purchase_ntg_approval_reference': 'SYN schriftlich beauftragter Nachtrag UV1'})
    review.action_sab_purchase_ntg_approve_customer()
    self.assertEqual(order.amount_untaxed, original_net)
    self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
    self.assertEqual(package.sab_material_current_ek, 154)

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
            line.delivery_qty = qty if line.product_id == self.product.odoo_product_id else line.open_qty
        entry.action_book()
        self.env.invalidate_all()
        self.assertAlmostEqual(sum(demands.mapped('project_reserved_quantity')), 6 if sequence == 1 else 14)
    self.assertFalse(purchase.invoice_ids)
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
    self.assertEqual(len(outputs), 2)
    self.assertEqual(sum(demands.mapped('commissioned_quantity')), 14)

    # Use the actual finished products. No inventory adjustment or synthetic finished stock.
    jobs = self.env['sab.production.order'].search([('order_id', '=', order.id)])
    self.assertEqual(len(jobs), 2)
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
        jobs.action_sab_prepare_selected_cabinets()
    contract = order.order_line.filtered(lambda r: not r.display_type)
    supplement = review.order_line.filtered(
        lambda r: r.sab_calculation_source_line_id == source.sab_purchase_ntg_selected_line_id)
    self.assertEqual(len(supplement), 1)
    income = self._ntg_invoice_accounts(order)
    (contract | supplement).product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
        'property_account_income_id': income.id, 'invoice_policy': 'order'})
    final = self.env['account.move'].browse(picking.action_sab_invoice_delivered_order()['res_id'])
    self.assertEqual(final.invoice_line_ids.sale_line_ids, contract | supplement)
    self.assertAlmostEqual(final.amount_untaxed, original_net + review.sab_purchase_ntg_approved_net, places=2)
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
    self.assertCountEqual(labels, ['UV1 – Material', 'UV2 – Material', 'UV1 – NTG 1 – SYN Nachtrag UV1'])
