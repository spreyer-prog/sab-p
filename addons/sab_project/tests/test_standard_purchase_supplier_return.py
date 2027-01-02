from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import Form

from .test_standard_purchase_bridge import TestSabStandardPurchaseBridge


class TestSabStandardPurchaseSupplierReturn(TestSabStandardPurchaseBridge):
    # Reuse the proven integrated setup/helpers without executing the six
    # purchase-bridge scenarios a second time in this dedicated regression class.
    test_total_bom_release_is_enough_for_procurement_handover = None
    test_requirement_creates_real_odoo_purchase_order = None
    test_supplier_confirmation_deviation_requires_approval = None
    test_standard_purchase_partial_receipt_creates_backorder = None
    test_three_way_mismatch_requires_current_explicit_approval = None
    test_standard_purchase_receipt_and_vendor_bill_flow = None

    def test_standard_purchase_supplier_return_reopens_requirement(self):
        _cabinet, _total, _package, requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        receipt = self._receive_full_purchase_order(
            purchase_order,
            "LS-RETURN-0001",
        )

        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertEqual(requirement.state, "received")
        self.assertEqual(requirement.stock_status, "received")
        self.assertEqual(requirement.project_reserved_quantity, 6.0)
        self.assertEqual(requirement.shortage_quantity, 0.0)

        return_form = Form(
            self.env["stock.return.picking"].with_context(
                active_ids=receipt.ids,
                active_id=receipt.id,
                active_model="stock.picking",
            )
        )
        return_wizard = return_form.save()
        self.assertEqual(len(return_wizard.product_return_moves), 1)
        return_wizard.product_return_moves.write(
            {
                "quantity": 2.0,
                "to_refund": True,
            }
        )
        # Synthetic fault injection: the originating completed receipt no
        # longer has its original requirement. The wizard must not infer it
        # from the current purchase line, and the savepoint restores the test.
        original_move = receipt.move_ids
        before_pickings = purchase_order.picking_ids
        before_events = self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', original_move.id)])
        # Catch the wizard error inside the synthetic fault-injection scope.
        # Its own transaction boundary must remove even an unlinked native return.
        return_domain = [('return_id', '=', receipt.id)]
        return_count = self.env['stock.picking'].search_count(return_domain)
        with self.env.cr.savepoint():
            original_move.write({'sab_purchase_requirement_id': False})
            with self.assertRaisesRegex(ValidationError, 'Retourenzuordnung'):
                return_wizard.action_create_returns()
            self.env.invalidate_all()
            self.assertEqual(self.env['stock.picking'].search_count(return_domain), return_count)
            original_move.write({'sab_purchase_requirement_id': requirement.id})
        self.assertEqual(original_move.sab_purchase_requirement_id, requirement)
        self.assertEqual(purchase_order.picking_ids, before_pickings)
        self.assertEqual(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', original_move.id)]), before_events)

        line = purchase_order.order_line
        allocation = line._sab_allocation_rows()
        self.assertEqual(len(allocation), 1)
        with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('DELETE FROM sab_purchase_material_allocation WHERE id = %s', [allocation.id])
            self.env.invalidate_all(flush=False)
            return_wizard.action_create_returns()
        self.env.invalidate_all(flush=False)
        self.assertEqual(purchase_order.picking_ids, before_pickings)
        self.assertEqual(line._sab_allocation_rows(), allocation)
        self.assertEqual(original_move.quantity, 6.0)
        self.assertEqual(requirement.project_reserved_quantity, 6.0)

        # A new tracked receipt may never fall back to a guessed project
        # share when its original allocation evidence is missing. Fault
        # injection is confined to this synthetic transaction/savepoint.
        self.assertTrue(line.sab_material_allocation_tracked)
        receipt_event = before_events.filtered(lambda row: row.odoo_bridge_event == 'receipt')
        self.assertEqual(len(receipt_event), 1)
        self.assertTrue(receipt_event.sab_receipt_allocation_known)
        with self.assertRaisesRegex(ValidationError, 'nachgewiesene Lagerzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('UPDATE sab_stock_movement SET sab_receipt_allocation_known = FALSE WHERE id = %s', [receipt_event.id])
            self.env.invalidate_all(flush=False)
            return_wizard.action_create_returns()
        self.env.invalidate_all(flush=False)
        self.assertTrue(receipt_event.sab_receipt_allocation_known)
        self.assertEqual(purchase_order.picking_ids, before_pickings)
        self.assertEqual(line.qty_received, 6.0)
        self.assertEqual(requirement.project_reserved_quantity, 6.0)

        action = return_wizard.action_create_returns()
        return_picking = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(len(return_picking.move_ids), 1)

        # An unfinished native return must never be treated as an open
        # replacement receipt, or trigger a second purchase.
        before_return = purchase_order.picking_ids
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            purchase_order.action_sab_recover_receipt()
        self.assertEqual(purchase_order.picking_ids, before_return)

        return_move = return_picking.move_ids
        self.assertEqual(return_move.sab_purchase_requirement_id, requirement)
        self.assertEqual(return_move.sab_project_id, requirement.project_id)
        self.assertEqual(return_move.sab_procurement_bom_id, requirement.bom_id)
        self.assertEqual(
            return_move.sab_source_cabinet_bom_id,
            requirement.source_cabinet_bom_id,
        )

        return_picking.move_line_ids.write({"quantity": 2.0})
        return_picking.move_ids.picked = True
        for method in ('button_validate', '_action_done'):
            with self.subTest(method=method):
                with self.assertRaisesRegex(ValidationError, 'nachgewiesene Lagerzuordnung'), self.env.cr.savepoint():
                    self.env.flush_all()
                    self.env.cr.execute('UPDATE sab_stock_movement SET sab_receipt_allocation_known = FALSE WHERE id = %s', [receipt_event.id])
                    self.env.invalidate_all(flush=False)
                    getattr(return_picking, method)()
                self.env.invalidate_all(flush=False)
                self.assertTrue(receipt_event.sab_receipt_allocation_known)
                self.assertNotEqual(return_picking.state, 'done')
                self.assertEqual(line.qty_received, 6.0)
                self.assertEqual(requirement.project_reserved_quantity, 6.0)
                self.assertFalse(self.env['sab.stock.movement'].search([
                    ('odoo_stock_move_id', '=', return_move.id)]))
        # A direct booking entry must independently enforce the original
        # allocation, even after the wizard has correctly prepared the return.
        with self.assertRaisesRegex(ValidationError, 'Retourenzuordnung'), self.env.cr.savepoint():
            return_move.write({'sab_project_id': False})
            return_picking.button_validate()
        self.assertNotEqual(return_picking.state, 'done')
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertFalse(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', return_move.id)]))
        self.assertEqual(return_move.sab_project_id, requirement.project_id)
        with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('DELETE FROM sab_purchase_material_allocation WHERE id = %s', [allocation.id])
            self.env.invalidate_all(flush=False)
            return_picking.button_validate()
        self.env.invalidate_all(flush=False)
        self.assertNotEqual(return_picking.state, 'done')
        self.assertEqual(line.qty_received, 6.0)
        self.assertEqual(requirement.project_reserved_quantity, 6.0)
        self.assertFalse(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', return_move.id)]))
        # A newly prepared return may lose its direct native PO link.
        # Its verified original completed move is still authoritative.
        return_move.write({'purchase_line_id': False})
        self.assertFalse(return_move.purchase_line_id)
        # Native stock access alone is insufficient even before the direct
        # purchase line is restored from the booked source movement.
        from unittest.mock import patch
        from odoo import Command
        from odoo.exceptions import AccessError

        native_user = self.env['res.users'].sudo().create({
            'name': 'Synthetische native Lagerrolle ohne SAB-P',
            'login': 'native-return-without-sab@example.invalid',
            'company_id': self.env.company.id,
            'company_ids': [Command.set([self.env.company.id])],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                      self.env.ref('stock.group_stock_user').id])],
        })
        restricted = return_picking.with_user(native_user)
        for method in ('button_validate', '_action_done'):
            with self.subTest(method=method):
                with self.assertRaisesRegex(AccessError, 'SAB-P-Wareneingänge'):
                    getattr(restricted, method)()
                self.env.invalidate_all()
                self.assertFalse(return_move.purchase_line_id)
                self.assertNotEqual(return_picking.state, 'done')
                self.assertEqual(line.qty_received, 6.0)

        # Simulate an inherited automatic credit hook in both actual native
        # picking entry points. Even sudo must remain inside the bill gate.
        def automatic_credit(picking):
            picking.env['account.move'].sudo().create({'move_type': 'in_refund'})

        before_invoices = purchase_order.invoice_ids
        for method in ('button_validate', '_action_done'):
            with self.subTest(method=method):
                with patch.object(type(return_picking), '_sab_check_receipt_booking_role', automatic_credit):
                    with self.assertRaisesRegex(ValidationError, 'bitte separat'):
                        getattr(return_picking, method)()
                self.env.invalidate_all()
                self.assertFalse(return_move.purchase_line_id)
                self.assertNotEqual(return_picking.state, 'done')
                self.assertEqual(line.qty_received, 6.0)
                self.assertEqual(purchase_order.invoice_ids, before_invoices)
                self.assertFalse(self.env['sab.stock.movement'].search([
                    ('odoo_stock_move_id', '=', return_move.id)]))

        # Force an error after the real return bridge has written its journal.
        # No outer test savepoint may conceal a partially completed booking.
        bridge = type(return_picking)._sab_bridge_done_purchase_move
        def fail_after_ledger(picking, move):
            result = bridge(picking, move)
            if move.id == return_move.id:
                raise ValidationError('synthetic late return failure')
            return result

        for method in ('button_validate', '_action_done'):
            with self.subTest(late_error=method):
                with patch.object(type(return_picking), '_sab_bridge_done_purchase_move', fail_after_ledger):
                    with self.assertRaisesRegex(ValidationError, 'synthetic late return failure'):
                        getattr(return_picking, method)()
                self.env.invalidate_all()
                self.assertFalse(return_move.purchase_line_id)
                self.assertNotEqual(return_picking.state, 'done')
                self.assertEqual(line.qty_received, 6.0)
                self.assertEqual(requirement.project_reserved_quantity, 6.0)
                self.assertFalse(self.env['sab.stock.movement'].search([
                    ('odoo_stock_move_id', '=', return_move.id)]))

        # With the proper SAB-P role, the unchanged return booking restores
        # the link and creates no credit note.
        return_picking.button_validate()
        self.assertEqual(purchase_order.invoice_ids, before_invoices)
        self.assertEqual(return_move.purchase_line_id, line)
        self.assertEqual(original_move.purchase_line_id, line)

        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(return_picking.state, "done")
        self.assertEqual(purchase_order.order_line.qty_received, 4.0)
        self.assertEqual(requirement.odoo_quantity_received, 4.0)
        self.assertEqual(requirement.state, "ordered")
        self.assertEqual(requirement.stock_status, "partial_received")
        self.assertEqual(requirement.project_reserved_quantity, 4.0)
        self.assertEqual(requirement.shortage_quantity, 2.0)

        return_release = requirement.stock_movement_ids.filtered(
            lambda movement: movement.odoo_bridge_event == "return_release"
            and movement.odoo_stock_move_id == return_move
        )
        self.assertEqual(len(return_release), 1)
        self.assertEqual(return_release.quantity, 2.0)

        # A second bridge invocation must verify existing journal evidence,
        # not just the presence of a return_issue. No historical repair.
        return_events = self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', return_move.id),
            ('odoo_bridge_event', 'in', ['return_issue', 'return_release'])])
        issue = return_events.filtered(lambda row: row.odoo_bridge_event == 'return_issue')
        self.assertEqual(len(issue), 1)
        self.assertEqual(issue.quantity, 2.0)
        for field, wrong in [('quantity', 1.0), ('project_id', requirement.project_id.id)]:
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValidationError, 'bisherige Retourenzuordnung'), self.env.cr.savepoint():
                    self.env.flush_all()
                    if field == 'quantity':
                        self.env.cr.execute('UPDATE sab_stock_movement SET quantity = %s WHERE id = %s', [wrong, issue.id])
                    else:
                        self.env.cr.execute('UPDATE sab_stock_movement SET project_id = %s WHERE id = %s', [wrong, issue.id])
                    self.env.invalidate_all(flush=False)
                    return_picking._sab_bridge_done_purchase_move(return_move)
                self.env.invalidate_all(flush=False)
                self.assertEqual(issue.quantity, 2.0)
                self.assertFalse(issue.project_id)
                self.assertEqual(line.qty_received, 4.0)
                self.assertEqual(requirement.project_reserved_quantity, 4.0)
        return_picking._sab_bridge_done_purchase_move(return_move)
        self.assertEqual(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', return_move.id),
            ('odoo_bridge_event', 'in', ['return_issue', 'return_release'])]), return_events)
        self.assertEqual(return_release.quantity, 2.0)

        # Explicit recovery after the completed, quantity-effective return.
        # It restores a native incoming movement, not a new order or a booking.
        self.assertTrue(purchase_order.sab_receipt_recovery_needed)
        before = purchase_order.picking_ids
        old_received = purchase_order.order_line.qty_received
        old_ordered = purchase_order.order_line.product_qty
        old_price = purchase_order.order_line.price_unit
        invoices = purchase_order.invoice_ids
        action = purchase_order.action_sab_recover_receipt()
        replacement = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(purchase_order.picking_ids - before, replacement)
        self.assertEqual(replacement.picking_type_id.code, "incoming")
        self.assertEqual(replacement.move_ids.product_uom_qty, 2.0)
        self.assertEqual(replacement.move_ids.quantity, 0.0)
        self.assertEqual(replacement.move_ids.sab_purchase_requirement_id, requirement)
        self.assertEqual(purchase_order.order_line.qty_received, old_received)
        self.assertEqual(purchase_order.order_line.product_qty, old_ordered)
        self.assertEqual(purchase_order.order_line.price_unit, old_price)
        self.assertEqual(purchase_order.invoice_ids, invoices)
        self.assertEqual(requirement.project_reserved_quantity, 4.0)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(receipt.move_ids.quantity, 6.0)
        self.assertEqual(return_picking.state, "done")
        self.assertEqual(return_move.quantity, 2.0)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            purchase_order.action_sab_recover_receipt()
        self.assertEqual(purchase_order.picking_ids - before, replacement)

        replacement.write({
            "sab_supplier_delivery_note_number": "LS-RETURN-REPLACEMENT",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        replacement.move_ids.quantity = 2.0
        replacement.button_validate()
        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(replacement.state, "done")
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertEqual(requirement.project_reserved_quantity, 6.0)
        self.assertEqual(requirement.shortage_quantity, 0.0)
        self.assertFalse(purchase_order.sab_receipt_recovery_needed)
        self.assertEqual(purchase_order.invoice_ids, invoices)
        self.assertEqual(return_release.quantity, 2.0)

    def test_receipt_correction_native_booking_and_automatic_reopening(self):
        from odoo import Command
        from odoo.exceptions import AccessError

        _cabinet, _total, _package, requirement, purchase_order = self._confirm_standard_purchase_order()
        receipt = self._receive_full_purchase_order(purchase_order, 'LS-CORRECTION-SYNTHETIC')
        line = purchase_order.order_line
        original_move = receipt.move_ids
        journal = self.env['sab.stock.movement'].search([('odoo_stock_move_id', '=', original_move.id)])
        historical = [(row.id, row.quantity, row.movement_type) for row in journal]
        warehouse_user = self.env['res.users'].sudo().create({
            'name': 'Synthetische Lagerrolle Korrektur', 'login': 'correction-warehouse@example.invalid',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                      self.env.ref('sab_project.group_sab_warehouse').id])],
        })
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            receipt.with_user(warehouse_user).action_sab_open_receipt_correction()
        action = receipt.action_sab_open_receipt_correction()
        wizard = self.env['stock.return.picking'].browse(action['res_id'])
        self.assertEqual(action['views'][0][0], self.env.ref('sab_project.view_sab_receipt_correction').id)
        self.assertEqual(wizard.picking_id, receipt)
        self.assertEqual(wizard.product_return_moves.quantity, 0.0)
        self.assertEqual(wizard.product_return_moves.sab_correction_returned_stock_qty, 0.0)
        self.assertEqual(wizard.product_return_moves.sab_correction_remaining_stock_qty, 6.0)
        self.assertEqual(wizard.product_return_moves.sab_correction_stock_uom_id, original_move.product_id.uom_id)
        self.assertFalse(wizard.product_return_moves.sab_correction_balance_issue)
        # The real purchasing role cannot delete native return wizards.
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            wizard.unlink()
        self.assertTrue(wizard.exists())
        wizard.product_return_moves.quantity = 2.0
        before_pickings = purchase_order.picking_ids
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_sab_book_receipt_correction()
        wizard.sab_correction_reason = 'Synthetischer Erfassungsfehler'
        wizard.product_return_moves.quantity = 7.0
        with self.assertRaisesRegex(ValidationError, 'Korrekturmenge'), self.env.cr.savepoint():
            wizard.action_sab_book_receipt_correction()
        self.assertEqual(purchase_order.picking_ids, before_pickings)
        self.assertEqual(line.qty_received, 6.0)
        wizard.product_return_moves.quantity = 2.0
        result = wizard.action_sab_book_receipt_correction()
        correction = self.env['stock.picking'].browse(result['res_id'])
        self.assertEqual(correction.state, 'done')
        self.assertEqual(correction.return_id, receipt)
        self.assertEqual(correction.sab_receipt_correction_source_id, receipt)
        self.assertEqual(correction.sab_receipt_correction_reason, 'Synthetischer Erfassungsfehler')
        self.assertEqual(correction.sab_receipt_correction_by_id, self.env.user)
        self.assertTrue(correction.sab_receipt_correction_at)
        self.assertEqual(correction.move_ids.origin_returned_move_id, original_move)
        self.assertEqual(correction.move_ids.sab_purchase_requirement_id, requirement)
        self.assertEqual(correction.move_ids.quantity, 2.0)
        self.assertTrue(correction.move_ids.to_refund)
        self.assertFalse(wizard.exists())
        after_correction = purchase_order.picking_ids
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_sab_book_receipt_correction()
        self.assertEqual(purchase_order.picking_ids, after_correction)
        self.assertEqual(line.qty_received, 4.0)
        replacement = correction.sab_receipt_correction_replacement_id
        self.assertTrue(replacement)
        self.assertNotIn(replacement.state, ('done', 'cancel'))
        self.assertEqual(replacement.move_ids.product_uom_qty, 2.0)
        self.assertEqual(replacement.move_ids.quantity, 0.0)
        self.assertEqual(line.qty_received, 4.0)
        self.assertEqual(requirement.project_reserved_quantity, 4.0)
        self.assertEqual(requirement.shortage_quantity, 2.0)
        self.assertFalse(purchase_order.invoice_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            correction.write({'sab_receipt_correction_reason': 'Manipulierter Grund'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            replacement.action_sab_open_receipt_correction()

        # A second correction of the same original access must account for
        # the previous return and reuse the already existing replacement.
        action = receipt.action_sab_open_receipt_correction()
        second = self.env['stock.return.picking'].browse(action['res_id'])
        self.assertEqual(second.product_return_moves.sab_correction_returned_stock_qty, 2.0)
        self.assertEqual(second.product_return_moves.sab_correction_remaining_stock_qty, 4.0)
        self.assertFalse(second.product_return_moves.sab_correction_balance_issue)
        second.sab_correction_reason = 'Weitere synthetische Korrektur'
        second.product_return_moves.quantity = 5.0
        with self.assertRaisesRegex(ValidationError, 'Korrekturmenge'), self.env.cr.savepoint():
            second.action_sab_book_receipt_correction()
        second.product_return_moves.quantity = 1.0
        result = second.action_sab_book_receipt_correction()
        second_correction = self.env['stock.picking'].browse(result['res_id'])
        self.assertEqual(second_correction.sab_receipt_correction_replacement_id, replacement)
        self.assertEqual(sum(replacement.move_ids.mapped('product_uom_qty')), 3.0)
        self.assertEqual(line.qty_received, 3.0)
        self.assertEqual(requirement.project_reserved_quantity, 3.0)
        self.assertEqual(requirement.shortage_quantity, 3.0)
        self.assertEqual(receipt.state, 'done')
        self.assertEqual(original_move.quantity, 6.0)
        self.assertEqual(line.product_qty, 6.0)
        self.assertEqual([(row.id, row.quantity, row.movement_type) for row in journal], historical)
        self.assertFalse(purchase_order.invoice_ids)
        self.assertEqual(purchase_order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')), replacement)
        # The automatically opened remainder is an ordinary native receipt.
        entry = self.env['sab.receipt.entry'].browse(purchase_order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(entry.line_ids.open_qty, 3.0)
        self.assertEqual(entry.line_ids.delivery_qty, 3.0)
        third = self.env['stock.return.picking'].browse(receipt.action_sab_open_receipt_correction()['res_id'])
        self.assertEqual(third.product_return_moves.sab_correction_returned_stock_qty, 3.0)
        self.assertEqual(third.product_return_moves.sab_correction_remaining_stock_qty, 3.0)
        self.assertEqual(third.product_return_moves.quantity, 0.0)
        self.assertFalse(third.product_return_moves.sab_correction_balance_issue)
