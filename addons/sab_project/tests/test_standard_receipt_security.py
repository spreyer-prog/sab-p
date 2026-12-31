from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestSabStandardReceiptSecurity(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.purchasing_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Einkauf Wareneingangstest",
                "login": "einkauf-wareneingang@example.invalid",
                "email": "einkauf-wareneingang@example.invalid",
                "mobile_access": False,
                "purchasing_access": True,
                "warehouse_access": True,
            }
        )
        cls.purchasing_profile.action_create_or_update_user()
        cls.purchasing_user = cls.purchasing_profile.user_id

        cls.approver_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Freigabe Wareneingangstest",
                "login": "freigabe-wareneingang@example.invalid",
                "email": "freigabe-wareneingang@example.invalid",
                "mobile_access": False,
                "purchase_approval_access": True,
            }
        )
        cls.approver_profile.action_create_or_update_user()
        cls.approver_user = cls.approver_profile.user_id

        cls.warehouse_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Lager Wareneingangstest",
                "login": "lager-wareneingang@example.invalid",
                "email": "lager-wareneingang@example.invalid",
                "mobile_access": False,
                "warehouse_access": True,
            }
        )
        cls.warehouse_profile.action_create_or_update_user()
        cls.warehouse_user = cls.warehouse_profile.user_id

        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Lieferant Wareneingangstest",
                "supplier_rank": 1,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Material Wareneingangstest",
                "type": "consu",
                "is_storable": True,
                "purchase_ok": True,
                "sale_ok": False,
                "purchase_method": "receive",
            }
        )

    def _create_receipt(self, items=None, *, dispatched=True):
        items = items if items is not None else [(self.product, 2.0, 20.0)]
        planned = fields.Datetime.now()
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "sab_is_suite_order": True,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "name": product.name,
                            "product_qty": qty,
                            "product_uom_id": product.uom_id.id,
                            "price_unit": price,
                            "date_planned": planned,
                        },
                    )
                    for product, qty, price in items
                ],
            }
        )
        order.with_user(self.purchasing_user).button_confirm()
        order.with_user(self.approver_user).button_approve()
        if dispatched:
            order._sab_dispatch_write({
                "sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now(),
            })
        receipt = order.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state != "cancel"
        )
        self.assertEqual(len(receipt), 1)
        receipt.invalidate_recordset()
        self.assertTrue(receipt.sab_is_suite_receipt)
        return receipt

    def test_incoming_requires_successful_dispatch_and_warehouse_role(self):
        receipt = self._create_receipt(dispatched=False)
        order = receipt.move_ids.purchase_line_id.order_id
        receipt.write({"sab_supplier_delivery_note_number": "SYN-DISPATCH",
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        receipt.move_ids.quantity = receipt.move_ids.product_uom_qty
        for state in ("pending", "failed", "sent"):
            order._sab_dispatch_write({"sab_order_dispatch_state": state, "sab_order_sent_at": False})
            self.assertFalse(receipt.sab_receipt_dispatch_ready)
            blocked = receipt.with_user(self.warehouse_user)
            self.assertTrue(blocked.sab_receipt_workspace_readonly)
            overview = blocked.action_sab_open_receipt_workspace()
            self.assertEqual((overview["res_model"], overview["res_id"]), ("stock.picking", receipt.id))
            self.assertFalse(overview["context"]["edit"])
            for method in ("button_validate", "_action_done", "action_sab_open_grouped_receipt"):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    getattr(receipt.with_user(self.warehouse_user), method)()
            self.assertNotEqual(receipt.state, "done")
        order._sab_dispatch_write({"sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now()})
        self.assertTrue(receipt.sab_receipt_dispatch_ready)
        buyer = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": "Nur Einkauf", "login": "test-nur-einkauf-we@example.invalid",
            "group_ids": [Command.set([self.env.ref("base.group_user").id,
                                       self.env.ref("sab_project.group_sab_purchasing").id])],
        })
        buyer_receipt = receipt.with_user(buyer)
        self.assertTrue(buyer_receipt.sab_receipt_workspace_readonly)
        overview = buyer_receipt.action_sab_open_receipt_workspace()
        self.assertEqual((overview["res_model"], overview["res_id"]), ("stock.picking", receipt.id))
        self.assertFalse(overview["context"]["edit"])
        details = buyer_receipt.action_sab_receipt_details()
        self.assertFalse(details["context"]["edit"])
        self.assertTrue(details["context"]["sab_receipt_show_moves"])
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            buyer_receipt.action_sab_open_grouped_receipt()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            buyer_receipt.button_validate()
        self.assertFalse(receipt.with_user(self.warehouse_user).sab_receipt_workspace_readonly)
        receipt.with_user(self.warehouse_user).button_validate()
        self.assertEqual(receipt.state, "done")

    def test_warehouse_groups_identical_articles_on_open_and_remainder(self):
        self.product.default_code = "SYN-ART-361"
        receipt = self._create_receipt([(self.product, 4, 20), (self.product, 6, 20)])
        order = receipt.move_ids.purchase_line_id.order_id
        self.assertFalse(self.warehouse_user.has_group("sab_project.group_sab_purchasing"))
        def open_entry(picking):
            action = picking.with_user(self.warehouse_user).action_sab_open_receipt_workspace()
            self.assertEqual(action["res_model"], "sab.receipt.entry")
            wizard = self.env["sab.receipt.entry"].with_user(self.warehouse_user).browse(action["res_id"])
            self.assertEqual(wizard.picking_id, picking)
            self.assertEqual(len(wizard.line_ids), 1)
            return wizard
        wizard = open_entry(receipt)
        self.assertEqual(wizard.line_ids.open_qty, 10)
        wizard.delivery_note = "SYN-ART-PART"
        wizard.line_ids.delivery_qty = 7
        wizard.action_book_partial()
        self.assertEqual(receipt.state, "done")
        self.assertEqual(order.order_line.sorted("id").mapped("qty_received"), [4, 3])
        self.assertEqual(receipt.with_user(self.warehouse_user).action_sab_open_grouped_receipt()["res_model"], "stock.picking")
        rest = open_entry(order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel")))
        self.assertEqual((rest.line_ids.ordered_qty, rest.line_ids.received_qty, rest.line_ids.open_qty), (10, 7, 3))
        rest.delivery_note = "SYN-ART-REST"
        rest.action_book_full()
        self.assertEqual(order.order_line.sorted("id").mapped("qty_received"), [4, 6])
        self.assertFalse(order.invoice_ids)

    def test_native_receipt_shows_one_article_and_keeps_each_move(self):
        from lxml import etree, html

        self.product.default_code = "SYN-ART-PAIR"
        picking = self._create_receipt([(self.product, 1, 20), (self.product, 1, 20)])
        receipt = picking.with_user(self.warehouse_user)
        order = picking.move_ids.purchase_line_id.order_id
        moves = receipt.move_ids.sorted("id")
        self.assertEqual(len(moves), 2)
        self.assertEqual(len(moves.purchase_line_id), 2)
        before = [(m.id, m.quantity, m.product_uom_qty) for m in moves]
        arch = etree.fromstring(receipt.get_view(
            view_id=self.env.ref("stock.view_picking_form").id, view_type="form")["arch"].encode())
        self.assertTrue(arch.xpath("//header/button[@name='action_sab_open_grouped_receipt']"))
        self.assertTrue(arch.xpath("//page[@name='sab_receipt_articles']/field[@name='sab_receipt_articles_html']"))
        self.assertTrue(arch.xpath("//page[@name='sab_receipt_detail_articles']/field[@name='sab_receipt_detail_articles_html']"))
        self.assertIn("sab_receipt_articles_html", arch.xpath("//page[@name='operations']")[0].get("invisible"))
        rows = html.fromstring(receipt.sab_receipt_articles_html).xpath("//tbody/tr")
        self.assertEqual(len(rows), 1)
        values = [cell.text_content() for cell in rows[0].xpath("./td")]
        self.assertIn("SYN-ART-PAIR", values[0])
        self.assertEqual(float(values[2].replace(",", ".")), 2)
        self.assertEqual(float(values[3].replace(",", ".")), sum(moves.mapped("quantity")))
        self.assertEqual(values[4], moves.product_uom.display_name)
        details = receipt.action_sab_receipt_details()
        self.assertEqual(details["res_id"], receipt.id)
        editor = receipt.with_context(**details["context"])
        self.assertFalse(editor.sab_receipt_articles_html)
        self.assertEqual(editor.sab_receipt_detail_articles_html, receipt.sab_receipt_articles_html)
        self.assertFalse(receipt.sab_receipt_detail_articles_html)
        self.assertEqual([(m.id, m.quantity, m.product_uom_qty) for m in moves], before)

        action = receipt.action_sab_open_grouped_receipt()
        self.assertEqual(action["res_model"], "sab.receipt.entry")
        entry = self.env["sab.receipt.entry"].with_user(self.warehouse_user).browse(action["res_id"])
        self.assertEqual(entry.picking_id, receipt)
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(entry.line_ids.open_qty, 2)
        entry.delivery_note = "SYN-ART-PAIR-PART"
        entry.line_ids.delivery_qty = 1
        entry.action_book_partial()
        self.assertEqual(sorted(order.order_line.mapped("qty_received")), [0, 1])
        rest = order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
        self.assertEqual(len(rest), 1)
        self.assertEqual(rest.move_ids.product_uom_qty, 1)
        self.assertFalse(order.invoice_ids)

    def test_receipt_started_delivery_shows_summary_before_native_editor(self):
        from lxml import html

        picking = self._create_receipt([(self.product, 1, 20), (self.product, 1, 20)])
        picking.write({"sab_supplier_delivery_note_number": "SYN-STARTED",
                       "sab_supplier_delivery_note_date": fields.Date.today()})
        receipt = picking.with_user(self.warehouse_user)
        before = [(move.id, move.quantity, move.state) for move in receipt.move_ids]
        action = receipt.action_sab_open_receipt_workspace()
        self.assertEqual((action["res_model"], action["res_id"]), ("stock.picking", picking.id))
        self.assertFalse(action["context"]["sab_receipt_show_moves"])
        self.assertTrue(action["context"]["sab_receipt_native_entry"])
        summary = receipt.with_context(**action["context"])
        self.assertEqual(len(html.fromstring(summary.sab_receipt_articles_html).xpath("//tbody/tr")), 1)
        for navigate in (summary.action_sab_receipt_details, summary.action_sab_open_grouped_receipt):
            details = navigate()
            self.assertEqual(details["res_id"], picking.id)
            self.assertTrue(details["context"]["sab_receipt_show_moves"])
            editor = receipt.with_context(**details["context"])
            self.assertFalse(editor.sab_receipt_articles_html)
            self.assertEqual(editor.sab_receipt_detail_articles_html, summary.sab_receipt_articles_html)
        self.assertEqual(picking.sab_supplier_delivery_note_number, "SYN-STARTED")
        self.assertEqual([(move.id, move.quantity, move.state) for move in receipt.move_ids], before)

    def test_receipt_entry_mixed_partial_rest_and_duplicate(self):
        other, last = [self.env["product.product"].create(
            {"name": name, "type": "consu", "is_storable": True,
             "purchase_ok": True, "sale_ok": False, "purchase_method": "receive"})
            for name in ("Synthetischer zweiter Eingang", "Synthetischer dritter Eingang")
        ]
        self.assertTrue(all(product.name and product.uom_id for product in (self.product, other, last)))
        self.assertEqual(len({self.product.id, other.id, last.id}), 3)
        receipt = self._create_receipt([(self.product, 4, 20), (other, 1, 21), (last, 2, 22)])
        order = receipt.move_ids.purchase_line_id.order_id
        order_user = order.with_user(self.purchasing_user)
        wizard_model = self.env['sab.receipt.entry'].with_user(self.purchasing_user)
        first = wizard_model.browse(order_user.action_sab_receipt_entry()['res_id'])
        stale = wizard_model.browse(order_user.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(first.line_ids), 3)
        self.assertEqual(first.line_ids.mapped('delivery_qty'), first.line_ids.mapped('open_qty'))
        self.assertEqual(first.booking_kind, 'full')
        before_reset = [(move.id, move.quantity, move.product_uom_qty) for move in receipt.move_ids]
        first.delivery_note = 'SYN-WE-1'
        self.assertEqual(first.action_clear_delivery_quantities()['res_id'], first.id)
        self.assertEqual(first.line_ids.mapped('delivery_qty'), [0.0, 0.0, 0.0])
        self.assertEqual(first.delivery_note, 'SYN-WE-1')
        self.assertEqual([(move.id, move.quantity, move.product_uom_qty) for move in receipt.move_ids], before_reset)
        self.assertEqual(first.booking_kind, 'invalid')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_book()
        self.assertEqual(first.action_restore_all()['res_id'], first.id)
        self.assertEqual(first.booking_kind, 'full')
        self.assertEqual(first.line_ids.mapped('delivery_qty'), first.line_ids.mapped('open_qty'))
        first.delivery_note = 'SYN-WE-1'
        stale.delivery_note = 'SYN-WE-STALE'
        skipped = first.line_ids.filtered(lambda row: row.product_id == other)
        before_moves = [(move.id, move.quantity, move.product_uom_qty) for move in receipt.move_ids]
        last_row = first.line_ids.filtered(lambda row: row.product_id == last)
        last_row.delivery_qty = 1
        self.assertEqual(skipped.action_skip_delivery()['res_id'], first.id)
        last_row.action_skip_delivery()
        self.assertTrue(first.can_undo_skip)
        self.assertEqual(first.action_undo_last_skip()['res_id'], first.id)
        self.assertEqual(last_row.delivery_qty, 1)
        self.assertFalse(last_row.is_skipped)
        self.assertTrue(skipped.is_skipped)
        first.action_undo_last_skip()
        self.assertEqual(skipped.delivery_qty, 1)
        self.assertFalse(first.can_undo_skip)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_undo_last_skip()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.write({'skip_history': [skipped.id]})
        self.assertEqual([(move.id, move.quantity, move.product_uom_qty) for move in receipt.move_ids], before_moves)
        # Bulk undo restores exact prior entries, not the full ordered quantities.
        first.action_restore_all()
        untouched = first.line_ids.filtered(lambda row: row.product_id == self.product)
        untouched.delivery_qty = 2
        skipped.delivery_qty = 0
        last_row.delivery_qty = 1
        skipped.action_skip_delivery()
        last_row.action_skip_delivery()
        self.assertEqual(first.skipped_count, 2)
        self.assertEqual(last_row.status, 'skipped')
        first.action_restore_skipped()
        self.assertEqual((untouched.delivery_qty, skipped.delivery_qty, last_row.delivery_qty), (2, 0, 1))
        self.assertFalse(first.skipped_count)
        self.assertFalse(first.can_undo_skip)
        self.assertFalse(last_row.is_skipped)
        self.assertEqual(last_row.status, 'open')
        self.assertEqual(first.delivery_note, 'SYN-WE-1')
        first.action_restore_skipped()
        self.assertEqual((untouched.delivery_qty, skipped.delivery_qty, last_row.delivery_qty), (2, 0, 1))
        self.assertEqual([(move.id, move.quantity, move.product_uom_qty) for move in receipt.move_ids], before_moves)
        first.action_restore_all()
        self.assertEqual(skipped.action_skip_delivery()['res_id'], first.id)
        self.assertTrue(skipped.is_skipped)
        self.assertEqual(skipped.delivery_qty, 0)
        self.assertEqual(first.booking_kind, 'partial')
        skipped.action_skip_delivery()
        self.assertEqual(skipped.previous_delivery_qty, 1)
        self.assertEqual(skipped.action_restore_delivery()['res_id'], first.id)
        self.assertEqual(skipped.delivery_qty, 1)
        self.assertFalse(skipped.is_skipped)
        self.assertEqual(first.booking_kind, 'full')
        skipped.action_skip_delivery()
        first.action_restore_all()
        self.assertFalse(skipped.is_skipped)
        self.assertEqual(skipped.delivery_qty, 1)
        self.assertEqual(skipped.previous_delivery_qty, 0)
        skipped.action_skip_delivery()
        skipped.write({'delivery_qty': 1})
        self.assertEqual(first.booking_kind, 'invalid')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_book()
        skipped.write({'delivery_qty': 0})
        self.assertEqual([(move.id, move.quantity, move.product_uom_qty) for move in receipt.move_ids],
                         before_moves)
        for row in first.line_ids - skipped:
            row.delivery_qty = 2
        for row in stale.line_ids:
            row.delivery_qty = 1 if row.product_id == self.product else 0
        self.assertEqual(first.booking_kind, 'partial')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.action_book_full()
        first.action_book_partial()
        self.assertEqual(receipt.state, 'done')
        received = {line.product_id.id: line.qty_received for line in order.order_line}
        self.assertEqual(received, {self.product.id: 2, other.id: 0, last.id: 2})
        self.assertFalse(order.invoice_ids)
        backorder = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        self.assertEqual(len(backorder), 1)
        self.assertEqual(sorted(backorder.move_ids.mapped('product_uom_qty')), [1, 2])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale.action_book()
        self.assertEqual({line.product_id.id: line.qty_received for line in order.order_line}, received)
        second = wizard_model.browse(order_user.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(second.line_ids), 2)
        self.assertNotIn(last, second.line_ids.product_id)
        self.assertEqual(second.line_ids.mapped('delivery_qty'), second.line_ids.mapped('open_qty'))
        self.assertEqual(second.booking_kind, 'full')
        second.delivery_note = 'SYN-WE-2'
        closed_vals = {
            'wizard_id': second.id,
            'purchase_line_id': order.order_line.filtered(lambda line: line.product_id == last).id,
            'delivery_qty': 1,
        }
        reviewed_ids = second.line_ids.ids
        with self.assertRaisesRegex(ValidationError, 'serverseitig'), self.env.cr.savepoint():
            second.line_ids.create(closed_vals)
        self.assertEqual(second.line_ids.ids, reviewed_ids)
        # Exercise the independent booking defence with deliberately corrupt
        # synthetic dialog data; the production creation guard stays enabled.
        with patch('odoo.addons.sab_project.wizard.sab_receipt_entry.assert_review_creation'):
            closed = second.line_ids.create(closed_vals)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second.action_book()
        closed.unlink()
        self.assertEqual(second.line_ids.ids, reviewed_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second.action_book_partial()
        second.line_ids.filtered(lambda row: row.product_id == other).delivery_qty = 0
        self.assertEqual(second.booking_kind, 'partial')
        second.action_book_partial()
        self.assertEqual(backorder.state, 'done')
        third = wizard_model.browse(order_user.action_sab_receipt_entry()['res_id'])
        self.assertEqual(third.line_ids.product_id, other)
        self.assertEqual(third.line_ids.delivery_qty, 1)
        self.assertEqual(third.booking_kind, 'full')
        third.delivery_note = 'SYN-WE-3'
        third.action_book_full()
        self.assertEqual({line.product_id.id: line.qty_received for line in order.order_line},
                         {self.product.id: 4, other.id: 1, last.id: 2})
        self.assertFalse(order.invoice_ids)
        self.assertEqual(len(order.picking_ids), 3)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            third.action_book()

    def test_receipt_form_hides_availability_only_for_suite_incoming(self):
        from lxml import etree

        view = self.env['stock.picking'].get_view(
            view_id=self.env.ref('stock.view_picking_form').id, view_type='form')
        arch = etree.fromstring(view['arch'].encode())
        availability = arch.xpath("//header/button[@name='action_assign']")
        self.assertTrue(availability)
        for button in availability:
            condition = button.get('invisible', '')
            self.assertIn('sab_is_suite_receipt', condition)
            self.assertIn("picking_type_code == 'incoming'", condition)
            self.assertIn('show_check_availability', condition)
        return_id = str(self.env.ref('stock.act_stock_return_picking').id)
        returns = arch.xpath("//header/button[@name=$name]", name=return_id)
        self.assertTrue(returns)
        for button in returns:
            condition = button.get('invisible', '')
            self.assertIn('state', condition)
            self.assertIn('done', condition)

    def test_receipt_entry_rejects_zero_overdelivery_and_unauthorized_role(self):
        receipt = self._create_receipt()
        order = receipt.move_ids.purchase_line_id.order_id
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            order.with_user(self.approver_user).action_sab_receipt_entry()
        wizard = self.env['sab.receipt.entry'].with_user(self.purchasing_user).browse(
            order.with_user(self.purchasing_user).action_sab_receipt_entry()['res_id'])
        wizard.delivery_note = 'SYN-WE-INVALID'
        for invalid in (0, -1, 3):
            wizard.line_ids.delivery_qty = invalid
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.action_book()
            self.assertNotIn(receipt.state, ('done', 'cancel'))
            self.assertFalse(receipt.sab_supplier_delivery_note_number)
            self.assertEqual(order.order_line.qty_received, 0)
            self.assertFalse(order.invoice_ids)

    def test_receipt_entry_confirmed_overdelivery_keeps_other_rest(self):
        other = self.env['product.product'].create({
            'name': 'Synthetischer Restartikel Überlieferung', 'type': 'consu',
            'is_storable': True, 'purchase_ok': True, 'sale_ok': False,
            'purchase_method': 'receive',
        })
        receipt = self._create_receipt([(self.product, 2, 20), (other, 2, 21)])
        order = receipt.move_ids.purchase_line_id.order_id
        buyer_order = order.with_user(self.purchasing_user)
        wizard_model = self.env['sab.receipt.entry'].with_user(self.purchasing_user)
        wizard = wizard_model.browse(buyer_order.action_sab_receipt_entry()['res_id'])
        wizard.delivery_note = 'SYN-WE-EXCESS'
        row = wizard.line_ids.filtered(lambda line: line.product_id == self.product)
        wizard.line_ids.filtered(lambda line: line.product_id == other).delivery_qty = 0
        row.delivery_qty = 3
        self.assertEqual(row.overdelivery_qty, 1)
        self.assertFalse(row.confirm_overdelivery)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_book()
        self.assertFalse(receipt.sab_supplier_delivery_note_number)
        self.assertNotIn(receipt.state, ('done', 'cancel'))
        row.confirm_overdelivery = True
        # Direct ORM/RPC writes do not execute the form onchange.
        row.write({'delivery_qty': 4})
        self.assertFalse(row.confirm_overdelivery)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_book()
        self.assertNotIn(receipt.state, ('done', 'cancel'))
        self.assertFalse(receipt.sab_supplier_delivery_note_number)
        self.assertEqual(order.order_line.mapped('qty_received'), [0.0, 0.0])
        self.assertFalse(order.invoice_ids)
        # A fresh explicit confirmation in the same write as a new quantity
        # is valid; the original overdelivery/remaining-quantity checks follow.
        row.write({'delivery_qty': 3, 'confirm_overdelivery': True})
        self.assertTrue(row.confirm_overdelivery)
        wizard.action_book()
        self.assertEqual(receipt.state, 'done')
        self.assertEqual({line.product_id.id: line.product_qty for line in order.order_line},
                         {self.product.id: 2, other.id: 2})
        self.assertEqual({line.product_id.id: line.qty_received for line in order.order_line},
                         {self.product.id: 3, other.id: 0})
        self.assertFalse(order.invoice_ids)
        notes = receipt.message_ids.filtered(lambda msg: 'Überlieferung bestätigt:' in (msg.body or ''))
        self.assertEqual(len(notes), 1)
        self.assertIn('Übermenge 1', notes.body)
        self.assertEqual(notes.author_id, self.purchasing_user.partner_id)
        rest = order.picking_ids.filtered(lambda picking: picking.state not in ('done', 'cancel'))
        self.assertEqual(len(rest), 1)
        self.assertEqual(rest.move_ids.product_id, other)
        self.assertEqual(rest.move_ids.product_uom_qty, 2)
        second = wizard_model.browse(buyer_order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(second.line_ids.product_id, other)
        self.assertEqual(second.line_ids.delivery_qty, 2)
        second.delivery_note = 'SYN-WE-EXCESS-REST'
        closed_vals = {
            'wizard_id': second.id,
            'purchase_line_id': order.order_line.filtered(lambda line: line.product_id == self.product).id,
            'delivery_qty': 1, 'confirm_overdelivery': True,
        }
        reviewed_ids = second.line_ids.ids
        with self.assertRaisesRegex(ValidationError, 'serverseitig'), self.env.cr.savepoint():
            second.line_ids.create(closed_vals)
        self.assertEqual(second.line_ids.ids, reviewed_ids)
        # Exercise the independent booking defence with deliberately corrupt
        # synthetic dialog data; the production creation guard stays enabled.
        with patch('odoo.addons.sab_project.wizard.sab_receipt_entry.assert_review_creation'):
            closed = second.line_ids.create(closed_vals)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            second.action_book()
        closed.unlink()
        self.assertEqual(second.line_ids.ids, reviewed_ids)
        self.assertEqual(second.booking_kind, 'full')
        second.action_book_full()
        self.assertEqual(rest.state, 'done')
        self.assertEqual({line.product_id.id: line.qty_received for line in order.order_line},
                         {self.product.id: 3, other.id: 2})
        self.assertFalse(order.invoice_ids)

    def test_only_warehouse_or_purchasing_can_validate_sab_receipt(self):
        receipt = self._create_receipt()
        receipt.write(
            {
                "sab_supplier_delivery_note_number": "LS-RECHTE-0001",
                "sab_supplier_delivery_note_date": fields.Date.today(),
            }
        )
        receipt.move_ids.quantity = receipt.move_ids.product_uom_qty

        with self.assertRaises(AccessError):
            receipt.with_user(self.approver_user).button_validate()

        receipt.with_user(self.warehouse_user).button_validate()
        self.assertEqual(receipt.state, "done")

    def test_native_receipt_rejects_invoice_side_effects_at_both_boundaries(self):
        from unittest.mock import patch

        receipt = self._create_receipt()
        order = receipt.move_ids.purchase_line_id.order_id
        receipt.write({
            'sab_supplier_delivery_note_number': 'SYN-WE-NO-BILL',
            'sab_supplier_delivery_note_date': fields.Date.today(),
        })
        receipt.move_ids.quantity = receipt.move_ids.product_uom_qty
        initial_state = receipt.state
        initial_pickings = order.picking_ids
        buyer_order = order.with_user(self.purchasing_user)

        def direct_bill_creation(picking):
            # Simulate an inherited automatic billing hook, even with sudo.
            picking.env['account.move'].sudo().create({'move_type': 'in_invoice'})

        def separate_invoice_action(picking):
            buyer_order.action_create_invoice()

        for method, hook in (('button_validate', direct_bill_creation),
                             ('_action_done', separate_invoice_action)):
            with self.subTest(method=method):
                with patch.object(type(receipt), '_sab_check_receipt_booking_role', hook):
                    with self.assertRaisesRegex(ValidationError, 'bitte separat'), self.env.cr.savepoint():
                        getattr(receipt.with_user(self.warehouse_user), method)()
                receipt.invalidate_recordset()
                order.invalidate_recordset()
                self.assertEqual(receipt.state, initial_state)
                self.assertEqual(order.picking_ids, initial_pickings)
                self.assertEqual(order.order_line.qty_received, 0)
                self.assertFalse(order.invoice_ids)

        # No leaked guard after an error: the native warehouse operation
        # itself still works; invoice creation remains a separate action.
        receipt.with_user(self.warehouse_user).button_validate()
        self.assertEqual(receipt.state, 'done')
        self.assertEqual(order.order_line.qty_received, 2)
        self.assertFalse(order.invoice_ids)

    def test_zero_receipt_rejected_even_when_native_sanity_check_is_skipped(self):
        receipt = self._create_receipt()
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-NULL-0001",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        receipt.move_ids.quantity = 0.0
        order = receipt.move_ids.purchase_line_id.order_id
        initial_state = receipt.state
        initial_pickings = order.picking_ids
        with self.assertRaises(ValidationError):
            receipt.with_user(self.warehouse_user).with_context(
                skip_sanity_check=True, skip_backorder=True,
                picking_ids_not_to_backorder=receipt.ids,
            ).button_validate()
        receipt.invalidate_recordset()
        order.invalidate_recordset()
        self.assertEqual(receipt.state, initial_state)
        self.assertNotIn(receipt.state, ("done", "cancel"))
        self.assertEqual(order.picking_ids, initial_pickings)
        self.assertEqual(sum(order.order_line.mapped("qty_received")), 0.0)
        self.assertFalse(order.invoice_ids)

    def test_zero_receipt_rejected_at_final_booking_boundary(self):
        receipt = self._create_receipt()
        receipt.move_ids.quantity = 0.0
        order = receipt.move_ids.purchase_line_id.order_id
        initial_state = receipt.state
        with self.assertRaises(ValidationError):
            receipt.with_context(cancel_backorder=True)._action_done()
        receipt.invalidate_recordset()
        order.invalidate_recordset()
        self.assertEqual(receipt.state, initial_state)
        self.assertNotIn(receipt.state, ("done", "cancel"))
        self.assertEqual(sum(order.order_line.mapped("qty_received")), 0.0)
        self.assertFalse(order.invoice_ids)

    def test_explicit_missing_receipt_recovery_does_not_duplicate_or_book(self):
        receipt = self._create_receipt()
        order = receipt.move_ids.purchase_line_id.order_id
        product = order.order_line.product_id
        location = receipt.location_dest_id
        before_stock = product.with_context(location=location.id).qty_available
        receipt.action_cancel()
        order.invalidate_recordset()
        self.assertTrue(order.sab_receipt_recovery_needed)
        with self.assertRaises(AccessError):
            order.with_user(self.approver_user).action_sab_recover_receipt()
        action = order.with_user(self.purchasing_user).action_sab_recover_receipt()
        order.invalidate_recordset()
        recovered = order.picking_ids - receipt
        self.assertEqual(len(recovered), 1)
        self.assertEqual(action.get("res_id"), recovered.id)
        self.assertEqual(receipt.state, "cancel")
        self.assertFalse(order.sab_receipt_recovery_needed)
        self.assertEqual(recovered.move_ids.product_uom_qty, 2.0)
        self.assertEqual(recovered.move_ids.quantity, 0.0)
        self.assertEqual(order.order_line.qty_received, 0.0)
        self.assertEqual(product.with_context(location=location.id).qty_available, before_stock)
        self.assertFalse(order.invoice_ids)
        with self.assertRaises(ValidationError):
            order.with_user(self.purchasing_user).action_sab_recover_receipt()
        self.assertEqual(order.picking_ids, receipt | recovered)

    def test_recover_missing_rest_after_real_partial_receipt(self):
        receipt = self._create_receipt()
        order = receipt.move_ids.purchase_line_id.order_id
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-REST-01",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        receipt.move_ids.quantity = 1.0
        receipt.with_user(self.warehouse_user).button_validate()
        order.invalidate_recordset()
        self.assertEqual(receipt.state, "done")
        backorder = order.picking_ids - receipt
        self.assertEqual(len(backorder), 1)
        backorder.action_cancel()
        order.invalidate_recordset()
        self.assertEqual(order.receipt_status, "full")
        self.assertEqual(order.order_line.qty_received, 1.0)
        self.assertTrue(order.sab_receipt_recovery_needed)
        before = order.picking_ids
        order.with_user(self.purchasing_user).action_sab_recover_receipt()
        order.invalidate_recordset()
        recovered = order.picking_ids - before
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered.move_ids.product_uom_qty, 1.0)
        self.assertEqual(recovered.move_ids.quantity, 0.0)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(receipt.move_ids.quantity, 1.0)
        self.assertEqual(backorder.state, "cancel")
        self.assertEqual(order.order_line.qty_received, 1.0)
        self.assertFalse(order.invoice_ids)
        recovered.write({
            "sab_supplier_delivery_note_number": "LS-REST-02",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        recovered.move_ids.quantity = 1.0
        recovered.with_user(self.warehouse_user).button_validate()
        order.invalidate_recordset()
        self.assertEqual(order.order_line.qty_received, 2.0)
        self.assertFalse(order.sab_receipt_recovery_needed)
        self.assertFalse(order.invoice_ids)
        with self.assertRaises(ValidationError):
            order.with_user(self.purchasing_user).action_sab_recover_receipt()

    def test_bulk_clear_and_set_cannot_erase_purchase_demand(self):
        receipt = self._create_receipt()
        order = receipt.move_ids.purchase_line_id.order_id
        moves = receipt.move_ids
        for field_name in ("move_ids", "move_ids_without_package"):
            if field_name not in receipt._fields:
                continue
            for command in (Command.clear(), Command.set([])):
                with self.subTest(field=field_name, command=command), self.assertRaises(ValidationError):
                    receipt.write({field_name: [command]})
                self.assertEqual(receipt.move_ids, moves)
                self.assertEqual(moves.product_uom_qty, 2.0)
                self.assertEqual(order.order_line.qty_received, 0.0)
                self.assertFalse(order.invoice_ids)

    def test_three_product_receipt_keeps_zero_row_and_exact_remainder(self):
        first = self.product
        second, third = [self.env["product.product"].create(
            {"name": name, "type": "consu", "is_storable": True,
             "purchase_ok": True, "sale_ok": False, "purchase_method": "receive"})
            for name in ("Synthetische Montageplatte 2", "Synthetisches Schloss 3")
        ]
        self.assertTrue(all(product.name for product in (first, second, third)))
        receipt = self._create_receipt([(first, 4.0, 34.70),
                                        (second, 1.0, 68.50),
                                        (third, 2.0, 24.30)])
        order = receipt.move_ids.purchase_line_id.order_id
        initial = {first.id: 2.0, second.id: 0.0, third.id: 1.0}
        remainder = {first.id: 2.0, second.id: 1.0, third.id: 1.0}
        self.assertEqual(len(receipt.move_ids), 3)
        for move in receipt.move_ids:
            move.quantity = initial[move.product_id.id]
        zero = receipt.move_ids.filtered(lambda move: move.product_id == second)
        receipt.write({"move_ids": [Command.delete(zero.id)]})
        self.assertEqual(zero.picking_id, receipt)
        self.assertEqual(zero.product_uom_qty, 1.0)
        self.assertEqual(zero.quantity, 0.0)
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-MIX-01",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        receipt.with_user(self.warehouse_user).button_validate()
        order.invalidate_recordset()
        self.assertEqual(receipt.state, "done")
        self.assertEqual({line.product_id.id: line.qty_received for line in order.order_line}, initial)
        self.assertFalse(order.invoice_ids)
        pending = order.picking_ids.filtered(lambda picking: picking.state not in ("done", "cancel"))
        self.assertEqual(len(pending), 1)
        self.assertEqual(len(pending.move_ids), 3)
        self.assertEqual({move.product_id.id: move.product_uom_qty for move in pending.move_ids}, remainder)
        pending.write({
            "sab_supplier_delivery_note_number": "LS-MIX-02",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        for move in pending.move_ids:
            move.quantity = remainder[move.product_id.id]
        pending.with_user(self.warehouse_user).button_validate()
        order.invalidate_recordset()
        self.assertEqual({line.product_id.id: line.qty_received for line in order.order_line},
                         {first.id: 4.0, second.id: 1.0, third.id: 2.0})
        self.assertFalse(order.picking_ids.filtered(lambda picking: picking.state not in ("done", "cancel")))
        self.assertFalse(order.invoice_ids)
        self.assertFalse(order.sab_receipt_recovery_needed)

    def test_purchase_receipt_overview_tracks_net_quantity(self):
        from ast import literal_eval
        from lxml import etree

        receipt = self._create_receipt(dispatched=False)
        order = receipt.move_ids.purchase_line_id.order_id
        line = order.order_line
        buyer_purchase = self.env["purchase.order"].with_user(self.purchasing_user)
        search = etree.fromstring(buyer_purchase.get_view(
            view_id=self.env.ref("sab_project.view_sab_order_dashboard_search").id,
            view_type="search",
        )["arch"].encode())

        def matches(name):
            domain = literal_eval(search.find("./filter[@name='%s']" % name).get("domain"))
            return bool(buyer_purchase.search([("id", "=", order.id), *domain]))

        self.assertEqual(search.find("./filter[@name='late']").getnext().tag, "separator")
        self.assertTrue(matches("prepared"))
        for state in ("pending", "failed"):
            order._sab_dispatch_write({"sab_order_dispatch_state": state, "sab_order_sent_at": False})
            self.assertTrue(matches(state))
            self.assertFalse(matches("prepared"))
        order._sab_dispatch_write({"sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now()})
        self.assertTrue(matches("open_orders"))
        self.assertTrue(matches("not_delivered"))
        self.assertFalse(matches("quantity_issue"))
        self.assertFalse(matches("prepared"))
        dashboard = etree.fromstring(buyer_purchase.get_view(
            view_id=self.env.ref("sab_project.view_sab_order_dashboard_list").id,
            view_type="list",
        )["arch"].encode())
        button = dashboard.xpath("//button[@name='action_sab_receipt_overview']")
        self.assertEqual(len(button), 1)
        self.assertNotIn("sab_receipt_has_quantity_issue", button[0].get("invisible"))
        self.assertEqual(line.sab_receipt_open_qty, 2.0)
        self.assertEqual(line.sab_receipt_line_status, "open")
        action = order.with_user(self.purchasing_user).action_sab_receipt_overview()
        self.assertEqual(action["res_model"], "purchase.order.line")
        self.assertEqual(action["views"][0][0], self.env.ref("sab_project.view_sab_receipt_overview_list").id)
        self.assertEqual(self.env["purchase.order.line"].with_user(self.purchasing_user).search(action["domain"]), line)
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-OVERVIEW-01",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        receipt.move_ids.quantity = 1.0
        receipt.with_user(self.warehouse_user).button_validate()
        self.assertEqual(line.sab_receipt_open_qty, 1.0)
        self.assertEqual(line.sab_receipt_line_status, "partial")
        self.assertTrue(matches("partial"))
        self.assertFalse(matches("not_delivered"))
        pending = order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
        self.assertEqual(len(pending), 1)
        pending.write({
            "sab_supplier_delivery_note_number": "LS-OVERVIEW-02",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        pending.move_ids.quantity = 1.0
        pending.with_user(self.warehouse_user).button_validate()
        self.assertEqual(line.sab_receipt_open_qty, 0.0)
        self.assertEqual(line.sab_receipt_line_status, "full")
        self.assertTrue(matches("completed"))
        self.assertFalse(matches("partial"))
        buyer_order = order.with_user(self.purchasing_user)
        all_action = buyer_order.action_sab_receipt_overview()
        open_action = buyer_order.action_sab_dashboard_open_lines()
        self.assertEqual(buyer_order.env["purchase.order.line"].search(all_action["domain"]), line)
        self.assertFalse(buyer_order.env["purchase.order.line"].search(open_action["domain"]))
        self.assertFalse(order.invoice_ids)

    def test_receipt_overview_opens_only_current_incoming_picking(self):
        receipt = self._create_receipt()
        order = receipt.move_ids.purchase_line_id.order_id
        line = order.order_line
        with self.assertRaises(AccessError):
            line.with_user(self.approver_user).action_sab_open_receipt_from_overview()
        action = line.with_user(self.purchasing_user).with_context(
            create=False, edit=False, delete=False,
        ).action_sab_open_receipt_from_overview()
        self.assertEqual(action["res_model"], "stock.picking")
        self.assertEqual(action["res_id"], receipt.id)
        self.assertTrue(action["context"]["edit"])
        self.assertEqual(line.qty_received, 0.0)
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-OVERVIEW-ACTION-1",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        receipt.move_ids.quantity = 1.0
        receipt.with_user(self.warehouse_user).button_validate()
        pending = order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
        self.assertEqual(len(pending), 1)
        action = line.with_user(self.purchasing_user).action_sab_open_receipt_from_overview()
        self.assertEqual(action["res_id"], pending.id)
        self.assertEqual(line.qty_received, 1.0)
        pending.write({
            "sab_supplier_delivery_note_number": "LS-OVERVIEW-ACTION-2",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        pending.move_ids.quantity = 1.0
        pending.with_user(self.warehouse_user).button_validate()
        self.assertEqual(line.qty_received, 2.0)
        with self.assertRaises(ValidationError):
            line.with_user(self.purchasing_user).action_sab_open_receipt_from_overview()
        with self.assertRaises(ValidationError):
            line.with_user(self.purchasing_user).action_sab_recover_receipt_from_overview()
        self.assertFalse(order.invoice_ids)

    def test_receipt_overview_explicit_recovery_is_not_booking(self):
        receipt = self._create_receipt()
        order = receipt.move_ids.purchase_line_id.order_id
        line = order.order_line
        receipt.action_cancel()
        order.invalidate_recordset()
        self.assertTrue(line.sab_receipt_order_recovery_needed)
        with self.assertRaises(ValidationError):
            line.with_user(self.purchasing_user).action_sab_open_receipt_from_overview()
        self.assertEqual(order.picking_ids, receipt)
        with self.assertRaises(AccessError):
            line.with_user(self.approver_user).action_sab_recover_receipt_from_overview()
        action = line.with_user(self.purchasing_user).action_sab_recover_receipt_from_overview()
        order.invalidate_recordset()
        recovered = order.picking_ids - receipt
        self.assertEqual(len(recovered), 1)
        self.assertEqual(action["res_id"], recovered.id)
        self.assertTrue(action["context"]["edit"])
        self.assertEqual(line.qty_received, 0.0)
        self.assertFalse(line.sab_receipt_order_recovery_needed)
        with self.assertRaises(ValidationError):
            line.with_user(self.purchasing_user).action_sab_recover_receipt_from_overview()
        self.assertEqual(order.picking_ids, receipt | recovered)
        self.assertFalse(order.invoice_ids)

    def test_recover_missing_line_with_other_open_receipt_move(self):
        other = self.env["product.product"].create({
            "name": "SAB fehlende Position Regression", "type": "consu",
            "is_storable": True, "purchase_ok": True, "purchase_method": "receive",
        })
        receipt = self._create_receipt([(self.product, 4.0, 20.0), (other, 2.0, 25.0)])
        order = receipt.move_ids.purchase_line_id.order_id
        existing = receipt.move_ids.filtered(lambda m: m.product_id == self.product)
        missing = receipt.move_ids.filtered(lambda m: m.product_id == other)
        missing_line = missing.purchase_line_id
        existing_line = existing.purchase_line_id
        missing._action_cancel()
        order.invalidate_recordset()
        self.assertNotIn(receipt.state, ("done", "cancel"))
        self.assertTrue(order.sab_receipt_recovery_needed)
        self.assertTrue(missing_line.sab_receipt_line_recovery_needed)
        self.assertFalse(existing_line.sab_receipt_line_recovery_needed)
        self.assertEqual(existing_line.with_user(self.purchasing_user).action_sab_open_receipt_from_overview()["res_id"], receipt.id)
        snapshot = (existing.state, existing.product_uom_qty, existing.quantity, existing.picked)
        with self.assertRaises(AccessError):
            missing_line.with_user(self.approver_user).action_sab_recover_receipt_from_overview()
        action = missing_line.with_user(self.purchasing_user).action_sab_recover_receipt_from_overview()
        order.invalidate_recordset()
        repaired = missing_line.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
        self.assertEqual(len(repaired), 1)
        self.assertEqual(action["res_id"], receipt.id)
        self.assertEqual(repaired.picking_id, receipt)
        self.assertEqual(repaired.product_uom_qty, 2.0)
        self.assertEqual(repaired.quantity, 0.0)
        self.assertEqual((existing.state, existing.product_uom_qty, existing.quantity, existing.picked), snapshot)
        self.assertEqual(missing.state, "cancel")
        self.assertEqual(sum(order.order_line.mapped("qty_received")), 0.0)
        self.assertFalse(order.sab_receipt_recovery_needed)
        self.assertFalse(order.invoice_ids)
        with self.assertRaises(ValidationError):
            order.with_user(self.purchasing_user).action_sab_recover_receipt()

    def test_recover_partial_gap_on_existing_receipt_line(self):
        receipt = self._create_receipt([(self.product, 4.0, 20.0)])
        order = receipt.move_ids.purchase_line_id.order_id
        buyer_order = order.with_user(self.purchasing_user)
        Wizard = self.env["sab.receipt.entry"].with_user(self.purchasing_user)
        first = Wizard.browse(buyer_order.action_sab_receipt_entry()["res_id"])
        first.delivery_note = "SYN-GAP-1"
        first.line_ids.delivery_qty = 1
        first.action_book_partial()
        rest = order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
        self.assertEqual(len(rest), 1)
        stale = Wizard.browse(buyer_order.action_sab_receipt_entry()["res_id"])
        stale.delivery_note = "SYN-GAP-STALE"
        existing = rest.move_ids
        line = order.order_line
        self.assertEqual(existing.product_uom_qty, 3)
        # Synthetic open-move defect: two pieces of the existing rest demand
        # are missing, while one piece still has a native open movement.
        existing.write({"product_uom_qty": 1, "quantity": 0, "picked": False})
        self.env.flush_all()
        order.invalidate_recordset()
        line.invalidate_recordset()
        self.assertTrue(order.sab_receipt_recovery_needed)
        self.assertTrue(line.sab_receipt_line_recovery_needed)
        before = (existing.state, existing.product_uom_qty, existing.quantity, existing.picked)
        old_pickings = order.picking_ids
        self.assertEqual(line.qty_received, 1)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            line.with_user(self.approver_user).action_sab_recover_receipt_from_overview()
        action = line.with_user(self.purchasing_user).action_sab_recover_receipt_from_overview()
        self.assertEqual(action["res_id"], rest.id)
        self.assertEqual(order.picking_ids, old_pickings)
        repaired = rest.move_ids - existing
        self.assertEqual(len(repaired), 1)
        self.assertEqual(repaired.product_uom_qty, 2)
        self.assertEqual(repaired.quantity, 0)
        self.assertEqual((existing.state, existing.product_uom_qty, existing.quantity, existing.picked), before)
        self.assertEqual(line.qty_received, 1)
        self.assertEqual(line.product_qty, 4)
        self.assertEqual(receipt.state, "done")
        self.assertEqual(receipt.move_ids.quantity, 1)
        self.assertFalse(order.invoice_ids)
        self.assertFalse(order.sab_receipt_recovery_needed)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale.action_book()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            buyer_order.action_sab_recover_receipt()
        current = Wizard.browse(buyer_order.action_sab_receipt_entry()["res_id"])
        self.assertEqual(current.line_ids.delivery_qty, 3)
        current.delivery_note = "SYN-GAP-2"
        current.action_book_full()
        self.assertEqual(line.qty_received, 4)
        self.assertFalse(order.sab_receipt_recovery_needed)
        self.assertFalse(order.invoice_ids)

    def test_final_booking_boundary_requires_receipt_role(self):
        receipt = self._create_receipt()
        receipt.write({
            "sab_supplier_delivery_note_number": "LS-FINAL-ROLE-0001",
            "sab_supplier_delivery_note_date": fields.Date.today(),
        })
        receipt.move_ids.quantity = receipt.move_ids.product_uom_qty
        order = receipt.move_ids.purchase_line_id.order_id
        initial_state = receipt.state
        initial_pickings = order.picking_ids
        with self.assertRaises(AccessError):
            receipt.with_user(self.approver_user)._action_done()
        receipt.invalidate_recordset()
        order.invalidate_recordset()
        self.assertEqual(receipt.state, initial_state)
        self.assertEqual(order.picking_ids, initial_pickings)
        self.assertEqual(sum(order.order_line.mapped("qty_received")), 0.0)
        self.assertFalse(order.invoice_ids)
        receipt.with_user(self.warehouse_user).button_validate()
        self.assertEqual(receipt.state, "done")
        self.assertEqual(sum(order.order_line.mapped("qty_received")), 2.0)
        self.assertFalse(order.invoice_ids)
