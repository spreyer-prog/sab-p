from odoo import fields
from odoo.fields import Command
from odoo.tests.common import TransactionCase


class TestSabStandardCommissioningBridge(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for xmlid in (
            "project.group_project_manager",
            "sab_project.group_sab_purchasing",
            "sab_project.group_sab_purchase_approver",
            "sab_project.group_sab_warehouse",
        ):
            cls.env.ref(xmlid).write(
                {"user_ids": [Command.link(cls.env.user.id)]}
            )

        # Der produktive Workflow verlangt mindestens einen tatsächlich aktiven
        # Einkaufsmitarbeiter. Deshalb bildet der Test auch das SAB-P-
        # Mitarbeiterprofil ab und verlässt sich nicht nur auf Superuser-Rechte.
        cls.procurement_user = cls.env["res.users"].sudo().with_context(
            no_reset_password=True
        ).create(
            {
                "name": "Test Einkauf Kommissionierung",
                "login": "test-einkauf-kommissionierung@example.invalid",
                "email": "test-einkauf-kommissionierung@example.invalid",
                "active": True,
                "group_ids": [Command.link(cls.env.ref("base.group_user").id)],
            }
        )
        cls.procurement_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Test Einkauf Kommissionierung",
                "login": "test-einkauf-kommissionierung@example.invalid",
                "email": "test-einkauf-kommissionierung@example.invalid",
                "user_id": cls.procurement_user.id,
                "mobile_access": False,
                "purchasing_access": True,
                "purchase_approval_access": True,
                "warehouse_access": True,
            }
        )
        cls.procurement_profile.action_apply_permissions()

        cls.customer = cls.env["res.partner"].create(
            {"name": "Kunde Odoo-Kommissionierung"}
        )
        cls.supplier = cls.env["sab.supplier"].create(
            {
                "name": "Lieferant Odoo-Kommissionierung",
                "supplier_number": "L-KOM-001",
            }
        )
        cls.project = cls.env["project.project"].create(
            {
                "name": "Projekt Odoo-Kommissionierung",
                "partner_id": cls.customer.id,
            }
        )
        cls.sale_order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "sab_project_id": cls.project.id,
                "sab_calculation_source": "schematic",
            }
        )
        cls.product = cls.env["sab.product"].create(
            {
                "name": "Material Odoo-Kommissionierung",
                "manufacturer_article_number": "KOM-100",
                "product_type": "material",
            }
        )
        cls.supplier_product = cls.env["sab.supplier.product"].create(
            {
                "supplier_id": cls.supplier.id,
                "product_id": cls.product.id,
                "supplier_article_number": "SUP-KOM-100",
                "purchase_price": 15.0,
                "unit": "pcs",
                "packaging_quantity": 1.0,
                "minimum_order_quantity": 1.0,
                "preferred": True,
            }
        )

    def _prepare_received_package(self, *, with_contract=False, cabinet_quantity=1):
        cabinet_heading = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": self.sale_order.id,
                "line_type": "cabinet",
                "description": "UV-KOM-01",
                "quantity": cabinet_quantity,
                "sequence": 10,
            }
        )
        if with_contract:
            # Release a real priced cabinet contract before the procurement fixture.
            # No direct invoice-line creation and no fabricated delivery value.
            self.product.write({'price_mode': 'fixed', 'fixed_purchase_price': 15.0})
            calculation = self.env['sab.calculation.item'].create({
                'name': 'SYN UV-KOM-01', 'quotation_text': 'SYN UV-KOM-01',
                'product_line_ids': [Command.create({
                    'product_id': self.product.id, 'quantity': 6 / cabinet_quantity, 'unit': 'pcs'})],
            })
            Line = self.env['sab.offer.calculation.line']
            Line.create({'order_id': self.sale_order.id, 'calculation_item_id': calculation.id,
                         'quantity': 1, 'sequence': 20})
            Line.create({'order_id': self.sale_order.id, 'line_type': 'cabinet_end', 'sequence': 30})
            self.sale_order.action_sab_release_offer()
            self.assertGreater(self.sale_order.amount_untaxed, 0)
        line_values = {
            "sequence": 10,
            "product_id": self.product.id,
            "odoo_product_id": self.product.odoo_product_id.id,
            "quantity": 6.0,
            "unit": "pcs",
            "supplier_product_id": self.supplier_product.id,
            "unit_purchase_price": 15.0,
        }
        cabinet_bom = self.env["sab.project.bom"].create(
            {
                "name": "STL Odoo-Kommissionierung / UV-KOM-01",
                "order_id": self.sale_order.id,
                "project_id": self.project.id,
                "bom_scope": "cabinet",
                "cabinet_line_id": cabinet_heading.id,
                "line_ids": [(0, 0, line_values)],
            }
        )
        total_bom = self.env["sab.project.bom"].create(
            {
                "name": "STL Odoo-Kommissionierung / GESAMT",
                "order_id": self.sale_order.id,
                "project_id": self.project.id,
                "bom_scope": "total",
                "line_ids": [(0, 0, line_values)],
            }
        )
        total_bom.action_release()
        self.sale_order.write({"state": "sale"})

        wizard = self.env["sab.procurement.package.wizard"].create(
            {
                "order_id": self.sale_order.id,
                "cabinet_bom_ids": [Command.set([cabinet_bom.id])],
            }
        )
        package_action = wizard.action_create_procurement_package()
        package = self.env["sab.project.bom"].browse(package_action["res_id"])
        package.action_release_for_purchase()
        requirement = package.purchase_requirement_ids
        requirement._sab_prepare_order_quantities(force=True)

        purchase_action = requirement.action_create_standard_purchase_orders()
        purchase_order = self.env["purchase.order"].browse(
            purchase_action["domain"][0][2]
        )
        purchase_order.button_confirm()
        if purchase_order.state == "to approve":
            purchase_order.button_approve()
        purchase_order._sab_dispatch_write({
            "sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now(),
        })

        receipt = purchase_order.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state != "cancel"
        )
        receipt.write(
            {
                "sab_supplier_delivery_note_number": "LS-KOM-0001",
                "sab_supplier_delivery_note_date": fields.Date.today(),
            }
        )
        receipt.move_ids.quantity = purchase_order.order_line.product_qty
        receipt.button_validate()
        requirement.invalidate_recordset()
        return cabinet_bom, package, requirement, purchase_order

    def test_received_material_is_commissioned_through_odoo_stock(self):
        # A real native valued input, not a mocked material source.
        self.env.ref('stock.group_stock_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        category = self.env['product.category'].create({
            'name': 'SYN Kommissionierung und Fertigprodukt',
            'property_cost_method': 'average', 'property_valuation': 'periodic'})
        self.product.odoo_product_id.product_tmpl_id.categ_id = category
        cabinet_bom, package, requirement, purchase_order = (
            self._prepare_received_package(with_contract=True)
        )
        self.assertEqual(requirement.project_reserved_quantity, 6.0)
        self.assertEqual(requirement.commissioned_quantity, 0.0)

        package.write({"picking_user_id": self.env.user.id})
        action = package.action_complete_picking()
        commission_pickings = self.env["stock.picking"].search(
            [("id", "in", action["domain"][0][2])]
        )

        self.assertEqual(len(commission_pickings), 1)
        self.assertEqual(commission_pickings.state, "done")
        self.assertTrue(commission_pickings.sab_is_suite_commissioning)
        self.assertEqual(commission_pickings.sab_procurement_bom_id, package)
        self.assertIn(self.project, commission_pickings.sab_project_ids)
        self.assertIn(
            cabinet_bom,
            commission_pickings.sab_source_cabinet_bom_ids,
        )

        requirement.invalidate_recordset()
        package.invalidate_recordset()
        self.assertEqual(requirement.project_reserved_quantity, 0.0)
        self.assertEqual(requirement.commissioned_quantity, 6.0)
        self.assertEqual(requirement.stock_status, "commissioned")
        self.assertEqual(package.picking_state, "done")

        bridge_events = self.env["sab.stock.movement"].search(
            [
                ("purchase_requirement_id", "=", requirement.id),
                ("odoo_bridge_event", "in", ("commission_release", "commission_issue")),
            ]
        )
        self.assertEqual(
            set(bridge_events.mapped("odoo_bridge_event")),
            {"commission_release", "commission_issue"},
        )

        warehouse = purchase_order.picking_type_id.warehouse_id
        stock_quantity = self.product.odoo_product_id.with_context(
            location=warehouse.lot_stock_id.id,
        ).qty_available
        self.assertEqual(stock_quantity, 0.0)

        self.env.ref('stock.group_stock_user').write({'user_ids': [Command.link(self.env.user.id)]})
        if cabinet_bom.state != 'released':
            cabinet_bom.action_release()
        production = self.env['sab.production.order'].browse(
            cabinet_bom.action_create_production_order()['res_id'])
        material_action = production.action_sab_view_dispatch_material()
        self.assertEqual(self.env['sab.purchase.requirement'].search(material_action['domain']), requirement)
        commission_action = production.action_sab_view_dispatch_commissioning()
        self.assertEqual(self.env['stock.move'].search(commission_action['domain']), commission_pickings.move_ids)
        self.assertEqual(self.env['stock.move'].search(commission_action['domain']).mapped('quantity'), [6.0])

        before = production._sab_production_cost_review()
        self.assertFalse(before['review'])
        self.assertEqual((before['required'], before['open'], before['moves']), (1, 0, 1))
        self.assertEqual(before['coverage'], [])
        self.assertAlmostEqual(before['ledger'], sum(bridge_events.filtered(
            lambda row: row.odoo_bridge_event == 'commission_issue').mapped('total_value')))
        self.assertEqual(before['confirmed'], 0)
        if 'value' in commission_pickings.move_ids._fields and commission_pickings.move_ids.is_out:
            self.assertAlmostEqual(before['native'], commission_pickings.move_ids.value)
        else:
            self.assertIsNone(before['native'])
        Entry = self.env['sab.time.entry']
        base = {'project_id': self.project.id, 'production_step_id': production.step_ids[0].id,
                'name': 'Synthetische Fertigungszeit', 'hours': 2.0, 'hourly_cost': 80.0}
        confirmed = Entry.create(dict(base, state='confirmed'))
        draft = Entry.create(dict(base, state='draft', hours=1.0))
        unassigned = Entry.create({'project_id': self.project.id, 'name': 'Nicht zugeordnet',
                                   'hours': 3.0, 'hourly_cost': 80.0, 'state': 'confirmed'})
        after = production._sab_production_cost_review()
        self.assertEqual((after['confirmed'], after['draft'], after['hours'], after['labor']),
                         (1, 1, 2.0, 160.0))
        self.assertEqual(after['native'], before['native'])
        self.assertEqual(after['ledger'], before['ledger'])
        time_action = production.action_sab_view_dispatch_time_entries()
        self.assertEqual(Entry.search(time_action['domain']), confirmed | draft)
        self.assertNotIn(unassigned, Entry.search(time_action['domain']))
        self.assertFalse(time_action['context']['create'])
        self.assertFalse(time_action['context']['edit'])
        self.assertIn('160', production.sab_production_cost_overview)

        # Complete the very same synthetic purchase -> receipt -> commission
        # -> time -> native finished output flow without replacing its resolver.
        self.assertIsNotNone(before['native'])
        self.assertGreater(before['native'], 0.0)
        draft.action_confirm()
        production.step_ids.sorted('sequence')[0].action_done()
        production.step_ids.filtered(lambda step: step.state != 'done').action_skip()
        production.action_sab_finish_and_open_output()
        source, direct = production._sab_finished_output_material_source()
        self.assertEqual(source, commission_pickings.move_ids.location_dest_id)
        self.assertAlmostEqual(direct, before['native'] + 240.0)
        # A confirmed zero-rate time entry still counts as hours, but must
        # not silently understate the valuation. Roll back only this fixture.
        from odoo.exceptions import AccessError, ValidationError
        with self.assertRaisesRegex(ValidationError, 'SYN rollback evidence'), self.env.cr.savepoint():
            missing_entry = Entry.create(dict(base, state='confirmed', hours=1.0, hourly_cost=0.0))
            missing = production._sab_production_cost_review()
            self.assertEqual(missing['hours'], 4.0)
            self.assertIsNone(missing['labor'])
            rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
            own = next(row for row in rows if row['name'] == cabinet_bom.cabinet_line_id.description)
            self.assertEqual(own['actual'], 4.0)
            self.assertIsNone(own['labor'])
            with self.assertRaisesRegex(ValidationError, 'Lohnkosten nicht nachgewiesen'):
                production._sab_finished_output_material_source()
            self.assertTrue(missing_entry.sab_can_record_labor_evidence)
            with self.assertRaises(AccessError):
                missing_entry.with_user(self.env.ref('base.public_user')).action_sab_open_labor_evidence()
            action = missing_entry.action_sab_open_labor_evidence()
            correction = self.env[action['res_model']].with_context(action['context']).create({
                'rate': 75.0, 'reason': 'SYN belegter Satz', 'confirmed': True})
            correction.action_book()
            self.assertEqual((missing_entry.hours, missing_entry.hourly_cost, missing_entry.cost_total), (1.0, 0.0, 0.0))
            self.assertFalse(missing_entry.sab_can_record_labor_evidence)
            evidence = missing_entry._sab_labor_evidence()
            self.assertEqual(evidence.reviewed_by_id, self.env.user)
            self.assertEqual(evidence.amount, 75.0)
            self.assertAlmostEqual(production._sab_finished_output_material_source()[1], direct + 75.0)
            rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
            own = next(row for row in rows if row['name'] == cabinet_bom.cabinet_line_id.description)
            self.assertEqual(own['actual'], 4.0)
            self.assertAlmostEqual(own['labor'], 315.0)
            with self.assertRaises(ValidationError):
                correction.action_book()
            with self.assertRaises(AccessError):
                evidence.write({'amount': 100.0})
            raise ValidationError('SYN rollback evidence')
        # Direct route: document separately proven auxiliary costs without
        # creating a finished output or changing any native valuation.
        with self.assertRaisesRegex(ValidationError, 'SYN rollback direct extra cost'), self.env.cr.savepoint():
            production.action_sab_release_for_dispatch()
            direct_picking = self.env['stock.picking'].browse(production.action_sab_direct_delivery()['res_id'])
            with self.assertRaises(ValidationError):
                production.action_sab_open_direct_costs()
            direct_picking.action_sab_confirm_direct_delivery()
            self.assertEqual(direct_picking.state, 'done')
            self.assertFalse(production._sab_finished_output_move())
            self.assertTrue(production.sab_can_record_direct_costs)
            Move = self.env['stock.move']
            count = Move.search_count([])
            value = direct_picking.move_ids.value
            rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
            own = next(row for row in rows if row['name'] == cabinet_bom.cabinet_line_id.description)
            self.assertAlmostEqual(own['current_direct'], direct)
            self.assertIsNone(own['current_total'])
            with self.assertRaises(AccessError):
                production.with_user(self.env.ref('base.public_user')).action_sab_open_direct_costs()
            action = production.action_sab_open_direct_costs()
            extra = self.env[action['res_model']].with_context(action['context']).create({
                'auxiliary': 25.0, 'other': 5.0, 'reason': 'SYN Zusatzbeleg 1', 'confirmed': True})
            extra.action_book()
            original = production._sab_direct_cost_latest()
            self.assertEqual((original.revision, original.auxiliary, original.other), (1, 25.0, 5.0))
            self.assertEqual(original.delivery_move_id, direct_picking.move_ids)
            with self.assertRaises(ValidationError):
                extra.action_book()
            with self.assertRaises(AccessError):
                original.write({'auxiliary': 1.0})
            rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
            own = next(row for row in rows if row['name'] == cabinet_bom.cabinet_line_id.description)
            self.assertAlmostEqual(own['current_total'], direct + 30.0)
            action = production.action_sab_open_direct_costs()
            correction = self.env[action['res_model']].with_context(action['context']).create({
                'auxiliary': 30.0, 'other': 0.0, 'reason': 'SYN korrigierter Zusatzbeleg', 'confirmed': True})
            correction.action_book()
            latest = production._sab_direct_cost_latest()
            self.assertEqual(latest.previous_id, original)
            self.assertEqual((latest.revision, latest.auxiliary, latest.other), (2, 30.0, 0.0))
            self.assertEqual(original.auxiliary, 25.0)
            self.assertIn('SYN Zusatzbeleg 1', production.sab_direct_cost_status)
            self.assertIn('SYN korrigierter Zusatzbeleg', production.sab_direct_cost_status)
            self.assertEqual(Move.search_count([]), count)
            self.assertEqual(direct_picking.move_ids.value, value)
            self.assertFalse(production._sab_finished_output_move())
            raise ValidationError('SYN rollback direct extra cost')
        Wizard = self.env['sab.finished.output.wizard'].with_context(default_production_id=production.id)
        defaults = Wizard.default_get(['production_id', 'direct_value', 'direct_known', 'cost_status'])
        self.assertTrue(defaults['direct_known'])
        self.assertAlmostEqual(defaults['direct_value'], direct)
        output_wizard = Wizard.create(dict(defaults, category_id=category.id,
            reason='SYN keine weiteren nachgewiesenen Herstellkosten',
            costs_confirmed=True, confirmed=True))
        Move = self.env['stock.move']
        move_count = Move.search_count([])
        self.assertFalse(production.sab_can_record_stored_costs)
        output_wizard.action_book()
        output = production._sab_finished_output_move()
        self.assertTrue(production.sab_can_record_stored_costs)
        self.assertEqual(output.state, 'done')
        self.assertEqual(output.quantity, cabinet_bom.cabinet_line_id.quantity)
        self.assertAlmostEqual(output.value, direct)
        matched = production._sab_finished_cost_reconciliation()
        self.assertEqual(matched['status'], 'matched')
        self.assertAlmostEqual(matched['booked'], direct)
        self.assertAlmostEqual(matched['delta'], 0.0)
        distribution = production._sab_stored_value_distribution()
        self.assertEqual(distribution, {'stock_qty': int(output.quantity), 'delivered_qty': 0,
            'stock_delta': 0.0, 'delivered_delta': 0.0})
        history = production.action_sab_view_finished_value_history()
        self.assertEqual(Move.search(history['domain']), output)
        self.assertFalse(history['context']['edit'])
        with self.assertRaises(AccessError):
            production.with_user(self.env.ref('base.public_user')).action_sab_view_finished_value_history()
        # Review and apply a native value-only correction while the entire
        # unique finished output is still in stock. Roll back this fixture
        # so the existing invoice and late-cost workflow remains unchanged.
        with self.assertRaisesRegex(ValidationError, 'SYN rollback native revaluation'), self.env.cr.savepoint():
            self.env.ref('account.group_account_manager').write({'user_ids': [Command.link(self.env.user.id)]})
            output.product_id.categ_id.with_company(output.company_id).property_valuation = 'periodic'
            action = production.action_sab_open_stored_costs()
            self.env[action['res_model']].with_context(action['context']).create({
                'auxiliary': 25.0, 'other': 5.0, 'reason': 'SYN geprüfter Zusatzbeleg', 'confirmed': True}).action_book()
            production.invalidate_recordset(['sab_can_revalue_finished_stock'])
            self.assertTrue(production.sab_can_revalue_finished_stock)
            with self.assertRaises(AccessError):
                production.with_user(self.env.ref('base.public_user')).action_sab_open_finished_revaluation()
            action = production.action_sab_open_finished_revaluation()
            wizard = self.env[action['res_model']].with_context(action['context']).create({
                'reason': 'SYN Bewertungskorrektur', 'confirmed': False})
            self.assertAlmostEqual(wizard.previous_value, direct)
            self.assertAlmostEqual(wizard.target_value, direct + 30.0)
            with self.assertRaises(ValidationError):
                wizard.action_book()
            Value = self.env['product.value']
            count = Move.search_count([])
            account_count = self.env['account.move'].search_count([])
            with self.assertRaises(AccessError):
                Value.create({'move_id': output.id, 'value': direct + 999.0, 'description': 'SYN Umgehung'})
            wizard.confirmed = True
            wizard.action_book()
            output.invalidate_recordset(['value', 'remaining_qty', 'remaining_value'])
            self.assertAlmostEqual(output.value, direct + 30.0)
            self.assertAlmostEqual(output.remaining_value, direct + 30.0)
            self.assertAlmostEqual(output.sab_finished_value, direct)
            self.assertEqual(output.remaining_qty, output.quantity)
            self.assertEqual(Move.search_count([]), count)
            self.assertEqual(self.env['account.move'].search_count([]), account_count)
            review = Value.search([('move_id', '=', output.id)])
            self.assertEqual(len(review), 1)
            self.assertEqual(review.description, 'SYN Bewertungskorrektur')
            self.assertEqual(review.user_id, self.env.user)
            self.assertAlmostEqual(review.sab_finished_review['previous'], direct)
            with self.assertRaises(AccessError):
                review.write({'value': direct + 99.0})
            with self.assertRaises(AccessError):
                review.unlink()
            with self.assertRaises(ValidationError):
                wizard.action_book()
            self.assertEqual(Value.search([('move_id', '=', output.id)]), review)
            self.assertAlmostEqual(production._sab_stored_value_distribution()['stock_delta'], 0.0)
            rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
            own = next(row for row in rows if row['name'] == cabinet_bom.cabinet_line_id.description)
            self.assertAlmostEqual(own['finished_value'], direct)
            self.assertAlmostEqual(own['native_finished_value'], direct + 30.0)
            self.assertAlmostEqual(own['native_delta'], 0.0)
            production.action_sab_release_for_dispatch()
            revised_delivery = self.env['sab.cabinet.delivery.wizard'].browse(
                production.action_sab_prepare_cabinet_delivery()['res_id'])
            revised_delivery.picking_type_id = warehouse.out_type_id
            revised_delivery.line_ids.quantity = output.quantity
            revised_picking = self.env['stock.picking'].browse(revised_delivery.action_create_delivery_draft()['res_id'])
            revised_picking.action_sab_reserve_cabinets()
            revised_picking.action_sab_book_cabinets()
            self.assertAlmostEqual(revised_picking.move_ids.value, direct + 30.0)
            with self.assertRaises(ValidationError):
                production.action_sab_open_finished_revaluation()
            raise ValidationError('SYN rollback native revaluation')
        self.assertEqual(output.location_id, source)
        self.assertEqual(output.location_dest_id, warehouse.lot_stock_id)
        self.assertEqual(Move.search_count([]), move_count + 1)
        output_wizard.action_book()
        self.assertEqual(production._sab_finished_output_move(), output)
        self.assertEqual(Move.search_count([]), move_count + 1)
        self.assertEqual(requirement.commissioned_quantity, 6.0)
        self.assertEqual(commission_pickings.move_ids.state, 'done')
        self.assertEqual(self.product.odoo_product_id.with_context(
            location=warehouse.lot_stock_id.id).qty_available, 0.0)
        production.action_sab_release_for_dispatch()
        with self.assertRaisesRegex(ValidationError, 'SYN rollback warehouse selection'), self.env.cr.savepoint():
            secondary = self.env['stock.warehouse'].create({
                'name': 'SYN zweites Auslieferungslager', 'code': 'SYNW2',
                'company_id': production.order_id.company_id.id,
                'delivery_steps': 'ship_only'})
            selection = self.env['sab.cabinet.delivery.wizard'].browse(
                production.action_sab_prepare_cabinet_delivery()['res_id'])
            self.assertIn(secondary.out_type_id, selection.eligible_picking_type_ids)
            self.assertEqual(selection.picking_type_id, warehouse.out_type_id)
            self.assertEqual(selection.line_ids.product_id, output.product_id)
            self.assertFalse(any(selection.line_ids.mapped('quantity')))
            selection.picking_type_id = secondary.out_type_id
            selection.action_reload_cabinets()
            self.assertEqual(selection.picking_type_id, secondary.out_type_id)
            selection.picking_type_id = False
            selection.action_reload_cabinets()
            self.assertEqual(selection.picking_type_id, warehouse.out_type_id)
            # The order-wide collective entry must also choose the actual
            # native storage location, not leave the operator with no source.
            collective = self.env['sab.cabinet.delivery.wizard'].browse(
                production.order_id.action_sab_create_order_cabinet_delivery()['res_id'])
            self.assertFalse(collective.production_fixed_id)
            self.assertEqual(collective.picking_type_id, warehouse.out_type_id)
            own = collective.line_ids.filtered(lambda row: row.production_id == production)
            self.assertEqual(own.product_id, output.product_id)
            self.assertFalse(any(collective.line_ids.mapped('quantity')))
            collective.picking_type_id = secondary.out_type_id
            collective.action_reload_cabinets()
            self.assertEqual(collective.picking_type_id, secondary.out_type_id)
            collective.picking_type_id = False
            collective.action_reload_cabinets()
            self.assertEqual(collective.picking_type_id, warehouse.out_type_id)
            # The immutable output movement records the original storage
            # destination, not the current physical warehouse after a transfer.
            transfer = Move.create({
                'product_id': output.product_id.id,
                'product_uom': output.product_uom.id,
                'product_uom_qty': output.quantity,
                'company_id': output.company_id.id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': secondary.lot_stock_id.id,
                'procure_method': 'make_to_stock',
                'origin': 'SYN interner Fertigprodukttransfer',
                **({'name': 'SYN interner Fertigprodukttransfer'} if 'name' in Move._fields else {}),
            })
            transfer._action_confirm(merge=False, create_proc=False)
            transfer._action_assign()
            self.assertEqual(transfer.state, 'assigned')
            self.assertEqual(transfer.quantity, output.quantity)
            transfer.picked = True
            transfer._action_done(cancel_backorder=True)
            self.assertEqual(transfer.state, 'done')
            self.assertEqual(output.location_dest_id, warehouse.lot_stock_id)
            self.assertEqual(output.product_id.with_context(location=warehouse.lot_stock_id.id).qty_available, 0.0)
            self.assertEqual(output.product_id.with_context(location=secondary.lot_stock_id.id).qty_available, output.quantity)
            selection = self.env['sab.cabinet.delivery.wizard'].browse(
                production.action_sab_prepare_cabinet_delivery()['res_id'])
            self.assertEqual(selection.picking_type_id, secondary.out_type_id)
            collective = self.env['sab.cabinet.delivery.wizard'].browse(
                production.order_id.action_sab_create_order_cabinet_delivery()['res_id'])
            self.assertEqual(collective.picking_type_id, secondary.out_type_id)
            own = collective.line_ids.filtered(lambda row: row.production_id == production)
            own.quantity = output.quantity
            transferred_delivery = self.env['stock.picking'].browse(
                collective.action_create_delivery_draft()['res_id'])
            self.assertEqual(transferred_delivery.location_id, secondary.lot_stock_id)
            transferred_delivery.action_sab_reserve_cabinets()
            self.assertEqual(transferred_delivery.state, 'assigned')
            transferred_delivery.action_sab_book_cabinets()
            self.assertEqual(transferred_delivery.state, 'done')
            self.assertEqual(production._sab_finished_output_move(), output)
            self.assertEqual(output.product_id.with_context(location=secondary.lot_stock_id.id).qty_available, 0.0)
            self.assertFalse(production.order_id.invoice_ids)
            raise ValidationError('SYN rollback warehouse selection')
        delivery = self.env['sab.cabinet.delivery.wizard'].browse(
            production.action_sab_prepare_cabinet_delivery()['res_id'])
        self.assertEqual(delivery.line_ids.product_id, output.product_id)
        self.assertEqual(delivery.picking_type_id, warehouse.out_type_id)
        delivery.line_ids.quantity = output.quantity
        picking = self.env['stock.picking'].browse(delivery.action_create_delivery_draft()['res_id'])
        self.assertEqual(picking.move_ids.product_id, output.product_id)
        self.assertEqual(picking.move_ids.sab_dispatch_production_id, production)
        picking.action_sab_reserve_cabinets()
        self.assertEqual(picking.state, 'assigned')
        picking.action_sab_book_cabinets()
        self.assertEqual(picking.state, 'done')
        self.assertAlmostEqual(picking.move_ids.value, output.value)
        self.assertEqual(output.product_id.with_context(location=warehouse.lot_stock_id.id).qty_available, 0.0)
        self.assertEqual(requirement.commissioned_quantity, 6.0)
        self.assertFalse(production.order_id.invoice_ids)

        # A late time entry changes the actual direct cost, not the booked
        # stock value. Open time is not a complete cost basis.
        late = Entry.create(dict(base, state='draft', hours=1.0))
        pending = production._sab_finished_cost_reconciliation()
        self.assertEqual(pending['status'], 'current_missing')
        self.assertIsNone(pending['current'])
        late.action_confirm()
        changed = production._sab_finished_cost_reconciliation()
        self.assertEqual(changed['status'], 'changed')
        self.assertAlmostEqual(changed['booked'], direct)
        self.assertAlmostEqual(changed['current'], direct + 80.0)
        self.assertAlmostEqual(changed['delta'], 80.0)
        rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
        own = next(row for row in rows if row['name'] == cabinet_bom.cabinet_line_id.description)
        self.assertEqual(own['cost_reconciliation'], changed)
        self.assertAlmostEqual(own['finished_value'], direct)
        self.assertAlmostEqual(own['current_direct'], direct + 80.0)
        self.assertAlmostEqual(own['current_total'], direct + 80.0)
        self.assertAlmostEqual(output.value, direct)
        self.assertAlmostEqual(picking.move_ids.value, direct)
        self.assertFalse(production.order_id.invoice_ids)

        # A later missing cost may be documented, but never changes the
        # original hours, finished receipt or delivery valuation.
        missing_late = Entry.create(dict(base, state='confirmed', hours=1.0, hourly_cost=0.0))
        self.assertEqual(production._sab_finished_cost_reconciliation()['status'], 'current_missing')
        action = missing_late.action_sab_open_labor_evidence()
        correction = self.env[action['res_model']].with_context(action['context']).create({
            'rate': 60.0, 'reason': 'SYN späterer Kostennachweis', 'confirmed': True})
        correction.action_book()
        revised = production._sab_finished_cost_reconciliation()
        self.assertEqual(revised['status'], 'changed')
        self.assertAlmostEqual(revised['delta'], 140.0)
        self.assertEqual((missing_late.hours, missing_late.hourly_cost, missing_late.cost_total), (1.0, 0.0, 0.0))
        self.assertAlmostEqual(output.value, direct)
        self.assertAlmostEqual(picking.move_ids.value, direct)

        # Supplementary costs of the stored route can be corrected separately.
        # Neither the original receipt nor the actual outgoing value is rewritten.
        before_count = Move.search_count([])
        with self.assertRaises(ValidationError):
            production.action_sab_open_direct_costs()
        with self.assertRaises(AccessError):
            production.with_user(self.env.ref('base.public_user')).action_sab_open_stored_costs()
        action = production.action_sab_open_stored_costs()
        self.assertTrue(action['context']['default_stored'])
        self.assertEqual(action['context']['default_expected_revision'], 0)
        self.assertEqual(action['context']['default_auxiliary'], 0.0)
        extra = self.env[action['res_model']].with_context(action['context']).create({
            'auxiliary': 25.0, 'other': 5.0, 'reason': 'SYN Lagerzusatzbeleg 1', 'confirmed': True})
        extra.action_book()
        original = production._sab_direct_cost_latest(stored=True)
        self.assertEqual(original.output_move_id, output)
        self.assertFalse(original.delivery_move_id)
        self.assertEqual((original.revision, original.auxiliary, original.other), (1, 25.0, 5.0))
        with self.assertRaises(ValidationError):
            extra.action_book()
        action = production.action_sab_open_stored_costs()
        self.assertEqual(action['context']['default_auxiliary'], 25.0)
        correction = self.env[action['res_model']].with_context(action['context']).create({
            'auxiliary': 15.0, 'other': 5.0, 'reason': 'SYN Lagerzusatzbeleg 2', 'confirmed': True})
        correction.action_book()
        latest = production._sab_direct_cost_latest(stored=True)
        self.assertEqual(latest.previous_id, original)
        self.assertEqual(original.auxiliary, 25.0)
        self.assertIn('SYN Lagerzusatzbeleg 1', production.sab_stored_cost_status)
        self.assertIn('SYN Lagerzusatzbeleg 2', production.sab_stored_cost_status)
        rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
        own = next(row for row in rows if row['name'] == cabinet_bom.cabinet_line_id.description)
        self.assertAlmostEqual(own['finished_value'], direct)
        self.assertAlmostEqual(own['current_total'], direct + 160.0)
        self.assertAlmostEqual(own['total_delta'], 160.0)
        history = production.action_sab_view_finished_value_history()
        self.assertEqual(Move.search(history['domain']), output | picking.move_ids)
        distribution = production._sab_stored_value_distribution()
        self.assertEqual(distribution, {'stock_qty': 0, 'delivered_qty': int(output.quantity),
            'stock_delta': 0.0, 'delivered_delta': 160.0})
        production.invalidate_recordset(['sab_stored_cost_status', 'sab_can_record_stored_costs'])
        self.assertIn('Rechnerische Wertabweichung', production.sab_stored_cost_status)
        self.assertAlmostEqual(output.value, direct)
        self.assertAlmostEqual(picking.move_ids.value, direct)
        self.assertEqual(Move.search_count([]), before_count)
        self.assertFalse(production.order_id.invoice_ids)

        # The very same priced contract, native purchase, receipt, material issue,
        # time booking, finished-product receipt and customer delivery reaches
        # a native posted customer invoice. Never send it outside the test DB.
        self.env.ref('account.group_account_invoice').write({'user_ids': [Command.link(self.env.user.id)]})
        order = production.order_id
        company = order.company_id
        Account = self.env['account.account'].sudo().with_company(company)
        income = Account.search([('company_ids', 'in', company.ids), ('account_type', '=', 'income')], limit=1)
        if not income:
            income = Account.create({'name': 'SYN Kommissionierung Erlöse', 'code': 'SBPK8401',
                'account_type': 'income', 'company_ids': [Command.set(company.ids)]})
        receivable = Account.search([('company_ids', 'in', company.ids),
            ('account_type', '=', 'asset_receivable')], limit=1)
        if not receivable:
            receivable = Account.create({'name': 'SYN Kommissionierung Forderungen', 'code': 'SBPK1411',
                'account_type': 'asset_receivable', 'reconcile': True,
                'company_ids': [Command.set(company.ids)]})
        Journal = self.env['account.journal'].sudo().with_company(company)
        if not Journal.search([('company_id', '=', company.id), ('type', '=', 'sale')], limit=1):
            Journal.create({'name': 'SYN Kommissionierung Rechnungen', 'code': 'SBPK',
                'type': 'sale', 'company_id': company.id, 'default_account_id': income.id})
        order.partner_invoice_id.sudo().with_company(company).property_account_receivable_id = receivable
        contract = order.order_line.filtered(lambda row: not row.display_type)
        self.assertTrue(contract)
        contract.product_id.product_tmpl_id.sudo().with_company(company).write({
            'property_account_income_id': income.id, 'invoice_policy': 'order'})
        self.assertFalse(order.invoice_ids)
        bill = self.env['account.move'].browse(picking.action_sab_invoice_picking()['res_id'])
        self.assertEqual(bill.state, 'draft')
        self.assertEqual(bill.sab_invoice_cabinet_picking_id, picking)
        self.assertEqual(bill.invoice_line_ids.sale_line_ids, contract)
        self.assertAlmostEqual(bill.amount_untaxed, order.amount_untaxed, places=2)
        self.assertEqual(bill.delivery_date, picking._sab_booked_delivery_day())
        bill.action_post()
        self.assertEqual(bill.state, 'posted')
        self.assertEqual(picking.action_sab_invoice_picking()['res_id'], bill.id)
        self.assertEqual(order.invoice_ids, bill)
        self.assertEqual(picking.action_sab_open_existing_delivery_invoice()['res_id'], bill.id)
        self.assertEqual(requirement.commissioned_quantity, 6.0)
        self.assertAlmostEqual(output.value, direct)
        self.assertAlmostEqual(picking.move_ids.value, direct)

    def test_fifo_partial_finished_value_correction_keeps_delivered_value(self):
        from odoo.exceptions import ValidationError
        for group in ('stock.group_stock_manager', 'account.group_account_manager'):
            self.env.ref(group).write({'user_ids': [Command.link(self.env.user.id)]})
        category = self.env['product.category'].create({
            'name': 'SYN FIFO Teilversand', 'property_cost_method': 'fifo', 'property_valuation': 'periodic'})
        self.product.odoo_product_id.product_tmpl_id.categ_id = category
        cabinet, package, requirement, purchase = self._prepare_received_package(
            with_contract=True, cabinet_quantity=2)
        package.write({'picking_user_id': self.env.user.id})
        package.action_complete_picking()
        if cabinet.state != 'released':
            cabinet.action_release()
        production = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
        self.env['sab.time.entry'].create({
            'project_id': self.project.id, 'production_step_id': production.step_ids[0].id,
            'name': 'SYN FIFO Lohn', 'hours': 2.0, 'hourly_cost': 80.0, 'state': 'confirmed'})
        production.step_ids.sorted('sequence')[0].action_done()
        production.step_ids.filtered(lambda step: step.state != 'done').action_skip()
        production.action_sab_finish_and_open_output()
        wizard = self.env['sab.finished.output.wizard'].with_context(default_production_id=production.id)
        defaults = wizard.default_get(['production_id', 'direct_value', 'direct_known', 'cost_status'])
        self.assertTrue(defaults['direct_known'])
        direct = defaults['direct_value']
        wizard.create(dict(defaults, category_id=category.id, reason='SYN FIFO Zusatzkosten null',
                           costs_confirmed=True, confirmed=True)).action_book()
        output = production._sab_finished_output_move()
        self.assertEqual(output.quantity, 2)
        production.action_sab_release_for_dispatch()
        warehouse = purchase.picking_type_id.warehouse_id

        def deliver_one():
            delivery = self.env['sab.cabinet.delivery.wizard'].browse(
                production.action_sab_prepare_cabinet_delivery()['res_id'])
            delivery.picking_type_id = warehouse.out_type_id
            delivery.line_ids.quantity = 1
            picking = self.env['stock.picking'].browse(delivery.action_create_delivery_draft()['res_id'])
            picking.action_sab_reserve_cabinets()
            picking.action_sab_book_cabinets()
            self.assertEqual(picking.state, 'done')
            return picking.move_ids

        first = deliver_one()
        self.assertAlmostEqual(first.value, direct / 2)
        action = production.action_sab_open_stored_costs()
        self.env[action['res_model']].with_context(action['context']).create({
            'auxiliary': 30.0, 'other': 0.0, 'reason': 'SYN Zusatzbeleg', 'confirmed': True}).action_book()
        before = production._sab_stored_value_distribution()
        self.assertEqual(before, {'stock_qty': 1, 'delivered_qty': 1,
                                  'stock_delta': 15.0, 'delivered_delta': 15.0})
        action = production.action_sab_open_finished_revaluation()
        review = self.env[action['res_model']].with_context(action['context']).create({
            'reason': 'SYN FIFO Teilkorrektur', 'confirmed': True})
        self.assertEqual((review.stock_qty, review.stock_delta, review.delivered_delta), (1, 15.0, 15.0))
        accounts = self.env['account.move'].search_count([])
        moves = self.env['stock.move'].search_count([])
        review.action_book()
        self.assertAlmostEqual(output.value, direct + 30.0)
        self.assertAlmostEqual(output.remaining_value, (direct + 30.0) / 2)
        self.assertAlmostEqual(output.sab_finished_value, direct)
        self.assertAlmostEqual(first.value, direct / 2)
        self.assertEqual(self.env['account.move'].search_count([]), accounts)
        self.assertEqual(self.env['stock.move'].search_count([]), moves)
        self.assertEqual(production._sab_stored_value_distribution(),
                         {'stock_qty': 1, 'delivered_qty': 1, 'stock_delta': 0.0, 'delivered_delta': 15.0})
        with self.assertRaises(ValidationError):
            review.action_book()
        second = deliver_one()
        self.assertAlmostEqual(second.value, (direct + 30.0) / 2)
        self.assertAlmostEqual(first.value, direct / 2)
        self.assertEqual(production._sab_stored_value_distribution(),
                         {'stock_qty': 0, 'delivered_qty': 2, 'stock_delta': 0.0, 'delivered_delta': 15.0})
        rows = production.order_id._sab_cabinet_evaluation_rows(production.order_id)
        own = next(row for row in rows if row['name'] == cabinet.cabinet_line_id.description)
        self.assertAlmostEqual(own['native_delta'], 15.0)
        self.assertEqual((own['stock_qty'], own['delivered_qty']), (0, 2))
        self.assertEqual((own['stock_delta'], own['delivered_delta']), (0.0, 15.0))
        self.assertEqual(own['finance_review'], 'Kaufmännische Prüfung offen')
        navigation = production.order_id.action_sab_cabinet_evaluation_productions()
        self.assertEqual(navigation['res_model'], 'sab.production.order')
        self.assertIn(production, self.env['sab.production.order'].search(navigation['domain']))
        self.assertFalse(navigation['context']['create'])
        with self.assertRaises(ValidationError):
            production.action_sab_open_finished_revaluation()

        # Posted product lines and company closing accounts are different scopes.
        from odoo.exceptions import AccessError
        self.assertTrue(production.sab_can_open_finished_finance)
        company = production.order_id.company_id
        Account = self.env['account.account'].with_company(company)
        valuation = Account.create({'name': 'SYN FIFO Bestandskonto', 'code': '9904471',
            'account_type': 'asset_current', 'company_ids': [Command.set(company.ids)]})
        variation = Account.create({'name': 'SYN FIFO Bestandsveränderung', 'code': '9904472',
            'account_type': 'expense', 'company_ids': [Command.set(company.ids)]})
        valuation.account_stock_variation_id = variation
        category.with_company(company).property_stock_valuation_account_id = valuation
        journal = self.env['account.journal'].with_company(company).create({
            'name': 'SYN FIFO Finanzabgleich', 'code': 'SF447', 'type': 'general', 'company_id': company.id})

        def evidence(product, *, post):
            document = self.env['account.move'].with_company(company).create({
                'move_type': 'entry', 'journal_id': journal.id, 'company_id': company.id,
                'date': fields.Date.today(), 'line_ids': [
                    Command.create({'name': 'SYN Bestand', 'account_id': valuation.id,
                        'product_id': product.id, 'debit': 15.0, 'credit': 0.0}),
                    Command.create({'name': 'SYN Gegenkonto', 'account_id': variation.id,
                        'debit': 0.0, 'credit': 15.0})]})
            if post:
                document.action_post()
            return document

        posted = evidence(output.product_id, post=True)
        other = evidence(self.product.odoo_product_id, post=True)
        draft = evidence(output.product_id, post=False)
        original_count = self.env['account.move'].search_count([])
        exact = production.action_sab_view_finished_finance()
        self.assertEqual(exact['res_model'], 'account.move.line')
        self.assertEqual(exact['context']['allowed_company_ids'], company.ids)
        self.assertFalse(exact['context']['create'])
        exact_lines = self.env['account.move.line'].search(exact['domain'])
        self.assertEqual(exact_lines & posted.line_ids, posted.line_ids.filtered(lambda line: line.product_id == output.product_id))
        self.assertFalse(exact_lines & (other | draft).line_ids)
        aggregate = production.action_sab_view_finished_accounts()
        aggregate_lines = self.env['account.move.line'].search(aggregate['domain'])
        self.assertTrue(posted.line_ids <= aggregate_lines)
        self.assertTrue(other.line_ids <= aggregate_lines)
        self.assertFalse(draft.line_ids & aggregate_lines)
        self.assertEqual(self.env['account.move'].search_count([]), original_count)
        self.assertEqual(production._sab_stored_value_distribution(),
                         {'stock_qty': 0, 'delivered_qty': 2, 'stock_delta': 0.0, 'delivered_delta': 15.0})
        with self.assertRaises(AccessError):
            production.with_user(self.procurement_user).action_sab_view_finished_finance()
        with self.assertRaises(AccessError):
            production.with_user(self.procurement_user).action_sab_view_finished_accounts()

        self.assertTrue(production.sab_can_review_finished_finance)
        finance_action = production.action_sab_open_finished_finance_review()
        Review = self.env[finance_action['res_model']].with_context(finance_action['context'])
        review = Review.create({'decision': 'correction_required', 'reason': 'SYN Klärung', 'confirmed': True})
        stale = Review.create({'decision': 'correction_required', 'reason': 'SYN veraltet', 'confirmed': True})
        self.assertEqual(review.delivered_delta, 15.0)
        review.action_book()
        own = next(row for row in production.order_id._sab_cabinet_evaluation_rows(production.order_id)
                   if row['name'] == cabinet.cabinet_line_id.description)
        self.assertEqual(own['finance_review'], 'Korrektur in der Buchhaltung erforderlich')
        self.assertEqual(own['delivered_delta'], 15.0)
        with self.assertRaises(ValidationError):
            stale.action_book()
        finance_action = production.action_sab_open_finished_finance_review()
        Review = self.env[finance_action['res_model']].with_context(finance_action['context'])
        expense = posted.line_ids.filtered(lambda line: line.account_id == variation)
        draft_expense = draft.line_ids.filtered(lambda line: line.account_id == variation)
        bad = Review.create({'decision': 'corrected', 'reason': 'SYN Entwurf', 'confirmed': True,
                             'line_ids': [Command.set(draft_expense.ids)]})
        with self.assertRaises(ValidationError):
            bad.action_book()
        good = Review.create({'decision': 'corrected', 'reason': 'SYN gebuchte Klärung', 'confirmed': True,
                              'line_ids': [Command.set(expense.ids)]})
        good.action_book()
        records = production._sab_finance_review_records()
        self.assertEqual(records.mapped('revision'), [2, 1])
        self.assertEqual(records[0].evidence['lines'][0]['id'], expense.id)
        self.assertEqual(records[0].decision, 'corrected')
        self.assertIn('Aktuelle dokumentierte Prüfentscheidung', production.sab_finished_finance_review_status)
        own = next(row for row in production.order_id._sab_cabinet_evaluation_rows(production.order_id)
                   if row['name'] == cabinet.cabinet_line_id.description)
        self.assertEqual(own['finance_review'], 'Korrektur bereits gebucht und geprüft')
        self.assertEqual(own['delivered_delta'], 15.0)
        html = str(production.order_id.sab_cabinet_evaluation_html)
        self.assertIn('Fertigproduktbestand und kaufmännischer Prüfstand', html)
        self.assertIn('Korrektur bereits gebucht und geprüft', html)
        with self.assertRaises(AccessError):
            records[0].write({'reason': 'SYN unzulässig'})
        with self.assertRaises(AccessError):
            production.with_user(self.procurement_user).action_sab_open_finished_finance_review()
        self.assertEqual(self.env['account.move'].search_count([]), original_count)
        self.assertEqual(production._sab_stored_value_distribution(),
                         {'stock_qty': 0, 'delivered_qty': 2, 'stock_delta': 0.0, 'delivered_delta': 15.0})

    def test_receipt_creates_project_assignment_list_from_done_quantity(self):
        cabinet_bom, package, requirement, purchase_order = (
            self._prepare_received_package()
        )
        receipt = purchase_order.picking_ids.filtered(
            lambda picking: picking.state == "done"
            and picking.picking_type_id.code == "incoming"
        )
        self.assertEqual(len(receipt), 1)
        self.assertEqual(receipt.sab_receipt_assignment_list_count, 1)
        assignment = receipt.sab_receipt_assignment_list_ids
        self.assertEqual(assignment.picking_id, receipt)
        self.assertEqual(len(assignment.line_ids), 1)
        line = assignment.line_ids
        self.assertEqual(line.purchase_requirement_id, requirement)
        self.assertEqual(line.project_id, self.project)
        self.assertEqual(line.source_cabinet_bom_id, cabinet_bom)
        self.assertEqual(line.procurement_bom_id, package)
        self.assertEqual(line.quantity_received, 6.0)
        self.assertEqual(line.quantity_project, 6.0)
        self.assertEqual(line.quantity_free_stock, 0.0)
        self.assertEqual(line.supplier_article_number, "SUP-KOM-100")
