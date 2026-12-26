from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user


class TestPurchaseSignalRequest(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.buyer = new_test_user(cls.env, login='signal_audit_buyer', groups='sab_project.group_sab_purchasing')
        cls.manager = new_test_user(cls.env, login='signal_audit_manager', groups='sab_project.group_sab_purchasing_manager')
        cls.director = new_test_user(cls.env, login='signal_audit_director', groups='sab_project.group_sab_management')
        cls.vendor = cls.env['res.partner'].create({'name': 'Ampel Antrag Lieferant'})
        cls.product = cls.env['product.product'].create({'name': 'Ampel Antrag Artikel', 'type': 'service'})
        cls.order = cls.env['purchase.order'].create({'partner_id': cls.vendor.id})

    def _line(self, signal):
        self.product.product_tmpl_id.write({'sab_purchase_signal': signal, 'sab_purchase_max_quantity': 1})
        return self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'product_id': self.product.id,
            'name': self.product.name, 'product_qty': 2,
            'product_uom_id': self.product.uom_id.id, 'price_unit': 10,
            'date_planned': fields.Datetime.now(),
        })

    def _request(self, line, reason='Ersatzbedarf'):
        return self.env['sab.purchase.signal.request'].with_user(self.buyer)._sab_create_signal_request(line.id, reason)

    def test_request_snapshot_and_generic_crud_protection(self):
        line = self._line('yellow')
        record = self._request(line, '  Ersatzbedarf  ').sudo()
        self.assertEqual(record.requested_by_uid, self.buyer.id)
        self.assertEqual(record.line_snapshot_id, line.id)
        self.assertEqual(record.reason, 'Ersatzbedarf')
        self.assertEqual(record.state, 'pending')
        self.assertTrue(record.requested_at)
        with self.assertRaises(ValidationError):
            self._request(line)
        with self.assertRaises(AccessError):
            record.write({'state': 'approved'})
        with self.assertRaises(AccessError):
            record.create({'reason': 'Falsch'})
        with self.assertRaises(AccessError):
            record.unlink()

    def test_red_requires_management_and_decision_is_terminal(self):
        record = self._request(self._line('red'))
        with self.assertRaises(AccessError):
            record.with_user(self.manager)._sab_decide_signal_request('approved')
        record.with_user(self.director)._sab_decide_signal_request('approved')
        self.assertEqual(record.sudo().state, 'approved')
        self.assertEqual(record.sudo().decided_by_uid, self.director.id)
        self.assertTrue(record.sudo().decided_at)
        with self.assertRaises(ValidationError):
            record.with_user(self.director)._sab_decide_signal_request('denied')

    def test_yellow_stale_request_and_missing_reason(self):
        line = self._line('yellow')
        with self.assertRaises(ValidationError):
            self._request(line, ' ')
        record = self._request(line)
        line.write({'product_qty': 3})
        with self.assertRaises(ValidationError):
            record.with_user(self.manager)._sab_decide_signal_request('approved')
        self.assertEqual(record.sudo().state, 'pending')
        fresh = self._request(line)
        fresh.with_user(self.manager)._sab_decide_signal_request('denied')
        self.assertEqual(fresh.sudo().state, 'denied')

    def test_ui_request_and_role_visibility(self):
        line = self._line('red')
        order = self.order.with_user(self.buyer)
        action = order.action_sab_open_signal_request()
        self.assertEqual(action['context']['default_order_id'], order.id)
        wizard = self.env['sab.purchase.signal.request.wizard'].with_user(self.buyer).create({
            'order_id': order.id, 'line_id': line.id, 'reason': 'Benötigter Ersatzartikel',
        })
        self.assertEqual(wizard.action_submit()['type'], 'ir.actions.act_window_close')
        store = self.env['sab.purchase.signal.request']
        record = store.with_user(self.buyer).search([('line_snapshot_id', '=', line.id)])
        self.assertEqual(len(record), 1)
        self.assertEqual(record.order_label, order.name)
        self.assertEqual(record.product_label, line.product_id.display_name)
        self.assertTrue(record.quantity_label)
        other = new_test_user(self.env, login='signal_other_buyer', groups='sab_project.group_sab_purchasing')
        self.assertFalse(store.with_user(other).search([('id', '=', record.id)]))
        with self.assertRaises(AccessError):
            record.with_user(other).action_approve()
        with self.assertRaises(AccessError):
            record.action_approve()
        with self.assertRaises(AccessError):
            record.with_user(self.manager).action_approve()
        record.with_user(self.director).action_approve()
        self.assertEqual(record.state, 'approved')

    def test_ui_wizard_rejects_foreign_order_and_standard_user(self):
        line = self._line('yellow')
        other_order = self.env['purchase.order'].create({'partner_id': self.vendor.id})
        wizard = self.env['sab.purchase.signal.request.wizard'].with_user(self.buyer).create({
            'order_id': other_order.id, 'line_id': line.id, 'reason': 'Falsche Zuordnung',
        })
        with self.assertRaises(ValidationError):
            wizard.action_submit()
        self.assertFalse(self.env['sab.purchase.signal.request'].sudo().search([
            ('line_snapshot_id', '=', line.id),
        ]))
        native = new_test_user(self.env, login='signal_native_buyer', groups='purchase.group_purchase_user')
        with self.assertRaises(AccessError):
            self.order.with_user(native).action_sab_open_signal_request()

    def test_ui_company_rule_blocks_review_outside_active_company(self):
        record = self._request(self._line('yellow'))
        other_company = self.env['res.company'].create({'name': 'Ampel Test Zweitfirma'})
        self.manager.write({'company_ids': [(4, other_company.id)]})
        restricted = record.with_user(self.manager).with_context(allowed_company_ids=[other_company.id])
        self.assertFalse(restricted.search([('id', '=', record.id)]))
        with self.assertRaises(AccessError):
            restricted.action_deny()
        self.assertEqual(record.sudo().state, 'pending')

    def test_notification_routing_red_and_yellow(self):
        self.buyer.email = 'buyer@example.invalid'
        self.manager.email = 'manager@example.invalid'
        self.director.email = 'director@example.invalid'
        self.vendor.email = 'vendor@example.invalid'
        other_company = self.env['res.company'].create({'name': 'Ampel Mail Zweitfirma'})
        outsider = new_test_user(self.env, login='signal_mail_outside',
            groups='sab_project.group_sab_management', company_id=other_company.id,
            company_ids=[(6, 0, [other_company.id])], email='outside@example.invalid')
        mail = self.env['mail.mail'].sudo()
        for signal in ('red', 'yellow'):
            record = self._request(self._line(signal), 'Vertrauliche Begründung').sudo()
            messages = mail.search([('subject', 'like', f'SAB-P Artikelfreigabe #{record.id}: %')])
            self.assertEqual(record.notification_count, len(messages))
            self.assertEqual(record.notification_status, 'queued')
            self.assertTrue(all(message.state == 'outgoing' for message in messages))
            recipients = messages.mapped('recipient_ids')
            self.assertIn(self.manager.partner_id, recipients)
            self.assertIn(self.director.partner_id, recipients)
            self.assertNotIn(self.vendor, recipients)
            self.assertNotIn(self.buyer.partner_id, recipients)
            self.assertNotIn(outsider.partner_id, recipients)
            manager_message = messages.filtered(lambda m: self.manager.partner_id in m.recipient_ids)
            self.assertEqual(len(manager_message), 1)
            self.assertIn('Zur Information' if signal == 'red' else 'Entscheidung erforderlich', manager_message.subject)
            self.assertTrue(all('Vertrauliche Begründung' not in (message.body_html or '') for message in messages))
            before = len(messages)
            with self.assertRaises(ValidationError):
                self._request(self.env['purchase.order.line'].browse(record.line_snapshot_id))
            self.assertEqual(mail.search_count([('subject', 'like', f'SAB-P Artikelfreigabe #{record.id}: %')]), before)

    def test_selected_line_guard_requires_exact_current_approval(self):
        line = self._line('yellow')
        buyer_line = line.with_user(self.buyer).with_context(sab_skip_signal_approval=True)
        with self.assertRaises(ValidationError):
            buyer_line._sab_assert_signal_approvals()
        record = self._request(line)
        with self.assertRaises(ValidationError):
            buyer_line._sab_assert_signal_approvals()
        record.with_user(self.manager)._sab_decide_signal_request('approved')
        self.assertTrue(buyer_line._sab_assert_signal_approvals())
        line.write({'product_qty': 3})
        with self.assertRaises(ValidationError):
            buyer_line._sab_assert_signal_approvals()
        fresh = self._request(line)
        fresh.with_user(self.manager)._sab_decide_signal_request('denied')
        with self.assertRaises(ValidationError):
            buyer_line._sab_assert_signal_approvals()
        self.assertEqual(self.order.state, 'draft')

    def test_selected_line_guard_green_and_red(self):
        line = self._line('green')
        buyer_line = line.with_user(self.buyer)
        self.assertTrue(buyer_line._sab_assert_signal_approvals())
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        with self.assertRaises(ValidationError):
            buyer_line._sab_assert_signal_approvals()
        record = self._request(line)
        record.with_user(self.director)._sab_decide_signal_request('approved')
        self.assertTrue(buyer_line._sab_assert_signal_approvals())
        second = self._line('red')
        with self.assertRaises(ValidationError):
            (buyer_line | second.with_user(self.buyer))._sab_assert_signal_approvals()
        self.assertEqual(self.order.state, 'draft')

    def test_group_request_split_yellow_and_stale_membership(self):
        first = self._line('yellow')
        second = self._line('yellow')
        self.product.product_tmpl_id.write({'sab_purchase_max_quantity': 3})
        store = self.env['sab.purchase.signal.group.request']
        buyer = store.with_user(self.buyer)
        manager = store.with_user(self.manager)
        request_id = buyer._sab_create_group_request(self.order.id, self.product.id, '  Mengenüberschreitung  ')
        record = store.sudo().browse(request_id)
        self.assertEqual(record.reason, 'Mengenüberschreitung')
        self.assertEqual(record.required_role, 'purchasing_manager')
        self.assertEqual(record.requested_by_uid, self.buyer.id)
        with self.assertRaises(ValidationError):
            buyer._sab_create_group_request(self.order.id, self.product.id, 'Doppelt')
        with self.assertRaises(AccessError):
            record.write({'state': 'approved'})
        with self.assertRaises(AccessError):
            record.unlink()
        self.assertIn(record.id, buyer.search([]).ids)
        second.write({'product_qty': 3})
        second.write({'product_qty': 2})
        with self.assertRaises(ValidationError):
            manager._sab_decide_group_request(request_id, 'approved')
        fresh_id = buyer._sab_create_group_request(self.order.id, self.product.id, 'Neuer Stand')
        manager._sab_decide_group_request(fresh_id, 'approved')
        fresh = store.sudo().browse(fresh_id)
        self.assertEqual(fresh.state, 'approved')
        self.assertEqual(fresh.decided_by_uid, self.manager.id)
        self.assertEqual(record.state, 'pending')
        self.assertEqual(first.product_qty, 2)
        self.assertEqual(self.order.state, 'draft')

    def test_group_request_red_roles_and_terminal_decision(self):
        self._line('red')
        store = self.env['sab.purchase.signal.group.request']
        request_id = store.with_user(self.buyer)._sab_create_group_request(self.order.id, self.product.id, 'Rot')
        with self.assertRaises(AccessError):
            store.with_user(self.manager)._sab_decide_group_request(request_id, 'approved')
        store.with_user(self.director)._sab_decide_group_request(request_id, 'denied')
        record = store.sudo().browse(request_id)
        self.assertEqual(record.state, 'denied')
        self.assertEqual(record.decided_by_uid, self.director.id)
        with self.assertRaises(ValidationError):
            store.with_user(self.director)._sab_decide_group_request(request_id, 'approved')

    def test_group_ui_and_notification(self):
        first = self._line('yellow')
        self._line('yellow')
        self.product.product_tmpl_id.write({'sab_purchase_max_quantity': 3})
        self.manager.partner_id.email = 'group-manager@example.invalid'
        self.director.partner_id.email = 'group-director@example.invalid'
        order = self.order.with_user(self.buyer)
        action = order.action_sab_open_signal_group_request()
        self.assertEqual(action['context']['default_order_id'], order.id)
        wizard = self.env['sab.purchase.signal.group.request.wizard'].with_user(self.buyer).create({
            'order_id': order.id, 'line_id': first.id, 'reason': 'Vertraulicher Gruppenbedarf',
        })
        self.assertEqual(wizard.action_submit()['type'], 'ir.actions.act_window_close')
        store = self.env['sab.purchase.signal.group.request']
        record = store.with_user(self.buyer).search([('order_snapshot_id', '=', order.id)])
        self.assertEqual(len(record), 1)
        self.assertEqual(record.order_label, order.name)
        self.assertTrue(record.quantity_label.startswith('4 '))
        self.assertTrue(record.maximum_label.startswith('3 '))
        other = new_test_user(self.env, login='group_other_buyer', groups='sab_project.group_sab_purchasing')
        self.assertFalse(store.with_user(other).search([('id', '=', record.id)]))
        with self.assertRaises(AccessError):
            record.with_user(other).action_approve()
        with self.assertRaises(AccessError):
            record.action_approve()
        messages = self.env['mail.mail'].sudo().search([
            ('subject', 'like', f'SAB-P Artikel-Gruppenfreigabe #{record.id}: %'),
        ])
        self.assertEqual(record.notification_count, len(messages))
        self.assertEqual(record.notification_status, 'queued')
        self.assertIn(self.manager.partner_id, messages.mapped('recipient_ids'))
        self.assertIn(self.director.partner_id, messages.mapped('recipient_ids'))
        self.assertNotIn(self.vendor, messages.mapped('recipient_ids'))
        self.assertTrue(all('Vertraulicher Gruppenbedarf' not in (msg.body_html or '') for msg in messages))
        record.with_user(self.manager).action_approve()
        self.assertEqual(record.sudo().state, 'approved')
        self.assertEqual(self.order.state, 'draft')

    def test_group_ui_rejects_foreign_order_and_red_manager_decision(self):
        line = self._line('red')
        other_order = self.env['purchase.order'].create({'partner_id': self.vendor.id})
        wizard_model = self.env['sab.purchase.signal.group.request.wizard'].with_user(self.buyer)
        wizard = wizard_model.create({'order_id': other_order.id, 'line_id': line.id, 'reason': 'Falsch'})
        with self.assertRaises(ValidationError):
            wizard.action_submit()
        wizard = wizard_model.create({'order_id': self.order.id, 'line_id': line.id, 'reason': 'Rot'})
        wizard.action_submit()
        store = self.env['sab.purchase.signal.group.request']
        record = store.with_user(self.buyer).search([('order_snapshot_id', '=', self.order.id)])
        self.assertEqual(len(record), 1)
        with self.assertRaises(AccessError):
            record.with_user(self.manager).action_approve()
        record.with_user(self.director).action_deny()
        self.assertEqual(record.sudo().state, 'denied')

    def test_group_guard_split_and_stale(self):
        first = self._line('yellow')
        second = self._line('yellow')
        self.product.product_tmpl_id.write({'sab_purchase_max_quantity': 3})
        order = self.order.with_user(self.buyer).with_context(sab_skip_signal_approval=True)
        store = self.env['sab.purchase.signal.group.request']
        with self.assertRaises(ValidationError):
            order._sab_assert_signal_group_approvals()
        request_id = store.with_user(self.buyer)._sab_create_group_request(
            order.id, self.product.id, 'Gesamtmenge')
        with self.assertRaises(ValidationError):
            order._sab_assert_signal_group_approvals()
        store.with_user(self.manager)._sab_decide_group_request(request_id, 'approved')
        self.assertTrue(order._sab_assert_signal_group_approvals())
        second.write({'product_qty': 3})
        second.write({'product_qty': 2})
        with self.assertRaises(ValidationError):
            order._sab_assert_signal_group_approvals()
        self.assertEqual(first.product_qty, 2)
        self.assertEqual(order.state, 'draft')

    def test_group_guard_green_and_denied_red(self):
        self._line('green')
        order = self.order.with_user(self.buyer)
        self.assertTrue(order._sab_assert_signal_group_approvals())
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        store = self.env['sab.purchase.signal.group.request']
        request_id = store.with_user(self.buyer)._sab_create_group_request(
            order.id, self.product.id, 'Rot')
        store.with_user(self.director)._sab_decide_group_request(request_id, 'denied')
        with self.assertRaises(ValidationError):
            order._sab_assert_signal_group_approvals()
        self.assertEqual(order.state, 'draft')
