from datetime import timedelta

from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user


class TestSabStandardPurchaseApproval(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.purchasing_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Einkauf Standardbestellung",
                "login": "einkauf-standard@example.invalid",
                "email": "einkauf-standard@example.invalid",
                "mobile_access": False,
                "purchasing_access": True,
                "purchase_approval_access": False,
                "warehouse_access": False,
            }
        )
        cls.purchasing_profile.action_create_or_update_user()
        cls.purchasing_user = cls.purchasing_profile.user_id

        cls.approver_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Freigabe Standardbestellung",
                "login": "freigabe-standard@example.invalid",
                "email": "freigabe-standard@example.invalid",
                "mobile_access": False,
                "purchasing_access": False,
                "purchase_approval_access": True,
                "warehouse_access": False,
            }
        )
        cls.approver_profile.action_create_or_update_user()
        cls.approver_user = cls.approver_profile.user_id

        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Lieferant Standardfreigabe",
                "supplier_rank": 1,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Prüfservice Standardfreigabe",
                "type": "service",
                "purchase_ok": True,
                "sale_ok": False,
            }
        )

    def _create_sab_purchase_order(self, suite=True):
        return self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "sab_is_suite_order": suite,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": self.product.display_name,
                            "product_qty": 1.0,
                            "product_uom_id": self.product.uom_id.id,
                            "price_unit": 100.0,
                            "date_planned": fields.Datetime.now(),
                        },
                    )
                ],
            }
        )

    def test_purchase_requires_separate_sab_approval(self):
        order = self._create_sab_purchase_order()

        order.with_user(self.purchasing_user).button_confirm()
        self.assertEqual(order.state, "to approve")

        with self.assertRaises(AccessError):
            order.with_user(self.purchasing_user).button_approve()

        order.with_user(self.approver_user).button_approve()
        self.assertEqual(order.state, "purchase")

        with self.assertRaises(AccessError):
            order.with_user(self.approver_user).button_cancel()

        order.with_user(self.purchasing_user).button_cancel()
        self.assertEqual(order.state, "cancel")

        with self.assertRaises(ValidationError):
            order.with_user(self.purchasing_user).button_draft()

    def test_signal_group_gate_rechecks_at_final_approval(self):
        director = new_test_user(self.env, login='signal_transition_director',
                                 groups='sab_project.group_sab_management')
        order = self._create_sab_purchase_order()
        template = self.product.product_tmpl_id
        template.write({'sab_purchase_signal': 'red'})
        buyer_order = order.with_user(self.purchasing_user).with_context(sab_skip_signal_approval=True)
        approver_order = order.with_user(self.approver_user).with_context(sab_skip_signal_approval=True)
        store = self.env['sab.purchase.signal.group.request']
        with self.assertRaises(ValidationError):
            buyer_order.button_confirm()
        self.assertEqual(order.state, 'draft')
        with self.assertRaises(ValidationError):
            approver_order.button_approve(force=True)
        self.assertEqual(order.state, 'draft')
        request = store.with_user(self.purchasing_user)._sab_create_group_request(
            order.id, self.product.id, 'Artikel erforderlich')
        store.with_user(director)._sab_decide_group_request(request, 'approved')
        buyer_order.button_confirm()
        self.assertEqual(order.state, 'to approve')
        template.write({'sab_purchase_signal': 'green'})
        template.write({'sab_purchase_signal': 'red'})
        with self.assertRaises(ValidationError):
            approver_order.button_approve(force=True)
        self.assertEqual(order.state, 'to approve')
        fresh = store.with_user(self.purchasing_user)._sab_create_group_request(
            order.id, self.product.id, 'Neue Regelrevision')
        store.with_user(director)._sab_decide_group_request(fresh, 'approved')
        approver_order.button_approve()
        self.assertEqual(order.state, 'purchase')

    def test_signal_group_gate_sums_split_yellow_before_confirmation(self):
        order = self._create_sab_purchase_order()
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'yellow',
                                            'sab_purchase_max_quantity': 1})
        order.order_line.copy({'order_id': order.id})
        self.assertEqual(len(order.order_line), 2)
        self.assertEqual(sum(order.order_line.mapped('product_qty')), 2)
        with self.assertRaises(ValidationError):
            order.with_user(self.purchasing_user).button_confirm()
        self.assertEqual(order.state, 'draft')

    def test_direct_suite_state_and_marker_writes_are_rejected(self):
        order = self._create_sab_purchase_order()
        buyer = order.with_user(self.purchasing_user).with_context(
            sab_purchase_approval_transition=True, sab_skip_signal_approval=True)
        for vals in ({'state': 'to approve'}, {'state': 'purchase'},
                     {'state': 'cancel'}, {'sab_is_suite_order': False}):
            with self.assertRaises(AccessError):
                buyer.write(vals)
        with self.assertRaises(AccessError):
            order.sudo().write({'state': 'purchase'})
        self.assertEqual(order.state, 'draft')
        self.assertTrue(order.sab_is_suite_order)
        buyer.button_confirm()
        order.with_user(self.approver_user).button_approve()
        self.assertEqual(order.state, 'purchase')
        with self.assertRaises(AccessError):
            buyer.write({'state': 'draft'})
        with self.assertRaises(AccessError):
            buyer.write({'state': 'cancel'})
        buyer.button_cancel()
        self.assertEqual(order.state, 'cancel')
        with self.assertRaises(AccessError):
            buyer.write({'state': 'purchase'})

    def test_suite_create_defaults_and_mixed_state_write(self):
        model = self.env['purchase.order']
        with self.assertRaises(AccessError):
            model.with_context(default_sab_is_suite_order=True,
                               default_state='purchase').create({'partner_id': self.vendor.id})
        with self.assertRaises(AccessError):
            model.create({'partner_id': self.vendor.id, 'sab_is_suite_order': True,
                          'state': 'to approve'})
        order = self._create_sab_purchase_order()
        regular = self._create_sab_purchase_order(suite=False)
        with self.assertRaises(AccessError):
            (regular | order).write({'state': 'to approve'})
        self.assertEqual(order.state, 'draft')
        self.assertEqual(regular.state, 'draft')
        regular.write({'state': 'to approve'})
        self.assertEqual(regular.state, 'to approve')
        with self.assertRaises(AccessError):
            regular.write({'sab_is_suite_order': True})
        self.assertFalse(regular.sab_is_suite_order)

    def test_suite_line_cannot_be_moved_to_regular_order(self):
        suite = self._create_sab_purchase_order()
        regular = self._create_sab_purchase_order(suite=False)
        target = self._create_sab_purchase_order()
        line = suite.order_line
        with self.assertRaises(AccessError):
            line.with_user(self.purchasing_user).write({'order_id': regular.id})
        self.assertEqual(line.order_id, suite)
        with self.assertRaises(AccessError):
            (regular.order_line | line).write({'order_id': regular.id})
        self.assertEqual(line.order_id, suite)
        line.write({'order_id': target.id})
        self.assertEqual(line.order_id, target)

    def test_regular_order_rejects_requirement_context_and_direct_link(self):
        regular = self._create_sab_purchase_order(suite=False)
        # The guard must reject before any requirement lookup or bridge write.
        probe_id = 2147483647
        with self.assertRaises(AccessError):
            regular.order_line.write({'sab_purchase_requirement_id': probe_id})
        with self.assertRaises(AccessError):
            self.env['purchase.order.line'].with_context(
                default_order_id=regular.id,
                default_sab_purchase_requirement_id=probe_id,
            ).create({'name': 'Unzulässige Zuordnung'})
        self.assertFalse(regular.order_line.sab_purchase_requirement_id)

    def test_sent_rfq_merge_rejected_before_any_order_changes(self):
        draft = self._create_sab_purchase_order()
        sent = self._create_sab_purchase_order()
        sent.with_user(self.purchasing_user).write({'state': 'sent'})
        line_ids = (draft.order_line.ids, sent.order_line.ids)
        revisions = (draft.sab_purchase_membership_revision,
                     sent.sab_purchase_membership_revision)
        with self.assertRaises(ValidationError):
            (draft | sent).with_user(self.purchasing_user).action_sab_merge_selected_orders()
        self.assertEqual((draft.state, sent.state), ('draft', 'sent'))
        self.assertEqual((draft.order_line.ids, sent.order_line.ids), line_ids)
        self.assertEqual((draft.sab_purchase_membership_revision,
                          sent.sab_purchase_membership_revision), revisions)

    def test_single_sent_rfq_remains_unchanged_in_merge_selection(self):
        order = self._create_sab_purchase_order()
        buyer = order.with_user(self.purchasing_user)
        buyer.write({'state': 'sent'})
        lines = order.order_line
        revision = order.sab_purchase_membership_revision
        action = buyer.action_sab_merge_selected_orders()
        self.assertEqual(action['domain'], [('id', 'in', order.ids)])
        self.assertEqual(order.state, 'sent')
        self.assertEqual(order.order_line, lines)
        self.assertEqual(order.sab_purchase_membership_revision, revision)

    def test_merge_keeps_different_commercial_terms_separate(self):
        term = self.env['account.payment.term'].create({'name': 'SAB-P Testzahlungsziel'})
        fiscal = self.env['account.fiscal.position'].create({
            'name': 'SAB-P Teststeuerposition', 'company_id': self.env.company.id,
        })
        incoterm = self.env['account.incoterms'].create({
            'name': 'SAB-P Testlieferkondition', 'code': 'ZZZ',
        })
        for field, value in (
            ('payment_term_id', term.id), ('fiscal_position_id', fiscal.id),
            ('incoterm_id', incoterm.id), ('partner_ref', 'SAB-TEST-REF'),
            ('note', '<p>SAB-P Testkondition</p>'),
        ):
            with self.subTest(field=field):
                first = self._create_sab_purchase_order()
                second = self._create_sab_purchase_order()
                first.write({field: False})
                second.write({field: value})
                self.assertNotEqual(first[field], second[field])
                before = [(o.state, o.order_line.ids, o[field],
                           o.sab_purchase_membership_revision) for o in (first, second)]
                action = (first | second).with_user(self.purchasing_user).action_sab_merge_selected_orders()
                self.assertEqual(set(action['domain'][0][2]), {first.id, second.id})
                after = [(o.state, o.order_line.ids, o[field],
                          o.sab_purchase_membership_revision) for o in (first, second)]
                self.assertEqual(after, before)

    def test_merge_same_commercial_terms_preserves_lines(self):
        first = self._create_sab_purchase_order()
        second = self._create_sab_purchase_order()
        terms = {'partner_ref': 'SAB-TEST-SAME', 'note': '<p>Gleiche Kondition</p>'}
        (first | second).write(terms)
        second.date_order = first.date_order + timedelta(days=1)
        moved = second.order_line
        moved.write({
            'name': 'SYN individuell vereinbarter Bestelltext',
            'price_unit': 123.45,
            'discount': 7.0,
            'date_planned': second.date_order + timedelta(days=19),
        })
        moved.flush_recordset()
        reviewed = (moved.name, moved.price_unit, moved.discount, moved.date_planned,
                    moved.product_qty, moved.price_subtotal, moved.price_tax, moved.price_total)
        line_ids = set((first.order_line | second.order_line).ids)
        amount = first.amount_total + second.amount_total
        action = (first | second).with_user(self.purchasing_user).action_sab_merge_selected_orders()
        self.assertEqual(action['domain'], [('id', 'in', first.ids)])
        self.assertEqual(first.state, 'draft')
        self.assertEqual(second.state, 'cancel')
        self.assertEqual(set(first.order_line.ids), line_ids)
        self.assertAlmostEqual(first.amount_total, amount, places=2)
        self.assertEqual(first.partner_ref, terms['partner_ref'])
        self.assertIn('Gleiche Kondition', first.note)
        self.assertEqual(moved.order_id, first)
        self.assertEqual(
            (moved.name, moved.price_unit, moved.discount, moved.date_planned,
             moved.product_qty, moved.price_subtotal, moved.price_tax, moved.price_total), reviewed)

    def test_open_dispatch_blocks_missing_group_approval(self):
        order = self._create_sab_purchase_order()
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        buyer = order.with_user(self.purchasing_user).with_context(sab_skip_signal_approval=True)
        with self.assertRaises(ValidationError):
            buyer.action_rfq_send()
        with self.assertRaises(ValidationError):
            buyer.print_quotation()
        self.assertEqual(order.state, 'draft')

    def test_composer_rechecks_after_open_and_rejects_mass_mail(self):
        order = self._create_sab_purchase_order()
        buyer = order.with_user(self.purchasing_user).with_context(sab_order_dashboard=True)
        action = buyer.action_sab_send_supplier_inquiry()
        self.assertEqual(action['res_model'], 'mail.compose.message')
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.sab_order_sent_at or order.sab_order_mail_id)
        composer = self.env['mail.compose.message'].with_user(self.purchasing_user).with_context(
            **action['context']).create({})
        # Complete deferred template/attachment computation while the order is
        # still green, as at the end of the actual dialog-opening RPC.
        self.env.flush_all()
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        with self.assertRaises(ValidationError):
            composer._action_send_mail_comment(order.ids)
        with self.assertRaises(ValidationError):
            composer._action_send_mail_mass_mail(order.ids)
        self.assertEqual(order.state, 'draft')

    def test_native_purchase_renderers_block_before_document_generation(self):
        order = self._create_sab_purchase_order()
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        reports = self.env['ir.actions.report'].with_user(self.purchasing_user).with_context(
            sab_skip_signal_approval=True)
        for report_ref in ('purchase.report_purchaseorder', 'purchase.report_purchasequotation'):
            for renderer in (reports._render_qweb_pdf, reports._render_qweb_html,
                             reports._render_qweb_text):
                with self.assertRaises(ValidationError):
                    renderer(report_ref, order.ids)
        self.assertEqual(order.state, 'draft')

    def test_native_purchase_report_guard_preserves_regular_and_historical_orders(self):
        regular = self._create_sab_purchase_order(suite=False)
        historical = self._create_sab_purchase_order()
        historical.with_user(self.purchasing_user).button_confirm()
        historical.with_user(self.approver_user).button_approve()
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        reports = self.env['ir.actions.report'].with_user(self.purchasing_user)
        for report_ref in ('purchase.report_purchaseorder', 'purchase.report_purchasequotation'):
            reports._sab_check_native_purchase_report(report_ref, (regular | historical).ids)
        self.assertEqual(regular.state, 'draft')
        self.assertEqual(historical.state, 'purchase')

    def test_direct_approval_from_draft_and_sent_creates_one_receipt(self):
        product = self.env["product.product"].create({
            "name": "SAB-P synthetischer Lagerartikel Direktfreigabe",
            "type": "consu", "is_storable": True, "purchase_ok": True,
        })
        for initial in ("draft", "sent"):
            with self.subTest(initial=initial):
                order = self._create_sab_purchase_order()
                order.order_line.write({"product_id": product.id})
                if initial == "sent":
                    order.with_user(self.purchasing_user).write({"state": "sent"})
                self.assertEqual(order.state, initial)
                self.assertFalse(order.picking_ids)
                approver = order.with_user(self.approver_user)
                with self.assertRaises(AccessError):
                    order.with_user(self.purchasing_user).button_approve(force=True)
                self.assertEqual(order.state, initial)
                approver.button_approve()
                self.assertEqual(order.state, "purchase")
                self.assertEqual(len(order.picking_ids), 1)
                self.assertEqual(len(order.picking_ids.move_ids), 1)
                self.assertEqual(order.picking_ids.move_ids.product_uom_qty, 1)
                picking_ids = order.picking_ids.ids
                approval_date = order.date_approve
                audit = order.message_ids.filtered(
                    lambda msg: "Bestellung freigegeben durch" in msg.body
                ).ids
                self.assertEqual(len(audit), 1)
                approver.button_approve()
                self.assertEqual(order.picking_ids.ids, picking_ids)
                self.assertEqual(order.date_approve, approval_date)
                self.assertEqual(order.message_ids.filtered(
                    lambda msg: "Bestellung freigegeben durch" in msg.body
                ).ids, audit)

    def test_direct_approval_does_not_skip_empty_order_preflight(self):
        order = self.env["purchase.order"].create({
            "partner_id": self.vendor.id, "sab_is_suite_order": True,
        })
        with self.assertRaises(ValidationError):
            order.with_user(self.approver_user).button_approve()
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.picking_ids)

    def test_empty_or_note_only_order_cannot_be_approved_in_batch(self):
        valid = self._create_sab_purchase_order()
        empty = self.env["purchase.order"].create({
            "partner_id": self.vendor.id, "sab_is_suite_order": True,
            "order_line": [(0, 0, {"display_type": "line_note", "name": "Nur Hinweis"})],
        })
        batch = valid | empty
        for action in (batch.with_user(self.purchasing_user).button_confirm,
                       batch.with_user(self.approver_user).button_approve):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                action()
            self.assertEqual(valid.state, "draft")
            self.assertEqual(empty.state, "draft")
            self.assertFalse(batch.picking_ids)

    def test_direct_approval_preserves_cancelled_orders(self):
        order = self._create_sab_purchase_order()
        order.with_user(self.purchasing_user).button_cancel()
        order.with_user(self.approver_user).button_approve(force=True)
        self.assertEqual(order.state, "cancel")
        self.assertFalse(order.picking_ids)

    def test_bulk_direct_approval_preserves_order_identity(self):
        product = self.env["product.product"].create({
            "name": "SAB-P synthetischer Sammelfreigabeartikel",
            "type": "consu", "is_storable": True, "purchase_ok": True,
        })
        draft, sent, pending = (self._create_sab_purchase_order() for _ in range(3))
        orders = draft | sent | pending
        orders.order_line.write({"product_id": product.id})
        sent.with_user(self.purchasing_user).write({"state": "sent"})
        pending.with_user(self.purchasing_user).button_confirm()
        before = {order.id: order.order_line.ids for order in orders}
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            orders.with_user(self.purchasing_user).action_sab_direct_order()
        self.assertEqual((draft.state, sent.state, pending.state),
                         ("draft", "sent", "to approve"))
        self.assertFalse(orders.picking_ids)
        action = orders.with_user(self.approver_user).action_sab_direct_order()
        self.assertEqual(set(action["domain"][0][2]), set(orders.ids))
        self.assertEqual(set(orders.mapped("state")), {"purchase"})
        self.assertEqual({order.id: order.order_line.ids for order in orders}, before)
        for order in orders:
            self.assertEqual(len(order.picking_ids), 1)
            self.assertEqual(len(order.picking_ids.move_ids), 1)
        pickings = orders.picking_ids.ids
        orders.with_user(self.approver_user).action_sab_direct_order()
        self.assertEqual(orders.picking_ids.ids, pickings)
        for order in orders:
            self.assertEqual(len(order.message_ids.filtered(
                lambda msg: "Bestellung freigegeben durch" in msg.body)), 1)

    def test_bulk_direct_approval_rejects_mixed_and_invalid_selection(self):
        valid = self._create_sab_purchase_order()
        regular = self._create_sab_purchase_order(suite=False)
        cancelled = self._create_sab_purchase_order()
        cancelled.with_user(self.purchasing_user).button_cancel()
        empty = self.env["purchase.order"].create({
            "partner_id": self.vendor.id, "sab_is_suite_order": True,
        })
        for invalid in (regular, cancelled, empty):
            with self.subTest(invalid=invalid.id):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    (valid | invalid).with_user(self.approver_user).action_sab_direct_order()
                self.assertEqual(valid.state, "draft")
                self.assertFalse(valid.picking_ids)
        self.assertEqual(regular.state, "draft")
        self.assertEqual(cancelled.state, "cancel")
        self.assertEqual(empty.state, "draft")

    def test_project_purchase_tab_requires_native_purchase_read_access(self):
        # The project form also requests fields of inactive tabs. A native
        # purchase.order M2M blocks web_read for a technical manager even
        # when the project has no orders yet.
        form_id = self.env.ref("project.edit_project").id
        for role, extra, allowed in (
            ("technical", (), False),
            ("buyer", ("sab_project.group_sab_purchasing",), True),
            ("warehouse", ("sab_project.group_sab_warehouse",), True),
            ("approver", ("sab_project.group_sab_purchase_approver",), True),
        ):
            with self.subTest(role=role):
                groups = ("base.group_user", "project.group_project_manager",
                          "sales_team.group_sale_manager") + extra
                user = new_test_user(
                    self.env, login=f"sab-project-tab-{role}@example.invalid",
                    groups=",".join(groups),
                )
                self.assertEqual(self.env["purchase.order"].with_user(user).has_access("read"), allowed)
                view = self.env["project.project"].with_user(user).get_view(
                    view_id=form_id, view_type="form")
                arch = etree.fromstring(view["arch"].encode())
                self.assertTrue(arch.xpath("//page[@name='sab_total_material']"))
                self.assertTrue(arch.xpath("//page[@name='sab_project_switchboards']"))
                self.assertEqual(bool(arch.xpath("//page[@name='sab_project_purchase_orders']")), allowed)
                self.assertEqual(bool(arch.xpath("//field[@name='sab_standard_purchase_order_ids']")), allowed)
