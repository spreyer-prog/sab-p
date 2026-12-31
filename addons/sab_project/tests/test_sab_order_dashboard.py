"""Outbound mail checks with an isolated fake PDF, no transport and no recipients contacted."""
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user


class TestSabOrderDashboard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # On Odoo.sh DEV missing test routing intentionally opens the contact
        # editor before PDF rendering. Configure a non-routable test inbox only
        # in this TransactionCase. Never disable the vendor protection.
        from ..models.sab_vendor_contact import DEV_KEY, _development
        cls.dev_inbox = "sandbox@example.invalid" if _development(cls.env) else False
        if cls.dev_inbox:
            cls.env["ir.config_parameter"].sudo().set_param(DEV_KEY, cls.dev_inbox)
        cls.vendor = cls.env["res.partner"].create({
            "name": "Bestellung Test", "email": "vendor@example.invalid", "supplier_rank": 1,
            "street": "Testweg 1", "zip": "12345", "city": "Teststadt",
            "country_id": cls.env.ref("base.de").id,
            "property_supplier_payment_term_id": cls.env.ref("account.account_payment_term_immediate").id,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Prüfdienst", "type": "service", "purchase_ok": True,
        })
        cls.buyer = new_test_user(cls.env, login="order_dashboard_buyer",
                                  email="buyer@example.invalid", groups="sab_project.group_sab_purchasing")
        cls.warehouse = new_test_user(cls.env, login="order_dashboard_stock",
                                      groups="sab_project.group_sab_warehouse")

    def _order(self):
        return self.env["purchase.order"].create({
            "partner_id": self.vendor.id, "sab_is_suite_order": True,
            "order_line": [Command.create({
                "product_id": self.product.id, "name": self.product.name,
                "product_qty": 1.0, "product_uom_id": self.product.uom_id.id,
                "price_unit": 100.0, "date_planned": fields.Datetime.now(),
            })],
        })

    def test_order_choice_manual_approval_is_not_a_dispatch(self):
        order = self._order().with_context(sab_order_dashboard=True)
        with patch.object(type(self.env["mail.mail"]), "send_after_commit") as outbox:
            action = order.action_sab_choose_order()
            wizard = self.env[action["res_model"]].browse(action["res_id"])
            self.assertTrue(wizard.can_manual and wizard.can_mail)
            self.assertEqual(order.state, "draft")
            with self.assertRaises(AccessError):
                order.with_user(self.warehouse).action_sab_choose_order()
            wizard.action_manual()
            self.assertEqual(order.state, "purchase")
            self.assertFalse(order.sab_order_sent_at or order.sab_order_mail_id or order.sab_order_dispatch_state)
            with self.assertRaises(ValidationError):
                wizard.action_mail()
            outbox.assert_not_called()
        buyer = order.with_user(self.buyer)
        action = buyer.action_sab_choose_order()
        wizard = buyer.env[action["res_model"]].browse(action["res_id"])
        self.assertFalse(wizard.can_manual)
        self.assertTrue(wizard.can_mail)
        with (
            patch.object(type(self.env["ir.actions.report"]), "_render_qweb_pdf",
                         return_value=(b"%PDF-1.4 test", "pdf")),
            patch.object(type(self.env["mail.mail"]), "send_after_commit") as outbox,
        ):
            wizard.action_mail()
            outbox.assert_called_once()
            self.assertEqual(order.sab_order_dispatch_state, "pending")
            self.assertFalse(order.sab_order_sent_at)

    def test_free_order_missing_incoming_type_stops_before_create(self):
        vendor = self.env['sab.supplier'].create({'name': 'SYN Lieferant ohne Lagereingang'})
        Purchase = self.env['purchase.order']
        # Reproduce an unconfigured company without archiving real warehouse settings.
        with (
            patch.object(type(Purchase), 'default_get', return_value={'picking_type_id': False}),
            patch.object(type(Purchase), 'create') as create,
        ):
            with self.assertRaisesRegex(ValidationError, 'fehlt ein direkter Wareneingang') as error:
                vendor.with_user(self.buyer).action_sab_create_free_purchase_order()
            self.assertIn(self.buyer.company_id.display_name, str(error.exception))
            create.assert_not_called()

    def test_vendor_missing_opens_editor_before_approval_and_never_queues(self):
        vendor = self.env["sab.supplier"].create({"name": "SYN Lieferant ohne Kontaktdaten"})
        action = vendor.with_user(self.buyer).action_sab_create_free_purchase_order()
        order = self.env["purchase.order"].browse(action["res_id"])
        buyer = order.with_user(self.buyer).with_context(sab_order_dashboard=True)
        other = self._order()
        with patch.object(type(self.env["mail.mail"]), "send_after_commit") as outbox:
            result = (buyer | other.with_env(buyer.env)).action_sab_order_and_send()
            outbox.assert_not_called()
        self.assertEqual(result["res_model"], "sab.vendor.contact")
        self.assertEqual(order.state, "draft")
        self.assertEqual(other.state, "draft")
        self.assertFalse(order.sab_order_mail_id or other.sab_order_mail_id)
        editor = self.env[result["res_model"]].with_user(self.buyer).browse(result["res_id"])
        self.assertIn("PLZ", editor.missing)
        self.assertEqual(editor.partner_id, vendor.partner_id)
        with self.assertRaises(AccessError):
            editor.write({"partner_id": self.vendor.id})
        with self.assertRaises(AccessError):
            vendor.with_user(self.warehouse).action_sab_vendor_contact()
        term = self.env.ref("account.account_payment_term_immediate")
        editor.write({"email": "syn@example.invalid", "country_id": self.env.ref("base.de").id,
                      "street": "Testweg 7", "zip": "12345", "city": "Teststadt",
                      "payment_term_id": term.id, "use_for_draft": True})
        editor.action_save()
        self.assertEqual(order.payment_term_id, term)
        self.assertEqual(vendor.partner_id.email, "syn@example.invalid")
        self.assertEqual(buyer._sab_dispatch_recipient(), self.dev_inbox or "syn@example.invalid")
        self.assertFalse(buyer.sab_vendor_missing)
        next_id = vendor.with_user(self.buyer).action_sab_create_free_purchase_order()["res_id"]
        self.assertEqual(order.browse(next_id).payment_term_id, term)
        self.assertEqual(order.state, "draft")

    def test_buyer_corrects_contact_and_finds_supplier_type(self):
        first, second = self.env['sab.supplier'].create([
            {'name': 'SYN Vertrieb', 'supplier_number': 'SYN-121'},
            {'name': 'SYN Handel', 'supplier_number': 'SYN-122'},
        ])
        product = self.env['product.product'].create({
            'name': 'SYN Wandgehäuse', 'purchase_ok': True, 'is_storable': True,
        })
        article = self.env['sab.supplier.product'].create({
            'odoo_product_id': product.id, 'supplier_id': second.id,
            'supplier_article_number': 'SYN-9123', 'datanorm_type_name': 'SY216W',
            'purchase_price': 17.50,
        })
        env = self.env(user=self.buyer)
        order = env['purchase.order'].browse(first.with_env(env).action_sab_create_free_purchase_order()['res_id'])
        old = env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        old.write({'catalog_product_id': product.id, 'usage': 'stock'})
        # The supplier master can have changed since someone opened a draft.
        first.partner_id = self.env['res.partner'].create({'name': 'SYN Lieferantenkontakt'})
        action = order.action_sab_vendor_contact()
        self.assertEqual(action['res_model'], 'sab.purchase.vendor.choice')
        wizard = env[action['res_model']].browse(action['res_id'])
        self.assertEqual(env['sab.supplier'].name_search('SYN-122')[0][0], second.id)
        wizard.supplier_id = second.id
        wizard.action_apply()
        self.assertFalse(order.sab_vendor_link_error)
        with self.assertRaisesRegex(ValidationError, 'Lieferant geändert'), self.env.cr.savepoint():
            old.action_add()
        selector = env['sab.supplier.product'].with_context(sab_order_article_search=True)
        results = selector.web_name_search('sy216w', {'display_name': {}},
                                           domain=[('supplier_id', '=', order.sab_supplier_id.id)])
        self.assertEqual([r['id'] for r in results], [article.id])
        self.assertIn('SY216W', results[0]['display_name'])
        extra = env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        extra.catalog_product_id = product.id
        extra._onchange_catalog_product_id()
        self.assertEqual(extra.article_id.id, article.id)
        # Supplier selection must not silently classify a free material row.
        with self.assertRaisesRegex(ValidationError, 'Materialverwendung'), self.env.cr.savepoint():
            extra.action_add()
        self.assertFalse(order.order_line)
        extra.write({'usage': 'stock', 'price_unit': 0.0})
        with self.assertRaisesRegex(ValidationError, 'Nullpreis'), self.env.cr.savepoint():
            extra.action_add()
        self.assertFalse(order.order_line or extra.completed)
        extra.zero_price_confirmed = True
        extra.price_unit = 17.5
        self.assertFalse(extra.zero_price_confirmed)
        extra.action_add()
        self.assertEqual(order.order_line.product_id.id, product.id)
        self.assertEqual(order.order_line.price_unit, 17.5)
        self.assertEqual(order.state, 'draft')
        zero = env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        zero.write({'article_id': article.id, 'usage': 'stock', 'price_unit': 0.0})
        zero.zero_price_confirmed = True
        zero.action_add()
        zero.action_add()
        self.assertEqual(len(order.order_line), 2)
        self.assertEqual(zero.result_line_id.price_unit, 0.0)
        self.assertEqual(zero.result_line_id.product_id, product)
        self.assertFalse(zero.result_line_id.sab_purchase_requirement_id)
        self.assertFalse(order.picking_ids or order.invoice_ids)

    def test_development_never_falls_back_to_real_vendor(self):
        order = self._order()
        params = self.env["ir.config_parameter"].sudo()
        key = "sab_project.development_order_recipient"
        params.set_param(key, False)
        with patch.dict("os.environ", ODOO_STAGE="development"):
            with self.assertRaises(ValidationError):
                order._sab_dispatch_recipient()
            self.env["sab.vendor.test.address"].create({"email": "dev@example.invalid"}).action_save()
            self.assertEqual(order._sab_dispatch_recipient(), "dev@example.invalid")
            self.vendor.email = False
            self.assertEqual(order._sab_dispatch_recipient(), "dev@example.invalid")
            self.assertFalse(self.vendor.email)
        with patch.dict("os.environ", ODOO_STAGE="production"):
            with self.assertRaises(ValidationError):
                order._sab_dispatch_recipient()
            self.vendor.email = "vendor@example.invalid"
            self.assertEqual(order._sab_dispatch_recipient(), self.vendor.email)
            with self.assertRaises(AccessError):
                self.env["sab.vendor.test.address"].create({"email": "dev@example.invalid"}).action_save()

    def test_only_dashboard_buyer_and_real_approval(self):
        order = self._order()
        with self.assertRaises(AccessError):
            order.write({"sab_order_dispatch_state": "sent", "sab_order_sent_at": fields.Datetime.now()})
        with self.assertRaises(AccessError):
            order.with_context(sab_order_dashboard=True).with_user(self.buyer).action_sab_order_and_send()
        self.assertEqual(order.state, "draft")
        order.button_approve()
        with self.assertRaises(AccessError):
            order.with_user(self.buyer).action_sab_order_and_send()
        with self.assertRaises(AccessError):
            order.with_user(self.warehouse).with_context(sab_order_dashboard=True).action_sab_order_and_send()
        with self.assertRaises(AccessError):
            order.with_user(self.buyer).action_rfq_send()
        with self.assertRaises(AccessError):
            self.env.ref("purchase.email_template_edi_purchase_done").with_user(self.buyer)._send_check_access(order.ids)
        self.assertFalse(order.sab_order_sent_at)

    def test_separate_supplier_pdfs_and_no_duplicate_dispatch(self):
        orders = self._order() | self._order()
        orders.button_approve()
        buyer = orders.with_user(self.buyer).with_context(sab_order_dashboard=True)
        with (
            patch.object(type(self.env["ir.actions.report"]), "_render_qweb_pdf",
                         return_value=(b"%PDF-1.4 test", "pdf")) as render,
            patch.object(type(self.env["mail.mail"]), "send_after_commit") as outbox,
        ):
            buyer.action_sab_order_and_send()
            self.assertEqual(render.call_count, 2)
            outbox.assert_called_once()
            self.assertEqual(len(orders.sab_order_mail_id), 2)
            self.assertFalse(orders.filtered("sab_order_sent_at"))
            with self.assertRaises(ValidationError):
                buyer.action_sab_order_and_send()
            good, bad = orders
            mail = good.sab_order_mail_id
            expected = self.dev_inbox or self.vendor.email
            self.assertEqual(mail._prepare_outgoing_list()[0]["email_to_normalized"], [expected])
            mail.write({"state": "sent"})
            mail._postprocess_sent_message([], [expected])
            self.assertTrue(good.sab_order_sent_at)
            self.assertEqual(good.sab_order_dispatch_state, "sent")
            with self.assertRaises(ValidationError):
                mail._prepare_outgoing_list()
            failed = bad.sab_order_mail_id
            failed.write({"email_to": "changed@example.invalid"})
            with self.assertRaises(ValidationError):
                failed._prepare_outgoing_list()
            failed.write({"state": "exception"})
            failed._postprocess_sent_message([], [], failure_type="mail_smtp")
            self.assertFalse(bad.sab_order_sent_at)
            self.assertEqual(bad.sab_order_dispatch_state, "failed")

    def test_dashboard_status_is_stored_searchable_and_sortable(self):
        draft = self._order()
        cancelled = self._order()
        self.assertEqual(draft.sab_dashboard_status_code, "draft")
        cancelled.button_cancel()
        self.assertEqual(cancelled.sab_dashboard_status_code, "cancelled")
        orders = self.env["purchase.order"].search(
            [("id", "in", (draft | cancelled).ids)],
            order="sab_dashboard_status_code asc,id asc",
        )
        self.assertEqual(orders.ids, [cancelled.id, draft.id])
        self.assertEqual(self.env["purchase.order"].search([
            ("id", "in", orders.ids), ("sab_dashboard_status_code", "=", "draft"),
        ]), draft)
        for order in orders:
            self.assertEqual(order.sab_dashboard_status_code, order._sab_dashboard_status_key())
            self.assertEqual(order.sab_dashboard_order_status, order._sab_dashboard_status())

    def test_dashboard_supplier_column_is_sortable_and_tracks_supplier_changes(self):
        first, second = self.env['sab.supplier'].create([
            {'name': 'SYN Zeta', 'supplier_number': 'SYN-001'},
            {'name': 'SYN Alpha', 'supplier_number': 'SYN-999'},
        ])
        env = self.env(user=self.buyer)
        Purchase = env['purchase.order']
        first_order = Purchase.browse(first.with_env(env).action_sab_create_free_purchase_order()['res_id'])
        second_order = Purchase.browse(second.with_env(env).action_sab_create_free_purchase_order()['res_id'])
        domain = [('id', 'in', (first_order | second_order).ids)]
        self.assertEqual(first_order.sab_dashboard_vendor_label, 'SYN Zeta · SYN-001')
        self.assertEqual(second_order.sab_dashboard_vendor_label, 'SYN Alpha · SYN-999')
        self.assertEqual(Purchase.search(domain, order='sab_dashboard_vendor_label asc,id asc').ids,
                         [second_order.id, first_order.id])
        first.name = 'SYN Aardvark'
        first_order.invalidate_recordset(['sab_dashboard_vendor_label'])
        self.assertEqual(Purchase.search(domain, order='sab_dashboard_vendor_label asc,id asc').ids,
                         [first_order.id, second_order.id])
        self.assertEqual(first_order.sab_dashboard_vendor_label, 'SYN Aardvark · SYN-001')
        legacy = self._order()
        self.assertEqual(legacy.sab_dashboard_vendor_label, self.vendor.name)
        normal = self.env['purchase.order'].create({'partner_id': self.vendor.id, 'sab_is_suite_order': False})
        self.assertFalse(normal.sab_dashboard_vendor_label)
        self.assertEqual(first_order.state, 'draft')
        self.assertFalse(first_order.order_line)

    def test_dashboard_project_sort_uses_only_readable_project_references(self):
        projects = self.env["project.project"].create([
            {"name": name, "company_id": self.env.company.id, "privacy_visibility": "employees"}
            for name in ("SYN Sort hidden", "SYN Sort A", "SYN Sort B")
        ]).sorted("sab_project_reference")
        hidden, first, second = projects
        buyer = new_test_user(
            self.env, login="order_dashboard_project_sort",
            groups="sab_project.group_sab_purchasing,project.group_project_user",
        )
        self.env["ir.rule"].create({
            "name": "Synthetic project sorting visibility",
            "model_id": self.env["ir.model"]._get_id("project.project"),
            "domain_force": "[('id', '!=', %d)]" % hidden.id,
            "perm_read": True, "perm_write": False, "perm_create": False, "perm_unlink": False,
        })
        visible = self.env["project.project"].with_user(buyer).search([("id", "in", projects.ids)])
        self.assertEqual(set(visible.ids), {first.id, second.id})
        Purchase = self.env["purchase.order"]

        def order(projects):
            return Purchase.create({
                "partner_id": self.vendor.id, "sab_is_suite_order": True,
                "sab_project_ids": [Command.set(projects.ids)],
            })

        only_second = order(second)
        mixed = order(hidden | second)
        only_first = order(first)
        hidden_only = order(hidden)
        free = order(self.env["project.project"])
        orders = only_second | mixed | only_first | hidden_only | free
        domain = [("id", "in", orders.ids)]
        buyer_purchase = Purchase.with_user(buyer).with_context(sab_order_dashboard=True)
        self.assertTrue(buyer_purchase.fields_get(
            ["sab_project_ids"], attributes=["sortable"]
        )["sab_project_ids"]["sortable"])
        self.assertEqual(buyer_purchase.search(domain, order="sab_project_ids asc,id asc").ids,
                         (only_first | only_second | mixed | hidden_only | free).ids)
        self.assertEqual(buyer_purchase.search(domain, order="sab_project_ids desc,id asc").ids,
                         (only_second | mixed | only_first | hidden_only | free).ids)
        self.assertEqual(buyer_purchase.search(domain, order="sab_project_ids asc,id asc",
                                               offset=1, limit=2).ids,
                         (only_second | mixed).ids)
        self.assertEqual(mixed.sab_project_ids, hidden | second)
        self.assertTrue(all(o.state == "draft" for o in orders))
        self.assertFalse(orders.order_line)
