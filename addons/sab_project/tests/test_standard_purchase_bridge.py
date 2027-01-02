from datetime import timedelta

from lxml import etree

from odoo import fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.addons.sab_project.models.sale_order import _store_offer_release


class TestSabStandardPurchaseBridge(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("sab_project.group_sab_purchasing").write(
            {"user_ids": [Command.link(cls.env.user.id)]}
        )
        cls.env.ref("sab_project.group_sab_purchase_approver").write(
            {"user_ids": [Command.link(cls.env.user.id)]}
        )
        cls.env.ref("sab_project.group_sab_warehouse").write(
            {"user_ids": [Command.link(cls.env.user.id)]}
        )
        cls.env.ref("project.group_project_manager").write(
            {"user_ids": [Command.link(cls.env.user.id)]}
        )

        if not cls.company_data["default_journal_purchase"]:
            cls.company_data["default_journal_purchase"] = cls.env[
                "account.journal"
            ].sudo().create(
                {
                    "name": "SAB-P Test Eingangsrechnungen",
                    "code": "SBPI",
                    "type": "purchase",
                    "company_id": cls.env.company.id,
                }
            )

        payable_account = cls.company_data["default_account_payable"]
        if not payable_account:
            payable_account = cls.env["account.account"].sudo().create(
                {
                    "name": "SAB-P Test Verbindlichkeiten",
                    "code": "SBP1600",
                    "account_type": "liability_payable",
                    "reconcile": True,
                    "company_ids": [Command.set([cls.env.company.id])],
                }
            )
            cls.company_data["default_account_payable"] = payable_account

        receivable_account = cls.company_data["default_account_receivable"]
        if not receivable_account:
            receivable_account = cls.env["account.account"].sudo().create(
                {
                    "name": "SAB-P Test Forderungen",
                    "code": "SBP1400",
                    "account_type": "asset_receivable",
                    "reconcile": True,
                    "company_ids": [Command.set([cls.env.company.id])],
                }
            )
            cls.company_data["default_account_receivable"] = receivable_account

        cls.customer = cls.env["res.partner"].create(
            {"name": "Kunde Standardbeschaffung"}
        )
        cls.supplier = cls.env["sab.supplier"].create(
            {
                "name": "Lieferant Standardbeschaffung",
                "supplier_number": "L-STD-001",
            }
        )
        cls.supplier.partner_id.write(
            {
                "email": "standardbeschaffung@example.invalid",
                "property_account_payable_id": payable_account.id,
                "property_account_receivable_id": receivable_account.id,
            }
        )
        # AccountTestInvoicingCommon runs with an accounting test user whose
        # project/sales ACLs are intentionally narrower in Odoo 19. Project and
        # sales-order creation are fixture setup only; all procurement actions
        # below still run with the test user's SAB-P roles.
        cls.project = cls.env["project.project"].sudo().create(
            {
                "name": "Projekt Standardbeschaffung",
                "partner_id": cls.customer.id,
            }
        )
        cls.sale_order = cls.env["sale.order"].sudo().create(
            {
                "partner_id": cls.customer.id,
                "sab_project_id": cls.project.id,
                "sab_calculation_source": "schematic",
            }
        )
        cls.product = cls.env["sab.product"].create(
            {
                "name": "Leistungsschalter Standardbeschaffung",
                "manufacturer_article_number": "STD-100",
            }
        )
        expense_account = cls.company_data["default_account_expense"]
        if not expense_account:
            expense_account = cls.env["account.account"].sudo().create(
                {
                    "name": "SAB-P Test Materialaufwand",
                    "code": "SBP6000",
                    "account_type": "expense",
                    "company_ids": [Command.set([cls.env.company.id])],
                }
            )
            cls.company_data["default_account_expense"] = expense_account
        cls.env.company.sudo().write({"expense_account_id": expense_account.id})
        product_template = cls.product.odoo_product_id.product_tmpl_id.with_company(
            cls.env.company
        ).sudo()
        product_template.write(
            {
                "purchase_method": "receive",
                "property_account_expense_id": expense_account.id,
            }
        )
        product_template.categ_id.with_company(cls.env.company).sudo().write(
            {"property_account_expense_categ_id": expense_account.id}
        )
        product_template.invalidate_recordset(
            ["property_account_expense_id", "categ_id"]
        )
        if not product_template._get_product_accounts()["expense"]:
            raise AssertionError(
                "Der Testaufbau konnte kein Aufwandskonto für das Einkaufsprodukt auflösen."
            )
        cls.supplier_product = cls.env["sab.supplier.product"].create(
            {
                "supplier_id": cls.supplier.id,
                "product_id": cls.product.id,
                "supplier_article_number": "SUP-STD-100",
                "purchase_price": 25.0,
                "packaging_quantity": 1.0,
                "minimum_order_quantity": 1.0,
                "delivery_time_days": 7,
                "preferred": True,
            }
        )

    def _assert_used_product_unit_preserved(self):
        product = self.product.odoo_product_id
        unit = self.env.ref('uom.product_uom_unit')
        self.assertEqual(product.uom_id, unit)
        # Exercise only the actual unit-sync entry, not a supplier price sync.
        # This is isolated synthetic data, not a repair of existing orders.
        self.supplier_product.with_context(skip_sab_supplierinfo_sync=True).write({'unit': 'm'})
        self.assertEqual(self.supplier_product._sab_odoo_uom(), self.env.ref('uom.product_uom_meter'))
        self.supplier_product._sab_sync_product_uom()
        product.invalidate_recordset(['uom_id'])
        self.assertEqual(product.uom_id, unit)
        return product

    def test_supplier_unit_sync_keeps_quant_without_stock_move(self):
        product = self.product.odoo_product_id.sudo()
        product.product_tmpl_id.write({'is_storable': True})
        warehouse = self.env['stock.warehouse'].sudo().search([
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        self.assertTrue(warehouse)
        quant_model = self.env['stock.quant'].sudo()
        quant_model._update_available_quantity(product, warehouse.lot_stock_id, quantity=3)
        domain = [('product_id', '=', product.id)]
        self.assertFalse(self.env['stock.move'].sudo().search_count(domain))
        self.assertFalse(self.env['purchase.order.line'].sudo().search_count(domain))
        quant = quant_model.search(domain + [('location_id', '=', warehouse.lot_stock_id.id)])
        self.assertEqual(len(quant), 1)
        self.assertEqual(quant.quantity, 3)
        self._assert_used_product_unit_preserved()
        quant.invalidate_recordset(['quantity', 'product_uom_id'])
        self.assertEqual(quant.quantity, 3)
        self.assertEqual(quant.product_uom_id, self.env.ref('uom.product_uom_unit'))

    def test_supplier_unit_sync_keeps_native_draft_sale_unit(self):
        product = self.product.odoo_product_id
        order = self.env['sale.order'].sudo().create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({'product_id': product.id, 'product_uom_qty': 2,
                                           'price_unit': 50})],
        })
        line = order.order_line
        unit = line.product_uom_id
        self.assertEqual(order.state, 'draft')
        self.assertFalse(self.env['stock.move'].sudo().search_count([('product_id', '=', product.id)]))
        self._assert_used_product_unit_preserved()
        self.assertEqual(line.product_uom_id, unit)
        self.assertEqual(line.product_uom_qty, 2)
        self.assertEqual(line.price_unit, 50)
        self.assertEqual(order.state, 'draft')

    def test_supplier_unit_sync_keeps_native_draft_bill_unit(self):
        product = self.product.odoo_product_id
        bill = self.env['account.move'].sudo().create({
            'move_type': 'in_invoice', 'partner_id': self.supplier.partner_id.id,
            'journal_id': self.company_data['default_journal_purchase'].id,
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'product_uom_id': product.uom_id.id,
                'quantity': 2, 'price_unit': 25,
                'account_id': self.company_data['default_account_expense'].id,
            })],
        })
        line = bill.invoice_line_ids
        self.assertEqual(len(line), 1)
        self.assertFalse(line.purchase_line_id)
        self.assertEqual(bill.state, 'draft')
        self._assert_used_product_unit_preserved()
        self.assertEqual(line.product_uom_id, self.env.ref('uom.product_uom_unit'))
        self.assertEqual(line.quantity, 2)
        self.assertEqual(line.price_unit, 25)
        self.assertEqual(bill.state, 'draft')

    def _create_released_package(self, cabinet_released=False, quantity=6.0):
        cabinet_heading = self.env["sab.offer.calculation.line"].create(
            {
                "order_id": self.sale_order.id,
                "line_type": "cabinet",
                "description": "UV-STD-01",
                "sequence": 10,
            }
        )
        line_values = {
            "sequence": 10,
            "product_id": self.product.id,
            "odoo_product_id": self.product.odoo_product_id.id,
            "quantity": quantity,
            "unit": "pcs",
            "supplier_product_id": self.supplier_product.id,
            "unit_purchase_price": 25.0,
        }
        cabinet_bom = self.env["sab.project.bom"].create(
            {
                "name": "STL Standardbeschaffung / UV-STD-01",
                "order_id": self.sale_order.id,
                "project_id": self.project.id,
                "bom_scope": "cabinet",
                "cabinet_line_id": cabinet_heading.id,
                "line_ids": [(0, 0, line_values)],
            }
        )
        if cabinet_released:
            cabinet_bom.action_release()

        total_bom = self.env["sab.project.bom"].create(
            {
                "name": "STL Standardbeschaffung / GESAMT",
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
                "require_individual_cabinet_release": False,
            }
        )
        package_action = wizard.action_create_procurement_package()
        package = self.env["sab.project.bom"].browse(package_action["res_id"])
        package.action_release_for_purchase()
        requirement = package.purchase_requirement_ids
        self.assertEqual(len(requirement), 1)
        requirement._sab_prepare_order_quantities(force=True)
        return cabinet_bom, total_bom, package, requirement

    def _create_standard_purchase_order(self):
        cabinet_bom, total_bom, package, requirement = (
            self._create_released_package(cabinet_released=False)
        )
        action = requirement.action_create_standard_purchase_orders()
        order_ids = action["domain"][0][2]
        purchase_order = self.env["purchase.order"].browse(order_ids)
        self.assertEqual(len(purchase_order), 1)
        return cabinet_bom, total_bom, package, requirement, purchase_order

    def _confirm_standard_purchase_order(self):
        cabinet, total, package, requirement, purchase_order = (
            self._create_standard_purchase_order()
        )
        purchase_order.button_confirm()
        if purchase_order.state == "to approve":
            purchase_order.button_approve()
        purchase_order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(purchase_order.state, "purchase")
        return cabinet, total, package, requirement, purchase_order

    def _receive_full_purchase_order(self, purchase_order, delivery_note):
        receipt = purchase_order.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state != "cancel"
        )
        self.assertEqual(len(receipt), 1)
        receipt.write(
            {
                "sab_supplier_delivery_note_number": delivery_note,
                "sab_supplier_delivery_note_date": fields.Date.today(),
            }
        )
        receipt.move_ids.quantity = purchase_order.order_line.product_qty
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        return receipt

    def test_project_overview_with_native_purchase_without_purchase_role(self):
        from odoo.exceptions import AccessError

        _cabinet, _total, _package, requirement, purchase = self._confirm_standard_purchase_order()
        company = purchase.company_id
        manager = self.env["res.users"].sudo().create({
            "name": "SYN Technik ohne Bestellrecht",
            "login": "syn-techniker-projekt-bestellung@example.invalid",
            "company_id": company.id,
            "company_ids": [Command.set(company.ids)],
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("project.group_project_manager").id,
            ])],
        })
        with self.assertRaises(AccessError):
            purchase.with_user(manager).check_access("read")
        project = requirement.project_id
        permitted = project.read(["sab_standard_purchase_order_ids"])[0]
        self.assertIn(purchase.id, permitted["sab_standard_purchase_order_ids"])
        order_action = project.action_view_sab_purchase_orders()
        self.assertEqual(order_action["res_model"], "purchase.order")
        self.assertEqual(tuple(order_action["views"][0]), (
            self.env.ref("sab_project.view_sab_standard_purchase_order_list").id, "list",
        ))
        self.assertEqual(order_action["search_view_id"][0],
                         self.env.ref("sab_project.view_sab_standard_purchase_order_search").id)
        self.assertEqual(order_action["context"]["search_default_sab_active"], 1)
        self.assertFalse(order_action["context"]["create"])
        self.assertIn(purchase, self.env["purchase.order"].search(order_action["domain"]))
        self.assertIn(("sab_project_ids", "in", [project.id]), order_action["domain"])
        search_arch = etree.fromstring(self.env.ref(
            "sab_project.view_sab_standard_purchase_order_search").sudo().arch_db.encode())
        active_filter = search_arch.xpath("//filter[@name='sab_active']")
        self.assertEqual(len(active_filter), 1)
        self.assertEqual(active_filter[0].get("domain"), "[('state','!=','cancel')]")
        self.assertEqual(active_filter[0].getnext().tag, "separator")
        restricted = project.with_user(manager)
        overview = restricted.read([
            "sab_material_requirement_count", "sab_material_available_percent",
            "sab_material_procured_percent", "sab_native_purchase_issue_count",
            "sab_standard_purchase_order_ids", "sab_standard_purchase_order_count",
        ])[0]
        self.assertGreater(overview["sab_material_requirement_count"], 0)
        self.assertGreater(overview["sab_native_purchase_issue_count"], 0)
        self.assertFalse(overview["sab_standard_purchase_order_ids"])
        self.assertEqual(overview["sab_standard_purchase_order_count"], 0)
        line = requirement.with_user(manager).read([
            "sab_native_ordered_requirement_qty", "sab_native_received_requirement_qty",
            "sab_native_quantity_issue",
        ])[0]
        self.assertEqual(line["sab_native_ordered_requirement_qty"], 0)
        self.assertEqual(line["sab_native_received_requirement_qty"], 0)
        self.assertTrue(line["sab_native_quantity_issue"])
        cabinet_action = restricted.action_view_sab_switchboards()
        self.assertEqual(cabinet_action["res_model"], "sab.project.bom")
        self.assertEqual(tuple(cabinet_action["views"][0]), (
            self.env.ref("sab_project.view_sab_project_bom_list").id, "list",
        ))
        self.assertFalse(cabinet_action["context"]["create"])
        self.assertIn(_cabinet, self.env["sab.project.bom"].search(cabinet_action["domain"]))
        self.assertNotIn(_package, self.env["sab.project.bom"].search(cabinet_action["domain"]))
        acknowledged = _package.procurement_acknowledged
        package_action = _package.action_sab_open_source_cabinets()
        self.assertEqual(package_action["res_model"], "sab.project.bom")
        self.assertFalse(package_action["context"]["create"])
        self.assertEqual(self.env["sab.project.bom"].search(package_action["domain"]), _cabinet)
        self.assertEqual(_package.procurement_acknowledged, acknowledged)
        with self.assertRaises(ValidationError):
            _total.action_sab_open_source_cabinets()
        material_action = restricted.action_view_sab_material_requirements()
        self.assertEqual(material_action["res_model"], "sab.purchase.requirement")
        self.assertEqual(tuple(material_action["views"][0]), (
            self.env.ref("sab_project.view_sab_purchase_requirement_list").id, "list",
        ))
        self.assertEqual(material_action["search_view_id"][0],
                         self.env.ref("sab_project.view_sab_purchase_requirement_search").id)
        self.assertIn(("project_id", "=", project.id), material_action["domain"])
        self.assertIn(requirement.id, dict((field, value) for field, _op, value
                      in material_action["domain"])["id"])
        issue_action = restricted.action_view_sab_purchase_issues()
        self.assertEqual(issue_action["res_model"], "sab.purchase.requirement")
        self.assertEqual(issue_action["views"], material_action["views"])
        self.assertFalse(issue_action["context"]["create"])
        self.assertIn(("project_id", "=", project.id), issue_action["domain"])
        issue_rows = self.env["sab.purchase.requirement"].with_user(manager).search(
            issue_action["domain"])
        self.assertIn(requirement.with_user(manager), issue_rows)
        self.assertEqual(len(issue_rows), overview["sab_native_purchase_issue_count"])
        self.assertEqual(
            len(self.env["sab.purchase.requirement"].search(
                project.action_view_sab_purchase_issues()["domain"])),
            project.sab_native_purchase_issue_count,
        )
        with self.assertRaises(AccessError):
            restricted.action_view_sab_standard_purchase_orders()
        # The role-specific read cache must not erase the buyer's own order list.
        self.assertIn(purchase.id, project.sab_standard_purchase_order_ids.ids)
        self.assertEqual(purchase.state, "purchase")
        # An onchange pseudo-record for a saved project still uses its real origin.
        draft = project.new({"name": project.name}, origin=project)
        self.assertIn(purchase.id, draft.sab_standard_purchase_order_ids.ids)
        restricted_draft = restricted.with_user(manager).new({"name": project.name}, origin=restricted)
        self.assertFalse(restricted_draft.sab_standard_purchase_order_ids)
        self.assertEqual(restricted_draft.sab_standard_purchase_order_count, 0)

    def test_unsaved_project_procurement_overview_does_not_query_newid(self):
        project = self.env["project.project"].new({"name": "SYN neues Projekt"})
        self.assertFalse(project._origin.id)
        self.assertFalse(project.sab_standard_purchase_order_ids)
        self.assertEqual(project.sab_standard_purchase_order_count, 0)
        self.assertEqual(project.sab_purchase_order_count, 0)
        self.assertEqual(project.sab_material_requirement_count, 0)

    def test_empty_project_overview_does_not_report_missing_material(self):
        project = self.env["project.project"].sudo().create({
            "name": "SYN Projekt ohne Materialbedarf",
        })
        self.assertEqual(project.sab_material_requirement_count, 0)
        self.assertEqual(project.sab_material_missing_percent, 0.0)
        self.assertIn(("id", "in", []), project.action_view_sab_purchase_issues()["domain"])

    def test_native_order_approval_and_confirmation_caught_failure_are_atomic(self):
        from unittest.mock import patch

        _cabinet, _total, _package, requirement, purchase = self._create_standard_purchase_order()
        line = purchase.order_line
        previous_state = requirement.state
        original_post = type(purchase).message_post

        def check_rollback(expected_state, expected_message_ids):
            self.env.flush_all()
            self.assertEqual(purchase.state, expected_state)
            self.assertFalse(purchase.picking_ids)
            self.assertFalse(line.move_ids)
            self.assertEqual(requirement.state, previous_state)
            self.assertEqual(requirement.odoo_purchase_line_id, line)
            self.assertEqual(set(purchase.message_ids.ids), expected_message_ids)
            line._sab_check_persisted_material_allocations()

        def assert_atomic_failure(action, expected_state, new_state, marker):
            self.assertEqual(purchase.state, expected_state)
            message_ids = set(purchase.message_ids.ids)
            reached = []

            def fail_after_post(orders, *args, **kwargs):
                result = original_post(orders, *args, **kwargs)
                if purchase.id in orders.ids and marker in str(kwargs.get('body', '')):
                    orders.env.flush_all()
                    self.assertEqual(purchase.state, new_state)
                    if new_state == 'purchase':
                        self.assertTrue(purchase.picking_ids)
                        self.assertTrue(line.move_ids)
                    reached.append(purchase.state)
                    raise ValidationError('SAB synthetic late order lifecycle failure')
                return result

            with patch.object(type(purchase), 'message_post', fail_after_post):
                # Intentionally no caller savepoint. Fail only after the actual
                # SAB action has changed state and posted its explicit audit.
                with self.assertRaisesRegex(ValidationError, 'SAB synthetic late order lifecycle failure'):
                    getattr(purchase, action)()
            self.assertEqual(reached, [new_state])
            check_rollback(expected_state, message_ids)

        # Legacy native confirmation has its own audit path and does not call
        # the standard requirement-state sync on this SAB-P branch.
        assert_atomic_failure('button_confirm', 'draft', 'to approve',
                              'Bestellfreigabe vorgelegt.')
        assert_atomic_failure('button_approve', 'draft', 'purchase',
                              'Bestellung freigegeben durch ')
        # Old pending proposals must also remain retryable after a caught error.
        purchase.button_confirm()
        self.assertEqual(purchase.state, 'to approve')
        assert_atomic_failure('button_approve', 'to approve', 'purchase',
                              'Bestellung freigegeben durch ')
        purchase.button_approve()
        purchase._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(purchase.state, 'purchase')
        self.assertEqual(len(purchase.picking_ids), 1)

    def test_native_order_cancellation_caught_failure_is_atomic(self):
        from unittest.mock import patch

        _cabinet, _total, _package, requirement, purchase = self._confirm_standard_purchase_order()
        line = purchase.order_line
        picking = purchase.picking_ids
        before = (requirement.state, picking.state, line.move_ids.mapped('state'))
        original = type(requirement).write

        def fail_after_unlink(records, values):
            result = original(records, values)
            if requirement.id in records.ids and values.get('odoo_purchase_line_id', True) is False:
                records.env.flush_all()
                raise ValidationError('SAB synthetic late cancellation failure')
            return result

        with patch.object(type(requirement), 'write', fail_after_unlink):
            with self.assertRaisesRegex(ValidationError, 'SAB synthetic late cancellation failure'):
                purchase.button_cancel()
        self.env.flush_all()
        self.assertEqual(purchase.state, 'purchase')
        self.assertEqual(requirement.odoo_purchase_line_id, line)
        self.assertEqual((requirement.state, picking.state, line.move_ids.mapped('state')), before)
        line._sab_check_persisted_material_allocations()
        purchase.button_cancel()
        self.assertEqual(purchase.state, 'cancel')
        self.assertFalse(requirement.odoo_purchase_line_id)
        self.assertEqual(requirement.state, 'open')

    def test_native_line_deletion_caught_membership_failure_is_atomic(self):
        from unittest.mock import patch

        _cabinet, _total, _package, requirement, purchase = self._create_standard_purchase_order()
        line = purchase.order_line
        allocation_ids = line._sab_allocation_rows().ids
        revision = purchase.sab_purchase_membership_revision
        original = type(line)._sab_advance_changed_membership

        def fail_after_membership(records, before, after):
            original(records, before, after)
            records.env.flush_all()
            raise ValidationError('SAB synthetic late deletion failure')

        with patch.object(type(line), '_sab_advance_changed_membership', fail_after_membership):
            with self.assertRaisesRegex(ValidationError, 'SAB synthetic late deletion failure'):
                line.unlink()
        self.env.flush_all()
        self.assertTrue(line.exists())
        self.assertEqual(purchase.order_line, line)
        self.assertEqual(requirement.odoo_purchase_line_id, line)
        self.assertEqual(line._sab_allocation_rows().ids, allocation_ids)
        self.assertEqual(purchase.sab_purchase_membership_revision, revision)
        line._sab_check_persisted_material_allocations()
        line.unlink()
        self.assertFalse(line.exists())
        self.assertFalse(requirement.odoo_purchase_line_id)

    def test_purchase_ntg_pending_blocks_native_final_post(self):
        # The Community installation may have no chart/journal for the active
        # company. Explicitly provision only synthetic accounts for this test.
        company = self.env.company
        Account = self.env['account.account'].sudo().with_company(company)
        income = Account.search([
            ('company_ids', 'in', company.ids), ('account_type', '=', 'income'),
        ], limit=1) or Account.create({
            'name': 'SAB-P Test NTG Erlöse', 'code': 'SBP8400',
            'account_type': 'income', 'company_ids': [Command.set(company.ids)],
        })
        receivable = Account.search([
            ('company_ids', 'in', company.ids), ('account_type', '=', 'asset_receivable'),
        ], limit=1) or Account.create({
            'name': 'SAB-P Test NTG Forderungen', 'code': 'SBP1410',
            'account_type': 'asset_receivable', 'reconcile': True,
            'company_ids': [Command.set(company.ids)],
        })
        Journal = self.env['account.journal'].sudo().with_company(company)
        journal = Journal.search([
            ('company_id', '=', company.id), ('type', '=', 'sale'),
        ], limit=1) or Journal.create({
            'name': 'SAB-P Test Ausgangsrechnungen NTG', 'code': 'SBNTG',
            'type': 'sale', 'company_id': company.id, 'default_account_id': income.id,
        })
        partner = self.customer.sudo().with_company(company)
        partner.property_account_receivable_id = receivable
        Sale = self.env['sale.order'].sudo().with_company(company)
        product = self.product_a.sudo().with_company(company)
        product.product_tmpl_id.write({
            'invoice_policy': 'order', 'property_account_income_id': income.id,
        })
        order = Sale.create({
            'partner_id': partner.id, 'company_id': company.id,
            'sab_project_id': self.project.id,
            'order_line': [Command.create({'product_id': product.id,
                'product_uom_qty': 10, 'price_unit': 100, 'tax_ids': [Command.clear()]})],
        })
        # This synthetic accounting fixture has native lines, not a SAB calculation.
        # Set only its release metadata through the private persistence step.
        _store_offer_release(order)
        order.write({'state': 'sale'})
        from unittest.mock import patch
        from odoo.addons.sab_project.models import sab_purchase_ntg_billing
        # A first review may appear concurrently with a linked credit. Even
        # an order with no current review must enter the same billing fence.
        with self.assertRaisesRegex(RuntimeError, 'SAB synthetic unreviewed credit fixture'), self.env.cr.savepoint():
            unreviewed = self.env['account.move'].with_company(company).create({
                'move_type': 'out_refund', 'partner_id': partner.id,
                'journal_id': journal.id, 'invoice_date': fields.Date.today(),
                'invoice_line_ids': [Command.create({
                    'product_id': product.id, 'quantity': 1, 'price_unit': 100,
                    'account_id': income.id, 'tax_ids': [Command.clear()],
                    'sale_line_ids': [Command.set(order.order_line.ids)],
                })],
            })
            self.assertFalse(order.sab_purchase_ntg_review_ids)
            with patch.object(sab_purchase_ntg_billing, '_acquire_billing_gates',
                              side_effect=ValidationError('SAB synthetic billing fence')) as gate:
                with self.assertRaisesRegex(ValidationError, 'SAB synthetic billing fence'):
                    unreviewed._post(soft=False)
                gate.assert_called_once_with(self.env.cr, order.ids)
            self.assertEqual(unreviewed.state, 'draft')
            raise RuntimeError('SAB synthetic unreviewed credit fixture')
        revision = Sale.browse(order.action_create_sab_revision()['res_id'])
        revision._sab_write_purchase_ntg_metadata({'sab_purchase_ntg_review': True})
        order._sab_write_purchase_ntg_metadata({'sab_purchase_ntg_open_review_id': revision.id})
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        # The posting test's accounting user has no native sales-wizard ACL.
        # Exercise the actual wizard with a separate authorized sales user;
        # do not change production ACLs or the accounting posting role.
        sales_user = self.env['res.users'].sudo().create({
            'name': 'SAB-P NTG Vertriebsprüfung',
            'login': 'sab-ntg-sales-wizard@example.invalid',
            'company_id': company.id,
            'company_ids': [Command.set(company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sales_team.group_sale_manager').id])],
        })
        # A real non-superuser cannot reopen or rewrite a fixed offer via RPC context.
        frozen_header = order.with_user(sales_user).with_context(sab_offer_release_write=True)
        self.assertFalse(frozen_header.env.su)
        frozen_header.check_access('write')
        for values in ({'sab_offer_release_state': 'draft'}, {'sab_offer_released_by_id': sales_user.id},
                       {'sab_material_factor': 4.0}, {'note': 'Unzulässige Vertragsänderung'}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                frozen_header.write(values)
        self.assertEqual(order.sab_offer_release_state, 'released')
        Wizard = self.env['sale.advance.payment.inv'].with_user(sales_user).with_company(company)
        self.assertFalse(Wizard.env.su)
        self.assertTrue(Wizard.env.user.has_group('sales_team.group_sale_salesman'))
        invoice_wizard = Wizard.create({'sale_order_ids': [Command.set(order.ids)],
                                        'advance_payment_method': 'delivered'})
        review_wizard = Wizard.create({'sale_order_ids': [Command.set(revision.ids)],
                                       'advance_payment_method': 'delivered'})
        self.assertTrue(invoice_wizard.sab_purchase_ntg_pending_warning)
        self.assertFalse(invoice_wizard.sab_purchase_ntg_review_blocked)
        self.assertTrue(review_wizard.sab_purchase_ntg_review_blocked)
        self.assertFalse(review_wizard.sab_purchase_ntg_pending_warning)
        view = Wizard.get_view(view_id=self.env.ref('sale.view_sale_advance_payment_inv').id, view_type='form')
        self.assertIn('sab_ntg_pending_warning', view['arch'])
        self.assertIn('sab_ntg_review_warning', view['arch'])
        arch = etree.fromstring(view['arch'].encode())
        create_buttons = arch.xpath('//footer/button[@name="create_invoices"]')
        self.assertTrue(create_buttons)
        for button in create_buttons:
            self.assertIn('sab_purchase_ntg_review_blocked', button.get('invisible', ''))
        before_lines = revision.order_line.ids
        before_invoices = revision.invoice_ids.ids
        for method, extra in [('delivered', {}), ('fixed', {'fixed_amount': 50}),
                              ('percentage', {'amount': 10})]:
            with self.subTest(method=method):
                blocked = Wizard.create({'sale_order_ids': [Command.set(revision.ids)],
                                         'advance_payment_method': method, **extra})
                with self.assertRaisesRegex(ValidationError, 'Technischer Nachtragsentwurf'), self.env.cr.savepoint():
                    blocked.create_invoices()
                self.assertEqual(revision.order_line.ids, before_lines)
                self.assertEqual(revision.invoice_ids.ids, before_invoices)
        first = order.with_context(default_journal_id=journal.id)._create_invoices()
        first.invoice_line_ids.filtered('sale_line_ids').quantity = 4
        final = order.with_context(default_journal_id=journal.id)._create_invoices()
        self.assertEqual(final.invoice_line_ids.filtered('sale_line_ids').quantity, 6)
        (first | final).invoice_date = fields.Date.today()
        self.assertEqual((first | final).journal_id, journal)
        self.assertTrue(order.sab_purchase_ntg_posted_available)
        self.assertEqual(order.sab_purchase_ntg_posted_net, 0)
        # Both drafts together would close the contract: reject the entire batch.
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'), self.env.cr.savepoint():
            (first | final)._post(soft=False)
        self.assertEqual(first.state, 'draft')
        self.assertEqual(final.state, 'draft')
        # A shared native sale-line link is not a quantity allocation. A
        # partial bill with that ambiguity must not bypass the NTG gate.
        other_order = Sale.create({
            'partner_id': partner.id, 'company_id': company.id,
            'order_line': [Command.create({'product_id': product.id,
                'product_uom_qty': 1, 'price_unit': 100, 'tax_ids': [Command.clear()]})],
        })
        first_line = first.invoice_line_ids.filtered('sale_line_ids')
        other_line = other_order.order_line.filtered(lambda row: not row.display_type)
        other_line.ensure_one()
        first_line.write({'sale_line_ids': [Command.link(other_line.id)]})
        self.assertEqual(len(first_line.sale_line_ids), 2)
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'), self.env.cr.savepoint():
            first.action_post()
        self.assertEqual(first.state, 'draft')
        first_line.write({'sale_line_ids': [Command.unlink(other_line.id)]})
        self.assertEqual(first_line.sale_line_ids, order.order_line.filtered(lambda row: not row.display_type))
        # Synthetic malformed draft: Odoo 19's factor conversion must not
        # interpret meters as the contracted piece quantity. Use a rollback
        # fixture so this reaches the actual posting boundary independently of
        # any native ORM domain on the invoice UoM field.
        contract_line = first_line.sale_line_ids
        wrong_unit = self.env.ref('uom.product_uom_meter')
        self.assertFalse(wrong_unit._has_common_reference(contract_line.product_uom_id))
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'), self.env.cr.savepoint():
            first_line.flush_recordset(['product_uom_id'])
            self.env.cr.execute('UPDATE account_move_line SET product_uom_id = %s WHERE id = %s',
                                [wrong_unit.id, first_line.id])
            first_line.invalidate_recordset(['product_uom_id'])
            first.action_post()
        self.assertEqual(first.state, 'draft')
        self.assertEqual(first_line.product_uom_id, contract_line.product_uom_id)
        # A valid product/company/currency link is insufficient for a
        # different legal recipient. Use an isolated synthetic partner.
        foreign = self.env['res.partner'].sudo().create({
            'name': 'SYN NTG anderer Rechnungskunde',
        }).with_company(company)
        foreign.property_account_receivable_id = receivable
        with self.assertRaisesRegex(ValidationError, 'Rechnungsempfänger'), self.env.cr.savepoint():
            first.write({'partner_id': foreign.id})
            self.assertEqual(first_line.sale_line_ids, contract_line)
            first.action_post()
        self.assertEqual(first.state, 'draft')
        self.assertEqual(first.partner_id, order.partner_invoice_id)
        # Native fixed and percentage advances must remain possible on the
        # immutable contract. Roll each synthetic cycle back so the following
        # existing regular-invoice/credit regression keeps its original amounts.
        contract_ids = order.order_line.filtered(lambda line: not line.is_downpayment).ids
        # A caller-controlled RPC context must never unlock native contract
        # lines, including a line's calculation-source identity.
        forged = contract_line.with_user(sales_user).with_context(sab_offer_release_write=True)
        for vals in ({'price_unit': 999}, {'sab_generated_from_calculation': True},
                     {'sab_calculation_source_line_id': False}):
            with self.subTest(forged_write=vals):
                with self.assertRaisesRegex(ValidationError, 'festgeschrieben'), self.env.cr.savepoint():
                    forged.write(vals)
        with self.assertRaisesRegex(ValidationError, 'nicht gelöscht'), self.env.cr.savepoint():
            forged.unlink()
        SaleLine = self.env['sale.order.line'].with_user(sales_user).with_context(sab_offer_release_write=True)
        for explicit in (True, False):
            with self.subTest(explicit_order=explicit):
                values = {'product_id': product.id, 'product_uom_qty': 1, 'price_unit': 999}
                target = SaleLine
                if explicit:
                    values['order_id'] = order.id
                else:
                    target = target.with_context(default_order_id=order.id)
                with self.assertRaisesRegex(ValidationError, 'keine Auftragspositionen'), self.env.cr.savepoint():
                    target.create(values)
        self.assertEqual(order.order_line.filtered(lambda line: not line.is_downpayment).ids, contract_ids)
        self.assertEqual(contract_line.price_unit, 100)
        self.assertEqual(contract_line.product_uom_qty, 10)
        # Native removal of a never-posted draft may remove only the derived
        # down-payment lines, not contractual lines or historical invoices.
        draft_wizard = Wizard.with_context(default_journal_id=journal.id).create({
            'sale_order_ids': [Command.set(order.ids)], 'advance_payment_method': 'fixed',
            'fixed_amount': 50,
        })
        draft_advance = draft_wizard._create_invoices(draft_wizard.sale_order_ids).with_env(self.env)
        draft_dp_lines = draft_advance.sudo().invoice_line_ids.sale_line_ids
        self.assertTrue(draft_dp_lines)
        self.assertTrue(all(line.is_downpayment and not line.product_id for line in draft_dp_lines))
        self.assertEqual(draft_advance.state, 'draft')
        self.assertFalse(draft_advance.posted_before)
        # Reproduce the actual accounting-only user ACL from the failed CI.
        # The technical cleanup must not grant a general sale-line unlink ACL.
        self.assertFalse(draft_dp_lines.with_env(self.env).has_access('unlink'))
        with self.assertRaisesRegex(ValidationError, 'nicht gelöscht'), self.env.cr.savepoint():
            draft_dp_lines.with_user(sales_user).with_context(sab_offer_release_write=True).unlink()
        self.assertTrue(draft_dp_lines.exists())
        self.assertTrue(draft_advance.exists())
        draft_advance.unlink()
        self.assertFalse(draft_advance.exists())
        self.assertFalse(draft_dp_lines.exists())
        self.assertEqual(order.sab_purchase_ntg_posted_net, 0)
        self.assertEqual(order.amount_untaxed, 1000)
        self.assertEqual(order.order_line.filtered(lambda line: not line.is_downpayment).ids, contract_ids)
        for method, extra, expected in [('fixed', {'fixed_amount': 50}, 50),
                                       ('percentage', {'amount': 10}, 100)]:
            with self.subTest(advance=method):
                with self.assertRaisesRegex(RuntimeError, 'SAB synthetic advance rollback'), self.env.cr.savepoint():
                    advance_wizard = Wizard.with_context(default_journal_id=journal.id).create({
                        'sale_order_ids': [Command.set(order.ids)],
                        'advance_payment_method': method, **extra,
                    })
                    advance = advance_wizard._create_invoices(advance_wizard.sale_order_ids).with_env(self.env)
                    advance.invoice_date = fields.Date.today()
                    dp_lines = advance.sudo().invoice_line_ids.sale_line_ids
                    self.assertTrue(dp_lines)
                    self.assertTrue(all(line.is_downpayment and not line.product_id
                                        and line.product_uom_qty == 0 for line in dp_lines))
                    self.assertEqual(advance.amount_untaxed, expected)
                    self.assertEqual(order.order_line.filtered(lambda line: not line.is_downpayment).ids, contract_ids)
                    with self.assertRaisesRegex(ValidationError, 'festgeschrieben'), self.env.cr.savepoint():
                        dp_lines.with_user(sales_user).write({'price_unit': 999})
                    with self.assertRaisesRegex(ValidationError, 'keine Auftragspositionen'), self.env.cr.savepoint():
                        self.env['sale.order.line'].with_user(sales_user).create({
                            'order_id': order.id, 'is_downpayment': True,
                            'product_uom_qty': 0, 'price_unit': 999,
                        })
                    with self.assertRaisesRegex(ValidationError, 'festgeschrieben'), self.env.cr.savepoint():
                        contract_line.with_user(sales_user).write({'is_downpayment': True})
                    with self.assertRaisesRegex(ValidationError, 'Rechnungsempfänger'), self.env.cr.savepoint():
                        advance.partner_id = foreign.id
                        advance.action_post()
                    self.assertEqual(advance.state, 'draft')
                    self.assertEqual(advance.partner_id, order.partner_invoice_id)
                    advance.action_post()
                    self.assertEqual(advance.state, 'posted')
                    self.assertTrue(advance.posted_before)
                    self.assertFalse(advance._sab_native_dp_lines(draft_only=True))
                    self.assertEqual(order.sab_purchase_ntg_posted_net, expected)
                    self.assertTrue(order.sab_purchase_ntg_pending_billing)
                    self.assertEqual(order.amount_untaxed, 1000)
                    self.assertEqual(contract_line.product_uom_qty, 10)
                    self.assertEqual(contract_line.price_unit, 100)
                    self.assertEqual(order.order_line.filtered(lambda line: not line.is_downpayment).ids, contract_ids)
                    raise RuntimeError('SAB synthetic advance rollback')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 0)
        # A partial quantity may not conceal a complete or excessive net bill.
        # Both drafts use actual native account.move.line subtotals.
        first_line.price_unit = 250
        self.assertEqual(first_line.price_subtotal, 1000)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'), self.env.cr.savepoint():
            first.action_post()
        self.assertEqual(first.state, 'draft')
        first_line.price_unit = 300
        self.assertEqual(first_line.price_subtotal, 1200)
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'), self.env.cr.savepoint():
            first.action_post()
        self.assertEqual(first.state, 'draft')
        first_line.price_unit = 100
        # Fail after the real native posting, without an outer test savepoint.
        # The SAB boundary must undo the document and its accounting effects.
        billing_class = sab_purchase_ntg_billing.AccountMovePurchaseNtgBilling
        mro = type(first).__mro__
        native_class = next(cls for cls in mro[mro.index(billing_class) + 1:]
                            if '_post' in cls.__dict__)
        native_post = native_class.__dict__['_post']

        def fail_after_native_post(records, soft=True):
            result = native_post(records, soft=soft)
            if first.id in records.ids:
                self.assertEqual(first.state, 'posted')
                raise ValidationError('SAB synthetic native posting rollback')
            return result

        with patch.object(native_class, '_post', fail_after_native_post):
            with self.assertRaisesRegex(ValidationError, 'SAB synthetic native posting rollback'):
                billing_class._post(first, soft=False)
        self.env.invalidate_all()
        self.assertEqual(first.state, 'draft')
        self.assertFalse(first.posted_before)
        self.assertEqual(final.state, 'draft')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 0)
        self.assertEqual(contract_line.product_uom_qty, 10)
        self.assertEqual(contract_line.price_unit, 100)
        # An unrelated draft is not counted against an actual partial posting.
        first.action_post()
        self.assertEqual(first.state, 'posted')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 400)
        self.assertEqual(order.sab_purchase_ntg_posted_excluded, 0)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'), self.env.cr.savepoint():
            final._post(soft=False)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'), self.env.cr.savepoint():
            final.action_post()
        self.assertEqual(final.state, 'draft')
        self.assertEqual(first.invoice_line_ids.filtered('sale_line_ids').quantity, 4)
        self.assertEqual(order.order_line.filtered(lambda row: not row.display_type).product_uom_qty, 10)
        # This synthetic empty review has no live extra material; cancelling it
        # must not create a replacement contract or keep blocking native billing.
        revision.write({'state': 'cancel'})
        self.assertFalse(order.sab_purchase_ntg_pending_billing)
        self.assertFalse(invoice_wizard.sab_purchase_ntg_pending_warning)
        # A resolved review lifts the closing gate, not the contractual ceiling.
        final_line = final.invoice_line_ids.filtered('sale_line_ids')
        final_line.ensure_one()
        final_line.quantity = 7
        with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'), self.env.cr.savepoint():
            final.action_post()
        self.assertEqual(final.state, 'draft')
        self.assertEqual(first.state, 'posted')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 400)
        # A nonzero quantity smaller than the commercial UoM rounding must
        # not evade the ceiling. Deliberately inject an exact fractional draft
        # quantity in this synthetic rollback fixture, never in posted history.
        with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'), self.env.cr.savepoint():
            final_line.price_unit = 0
            final_line.flush_recordset(['quantity', 'price_unit'])
            tiny = contract_line.product_uom_id.rounding / 4
            self.env.cr.execute('UPDATE account_move_line SET quantity = %s WHERE id = %s',
                                [6 + tiny, final_line.id])
            final_line.invalidate_recordset(['quantity'])
            self.assertGreater(final_line.quantity, 6)
            final.action_post()
        self.assertEqual(final.state, 'draft')
        self.assertEqual(first.state, 'posted')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 400)
        final_line.quantity = 6
        final_line.price_unit = 101
        self.assertEqual(final_line.price_subtotal, 606)
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'), self.env.cr.savepoint():
            final._post(soft=False)
        self.assertEqual(final.state, 'draft')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 400)
        final_line.price_unit = 100
        final.action_post()
        self.assertEqual(final.state, 'posted')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 1000)
        self.assertEqual(order.sab_purchase_ntg_posted_excluded, 0)

        # An explicitly linked foreign credit must not reopen contract value.
        credit = self.env['account.move'].with_company(company).create({
            'move_type': 'out_refund', 'partner_id': foreign.id,
            'journal_id': journal.id, 'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'quantity': 1, 'price_unit': 100,
                'account_id': income.id, 'tax_ids': [Command.clear()],
                'sale_line_ids': [Command.set(contract_line.ids)],
            })],
        })
        with self.assertRaisesRegex(ValidationError, 'Gutschriftempfänger'), self.env.cr.savepoint():
            credit.action_post()
        self.assertEqual(credit.state, 'draft')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 1000)
        # Another invoice address of the same legal customer is legitimate.
        address = self.env['res.partner'].sudo().create({
            'name': 'SYN NTG weitere Rechnungsadresse', 'parent_id': partner.id,
            'type': 'invoice',
        })
        self.assertEqual(address.commercial_partner_id, order.partner_invoice_id.commercial_partner_id)
        credit.write({'partner_id': address.id})
        credit_line = credit.invoice_line_ids.filtered('sale_line_ids')
        self.assertEqual(credit_line.sale_line_ids, contract_line)
        # A new credit must be validated before it becomes posted contract
        # history, not only on the next invoice. All fixtures are synthetic.
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'), self.env.cr.savepoint():
            credit_line.write({'sale_line_ids': [Command.link(other_line.id)]})
            credit.action_post()
        self.assertEqual(credit.state, 'draft')
        self.assertEqual(credit_line.sale_line_ids, contract_line)
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'), self.env.cr.savepoint():
            credit_line.flush_recordset(['product_uom_id'])
            self.env.cr.execute('UPDATE account_move_line SET product_uom_id = %s WHERE id = %s',
                                [wrong_unit.id, credit_line.id])
            credit_line.invalidate_recordset(['product_uom_id'])
            credit.action_post()
        self.assertEqual(credit.state, 'draft')
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'), self.env.cr.savepoint():
            credit_line.quantity = 11
            credit.action_post()
        self.assertEqual(credit.state, 'draft')
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'), self.env.cr.savepoint():
            credit_line.price_unit = 0
            credit_line.flush_recordset(['quantity', 'price_unit'])
            tiny = contract_line.product_uom_id.rounding / 4
            self.env.cr.execute('UPDATE account_move_line SET quantity = %s WHERE id = %s',
                                [10 + tiny, credit_line.id])
            credit_line.invalidate_recordset(['quantity'])
            self.assertGreater(credit_line.quantity, 10)
            credit.action_post()
        self.assertEqual(credit.state, 'draft')
        with self.assertRaisesRegex(ValidationError, 'netto fakturierten Betrag'), self.env.cr.savepoint():
            credit_line.price_unit = 1001
            credit.action_post()
        self.assertEqual(credit.state, 'draft')
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'), self.env.cr.savepoint():
            credit_line.quantity = 6
            second_credit = self.env['account.move'].with_company(company).create({
                'move_type': 'out_refund', 'partner_id': address.id,
                'journal_id': journal.id, 'invoice_date': fields.Date.today(),
                'invoice_line_ids': [Command.create({
                    'product_id': product.id, 'quantity': 6, 'price_unit': 100,
                    'account_id': income.id, 'tax_ids': [Command.clear()],
                    'sale_line_ids': [Command.set(contract_line.ids)],
                })],
            })
            (credit | second_credit)._post(soft=False)
        self.assertEqual(credit.state, 'draft')
        self.assertEqual(credit_line.quantity, 1)
        self.assertEqual(credit_line.price_unit, 100)
        self.assertEqual(order.sab_purchase_ntg_posted_net, 1000)
        credit.action_post()
        self.assertEqual(credit.state, 'posted')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 900)
        replacement = order.with_context(default_journal_id=journal.id)._create_invoices()
        replacement.invoice_date = fields.Date.today()
        self.assertEqual(replacement.invoice_line_ids.filtered('sale_line_ids').quantity, 1)
        replacement.action_post()
        self.assertEqual(replacement.state, 'posted')
        self.assertEqual(order.sab_purchase_ntg_posted_net, 1000)
        self.assertEqual(first.state, 'posted')
        self.assertEqual(final.state, 'posted')

        # A partial invoice on a multi-position order must not use an open
        # second line to conceal an excessive or negative quantity on the first.
        multi = Sale.create({
            'partner_id': partner.id, 'company_id': company.id,
            'sab_project_id': self.project.id,
            'order_line': [
                Command.create({'product_id': product.id, 'product_uom_qty': 10,
                    'price_unit': 100, 'tax_ids': [Command.clear()]}),
                Command.create({'product_id': product.id, 'product_uom_qty': 2,
                    'price_unit': 100, 'tax_ids': [Command.clear()]}),
                Command.create({'product_id': product.id, 'product_uom_qty': 0,
                    'price_unit': 100, 'tax_ids': [Command.clear()]}),
            ],
        })
        # This synthetic accounting fixture has native lines, not a SAB calculation.
        # Set only its release metadata through the private persistence step.
        _store_offer_release(multi)
        multi.write({'state': 'sale'})
        multi_revision = Sale.browse(multi.action_create_sab_revision()['res_id'])
        multi_revision._sab_write_purchase_ntg_metadata({'sab_purchase_ntg_review': True})
        multi._sab_write_purchase_ntg_metadata({'sab_purchase_ntg_open_review_id': multi_revision.id})
        self.assertTrue(multi.sab_purchase_ntg_pending_billing)
        contract_a, contract_b, contract_zero = multi.order_line.filtered(lambda row: not row.display_type).sorted('id')
        self.assertEqual(contract_zero.product_uom_qty, 0)
        invoice = multi.with_context(default_journal_id=journal.id)._create_invoices()
        invoice.invoice_date = fields.Date.today()
        invoice_a = invoice.invoice_line_ids.filtered(lambda row: contract_a in row.sale_line_ids)
        invoice_b = invoice.invoice_line_ids.filtered(lambda row: contract_b in row.sale_line_ids)
        invoice_a.ensure_one()
        invoice_b.ensure_one()
        invoice_a.quantity = 11
        invoice_b.quantity = 1
        with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'), self.env.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, 'draft')
        invoice_a.quantity = -1
        with self.assertRaisesRegex(ValidationError, 'Negative oder ungültige'), self.env.cr.savepoint():
            invoice._post(soft=False)
        self.assertEqual(invoice.state, 'draft')
        invoice_a.quantity = 4
        invoice_a.price_unit = 300
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'), self.env.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, 'draft')
        invoice_a.price_unit = 250
        invoice_b.price_unit = 200
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'), self.env.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, 'draft')
        # Each line can exhaust a different contractual limit. Neither all
        # quantities nor all net amounts are exhausted globally in this case.
        invoice_a.quantity = 10
        invoice_a.price_unit = 90
        invoice_b.quantity = 1
        invoice_b.price_unit = 200
        self.assertEqual(invoice_a.price_subtotal, 900)
        self.assertEqual(invoice_b.price_subtotal, 200)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'), self.env.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, 'draft')
        # Reverse the two closure mechanisms.
        invoice_a.quantity = 4
        invoice_a.price_unit = 250
        invoice_b.quantity = 2
        invoice_b.price_unit = 90
        self.assertEqual(invoice_a.price_subtotal, 1000)
        self.assertEqual(invoice_b.price_subtotal, 180)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'), self.env.cr.savepoint():
            invoice._post(soft=False)
        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(multi.sab_purchase_ntg_posted_net, 0)
        # Genuine partial billing remains possible.
        invoice_a.quantity = 4
        invoice_b.quantity = 1
        invoice_a.price_unit = 100
        invoice_b.price_unit = 100
        # A manually added invoice row linked to an ordinary contractual
        # zero-quantity position must not escape the same posting gate.
        # Test both open and resolved reviews in isolated rollback fixtures.
        before_invoice_lines = invoice.invoice_line_ids.ids
        for resolved in (False, True):
            with self.subTest(resolved=resolved):
                with self.assertRaisesRegex(ValidationError, 'Nullmenge'), self.env.cr.savepoint():
                    if resolved:
                        multi_revision.write({'state': 'cancel'})
                        self.assertFalse(multi.sab_purchase_ntg_pending_billing)
                    invoice.write({'invoice_line_ids': [Command.create({
                        'product_id': product.id, 'quantity': 1, 'price_unit': 100,
                        'product_uom_id': contract_zero.product_uom_id.id,
                        'account_id': income.id, 'tax_ids': [Command.clear()],
                        'sale_line_ids': [Command.set(contract_zero.ids)],
                    })]})
                    self.assertTrue(invoice.invoice_line_ids.filtered(
                        lambda row: contract_zero in row.sale_line_ids and row.quantity == 1))
                    invoice.action_post()
                self.assertEqual(invoice.state, 'draft')
                self.assertEqual(invoice.invoice_line_ids.ids, before_invoice_lines)
                self.assertTrue(multi.sab_purchase_ntg_pending_billing)
                self.assertEqual(multi.sab_purchase_ntg_posted_net, 0)
                self.assertEqual(contract_zero.product_uom_qty, 0)
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(multi.sab_purchase_ntg_posted_net, 500)
        self.assertEqual(contract_a.product_uom_qty, 10)
        self.assertEqual(contract_b.product_uom_qty, 2)

    def test_total_bom_release_is_enough_for_procurement_handover(self):
        cabinet_bom, total_bom, package, requirement = (
            self._create_released_package(cabinet_released=False)
        )
        self.assertEqual(total_bom.state, "released")
        self.assertEqual(cabinet_bom.state, "draft")
        self.assertEqual(package.state, "released")
        self.assertEqual(requirement.source_cabinet_bom_id, cabinet_bom)
        self.assertEqual(
            requirement.source_cabinet_line_id.bom_id,
            cabinet_bom,
        )

    def test_unreleased_legacy_package_does_not_get_automatic_purchase_approval(self):
        """A technical release alone must not forge purchasing release metadata.

        Simulate an old procurement package missing the separate release. The
        SQL mutation is test-only and does not bypass production CRUD guards.
        """
        _cabinet, _total, package, requirement = (
            self._create_released_package(cabinet_released=False)
        )
        self.assertEqual(package.purchase_release_state, "released")

        # Flush pending ORM writes before simulating a legacy row with SQL.
        # Otherwise invalidate_recordset() may flush the old approval back.
        package.flush_recordset(
            ["purchase_release_state", "purchase_released_at", "purchase_released_by_id"]
        )
        self.env.cr.execute(
            """
            UPDATE sab_project_bom
               SET purchase_release_state = %s,
                   purchase_released_at = NULL,
                   purchase_released_by_id = NULL
             WHERE id = %s
            """,
            ("not_released", package.id),
        )
        package.invalidate_recordset(
            ["purchase_release_state", "purchase_released_at", "purchase_released_by_id"]
        )
        self.assertEqual(package.state, "released")
        self.assertEqual(package.purchase_release_state, "not_released")

        # The real standard Odoo purchasing entry point must be blocked and
        # must neither produce an order nor invent a release by the purchaser.
        with self.assertRaisesRegex(ValidationError, "freigegeben"):
            requirement.action_create_standard_purchase_orders()

        package.invalidate_recordset(
            ["purchase_release_state", "purchase_released_at", "purchase_released_by_id"]
        )
        self.assertEqual(package.purchase_release_state, "not_released")
        self.assertFalse(package.purchase_released_at)
        self.assertFalse(package.purchase_released_by_id)
        self.assertFalse(requirement.odoo_purchase_order_id)

    def test_requirement_creates_real_odoo_purchase_order(self):
        _cabinet, _total, package, requirement, purchase_order = (
            self._create_standard_purchase_order()
        )
        self.assertTrue(self.supplier.partner_id)
        self.assertGreaterEqual(self.supplier.partner_id.supplier_rank, 1)
        self.assertTrue(self.supplier_product.odoo_supplierinfo_id)
        self.assertTrue(purchase_order.sab_is_suite_order)
        self.assertEqual(purchase_order.sab_supplier_id, self.supplier)
        self.assertIn(self.project, purchase_order.sab_project_ids)
        self.assertIn(package, purchase_order.sab_procurement_bom_ids)
        self.assertEqual(len(purchase_order.order_line), 1)
        self.assertEqual(
            purchase_order.order_line.sab_purchase_requirement_id,
            requirement,
        )
        self.assertEqual(
            purchase_order.order_line.sab_source_cabinet_bom_id,
            requirement.source_cabinet_bom_id,
        )
        self.assertEqual(requirement.odoo_purchase_order_id, purchase_order)
        self.assertEqual(purchase_order.order_line.product_qty, 6.0)
        self.assertEqual(purchase_order.order_line.price_unit, 25.0)
        line = purchase_order.order_line
        self.assertNotIn("Zuordnung:", line.name)
        self.assertNotIn(requirement.source_cabinet_bom_id.name, line.name)
        self.assertIn("Lieferanten-Art.-Nr.: SUP-STD-100", line.name)
        self.assertEqual(line.sab_supplier_article_number, "SUP-STD-100")
        self.assertEqual(line.sab_supplier_product_id, self.supplier_product)
        self.assertEqual(self.supplier_product.odoo_supplierinfo_id.product_code,
                         "SUP-STD-100")

        with self.assertRaises(ValidationError):
            requirement.action_create_standard_purchase_orders()

    def test_original_folder_material_keeps_confirmed_supplier_reference(self):
        cabinet, total, _package, _requirement, order = self._confirm_standard_purchase_order()
        production = self.env['sab.production.order'].sudo().create({
            'name': 'SYN Originalmappe', 'bom_id': total.id,
        })
        doc = self.env['sab.production.document'].sudo().create({
            'production_order_id': production.id, 'cabinet_bom_id': cabinet.id,
            'document_type': 'nameplate',
        }).with_env(self.env)
        before = order.order_line.name
        rows = doc._sab_original_material()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 'SUP-STD-100')
        self.supplier_product.with_context(skip_sab_supplierinfo_sync=True).write({
            'supplier_article_number': 'SYN-SPAETER-GEAENDERT',
        })
        self.assertEqual(order.order_line.name, before)
        self.assertEqual(doc._sab_original_material(), rows)

    def test_native_receipt_reservation_scope_cannot_release_another_project(self):
        cabinet, _total, _package, requirement, purchase = self._confirm_standard_purchase_order()
        self._receive_full_purchase_order(purchase, 'SYN-SCOPE')
        Movement = self.env['sab.stock.movement'].sudo()
        other = self.env['project.project'].sudo().create({'name': 'SYN Other reservation'})
        product = requirement._movement_product_values()
        common = dict(product, unit=requirement.unit, project_id=requirement.project_id.id,
                      purchase_requirement_id=requirement.id, source_cabinet_bom_id=cabinet.id)
        # Synthetic additional ledger stock, independent of the native receipt.
        Movement.create(dict(product, movement_type='receipt', quantity=4, unit=requirement.unit,
                             unit_cost=25.0))
        Movement.create(dict(product, movement_type='reserve', quantity=4, unit=requirement.unit,
                             project_id=other.id))
        domain = [('odoo_product_id', '=', requirement.odoo_product_id.id)]
        before = Movement.search(domain).ids
        with self.assertRaisesRegex(ValidationError, 'Freigabe überschreitet die Reservierung'):
            Movement.create(dict(common, movement_type='release', quantity=7))
        with self.assertRaisesRegex(ValidationError, 'Projekt und Verteiler'):
            Movement.create(dict(common, project_id=other.id, movement_type='release', quantity=1))
        self.assertEqual(Movement.search(domain).ids, before)
        released = Movement.create(dict(common, movement_type='release', quantity=2))
        self.assertEqual(released.purchase_requirement_id, requirement)
        with self.assertRaisesRegex(ValidationError, 'Artikel oder Einheit'):
            Movement.create(dict(common, movement_type='reserve', quantity=1, unit='m'))
        with self.assertRaises(ValidationError):
            released.write({'source_cabinet_bom_id': False})
        rows = Movement.search(domain)
        own = rows.filtered(lambda row: row.purchase_requirement_id == requirement)
        foreign = rows.filtered(lambda row: row.project_id == other)
        def balance(entries):
            return (sum(entries.filtered(lambda row: row.movement_type == 'reserve').mapped('quantity'))
                    - sum(entries.filtered(lambda row: row.movement_type == 'release').mapped('quantity')))
        self.assertEqual(balance(own), 4)
        self.assertEqual(balance(foreign), 4)

    def test_supplier_document_render_has_no_internal_allocations(self):
        cabinet, _total, package, requirement = self._create_released_package()
        order = self.env['sab.purchase.order'].create({
            'supplier_id': self.supplier.id,
            'line_ids': [Command.create({
                'requirement_id': requirement.id,
                'quantity_ordered': 6.0,
                'unit_purchase_price': 25.0,
            })],
        })
        before = (order.line_ids.ids, requirement.purchase_order_line_id.id,
                  order.amount_total, order.state)
        self.assertEqual(order.line_ids.requirement_id, requirement)
        self.assertEqual(order.line_ids.source_cabinet_bom_id, cabinet)
        self.assertEqual(order.line_ids.procurement_bom_id, package)
        report_html, _ = self.env['ir.actions.report']._render_qweb_html(
            'sab_project.action_report_sab_purchase_order', order.ids)
        from lxml import html
        document = html.fromstring(report_html)
        table = document.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," o_main_table ")]')[0]
        visible = ' '.join(document.text_content().split())
        self.assertIn('SUP-STD-100', visible)
        self.assertIn('Voraussichtlicher Liefertermin', visible)
        for internal in ('Projekte:', 'Materialanforderung:', 'Verteiler:',
                         cabinet.name, package.name, self.project.name):
            self.assertNotIn(internal, visible)
        self.assertEqual(len(table.xpath('./thead/tr/th')), 8)
        self.assertEqual(len(table.xpath('./tbody/tr/td')), 8)
        unit_cell = table.xpath('./tbody/tr/td[@name="sab_order_uom"]')[0]
        self.assertEqual(order.line_ids.unit, 'pcs')
        unit_labels = dict(order.line_ids.fields_get(['unit'])['unit']['selection'])
        self.assertTrue(unit_labels['pcs'])
        self.assertEqual(' '.join(unit_cell.text_content().split()), unit_labels['pcs'])
        self.assertEqual(table.xpath('./tfoot/tr/td[1]/@colspan'), ['7'])
        self.assertEqual((order.line_ids.ids, requirement.purchase_order_line_id.id,
                          order.amount_total, order.state), before)

    def test_native_supplier_documents_render_without_cabinet_assignment(self):
        from lxml import html
        cabinet, _total, package, requirement, order = self._create_standard_purchase_order()
        self.assertEqual(order.order_line.sab_purchase_requirement_id, requirement)
        for report in ('purchase.report_purchaseorder', 'purchase.report_purchasequotation'):
            with self.subTest(report=report):
                rendered, _ = self.env['ir.actions.report']._render_qweb_html(report, order.ids)
                visible = ' '.join(html.fromstring(rendered).text_content().split())
                self.assertIn('SUP-STD-100', visible)
                for internal in ('Zuordnung:', cabinet.name, package.name):
                    self.assertNotIn(internal, visible)
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.invoice_ids)

    def test_supplier_confirmation_deviation_requires_approval(self):
        _cabinet, _total, _package, _requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        line = purchase_order.order_line
        original_date = fields.Date.to_date(line.date_planned)
        confirmed_date = original_date + timedelta(days=5)

        self.assertEqual(line.sab_ordered_quantity_snapshot, 6.0)
        self.assertEqual(line.sab_ordered_price_snapshot, 25.0)
        self.assertEqual(line.sab_ordered_delivery_date_snapshot, original_date)

        purchase_order.write(
            {
                "sab_supplier_confirmation_number": "AB-4711",
                "sab_supplier_confirmation_date": fields.Date.today(),
            }
        )
        line.write(
            {
                "sab_supplier_confirmed_quantity": 8.0,
                "sab_supplier_confirmed_price": 27.0,
                "sab_supplier_confirmed_delivery_date": confirmed_date,
            }
        )
        purchase_order.action_sab_record_supplier_confirmation()
        purchase_order.invalidate_recordset()
        line.invalidate_recordset()

        self.assertEqual(purchase_order.sab_supplier_confirmation_state, "deviation")
        self.assertTrue(purchase_order.sab_supplier_confirmation_has_deviation)
        self.assertTrue(line.sab_supplier_quantity_deviation)
        self.assertTrue(line.sab_supplier_price_deviation)
        self.assertTrue(line.sab_supplier_delivery_deviation)
        self.assertEqual(line.product_qty, 6.0)
        self.assertEqual(line.price_unit, 25.0)
        self.assertEqual(fields.Date.to_date(line.date_planned), original_date)

        # A failed native move preparation after the early allocation sync
        # must roll the commercial quantity and its private snapshot back.
        from unittest.mock import patch
        original_prepare = type(line)._prepare_stock_move_vals
        before_moves = [(move.id, move.product_uom_qty, move.state)
                        for move in purchase_order.picking_ids.move_ids]

        def fail_after_preparing(record, *args, **kwargs):
            original_prepare(record, *args, **kwargs)
            self.assertTrue(record._sab_check_persisted_material_allocations())
            self.assertEqual(record._sab_allocation_rows().quantity, 8.0)
            raise ValidationError("Synthetic failure after allocation sync")

        with patch.object(type(line), '_prepare_stock_move_vals', fail_after_preparing):
            with self.assertRaisesRegex(ValidationError, 'Synthetic failure after allocation sync'):
                purchase_order.action_sab_accept_supplier_confirmation()
        purchase_order.invalidate_recordset()
        line.invalidate_recordset()
        self.assertEqual(purchase_order.sab_supplier_confirmation_state, "deviation")
        self.assertEqual((line.product_qty, line.price_unit), (6.0, 25.0))
        self.assertEqual(line._sab_allocation_rows().quantity, 6.0)
        self.assertTrue(line._sab_check_persisted_material_allocations())
        self.assertEqual([(move.id, move.product_uom_qty, move.state)
                          for move in purchase_order.picking_ids.move_ids], before_moves)

        purchase_order.action_sab_accept_supplier_confirmation()
        purchase_order.invalidate_recordset()
        line.invalidate_recordset()
        self.assertEqual(purchase_order.sab_supplier_confirmation_state, "accepted")
        self.assertEqual(line.product_qty, 8.0)
        self.assertEqual(line.price_unit, 27.0)
        self.assertEqual(fields.Date.to_date(line.date_planned), confirmed_date)

        receipt = purchase_order.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state != "cancel"
        )
        self.assertEqual(len(receipt), 1)
        self.assertEqual(receipt.move_ids.product_uom_qty, 8.0)
        allocations = line._sab_allocation_rows()
        self.assertEqual(len(allocations), 1)
        self.assertEqual((allocations.initial_quantity, allocations.quantity), (6.0, 8.0))
        self.assertEqual(allocations.requirement_id, _requirement)
        self.assertEqual(receipt.move_ids.sab_purchase_requirement_id, _requirement)
        self.assertEqual(line.sab_ordered_quantity_snapshot, 6.0)
        self.assertTrue(line._sab_check_persisted_material_allocations())

    def test_supplier_confirmation_reversion_requires_explicit_approval(self):
        _cabinet, _total, _package, requirement, order = self._confirm_standard_purchase_order()
        line = order.order_line
        original = (line.product_qty, line.price_unit, fields.Date.to_date(line.date_planned))
        order.write({"sab_supplier_confirmation_number": "SYN-AB-FIRST",
                     "sab_supplier_confirmation_date": fields.Date.today()})
        changed = (original[0] + 2, original[1] + 2, original[2] + timedelta(days=5))
        line.write({"sab_supplier_confirmed_quantity": changed[0],
                    "sab_supplier_confirmed_price": changed[1],
                    "sab_supplier_confirmed_delivery_date": changed[2]})
        order.action_sab_record_supplier_confirmation()
        order.action_sab_accept_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "accepted")
        self.assertEqual((line.product_qty, line.price_unit, fields.Date.to_date(line.date_planned)), changed)

        # A later AB can agree with the original snapshot but disagree with
        # the already amended native PO. It requires another explicit decision.
        order.sab_supplier_confirmation_number = "SYN-AB-REVERT"
        line.write({"sab_supplier_confirmed_quantity": original[0],
                    "sab_supplier_confirmed_price": original[1],
                    "sab_supplier_confirmed_delivery_date": original[2]})
        order.action_sab_record_supplier_confirmation()
        self.assertTrue(order.sab_supplier_confirmation_has_deviation)
        self.assertEqual(order.sab_supplier_confirmation_state, "deviation")
        self.assertFalse(order.sab_supplier_confirmation_accepted_by_id)
        self.assertEqual((line.product_qty, line.price_unit, fields.Date.to_date(line.date_planned)), changed)
        self.assertEqual((line.sab_ordered_quantity_snapshot, line.sab_ordered_price_snapshot,
                          line.sab_ordered_delivery_date_snapshot), original)
        self.assertTrue(line.sab_supplier_quantity_deviation)
        self.assertTrue(line.sab_supplier_price_deviation)
        self.assertTrue(line.sab_supplier_delivery_deviation)

        from odoo.tests.common import new_test_user
        from odoo.exceptions import AccessError
        approver = new_test_user(
            self.env, login="sab-ab-only-approver@example.invalid",
            groups="base.group_user,sab_project.group_sab_purchase_approver",
            company_id=order.company_id.id,
            company_ids=[Command.set([order.company_id.id])],
        )
        restricted = order.with_user(approver).with_context(
            allowed_company_ids=[order.company_id.id])
        self.assertTrue(restricted._sab_is_pure_purchase_approver())
        self.assertFalse(restricted.sab_supplier_confirmation_can_edit)
        self.assertTrue(order.sab_supplier_confirmation_can_edit)
        with self.assertRaises(AccessError):
            restricted.order_line.write({"price_unit": original[1]})
        with self.assertRaises(AccessError):
            restricted.write({"sab_supplier_confirmation_state": "accepted"})
        restricted.action_sab_accept_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_accepted_by_id, approver)
        with self.assertRaises(AccessError):
            restricted.order_line.write({"price_unit": original[1] + 1})
        self.assertEqual((line.product_qty, line.price_unit, fields.Date.to_date(line.date_planned)), original)
        self.assertTrue(line._sab_check_persisted_material_allocations())
        self.assertEqual(line._sab_allocation_rows().requirement_id, requirement)
        self.assertEqual(line._sab_allocation_rows().quantity, original[0])
        self.assertEqual(sum(line.move_ids.filtered(lambda move: move.state != "cancel").mapped("product_uom_qty")), original[0])
        planned = line.date_planned
        order.action_sab_record_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "matched")
        self.assertFalse(order.sab_supplier_confirmation_accepted_by_id)
        self.assertFalse(order.sab_supplier_confirmation_accepted_at)
        self.assertEqual(line.date_planned, planned)
        self.assertFalse(order.invoice_ids)

        # A fresh quantity on a now-red article must not bypass the signal gate.
        line.product_id.product_tmpl_id.sudo().write({"sab_purchase_signal": "red"})
        line.write({"sab_supplier_confirmed_quantity": original[0] + 2})
        order.action_sab_record_supplier_confirmation()
        before_moves = [(m.id, m.product_uom_qty, m.state) for m in line.move_ids]
        with self.assertRaisesRegex(ValidationError, "Artikel-Gruppenfreigabe"):
            restricted.action_sab_accept_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "deviation")
        self.assertEqual(line.product_qty, original[0])
        self.assertEqual(line._sab_allocation_rows().quantity, original[0])
        self.assertEqual([(m.id, m.product_uom_qty, m.state) for m in line.move_ids],
                         before_moves)

    def test_supplier_confirmation_includes_explicit_stock_lines(self):
        _cabinet, _total, _package, requirement, order = self._create_standard_purchase_order()
        bound = requirement.odoo_purchase_line_id
        extra = self.env["sab.native.stock.extra"].browse(
            order.action_sab_add_free_stock()["res_id"])
        extra.write({"article_id": self.supplier_product.id, "quantity": 5,
                     "price_unit": 26})
        extra.action_add()
        free = extra.result_line_id
        self.assertNotEqual(bound, free)
        self.assertFalse(free.sab_purchase_requirement_id)
        self.assertEqual(free.sab_free_stock_article_id, self.supplier_product)
        self.assertEqual(set(order._sab_confirmation_lines().ids), set((bound | free).ids))
        note = self.env["purchase.order.line"].create({
            "order_id": order.id, "display_type": "line_note", "name": "SYN AB note",
        })
        self.assertNotIn(note, order._sab_confirmation_lines())
        allocations = free._sab_allocation_rows()
        bound.date_planned = bound.date_planned.replace(hour=13, minute=15)
        order.button_approve()
        unchanged_timestamp = bound.date_planned
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, "purchase")
        original_date = fields.Date.to_date(free.date_planned)
        self.assertEqual(free.sab_ordered_quantity_snapshot, 5)
        self.assertEqual(free.sab_ordered_price_snapshot, 26)
        self.assertEqual(free.sab_ordered_delivery_date_snapshot, original_date)
        self.assertFalse(note.sab_ordered_quantity_snapshot)
        order.write({"sab_supplier_confirmation_number": "SYN-AB-STOCK",
                     "sab_supplier_confirmation_date": fields.Date.today()})
        confirmed_date = original_date + timedelta(days=5)
        free.write({"sab_supplier_confirmed_quantity": 5,
                    "sab_supplier_confirmed_price": 27,
                    "sab_supplier_confirmed_delivery_date": confirmed_date})
        order.action_sab_record_supplier_confirmation()
        order.invalidate_recordset()
        free.invalidate_recordset()
        self.assertEqual(order.sab_supplier_confirmation_state, "deviation")
        self.assertTrue(order.sab_supplier_confirmation_has_deviation)
        self.assertTrue(free.sab_supplier_price_deviation)
        self.assertTrue(free.sab_supplier_delivery_deviation)
        self.assertFalse(free.sab_supplier_quantity_deviation)
        self.assertEqual((free.product_qty, free.price_unit), (5, 26))
        self.assertEqual(fields.Date.to_date(free.date_planned), original_date)
        self.assertEqual(bound.sab_supplier_confirmed_quantity, bound.product_qty)
        self.assertEqual(free._sab_allocation_rows(), allocations)
        self.assertEqual(allocations.quantity, 5)
        self.assertFalse(order.invoice_ids)
        self.assertTrue(free._sab_check_persisted_material_allocations())
        free.write({"sab_supplier_confirmed_quantity": 6})
        with self.assertRaisesRegex(ValidationError, "Mengenabweichungen bei Lager- oder Sammelpositionen"):
            order.action_sab_accept_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "deviation")
        self.assertEqual((free.product_qty, free.price_unit), (5, 26))
        self.assertEqual(allocations.quantity, 5)
        free.write({"sab_supplier_confirmed_quantity": 5})
        order.action_sab_accept_supplier_confirmation()
        order.invalidate_recordset()
        free.invalidate_recordset()
        self.assertEqual(order.sab_supplier_confirmation_state, "accepted")
        self.assertEqual((free.product_qty, free.price_unit), (5, 27))
        self.assertEqual(bound.date_planned, unchanged_timestamp)
        self.assertEqual(fields.Date.to_date(free.date_planned), confirmed_date)
        self.assertEqual(free.sab_ordered_price_snapshot, 26)
        self.assertEqual(free._sab_allocation_rows(), allocations)
        self.assertEqual(allocations.quantity, 5)
        self.assertTrue(free._sab_check_persisted_material_allocations())
        self.assertFalse(order.invoice_ids)

        # A deliberately confirmed zero price before any receipt or bill
        # must not silently restore the previously accepted price.
        free.write({"sab_supplier_confirmed_price": 0.0,
                    "sab_supplier_zero_price_confirmed": True})
        order.action_sab_record_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "deviation")
        self.assertTrue(free.sab_supplier_price_deviation)
        order.action_sab_accept_supplier_confirmation()
        self.assertEqual(free.price_unit, 0.0)
        self.assertEqual(free.sab_ordered_price_snapshot, 26)
        self.assertEqual(free._sab_allocation_rows(), allocations)
        self.assertEqual(allocations.quantity, 5)
        self.assertTrue(free._sab_check_persisted_material_allocations())
        self.assertFalse(order.invoice_ids)

    def test_supplier_confirmation_explicit_zero_is_not_missing_input(self):
        _cabinet, _total, _package, _requirement, order = self._confirm_standard_purchase_order()
        line = order.order_line
        original_quantity = line.product_qty
        original_price = line.price_unit
        original_moves = [(move.id, move.product_uom_qty, move.state)
                          for move in order.picking_ids.move_ids]
        order.write({"sab_supplier_confirmation_number": "SYN-AB-ZERO",
                     "sab_supplier_confirmation_date": fields.Date.today()})
        line.write({"sab_supplier_confirmed_quantity": 0.0,
                    "sab_supplier_confirmed_price": 0.0,
                    "sab_supplier_zero_quantity_confirmed": True,
                    "sab_supplier_zero_price_confirmed": True})
        order.action_sab_record_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "deviation")
        self.assertTrue(line.sab_supplier_quantity_deviation)
        self.assertTrue(line.sab_supplier_price_deviation)
        self.assertEqual((line.sab_supplier_confirmed_quantity,
                          line.sab_supplier_confirmed_price), (0.0, 0.0))
        with self.assertRaisesRegex(ValidationError, "Nullmenge"):
            order.action_sab_accept_supplier_confirmation()
        self.assertEqual((line.product_qty, line.price_unit),
                         (original_quantity, original_price))
        self.assertEqual([(move.id, move.product_uom_qty, move.state)
                          for move in order.picking_ids.move_ids], original_moves)
        line.write({"sab_supplier_confirmed_quantity": original_quantity})
        with self.assertRaisesRegex(ValidationError, "bestätigte Null"):
            order.action_sab_record_supplier_confirmation()
        with self.assertRaisesRegex(ValidationError, "bestätigte Null"):
            order.action_sab_accept_supplier_confirmation()
        line.write({"sab_supplier_zero_quantity_confirmed": False,
                    "sab_supplier_confirmed_quantity": 0.0,
                    "sab_supplier_zero_price_confirmed": False,
                    "sab_supplier_confirmed_price": 0.0})
        order.action_sab_record_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "matched")
        self.assertEqual((line.sab_supplier_confirmed_quantity,
                          line.sab_supplier_confirmed_price),
                         (original_quantity, original_price))
        self.assertEqual((line.sab_ordered_quantity_snapshot,
                          line.sab_ordered_price_snapshot),
                         (original_quantity, original_price))
        self.assertFalse(order.invoice_ids)

        # The new zero-price transfer must never rewrite a line with
        # actual historical goods receipts, including a partial receipt.
        entry = self.env["sab.receipt.entry"].browse(
            order.action_sab_receipt_entry()["res_id"])
        entry.delivery_note = "SYN-AB-ZERO-RECEIPT"
        for row in entry.line_ids:
            row.delivery_qty = 1
        entry.action_book()
        line.invalidate_recordset()
        self.assertEqual(line.qty_received, 1)
        booked_moves = [(move.id, move.product_uom_qty, move.state)
                        for move in order.picking_ids.move_ids]
        line.write({"sab_supplier_confirmed_price": 0.0,
                    "sab_supplier_zero_price_confirmed": True})
        order.action_sab_record_supplier_confirmation()
        with self.assertRaisesRegex(ValidationError, "Nullpreis"):
            order.action_sab_accept_supplier_confirmation()
        self.assertEqual((line.product_qty, line.price_unit, line.qty_received),
                         (original_quantity, original_price, 1))
        self.assertEqual([(move.id, move.product_uom_qty, move.state)
                          for move in order.picking_ids.move_ids], booked_moves)
        self.assertFalse(order.invoice_ids)

        # The same protection applies to positive EK amendments; a completed
        # receipt must not be retroactively repriced through the AB action.
        line.write({"sab_supplier_confirmed_price": original_price + 2,
                    "sab_supplier_zero_price_confirmed": False})
        order.action_sab_record_supplier_confirmation()
        self.assertEqual(order.sab_supplier_confirmation_state, "deviation")
        with self.assertRaisesRegex(ValidationError, "Preisänderung"):
            order.action_sab_accept_supplier_confirmation()
        self.assertEqual((line.product_qty, line.price_unit, line.qty_received),
                         (original_quantity, original_price, 1))
        self.assertEqual([(move.id, move.product_uom_qty, move.state)
                          for move in order.picking_ids.move_ids], booked_moves)
        self.assertTrue(line._sab_check_persisted_material_allocations())
        self.assertFalse(order.invoice_ids)

    def test_native_overdue_delivery_uses_open_article_quantities(self):
        from ast import literal_eval
        _cabinet, _total, _package, requirement, order = self._create_standard_purchase_order()
        bound = requirement.odoo_purchase_line_id
        extra = self.env["sab.native.stock.extra"].browse(
            order.action_sab_add_free_stock()["res_id"])
        extra.write({"article_id": self.supplier_product.id, "quantity": 5,
                     "price_unit": 26})
        extra.action_add()
        free = extra.result_line_id
        self.assertNotEqual(bound, free)
        today = fields.Date.context_today(order)
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)
        order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, "purchase")
        order.write({"sab_supplier_confirmation_number": "SYN-AB-LATE",
                     "sab_supplier_confirmation_date": today})
        bound.write({"sab_supplier_confirmed_delivery_date": yesterday})
        free.write({"sab_supplier_confirmed_delivery_date": tomorrow})
        order.action_sab_record_supplier_confirmation()
        if order.sab_supplier_confirmation_state == "deviation":
            order.action_sab_accept_supplier_confirmation()
        action = self.env.ref("sab_project.action_sab_native_overdue_lines")
        order_action = self.env.ref("sab_project.action_sab_standard_overdue_purchase_orders")
        line_domain = literal_eval(action.domain) + [("id", "in", order.order_line.ids)]
        order_domain = literal_eval(order_action.domain) + [("id", "=", order.id)]
        self.assertEqual(bound.sab_delivery_overdue_days, 1)
        self.assertEqual(free.sab_delivery_overdue_days, 0)
        self.assertEqual(order.sab_delivery_overdue_count, 1)
        self.assertEqual(self.env["purchase.order.line"].search(line_domain), bound)
        self.assertEqual(self.env["purchase.order"].search(order_domain), order)
        # Queue only synthetic addresses. Never invoke the actual SMTP sender.
        self.env.user.partner_id.email = "buyer-overdue@example.invalid"
        order.partner_id.email = "supplier-overdue@example.invalid"
        mail_domain = [("model", "=", "purchase.order"), ("res_id", "=", order.id),
                       ("subject", "=", "Liefertermin-Nachfrage – Bestellung %s" % order.name)]
        mails = self.env["mail.mail"].sudo()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            (bound | free).action_sab_queue_delivery_reminder()
        self.assertFalse(mails.search(mail_domain))
        bound.action_sab_queue_delivery_reminder()
        mail = mails.search(mail_domain)
        self.assertEqual(len(mail), 1)
        self.assertEqual(mail.state, "outgoing")
        self.assertEqual(mail.email_to, "supplier-overdue@example.invalid")
        self.assertEqual(mail.author_id, self.env.user.partner_id)
        self.assertIn("offen: 6", mail.body_html)
        self.assertIn(yesterday.isoformat(), mail.body_html)
        self.assertNotIn(tomorrow.isoformat(), mail.body_html)
        self.assertFalse(mail.attachment_ids or mail.recipient_ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bound.action_sab_queue_delivery_reminder()
        self.assertEqual(mails.search(mail_domain), mail)
        for qty, count, remainder in ((1, 1, 5), (5, 0, 0)):
            entry = self.env["sab.receipt.entry"].browse(
                order.action_sab_receipt_entry()["res_id"])
            entry.delivery_note = "SYN-LATE-%s" % qty
            self.assertFalse(entry.delivery_file or entry.discrepancy_note)
            original_picking = entry.picking_id
            scan = b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0u8AAAAASUVORK5CYII="
            filename = "SYN-LATE-%s.png" % qty
            note = "Synthetische Lieferabweichung %s" % qty
            entry.write({"delivery_file": scan, "delivery_filename": filename,
                         "discrepancy_note": note})
            entry = self.env["sab.receipt.entry"].browse(
                entry.action_show_individual()["res_id"])
            self.assertEqual(entry.with_context(bin_size=False).delivery_file, scan)
            self.assertEqual(entry.delivery_filename, filename)
            self.assertEqual(entry.discrepancy_note, note)
            for row in entry.line_ids:
                row.delivery_qty = qty if row.purchase_line_id == bound else 0
            entry.action_book()
            order.invalidate_recordset()
            (bound | free).invalidate_recordset()
            self.assertEqual(original_picking.state, "done")
            self.assertEqual(original_picking.with_context(bin_size=False).sab_supplier_delivery_note_file, scan)
            self.assertEqual(original_picking.sab_supplier_delivery_note_filename, filename)
            self.assertEqual(original_picking.sab_supplier_receipt_discrepancy, note)
            for pending in order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel")):
                self.assertFalse(pending.sab_supplier_delivery_note_file or pending.sab_supplier_receipt_discrepancy)
            self.assertEqual(bound.sab_receipt_open_stock_qty, remainder)
            self.assertEqual(free.sab_receipt_open_stock_qty, 5)
            self.assertEqual(order.sab_delivery_overdue_count, count)
            self.assertEqual(self.env["purchase.order.line"].search(line_domain),
                             bound if count else bound.browse())
            self.assertEqual(self.env["purchase.order"].search(order_domain),
                             order if count else order.browse())
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bound.action_sab_queue_delivery_reminder()
        self.assertEqual(mails.search(mail_domain), mail)
        self.assertFalse(order.invoice_ids)

    def test_native_rfq_commitment_becomes_physical_receipt(self):
        from ..models.sab_minimum_stock_native_rfqs import read_native_rfq_commitments
        from ..models.sab_minimum_stock_native_receipts import read_confirmed_native_receipts
        _cabinet, _total, _package, requirement, purchase_order = (
            self._create_standard_purchase_order()
        )
        line = purchase_order.order_line
        warehouse = purchase_order.picking_type_id.warehouse_id
        product = line.product_id
        self.assertEqual(purchase_order.state, "draft")
        rows = read_native_rfq_commitments(warehouse, product)
        self.assertEqual([(r.line_id, r.requirement_id, r.quantity) for r in rows],
                         [(line.id, requirement.id, 6)])
        self.assertEqual(read_confirmed_native_receipts(warehouse, product), ())
        purchase_order.button_confirm()
        if purchase_order.state == "to approve":
            purchase_order.button_approve()
        self.assertEqual(purchase_order.state, "purchase")
        self.assertEqual(read_native_rfq_commitments(warehouse, product), ())
        self.assertEqual(sum(r.remaining for r in
                             read_confirmed_native_receipts(warehouse, product)), 6)

    def test_native_catalog_requires_explicit_material_usage(self):
        _cabinet, _total, _package, requirement, purchase_order = self._create_standard_purchase_order()
        product = requirement.odoo_product_id
        bound = requirement.odoo_purchase_line_id
        before = (bound.product_qty, bound.price_unit, purchase_order.order_line.ids)
        lines = self.env['purchase.order.line'].with_context(order_id=purchase_order.id)
        for action in (purchase_order.action_add_from_catalog(),
                       lines.action_add_from_catalog(),
                       lines.action_sab_add_material_from_list()):
            self.assertEqual(action['res_model'], 'sab.native.stock.extra')
            self.assertEqual(action['target'], 'new')
            wizard = self.env['sab.native.stock.extra'].browse(action['res_id'])
            self.assertEqual(wizard.order_id, purchase_order)
            self.assertFalse(wizard.usage)
            self.assertFalse(wizard.article_id)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.action_add()
            self.assertEqual((bound.product_qty, bound.price_unit, purchase_order.order_line.ids), before)
        for quantity in (0, before[0] + 1):
            with self.assertRaisesRegex(ValidationError, 'Materialverwendung'), self.env.cr.savepoint():
                purchase_order._update_order_line_info(product.id, quantity)
        self.assertEqual((bound.product_qty, bound.price_unit, purchase_order.order_line.ids), before)
        self.assertFalse(purchase_order.picking_ids or purchase_order.invoice_ids)

        # The form actually compiled by Odoo must keep note/section creation,
        # hide both generic material controls and expose the existing dialog.
        view = self.env['purchase.order'].get_view(
            view_id=self.env.ref('purchase.purchase_order_form').id, view_type='form')
        arch = etree.fromstring(view['arch'].encode())
        control, = arch.xpath("//field[@name='order_line']/list/control")
        for name in ('add_product_control', 'action_add_from_catalog'):
            node, = control.xpath("./*[@name='%s']" % name)
            self.assertIn('parent.sab_is_suite_order', node.get('invisible', ''))
        entry, = control.xpath("./button[@name='action_sab_add_material_from_list']")
        self.assertIn('not parent.sab_is_suite_order', entry.get('invisible', ''))
        self.assertIn("parent.state != 'draft'", entry.get('invisible', ''))
        self.assertTrue(control.xpath("./create[@name='add_section_control']"))
        self.assertTrue(control.xpath("./create[@name='add_note_control']"))

        # An ordinary native PO still uses the normal catalogue, including
        # its native update method. Only synthetic draft records are involved.
        normal = self.env['purchase.order'].create({'partner_id': self.supplier.partner_id.id})
        self.assertFalse(normal.sab_is_suite_order)
        self.assertEqual(normal.action_add_from_catalog()['res_model'], 'product.product')
        normal._update_order_line_info(product.id, 2)
        self.assertEqual(normal.order_line.product_id, product)
        self.assertEqual(normal.order_line.product_qty, 2)

    def test_free_purchase_explicit_delivery_timestamps(self):
        order = self.env['purchase.order'].browse(
            self.supplier.action_sab_create_free_purchase_order()['res_id'])
        self.assertEqual(order.sab_dashboard_usage_code, 'empty')
        self.assertEqual(order.sab_dashboard_material_count, 0)
        morning = fields.Datetime.now().replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=10)
        afternoon = morning + timedelta(hours=4)
        lines = []
        for quantity, planned in ((2, morning), (3, afternoon), (4, morning)):
            wizard = self.env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
            wizard.write({'article_id': self.supplier_product.id, 'usage': 'stock',
                          'quantity': quantity, 'price_unit': 25,
                          'requested_delivery_at': planned})
            wizard.action_add()
            wizard.action_add()
            self.assertEqual(wizard.result_line_id.date_planned, planned)
            lines.append(wizard.result_line_id)
        self.assertEqual(len(order.order_line), 2)
        self.assertEqual(lines[0], lines[2])
        self.assertNotEqual(lines[0], lines[1])
        self.assertEqual(lines[0].product_qty, 6)
        self.assertEqual(lines[1].product_qty, 3)
        self.assertEqual(order.sab_dashboard_usage_code, 'stock')
        self.assertEqual(order.sab_dashboard_material_count, 2)
        self.assertEqual(order.sab_dashboard_full_lines, 0)
        self.assertIn(order, self.env['purchase.order'].search([
            ('id', '=', order.id), ('sab_dashboard_usage_code', '=', 'stock')]))
        self.assertFalse(order.sab_project_ids or order.sab_procurement_bom_ids)
        self.assertFalse(order.picking_ids or order.invoice_ids)
        self.assertEqual(order.state, 'draft')

    def test_free_stock_source_and_atomic_extra(self):
        from unittest.mock import patch
        from ..models.sab_purchase_bulk_and_merge import _sab_merge_header_fields
        from ..models import sab_native_stock_extra

        # A separate, synthetic stock-only RFQ isolates this guard from the
        # existing project-requirement supplier guard.
        _cabinet, _total, _package, _requirement, project_order = self._create_standard_purchase_order()
        header = {name: getattr(project_order[name], "id", project_order[name]) or False
                  for name in _sab_merge_header_fields(project_order)}
        order = self.env["purchase.order"].create({**header, "sab_is_suite_order": True})
        wizard = self.env["sab.native.stock.extra"].browse(
            order.action_sab_add_free_stock()["res_id"])
        wizard.write({"article_id": self.supplier_product.id, "quantity": 2, "price_unit": 25})
        partner = self.supplier.partner_id
        for record in (self.supplier, partner):
            with self.subTest(creation=record._name):
                record.write({"active": False})
                try:
                    with self.assertRaisesRegex(ValidationError, "Lieferant oder Lieferantenkontakt"), self.env.cr.savepoint():
                        wizard.action_add()
                    self.assertFalse(order.order_line or order.picking_ids or order.invoice_ids)
                    self.assertFalse(wizard.completed or wizard.result_line_id)
                finally:
                    record.write({"active": True})

        # Invalid references, including Unicode line breaks, fail at source
        # validation before native creation or material use is committed.
        article = self.supplier_product.with_context(skip_sab_supplierinfo_sync=True)
        original_number = article.supplier_article_number
        for invalid_number in ("A\u20281", "A\u20291", "A\n1"):
            with self.subTest(reference=invalid_number):
                article.write({"supplier_article_number": invalid_number})
                try:
                    with self.assertRaisesRegex(ValidationError, "Lagerzusatz: Artikel, Lieferant und gültige Lieferantenartikelnummer"), self.env.cr.savepoint():
                        wizard.action_add()
                    self.assertFalse(order.order_line or order.picking_ids or order.invoice_ids)
                    self.assertFalse(wizard.completed or wizard.result_line_id)
                finally:
                    article.write({"supplier_article_number": original_number})

        # An internal exception after native creation must roll back the
        # entire addition, even when the caller catches the exception.
        # Deliberately do not put an external savepoint around the action.
        with patch.object(sab_native_stock_extra, "consolidate_new_free_stock_line",
                          side_effect=ValidationError("SYN consolidation failure")):
            with self.assertRaisesRegex(ValidationError, "SYN consolidation failure"):
                wizard.action_add()
        order.invalidate_recordset(["order_line"])
        wizard.invalidate_recordset()
        self.assertFalse(order.order_line)
        self.assertFalse(wizard.completed or wizard.result_line_id)
        wizard.action_add()
        wizard.action_add()
        self.assertEqual(len(order.order_line), 1)
        self.assertEqual(wizard.result_line_id, order.order_line)
        self.assertEqual(order.order_line.product_qty, 2)
        self.assertFalse(order.order_line.sab_purchase_requirement_id)
        self.assertEqual(order.order_line.sab_ordered_supplier_article_number, "SUP-STD-100")

        # Editing actual native commercial terms must not create a negative
        # receipt valuation; a legitimate discount remains editable.
        free_line = order.order_line
        free_line.write({"discount": 20})
        self.assertEqual(free_line.discount, 20)
        for invalid in ({"discount": 101}, {"price_unit": -1}):
            with self.subTest(terms=invalid):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    free_line.write(invalid)
                self.assertEqual(free_line.discount, 20)
                self.assertEqual(free_line.price_unit, 25)
                self.assertEqual(free_line.product_qty, 2)
                self.assertFalse(order.picking_ids or order.invoice_ids)

        # A supplier/contact archived after preparation must also stop
        # actual native approval; it must not change the prepared quantity.
        for record in (self.supplier, partner):
            with self.subTest(approval=record._name):
                record.write({"active": False})
                try:
                    with self.assertRaisesRegex(ValidationError, "Lieferant oder Lieferantenkontakt"), self.env.cr.savepoint():
                        order.button_approve()
                    self.assertEqual(order.state, "draft")
                    self.assertEqual(order.order_line.product_qty, 2)
                    self.assertFalse(order.picking_ids or order.invoice_ids)
                finally:
                    record.write({"active": True})
        order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, "purchase")
        self.assertTrue(order.picking_ids)
        self.assertFalse(order.invoice_ids)

    def test_native_merge_ordinary_orders_remains_native(self):
        Order = self.env['purchase.order']
        product = self.product.odoo_product_id
        now = fields.Datetime.now()
        def ordinary(quantity, deadline):
            return Order.create({
                'partner_id': self.supplier.partner_id.id,
                'sab_is_suite_order': False, 'date_order': deadline,
                'order_line': [Command.create({
                    'product_id': product.id, 'product_uom_id': product.uom_id.id,
                    'name': 'SYN native ordinary RFQ', 'product_qty': quantity,
                    'price_unit': 25.0, 'discount': 0.0, 'date_planned': now,
                })],
            })
        first = ordinary(2, now)
        second = ordinary(3, now + timedelta(seconds=1))
        action = (first | second).action_merge()
        self.assertEqual(action['res_id'], first.id)
        self.assertEqual(first.state, 'draft')
        self.assertEqual(second.state, 'cancel')
        self.assertEqual(len(first.order_line), 1)
        self.assertEqual(first.order_line.product_qty, 5)
        self.assertFalse(first.order_line.sab_purchase_requirement_id)
        self.assertFalse(first.order_line._sab_allocation_rows())
        self.assertFalse(first.picking_ids or first.invoice_ids)

    def test_extra_addition_preserves_material_allocation_provenance(self):
        from ..models.sab_purchase_bulk_and_merge import _sab_merge_header_fields

        _cabinet, _total, _package, _requirement, project_order = self._create_standard_purchase_order()
        header = {name: getattr(project_order[name], "id", project_order[name]) or False
                  for name in _sab_merge_header_fields(project_order)}
        Order = self.env["purchase.order"]
        order = Order.create({**header, "sab_is_suite_order": True})

        def dialog(target, quantity, price):
            wizard = self.env["sab.native.stock.extra"].browse(
                target.action_sab_add_free_stock()["res_id"])
            wizard.write({"article_id": self.supplier_product.id, "quantity": quantity,
                          "price_unit": price})
            return wizard

        first_w = dialog(order, 2, 25)
        first_w.action_add()
        first = first_w.result_line_id
        second_w = dialog(order, 3, 26)
        second_w.action_add()
        second = second_w.result_line_id
        self.assertNotEqual(first, second)
        second.write({"price_unit": 25, "date_planned": first.date_planned})
        third = dialog(order, 4, 25)
        self.env.flush_all()
        allocation = second._sab_allocation_rows()
        self.assertEqual(len(allocation), 1)
        before = allocation.quantity
        # Synthetic corruption only: the row that consolidation would absorb.
        try:
            self.env.cr.execute(
                "UPDATE sab_purchase_material_allocation SET quantity=%s WHERE id=%s",
                (before + 1, allocation.id))
            allocation.invalidate_recordset(["quantity"], flush=False)
            with self.assertRaisesRegex(ValidationError, "persistierte Materialzuordnung"):
                third.action_add()
            order.invalidate_recordset(["order_line"])
            self.assertEqual(set(order.order_line.ids), set((first | second).ids))
            self.assertEqual((first.product_qty, second.product_qty), (2, 3))
            self.assertFalse(third.completed or third.result_line_id)
            self.assertEqual(second._sab_allocation_rows(), allocation)
            self.assertFalse(order.picking_ids or order.invoice_ids)
        finally:
            self.env.cr.execute(
                "UPDATE sab_purchase_material_allocation SET quantity=%s WHERE id=%s",
                (before, allocation.id))
            allocation.invalidate_recordset(["quantity"], flush=False)

        third.action_add()
        third.action_add()
        self.assertEqual(order.order_line, first)
        self.assertEqual(first.product_qty, 9)
        self.assertEqual(first._sab_allocation_rows().quantity, 9)
        self.assertTrue(first._sab_check_persisted_material_allocations())
        self.assertFalse(order.picking_ids or order.invoice_ids)

        legacy_order = Order.create({**header, "sab_is_suite_order": True})
        legacy_w = dialog(legacy_order, 2, 25)
        legacy_w.action_add()
        legacy = legacy_w.result_line_id
        # Model a pre-allocation draft in this synthetic transaction only.
        self.env.flush_all()
        self.env.cr.execute(
            "DELETE FROM sab_purchase_material_allocation WHERE purchase_line_id=%s",
            (legacy.id,))
        self.env.cr.execute(
            "UPDATE purchase_order_line SET sab_material_allocation_tracked=FALSE WHERE id=%s",
            (legacy.id,))
        self.env.invalidate_all(flush=False)
        self.assertFalse(legacy.sab_material_allocation_tracked)
        self.assertFalse(legacy._sab_allocation_rows())
        new_w = dialog(legacy_order, 3, 25)
        new_w.action_add()
        new = new_w.result_line_id
        self.assertNotEqual(new, legacy)
        self.assertTrue(new.sab_material_allocation_tracked)
        self.assertEqual(new._sab_allocation_rows().quantity, 3)
        self.assertEqual(legacy.product_qty, 2)
        self.assertFalse(legacy._sab_allocation_rows())
        new.write({"date_planned": legacy.date_planned})
        legacy_order.action_merge()
        self.assertEqual(set(legacy_order.order_line.ids), set((legacy | new).ids))
        self.assertEqual((legacy.product_qty, new.product_qty), (2, 3))
        self.assertFalse(legacy.sab_material_allocation_tracked)
        self.assertTrue(new._sab_check_persisted_material_allocations())
        self.assertFalse(legacy_order.picking_ids or legacy_order.invoice_ids)

    def test_explicit_merge_normalizes_existing_free_stock_draft_groups(self):
        from ..models.sab_purchase_bulk_and_merge import _sab_merge_header_fields

        target = self.env['purchase.order'].create({
            'partner_id': self.supplier.partner_id.id,
            'sab_supplier_id': self.supplier.id, 'sab_is_suite_order': True,
        })
        _cabinet, _total, _package, requirement, source = self._create_standard_purchase_order()
        target.write({name: getattr(source[name], 'id', source[name]) or False
                      for name in _sab_merge_header_fields(source)})
        bound = requirement.odoo_purchase_line_id
        bound_snapshot = (bound.product_qty, bound.price_unit, bound.date_planned,
                          bound.sab_purchase_requirement_id)
        bound_allocations = bound._sab_allocation_rows()
        # Distinct header settings and structured documents must remain separate.
        for field, value in (
                ('priority', '1' if source.priority == '0' else '0'),
                ('receipt_reminder_email', not source.receipt_reminder_email),
                ('reminder_date_before_receipt', source.reminder_date_before_receipt + 1)):
            with self.subTest(header=field):
                target.write({field: value})
                result = (target | source).action_merge()
                self.assertEqual(set(result['domain'][0][2]), set((target | source).ids))
                self.assertEqual(source.state, 'draft')
                self.assertEqual(target.state, 'draft')
                self.assertFalse(target.order_line)
                self.assertEqual(bound.order_id, source)
                self.assertEqual(bound._sab_allocation_rows(), bound_allocations)
                target.write({field: source[field]})
        section = self.env['purchase.order.line'].create({
            'order_id': target.id, 'display_type': 'line_section',
            'name': 'SYN separate Bestellgruppe', 'sequence': 1,
        })
        result = (target | source).action_merge()
        self.assertEqual(set(result['domain'][0][2]), set((target | source).ids))
        self.assertEqual(target.order_line, section)
        self.assertEqual(source.order_line, bound)
        self.assertEqual(source.state, 'draft')
        self.assertEqual(requirement.odoo_purchase_line_id, bound)
        self.assertEqual(bound._sab_allocation_rows(), bound_allocations)
        self.assertFalse((source | target).picking_ids or (source | target).invoice_ids)
        section.unlink()
        ordinary = self.env['purchase.order'].create({
            'partner_id': source.partner_id.id, 'sab_is_suite_order': False,
        })
        with self.assertRaisesRegex(ValidationError, 'getrennt'):
            (target | source | ordinary).action_merge()
        self.assertEqual(source.state, 'draft')
        self.assertEqual(ordinary.state, 'draft')
        self.assertEqual(source.order_line, bound)
        self.assertFalse(target.order_line)
        self.assertEqual(bound._sab_allocation_rows(), bound_allocations)
        self.assertEqual(requirement.odoo_purchase_line_id, bound)
        dialogs = []

        def totals(orders):
            orders.flush_recordset(['amount_untaxed', 'amount_tax', 'amount_total'])
            return tuple(sum(order[name] for order in orders)
                         for name in ('amount_untaxed', 'amount_tax', 'amount_total'))

        def add_stock(quantity, price):
            dialog = self.env['sab.native.stock.extra'].browse(
                target.action_sab_add_free_stock()['res_id'])
            dialog.write({'article_id': self.supplier_product.id,
                          'quantity': quantity, 'price_unit': price})
            dialog.action_add()
            dialogs.append(dialog)
            return dialog.result_line_id

        first, second, third = add_stock(2, 25), add_stock(3, 26), add_stock(4, 27)
        distinct = add_stock(1, 28)
        # Align the actual timestamp, independent of how long the two draft
        # creation steps took. The separate delivery remains one hour later.
        planned = bound.date_planned
        first.write({'date_planned': planned})
        (second | third).write({'price_unit': 25, 'date_planned': planned})
        distinct.write({'price_unit': 25, 'date_planned': planned + timedelta(hours=1)})
        self.env.flush_all()
        self.assertEqual(len(target.order_line), 4)
        before_totals = totals(target)
        target.action_sab_merge_selected_orders()
        for before, after in zip(before_totals, totals(target)):
            self.assertAlmostEqual(before, after, places=8)
        self.assertEqual(target.order_line, first | distinct)
        self.assertFalse((second | third).exists())
        self.assertEqual(first.product_qty, 9)
        self.assertEqual(first.date_planned, planned)
        self.assertEqual(distinct.product_qty, 1)
        self.assertEqual(distinct.date_planned, planned + timedelta(hours=1))
        self.assertEqual(first._sab_allocation_rows().quantity, 9)
        self.assertEqual(first._sab_allocation_rows().initial_quantity, 2)
        self.assertFalse(target.picking_ids or target.invoice_ids)
        target.action_sab_merge_selected_orders()
        for dialog in dialogs:
            dialog.action_add()
        self.assertEqual(first.product_qty, 9)
        self.assertEqual(target.order_line, first | distinct)

        # No incoming stock line triggers the old relocation helper: the
        # target already contains both duplicates when the project RFQ merges.
        duplicate = add_stock(2, 29)
        duplicate.write({'price_unit': 25, 'date_planned': planned})
        self.env.flush_all()
        self.assertEqual(len(target.order_line), 3)
        before_totals = totals(target | source)
        self.assertEqual(bound_snapshot, (6, 25, planned, requirement))
        self.assertEqual(requirement.supplier_product_id, self.supplier_product)
        for stock in (first, duplicate):
            self.assertEqual(stock.sab_free_stock_article_id, self.supplier_product)
            for name in ('product_id', 'product_uom_id', 'name', 'price_unit', 'discount',
                         'tax_ids', 'currency_id', 'date_planned'):
                self.assertEqual(stock[name], bound[name], name)
        stock_allocation = first._sab_allocation_rows()
        distinct_allocation = distinct._sab_allocation_rows()
        (target | source).action_merge()
        for before, after in zip(before_totals, totals(target)):
            self.assertAlmostEqual(before, after, places=8)
        self.assertEqual(source.state, 'cancel')
        self.assertEqual(set(target.order_line.ids), set((bound | distinct).ids))
        self.assertFalse((first | duplicate).exists())
        self.assertEqual(bound.sab_material_usage_state, 'mixed')
        self.assertEqual((bound.product_qty, bound.price_unit, bound.date_planned), (17, 25, planned))
        self.assertAlmostEqual(bound.price_subtotal, 425, places=2)
        self.assertEqual((distinct.product_qty, distinct.price_unit, distinct.date_planned),
                         (1, 25, planned + timedelta(hours=1)))

        def check_allocations():
            self.assertTrue(target.order_line._sab_check_persisted_material_allocations())
            self.assertEqual(requirement.odoo_purchase_line_id, bound)
            self.assertEqual(bound.sab_purchase_requirement_id, requirement)
            self.assertEqual(requirement.sab_native_ordered_requirement_qty, 6)
            self.assertFalse(requirement.sab_native_quantity_issue)
            rows = bound._sab_allocation_rows()
            self.assertEqual(rows.filtered('requirement_id'), bound_allocations)
            self.assertEqual(rows.filtered('stock_article_id'), stock_allocation)
            self.assertEqual(distinct._sab_allocation_rows(), distinct_allocation)
            for row, line, quantity, initial in ((bound_allocations, bound, 6, 6),
                                                (stock_allocation, bound, 11, 2),
                                                (distinct_allocation, distinct, 1, 1)):
                row.invalidate_recordset()
                self.assertEqual(row.purchase_line_id, line)
                self.assertEqual(row.product_id, line.product_id)
                self.assertEqual(row.uom_id, line.product_uom_id)
                self.assertEqual(row.initial_uom_id, line.product_uom_id)
                self.assertEqual((row.quantity, row.initial_quantity), (quantity, initial))
            self.assertEqual(bound_allocations.requirement_id, requirement)
            self.assertEqual(stock_allocation.stock_article_id, self.supplier_product)
            self.assertEqual(distinct_allocation.stock_article_id, self.supplier_product)

        check_allocations()
        self.assertFalse(target.picking_ids or target.invoice_ids)
        target.button_approve()
        target._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(target.state, 'purchase')
        receipt = target.picking_ids.filtered(lambda row: row.picking_type_id.code == 'incoming')
        self.assertEqual(len(receipt), 1)
        receipt.write({'sab_supplier_delivery_note_number': 'SYN-MERGE-STOCK',
                       'sab_supplier_delivery_note_date': fields.Date.today()})
        for move in receipt.move_ids:
            move.quantity = move.product_uom_qty
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        check_allocations()
        self.assertEqual((bound.qty_received, distinct.qty_received), (17, 1))
        self.assertEqual(requirement.odoo_quantity_received, 6)
        self.assertEqual(requirement.project_reserved_quantity, 6)
        assignments = receipt.sab_receipt_assignment_list_ids.line_ids
        project = assignments.filtered(lambda row: row.purchase_requirement_id == requirement)
        self.assertEqual(project.mapped('project_id'), requirement.project_id)
        self.assertEqual(sum(project.mapped('quantity_project')), 6)
        self.assertEqual(sum(assignments.mapped('quantity_free_stock')), 12)
        for line, expected in ((bound, 11), (distinct, 1)):
            free = assignments.filtered(lambda row: row.stock_move_id.purchase_line_id == line
                                        and not row.stock_move_id.sab_purchase_requirement_id)
            self.assertFalse(free.mapped('project_id'))
            self.assertEqual(sum(free.mapped('quantity_free_stock')), expected)
        self.assertFalse(target.invoice_ids)

    def test_free_stock_dashboard_dispatch_to_two_receipts(self):
        """A project-free order leaves the dashboard through its actual dispatch callback."""
        from email.parser import BytesParser
        from email.policy import default
        from smtplib import SMTP
        from unittest.mock import patch
        from .smtp_loopback import capture_smtp
        from ..models.sab_vendor_contact import DEV_KEY, _development

        self.supplier.partner_id.write({
            'street': 'Testweg 1', 'zip': '12345', 'city': 'Teststadt',
            'email': 'supplier@example.invalid',
            'country_id': self.env.ref('base.de').id,
            'property_supplier_payment_term_id': self.env.ref('account.account_payment_term_immediate').id,
        })
        inbox = self.supplier.partner_id.email
        if _development(self.env):
            inbox = 'sandbox@example.invalid'
            self.env['ir.config_parameter'].sudo().set_param(DEV_KEY, inbox)
        self.env.user.sudo().email = 'buyer@example.invalid'
        order = self.env['purchase.order'].browse(self.supplier.action_sab_create_free_purchase_order()['res_id'])
        add = self.env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        self.assertFalse(add.usage)
        add.write({'article_id': self.supplier_product.id, 'usage': 'stock', 'quantity': 2, 'price_unit': 25})
        add.action_add()
        self.assertEqual(order.sab_dashboard_usage_code, 'stock')
        self.assertFalse(order.sab_project_ids or order.sab_procurement_bom_ids)
        self.assertAlmostEqual(order.amount_untaxed, 50.0, places=2)
        choice = order.with_context(sab_order_dashboard=True).action_sab_choose_order()
        wizard = self.env[choice['res_model']].browse(choice['res_id'])
        # Use the normal order validation and attachment binding. Intercept only
        # scheduling (test transactions cannot commit) and the existing synthetic PDF fixture.
        # The native transport below must actually hand the MIME message to loopback SMTP.
        with (
            patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf',
                         return_value=(b'%PDF-1.4 SYN', 'pdf')),
            patch.object(type(self.env['mail.mail']), 'send_after_commit') as outbox,
        ):
            wizard.action_mail()
            outbox.assert_called_once()
            self.assertEqual(order.sab_dashboard_status_code, 'pending')
            self.assertFalse(order.sab_order_sent_at)
            mail = order.sudo().sab_order_mail_id
            self.assertEqual(mail._prepare_outgoing_list()[0]['email_to_normalized'], [inbox])
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.action_mail()
            outbox.assert_called_once()

        with capture_smtp(inbox) as (port, deliveries), SMTP(
            '127.0.0.1', port, local_hostname='localhost', timeout=5
        ) as smtp:
            # The real native _send path is enabled only with the preconnected
            # loopback session; any attempt to open another connection fails.
            with (
                patch.object(type(self.env['ir.mail_server']), '_disable_send', return_value=False),
                patch.object(type(self.env['ir.mail_server']), '_connect__',
                             side_effect=AssertionError('External SMTP forbidden in this test')),
            ):
                mail._send(raise_exception=True, smtp_session=smtp)
        self.assertEqual(len(deliveries), 1)
        self.assertEqual(deliveries[0][1], (inbox.encode('ascii'),))
        message = BytesParser(policy=default).parsebytes(deliveries[0][2])
        attachments = list(message.iter_attachments())
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0].get_content_type(), 'application/pdf')
        self.assertEqual(attachments[0].get_payload(decode=True), b'%PDF-1.4 SYN')
        self.assertEqual(mail.state, 'sent')
        self.assertEqual(order.sab_dashboard_status_code, 'ordered')
        self.assertTrue(order.sab_order_sent_at)
        with patch.object(type(self.env['mail.mail']), 'send_after_commit') as outbox:
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.action_mail()
            outbox.assert_not_called()

        for idx, status in enumerate(('partial', 'completed'), 1):
            receipt = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
            self.assertEqual(receipt.line_ids.open_qty, 3 - idx)
            receipt.delivery_note = 'SYN-WE-LAGER-%s' % idx
            receipt.line_ids.delivery_qty = 1
            receipt.action_book()
            self.assertEqual(order.order_line.qty_received, idx)
            self.assertEqual(order.sab_dashboard_status_code, status)
            self.assertFalse(order.sab_project_ids or order.sab_procurement_bom_ids or order.invoice_ids)
        moves = self.env['sab.stock.movement'].sudo().search([
            ('odoo_stock_move_id', 'in', order.order_line.move_ids.ids), ('odoo_bridge_event', '=', 'receipt'),
        ])
        self.assertEqual(sum(moves.mapped('quantity')), 2)
        self.assertFalse(moves.mapped('project_id'))
        self.assertEqual(len(moves), 2)
        currency = self.env.company.currency_id
        self.assertEqual(moves.mapped('sab_receipt_currency_id'), currency)
        self.assertEqual(set(moves.mapped('unit_cost')), {25.0})
        self.assertEqual(sum(moves.mapped('total_value')), 50.0)
        assignments = order.picking_ids.mapped('sab_receipt_assignment_list_ids.line_ids')
        self.assertEqual(len(assignments), 2)
        for row in assignments:
            self.assertEqual(row.sab_ledger_unit_cost, '%s 25.0000' % currency.name)
            self.assertEqual(row.sab_ledger_value, '%s 25.0000' % currency.name)
            self.assertIn('Journal nachgewiesen', row.sab_ledger_status)
        from odoo.tests.common import new_test_user
        from odoo.exceptions import AccessError
        warehouse_only = new_test_user(self.env, login='syn_free_value_warehouse',
                                       groups='base.group_user,sab_project.group_sab_warehouse',
                                       company_id=self.env.company.id,
                                       company_ids=[Command.set([self.env.company.id])])
        with self.assertRaises(AccessError):
            assignments.with_user(warehouse_only).with_context(
                allowed_company_ids=[self.env.company.id]).read(['sab_ledger_value'])
        with self.assertRaises(ValidationError):
            moves.write({'sab_receipt_currency_id': False})
        # Finance access is explicit and read-only; a periodic stock value is
        # not proof of a posted accounting entry. Verify the actual link, not
        # a product/date search or a fabricated journal.
        finance = new_test_user(self.env, login='syn_free_receipt_finance',
                                groups='account.group_account_manager,sab_project.group_sab_purchasing',
                                company_id=self.env.company.id,
                                company_ids=[Command.set([self.env.company.id])])
        for row in assignments:
            secured = row.with_user(finance).with_context(allowed_company_ids=[self.env.company.id])
            action = secured.action_sab_receipt_finance()
            posted = row.stock_move_id.account_move_id.filtered(lambda doc: doc.state == 'posted')
            self.assertEqual(action['domain'], [('company_id', '=', self.env.company.id),
                                                 ('parent_state', '=', 'posted'),
                                                 ('move_id', 'in', posted.ids)])
            self.assertEqual(action['res_model'], 'account.move.line')
            self.assertFalse(action['context']['create'] or action['context']['edit']
                             or action['context']['delete'])
            with self.assertRaises(AccessError):
                row.with_user(warehouse_only).action_sab_receipt_finance()
            with self.assertRaises(AccessError):
                row.with_user(warehouse_only).action_sab_receipt_accounts()
        self.assertEqual(order.order_line.qty_received, 2)
        self.assertFalse(order.invoice_ids)

    def test_free_stock_native_account_reconciliation(self):
        """The actual stock closing, not the receipt journal, reconciles the native account."""
        from odoo.tests.common import new_test_user
        from odoo.exceptions import AccessError

        company = self.env.company
        expense = self.company_data['default_account_expense']
        accounts = self.env['account.account'].sudo().with_company(company)
        valuation = accounts.create({'name': 'SYN Wareneingang Bewertung', 'code': 'SBP529V',
                                     'account_type': 'asset_current', 'company_ids': [Command.set(company.ids)],
                                     'account_stock_variation_id': expense.id})
        default_valuation = company.account_stock_valuation_id or accounts.create({
            'name': 'SYN Sonstige Bewertung', 'code': 'SBP529D', 'account_type': 'asset_current',
            'company_ids': [Command.set(company.ids)], 'account_stock_variation_id': expense.id})
        journal = self.env['account.journal'].sudo().create({
            'name': 'SYN Lagerabschluss', 'code': 'SB529', 'type': 'general', 'company_id': company.id})
        company.sudo().write({'account_stock_journal_id': journal.id,
                              'account_stock_valuation_id': default_valuation.id})
        category = self.env['product.category'].sudo().with_company(company).create({
            'name': 'SYN Wareneingang Bewertung', 'property_valuation': 'periodic',
            'property_cost_method': 'standard', 'property_stock_valuation_account_id': valuation.id,
            'property_account_expense_categ_id': expense.id})
        product = self.product.odoo_product_id.with_company(company).sudo()
        product.product_tmpl_id.write({'categ_id': category.id, 'is_storable': True, 'standard_price': 25.0})
        self.assertTrue(product.is_storable)
        self.assertEqual(product._get_product_accounts()['stock_valuation'], valuation)
        self.assertEqual(product.valuation, 'periodic')
        self.assertFalse(product.qty_available)

        order = self.env['purchase.order'].browse(self.supplier.action_sab_create_free_purchase_order()['res_id'])
        extra = self.env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        extra.write({'usage': 'stock', 'article_id': self.supplier_product.id, 'quantity': 2, 'price_unit': 25})
        extra.action_add()
        order.button_approve()
        # Dispatch is outside this accounting test; actual SMTP is covered by the separate native test.
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        for idx in (1, 2):
            entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
            entry.delivery_note = 'SYN-BALANCE-%s' % idx
            entry.line_ids.delivery_qty = 1
            entry.action_book()
        self.assertEqual(order.order_line.qty_received, 2)
        self.assertFalse(order.sab_project_ids or order.invoice_ids)
        rows = order.picking_ids.mapped('sab_receipt_assignment_list_ids.line_ids')
        self.assertEqual(len(rows), 2)
        row = rows[:1]
        finance = new_test_user(self.env, login='syn_stock_balance_finance',
                                groups='account.group_account_manager,stock.group_stock_manager,sab_project.group_sab_purchasing',
                                company_id=company.id, company_ids=[Command.set(company.ids)])
        warehouse = new_test_user(self.env, login='syn_stock_balance_warehouse',
                                  groups='stock.group_stock_manager,sab_project.group_sab_warehouse',
                                  company_id=company.id, company_ids=[Command.set(company.ids)])
        secured = row.with_user(finance).with_context(allowed_company_ids=company.ids, to_date='2000-01-01')
        action = secured.action_sab_receipt_stock_balance()
        before = secured.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(before.account_id, valuation)
        self.assertEqual(before.company_id, company)
        self.assertEqual(before.product_count, 1)
        self.assertAlmostEqual(before.stock_value, 50.0, places=2)
        self.assertEqual(before.accounting_value, 0.0)
        self.assertAlmostEqual(before.difference, 50.0, places=2)
        with self.assertRaises(AccessError):
            row.with_user(warehouse).action_sab_receipt_stock_balance()
        with self.assertRaises(ValidationError):
            secured.env['sab.receipt.stock.balance'].create({'assignment_line_id': row.id, 'difference': 0})
        template = product.product_tmpl_id.with_user(finance).with_context(allowed_company_ids=company.ids)
        self.assertTrue(template.sab_can_open_warehouse_balance)
        self.assertFalse(template.with_user(warehouse).sab_can_open_warehouse_balance)
        warehouse_action = template.with_context(default_assignment_line_id=row.id, default_production_id=1).action_sab_warehouse_stock_balance()
        warehouse_before = template.env[warehouse_action['res_model']].browse(warehouse_action['res_id'])
        self.assertEqual(warehouse_before.warehouse_template_id, template)
        self.assertFalse(warehouse_before.assignment_line_id or warehouse_before.production_id)
        self.assertEqual(warehouse_before.account_id, valuation)
        self.assertAlmostEqual(warehouse_before.stock_value, 50.0, places=2)
        self.assertAlmostEqual(warehouse_before.difference, 50.0, places=2)
        self.assertIn(('account_id', '=', valuation.id), warehouse_before.action_open_posted_lines()['domain'])
        with self.assertRaises(AccessError):
            template.with_user(warehouse).action_sab_warehouse_stock_balance()
        with self.assertRaises(ValidationError):
            template.env['sab.receipt.stock.balance'].create({'warehouse_template_id': template.id,
                                                             'assignment_line_id': row.id})
        legacy_action = secured.with_context(default_warehouse_template_id=template.id).action_sab_receipt_stock_balance()
        self.assertFalse(secured.env[legacy_action['res_model']].browse(legacy_action['res_id']).warehouse_template_id)
        view = self.env.ref('sab_project.view_sab_warehouse_products')
        self.assertIn('action_sab_warehouse_stock_balance', template.get_view(view_id=view.id, view_type='list')['arch'])
        self.assertNotIn('action_sab_warehouse_stock_balance', template.with_user(warehouse).get_view(view_id=view.id, view_type='list')['arch'])
        # Only the native closing action creates accounting entries, inside this isolated transaction.
        closing_company = company.with_user(finance).with_context({}, allowed_company_ids=company.ids).with_company(company)
        close_action = closing_company.action_close_stock_valuation(at_date=before.as_of)
        close = closing_company.env['account.move'].browse(close_action['res_id'])
        self.assertEqual(close.state, 'draft')
        close.action_post()
        self.assertEqual(close.state, 'posted')
        self.assertAlmostEqual(sum(close.line_ids.filtered(lambda line: line.account_id == valuation).mapped('balance')), 50.0, places=2)
        after_action = secured.action_sab_receipt_stock_balance()
        after = secured.env[after_action['res_model']].browse(after_action['res_id'])
        self.assertAlmostEqual(after.stock_value, 50.0, places=2)
        self.assertAlmostEqual(after.accounting_value, 50.0, places=2)
        self.assertEqual(after.difference, 0.0)
        self.assertEqual(before.difference, 50.0)
        warehouse_action = template.action_sab_warehouse_stock_balance()
        warehouse_after = template.env[warehouse_action['res_model']].browse(warehouse_action['res_id'])
        self.assertAlmostEqual(warehouse_after.stock_value, 50.0, places=2)
        self.assertAlmostEqual(warehouse_after.accounting_value, 50.0, places=2)
        self.assertEqual(warehouse_after.difference, 0.0)
        self.assertEqual(warehouse_before.difference, 50.0)
        posted_action = after.action_open_posted_lines()
        self.assertIn(('account_id', '=', valuation.id), posted_action['domain'])
        self.assertIn(('company_id', '=', company.id), posted_action['domain'])
        posted_lines = closing_company.env['account.move.line'].search(posted_action['domain'])
        self.assertAlmostEqual(sum(posted_lines.mapped('balance')), 50.0, places=2)
        self.assertEqual(order.order_line.qty_received, 2)
        self.assertFalse(order.invoice_ids)

    def test_explicit_free_stock_extra_native_receipt_and_return(self):
        from odoo.tests import Form
        from ..models.sab_purchase_bulk_and_merge import _sab_merge_header_fields
        # The lower-id draft is the merge target. Move a real requirement-bound
        # line first, then exercise the existing stock/receipt/return path.
        action = self.supplier.action_sab_create_free_purchase_order()
        self.assertEqual(action["res_model"], "purchase.order")
        target = self.env["purchase.order"].browse(action["res_id"])
        self.assertTrue(target.sab_is_suite_order)
        self.assertEqual(target.sab_supplier_id, self.supplier)
        self.assertEqual(target.partner_id, self.supplier.partner_id)
        self.assertEqual(target.state, "draft")
        self.assertFalse(target.sab_project_ids or target.sab_procurement_bom_ids)
        self.assertFalse(target.order_line or target.picking_ids or target.invoice_ids)
        _cabinet, _total, _package, requirement, purchase_order = self._create_standard_purchase_order()
        header = {name: getattr(purchase_order[name], "id", purchase_order[name]) or False
                  for name in _sab_merge_header_fields(purchase_order)}
        target.write({**header, "date_order": purchase_order.date_order + timedelta(days=1)})
        bound = requirement.odoo_purchase_line_id
        bound.date_planned = purchase_order.date_order + timedelta(days=19)
        bound.flush_recordset()
        reviewed = (bound.name, bound.price_unit, bound.discount, bound.date_planned,
                    bound.product_qty, bound.product_uom_id)
        allocation_fields = ['purchase_line_id', 'requirement_id', 'stock_article_id',
                             'product_id', 'uom_id', 'quantity', 'initial_uom_id',
                             'initial_quantity']
        allocations = bound._sab_allocation_rows()
        self.assertEqual(len(allocations), 1)
        allocation_before = allocations.read(allocation_fields)
        merged = (target | purchase_order).action_sab_merge_selected_orders()
        self.env.flush_all()
        bound.invalidate_recordset()
        self.assertEqual(bound._sab_allocation_rows(), allocations)
        allocations.invalidate_recordset()
        self.assertEqual(allocations.read(allocation_fields), allocation_before)
        self.assertTrue(bound._sab_check_persisted_material_allocations())
        self.assertEqual(merged["domain"], [("id", "in", target.ids)])
        self.assertEqual(purchase_order.state, "cancel")
        self.assertEqual(requirement.odoo_purchase_line_id, bound)
        self.assertEqual(requirement.odoo_purchase_order_id, target)
        self.assertEqual(bound.order_id, target)
        self.assertEqual(
            (bound.name, bound.price_unit, bound.discount, bound.date_planned,
             bound.product_qty, bound.product_uom_id), reviewed)
        self.assertFalse(target.picking_ids or target.invoice_ids)
        purchase_order = target
        product = requirement.odoo_product_id
        location = purchase_order.picking_type_id.warehouse_id.lot_stock_id
        native_before = product.with_context(location=location.id).qty_available
        template = product.product_tmpl_id
        ledger_before = template.sab_stock_on_hand
        self.assertEqual(purchase_order.order_line.sab_material_usage_state, "project")
        self.assertEqual(purchase_order.sab_dashboard_usage_code, 'project')
        manual = self.env["purchase.order.line"].create({
            "order_id": purchase_order.id, "product_id": product.id,
            "product_uom_id": product.uom_id.id, "product_qty": 2.0,
            "price_unit": 25.0, "name": "SYN ungeklärte Zusatzposition",
            "date_planned": fields.Datetime.now(),
        })
        self.assertEqual(manual.sab_material_usage_state, "unclassified")
        self.assertEqual(purchase_order.sab_dashboard_usage_code, 'review')
        with self.assertRaisesRegex(ValidationError, "Materialverwendung ungeklärt"), self.env.cr.savepoint():
            purchase_order.button_approve()
        self.assertEqual(purchase_order.state, "draft")
        self.assertFalse(purchase_order.picking_ids)
        manual.unlink()
        section = self.env["purchase.order.line"].create({
            "order_id": purchase_order.id, "display_type": "line_section",
            "name": "SYN Zusatzmaterial",
        })
        self.assertFalse(section.sab_material_usage_state)
        self.assertEqual(purchase_order.sab_dashboard_usage_code, 'project')
        self.assertEqual(purchase_order.sab_dashboard_material_count, 1)
        section.unlink()
        action = purchase_order.action_sab_add_free_stock()
        extra = self.env["sab.native.stock.extra"].browse(action["res_id"])
        self.assertEqual(extra.price_unit, 0.0)
        self.assertFalse(extra.article_id)
        self.assertEqual(len(purchase_order.order_line), 1)
        with self.assertRaises(ValidationError):
            extra.action_add()
        self.assertEqual(len(purchase_order.order_line), 1)
        extra.write({"article_id": self.supplier_product.id, "quantity": 2})
        self.assertEqual(extra.price_unit, self.supplier_product.net_purchase_price)
        extra.write({"price_unit": 25})
        extra.action_add()
        extra.action_add()
        free = extra.result_line_id
        self.assertEqual(free.product_qty, 2)
        planned = free.date_planned
        additional = self.env["sab.native.stock.extra"].browse(
            purchase_order.action_sab_add_free_stock()["res_id"])
        additional.write({"article_id": self.supplier_product.id, "quantity": 1, "price_unit": 25})
        additional.action_add()
        additional.action_add()
        self.assertEqual(additional.result_line_id, free)
        self.assertEqual(free.date_planned, planned)
        self.assertEqual(free.product_qty, 3)

        # A normal addition into a separate stock-only RFQ must consolidate
        # an exact existing group without touching the actual project RFQ.
        ordinary = self.env["purchase.order"].create({
            **{name: getattr(purchase_order[name], "id", purchase_order[name]) or False
               for name in _sab_merge_header_fields(purchase_order)},
            "sab_is_suite_order": True,
        })
        dialogs = []
        for quantity, price in ((2, 25), (4, 26), (3, 25)):
            dialog = self.env["sab.native.stock.extra"].browse(
                ordinary.action_sab_add_free_stock()["res_id"])
            dialog.write({"article_id": self.supplier_product.id,
                          "quantity": quantity, "price_unit": price})
            if len(dialogs) == 2:
                first, second = [row.result_line_id for row in dialogs]
                second.write({"price_unit": 25, "date_planned": first.date_planned})
                second.flush_recordset()
                self.assertEqual(second.date_planned, first.date_planned)
                self.assertEqual(second.price_unit, first.price_unit)
                ordinary_planned = first.date_planned
            dialog.action_add()
            dialogs.append(dialog)
        ordinary.invalidate_recordset(["order_line"])
        self.assertEqual(ordinary.order_line, first)
        self.assertFalse(second.exists())
        self.assertEqual(first.product_qty, 9)
        self.assertEqual(first.price_unit, 25)
        self.assertEqual(first.date_planned, ordinary_planned)
        self.assertAlmostEqual(first.price_subtotal, 225, places=2)
        self.assertFalse(first.sab_purchase_requirement_id)
        self.assertFalse(ordinary.picking_ids or ordinary.invoice_ids)
        for dialog in dialogs:
            dialog.action_add()
        self.assertEqual(ordinary.order_line, first)
        self.assertEqual(first.product_qty, 9)
        self.assertEqual(free.product_qty, 3)
        ordinary.button_cancel()

        # A separately reviewed draft row may become exactly compatible.
        # Explicit supplier consolidation must merge the entire compatible
        # group; ordinary addition may only use an unambiguous existing time.
        duplicate = self.env["sab.native.stock.extra"].browse(
            purchase_order.action_sab_add_free_stock()["res_id"])
        duplicate.write({"article_id": self.supplier_product.id, "quantity": 1, "price_unit": 26})
        duplicate.action_add()
        duplicate_line = duplicate.result_line_id
        self.assertNotEqual(duplicate_line, free)
        duplicate_line.write({"price_unit": 25, "date_planned": planned})
        duplicate_line.flush_recordset()
        self.assertEqual(duplicate_line.price_unit, free.price_unit)
        self.assertEqual(duplicate_line.date_planned, planned)
        self.assertEqual(len(purchase_order.order_line), 3)

        # A second unsubmitted RFQ with an explicitly classified free-stock
        # line must not make the supplier merge fail at the identity guard.
        from ..models.sab_purchase_bulk_and_merge import _sab_merge_header_fields
        header = {name: getattr(purchase_order[name], "id", purchase_order[name]) or False
                  for name in _sab_merge_header_fields(purchase_order)}
        source = self.env["purchase.order"].create({
            **header, "sab_is_suite_order": True,
            "date_order": purchase_order.date_order + timedelta(days=1),
        })
        source_wizard = self.env["sab.native.stock.extra"].browse(
            source.action_sab_add_free_stock()["res_id"])
        source_wizard.write({"article_id": self.supplier_product.id,
                             "quantity": 1, "price_unit": 25})
        source_wizard.action_add()
        source_line = source_wizard.result_line_id
        source_line.date_planned = planned
        source_line.flush_recordset()
        self.assertEqual(source_line.date_planned, planned)
        self.assertEqual(source_line.price_unit, 25)
        self.assertNotEqual(source.date_order, purchase_order.date_order)
        with self.assertRaisesRegex(ValidationError, "Artikelidentität"), self.env.cr.savepoint():
            source_line.write({"order_id": purchase_order.id})
        self.assertEqual(source_line.order_id, source)
        source_revision = source.sab_purchase_membership_revision
        target_revision = purchase_order.sab_purchase_membership_revision
        merged = (purchase_order | source).action_sab_merge_selected_orders()
        self.assertEqual(merged["domain"], [("id", "in", purchase_order.ids)])
        self.assertEqual(source.state, "cancel")
        self.assertFalse(source.order_line)
        self.assertGreater(source.sab_purchase_membership_revision, source_revision)
        self.assertGreater(purchase_order.sab_purchase_membership_revision, target_revision)
        self.assertFalse(duplicate_line.exists())
        self.assertFalse(source_line.exists())
        self.assertEqual(len(purchase_order.order_line), 2)
        duplicate.action_add()
        source_wizard.action_add()
        self.assertEqual(free.product_qty, 5)
        self.assertEqual(len(purchase_order.order_line), 2)
        self.assertEqual(free.date_planned, planned)
        self.assertEqual(free.price_unit, 25)
        self.assertEqual(requirement.odoo_purchase_line_id.order_id, purchase_order)
        self.assertFalse(purchase_order.picking_ids or purchase_order.invoice_ids)
        different = self.env["sab.native.stock.extra"].browse(
            purchase_order.action_sab_add_free_stock()["res_id"])
        different.write({"article_id": self.supplier_product.id, "quantity": 1, "price_unit": 26})
        different.action_add()
        self.assertNotEqual(different.result_line_id, free)
        self.assertEqual(len(purchase_order.order_line), 3)
        different.result_line_id.unlink()
        self.assertEqual(len(purchase_order.order_line), 2)
        self.assertFalse(free.sab_purchase_requirement_id)
        self.assertEqual(free.sab_free_stock_article_id, self.supplier_product)
        self.assertEqual(free.sab_material_usage_state, "stock")
        self.assertEqual(free.product_qty, 5)
        free.write({"discount": 20})
        purchase_order.button_approve()
        purchase_order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(purchase_order.state, "purchase")
        # A legacy confirmed order must not turn a foreign price into company EK.
        # SQL is restricted to this synthetic fixture; restore before receipt.
        company_currency = purchase_order.company_id.currency_id
        foreign_currency = self.env.ref("base.USD")
        if foreign_currency == company_currency:
            foreign_currency = self.env.ref("base.EUR")
        foreign_currency.active = True
        purchase_order.flush_recordset(["currency_id"])
        self.env.cr.execute("UPDATE purchase_order SET currency_id = %s WHERE id = %s",
                            [foreign_currency.id, purchase_order.id])
        purchase_order.invalidate_recordset(["currency_id"], flush=False)
        try:
            self.assertEqual(purchase_order.currency_id, foreign_currency)
            with self.assertRaisesRegex(ValidationError, "Firmenwährung"):
                entry = self.env["sab.receipt.entry"].browse(
                    purchase_order.action_sab_receipt_entry()["res_id"])
                entry.delivery_note = "SYN-FOREIGN"
                for row in entry.line_ids:
                    row.delivery_qty = 1 if row.purchase_line_id == free else 0
                entry.action_book()
            product.invalidate_recordset()
            template.invalidate_recordset()
            self.assertEqual(product.with_context(location=location.id).qty_available, native_before)
            self.assertEqual(template.sab_stock_on_hand, ledger_before)
            self.assertEqual(free.qty_received, 0)
            self.assertEqual(bound.qty_received, 0)
            self.assertFalse(purchase_order.invoice_ids)
        finally:
            self.env.cr.execute("UPDATE purchase_order SET currency_id = %s WHERE id = %s",
                                [company_currency.id, purchase_order.id])
            purchase_order.invalidate_recordset(["currency_id"], flush=False)
        for project_qty, free_qty, note in ((2, 3, "SYN-FREE-1"), (4, 2, "SYN-FREE-2")):
            entry = self.env["sab.receipt.entry"].browse(purchase_order.action_sab_receipt_entry()["res_id"])
            entry.delivery_note = note
            for row in entry.line_ids:
                row.delivery_qty = free_qty if row.purchase_line_id == free else project_qty
            entry.action_book()
            self.assertFalse(purchase_order.invoice_ids)
        requirement.invalidate_recordset()
        product.invalidate_recordset()
        template.invalidate_recordset()
        self.assertEqual(requirement.project_reserved_quantity, 6)
        self.assertEqual(free.qty_received, 5)
        free_receipts = self.env["sab.stock.movement"].sudo().search([
            ("odoo_stock_move_id", "in", free.move_ids.ids),
            ("odoo_bridge_event", "=", "receipt"),
        ])
        self.assertEqual(sum(free_receipts.mapped("quantity")), 5)
        self.assertEqual(set(free_receipts.mapped("unit_cost")), {20.0})
        self.assertFalse(free_receipts.mapped("project_id"))
        self.assertEqual(product.with_context(location=location.id).qty_available, native_before + 11)
        self.assertEqual(template.sab_stock_on_hand, ledger_before + 11)
        assignments = purchase_order.picking_ids.mapped("sab_receipt_assignment_list_ids.line_ids")
        free_assignments = assignments.filtered(lambda row: row.stock_move_id.purchase_line_id == free)
        self.assertEqual(sum(free_assignments.mapped("quantity_free_stock")), 5)
        self.assertFalse(free_assignments.mapped("project_id"))
        origin = free.move_ids.filtered(lambda row: row.state == "done" and row.quantity == 3)
        self.assertEqual(len(origin), 1)
        receipt = origin.picking_id
        returned = Form(self.env["stock.return.picking"].with_context(
            active_ids=receipt.ids, active_id=receipt.id, active_model="stock.picking")).save()
        for row in returned.product_return_moves:
            row.write({"quantity": 1 if row.move_id == origin else 0, "to_refund": True})
        picking = self.env["stock.picking"].browse(returned.action_create_returns()["res_id"])
        picking.move_line_ids.write({"quantity": 1})
        picking.move_ids.picked = True
        # Synthetic lost link: native same-product matching must not select
        # the project line instead of the original explicit free-stock line.
        return_move = picking.move_ids
        return_move.write({"purchase_line_id": False})
        self.assertFalse(return_move.purchase_line_id)
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(return_move.purchase_line_id, free)
        self.assertEqual(origin.purchase_line_id, free)
        self.assertEqual(bound.qty_received, 6)
        requirement.invalidate_recordset()
        product.invalidate_recordset()
        template.invalidate_recordset()
        self.assertEqual(requirement.project_reserved_quantity, 6)
        self.assertEqual(free.qty_received, 4)
        self.assertEqual(product.with_context(location=location.id).qty_available, native_before + 10)
        self.assertEqual(template.sab_stock_on_hand, ledger_before + 10)
        self.assertFalse(purchase_order.invoice_ids)

        # Free order from the supplier selection: no dummy customer project,
        # explicit usage, native approval and two separate receipt bookings.
        independent = self.env["purchase.order"].browse(
            self.supplier.action_sab_create_free_purchase_order()["res_id"])
        dialog = self.env["sab.native.stock.extra"].browse(
            independent.action_sab_add_material()["res_id"])
        self.assertFalse(dialog.usage)
        dialog.write({"usage": "stock", "article_id": self.supplier_product.id,
                      "quantity": 2, "price_unit": 25})
        dialog.action_add()
        self.assertFalse(independent.sab_project_ids or independent.sab_procurement_bom_ids)
        self.assertEqual(independent.order_line.sab_material_usage_state, "stock")
        independent.button_approve()
        independent._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(independent.state, "purchase")
        for idx in (1, 2):
            entry = self.env["sab.receipt.entry"].browse(
                independent.action_sab_receipt_entry()["res_id"])
            entry.delivery_note = "SYN-INDEPENDENT-%s" % idx
            self.assertEqual(len(entry.line_ids), 1)
            entry.line_ids.delivery_qty = 1
            entry.action_book()
            self.assertFalse(independent.invoice_ids)
        self.assertEqual(independent.order_line.qty_received, 2)
        product.invalidate_recordset()
        template.invalidate_recordset()
        self.assertEqual(product.with_context(location=location.id).qty_available, native_before + 12)
        self.assertEqual(template.sab_stock_on_hand, ledger_before + 12)
        self.assertFalse(independent.sab_project_ids)


    def test_free_stock_added_to_project_keeps_different_terms(self):
        _cabinet, _total, _package, requirement = self._create_released_package(quantity=2.0)
        action = requirement.action_create_standard_purchase_orders()
        order = self.env['purchase.order'].browse(action['domain'][0][2])
        bound = requirement.odoo_purchase_line_id
        original = (bound.name, bound.price_unit, bound.date_planned, bound.product_qty)
        for planned, price in ((bound.date_planned + timedelta(days=1), bound.price_unit),
                               (bound.date_planned, bound.price_unit + 1)):
            extra = self.env['sab.native.stock.extra'].browse(order.action_sab_add_free_stock()['res_id'])
            extra.write({'article_id': self.supplier_product.id, 'quantity': 5,
                         'price_unit': price, 'requested_delivery_at': planned})
            extra.action_add()
            self.assertNotEqual(extra.result_line_id, bound)
            self.assertEqual(extra.result_line_id.product_qty, 5)
            self.assertEqual(extra.result_line_id.date_planned, planned)
        self.assertEqual(len(order.order_line), 3)
        self.assertEqual(requirement.odoo_purchase_line_id, bound)
        self.assertEqual((bound.name, bound.price_unit, bound.date_planned, bound.product_qty), original)
        self.assertFalse(order.picking_ids or order.invoice_ids)

    def test_receipt_entry_combines_classified_project_and_free_stock(self):
        self._exercise_mixed_project_free_stock_receipt()

    def _exercise_mixed_project_free_stock_receipt(self, *, automatic=False):
        from odoo.tests import Form
        from .native_mixed_allocation_assertions import assert_mixed_allocation_snapshot
        _cabinet, _total, _package, requirement = self._create_released_package(quantity=2.0)
        action = requirement.action_create_standard_purchase_orders()
        order = self.env['purchase.order'].browse(action['domain'][0][2])
        self.assertEqual(len(order), 1)
        bound = requirement.odoo_purchase_line_id
        self.assertEqual(bound.product_qty, 2)
        extra = self.env['sab.native.stock.extra'].browse(order.action_sab_add_free_stock()['res_id'])
        values = {'article_id': self.supplier_product.id, 'quantity': 5,
                  'price_unit': bound.price_unit}
        if automatic:
            values['requested_delivery_at'] = bound.date_planned
        extra.write(values)
        extra.action_add()
        free = extra.result_line_id
        if automatic:
            self.assertEqual(free, bound, 'Matching explicit delivery time must group immediately')
            self.assertEqual(order.order_line, bound)
            self.assertEqual(bound.product_qty, 7)
            extra.action_add()
            self.assertEqual(extra.result_line_id, bound)
            self.assertEqual(bound.product_qty, 7)
        if free != bound:
            free.write({'date_planned': bound.date_planned})
            self.env.flush_all()
            self.assertEqual(free.name, bound.name)
            self.assertEqual(free.date_planned, bound.date_planned)
            self.assertEqual(free.product_uom_id, bound.product_uom_id)
            self.assertEqual(free.price_unit, bound.price_unit)
            self.assertEqual(free.discount, bound.discount)
        # Preserve a separate regression for the explicit draft merge path.
        if not automatic:
            order.action_sab_merge_selected_orders()
        self.env.flush_all()
        order.invalidate_recordset(['order_line'])
        requirement.invalidate_recordset(['odoo_purchase_line_id'])
        lines = order.order_line.filtered(lambda line: not line.display_type)
        bound = requirement.odoo_purchase_line_id
        free_rows = lines._sab_allocation_rows().filtered(lambda row: row.stock_article_id)
        self.assertEqual(len(free_rows), 1)
        free = free_rows.purchase_line_id
        merged = bound == free
        self.assertEqual(len(lines), 1 if merged else 2)
        if merged:
            self.assertEqual(bound.product_qty, 7)
            self.assertEqual(bound.sab_material_usage_state, 'mixed')
            summary = bound.sab_grouped_allocation_summary
            self.assertIn('%s / %s: 2' % (requirement.project_id.display_name,
                                         requirement.source_cabinet_bom_id.name), summary)
            self.assertIn('Freier Lagerbedarf: 5', summary)
            self.assertEqual(bound.action_sab_view_line_material_requirements()['domain'],
                             [('id', 'in', requirement.ids)])
        else:
            self.assertEqual((bound.product_qty, free.product_qty), (2, 5))
            self.assertEqual(bound.sab_material_usage_state, 'project')
            self.assertEqual(free.sab_material_usage_state, 'stock')
            self.assertLess(bound.id, free.id)
        native_count = len(lines)
        self.assertEqual(order.sab_dashboard_usage_code, 'mixed')
        self.assertEqual(order.sab_dashboard_material_count, native_count)
        self.assertEqual(order.sab_dashboard_full_lines, 0)
        product = requirement.odoo_product_id
        template = product.product_tmpl_id
        location = order.picking_type_id.warehouse_id.lot_stock_id
        native_before = product.with_context(location=location.id).qty_available
        ledger_before = template.sab_stock_on_hand
        snapshot = assert_mixed_allocation_snapshot(self, lines, requirement, self.supplier_product)

        def check_allocations():
            self.assertEqual(order.order_line.filtered(lambda line: not line.display_type), lines)
            assert_mixed_allocation_snapshot(self, lines, requirement, self.supplier_product, snapshot=snapshot)

        def check_received(project_qty, free_qty):
            lines.invalidate_recordset(['qty_received'])
            self.assertEqual(sum(lines.mapped('qty_received')), project_qty + free_qty)
            if not merged:
                self.assertEqual((bound.qty_received, free.qty_received), (project_qty, free_qty))
            moves = lines.move_ids.filtered(lambda move: move.state == 'done')
            project_net = sum(-move.quantity if move.location_dest_id.usage == 'supplier' else move.quantity
                              for move in moves if move.sab_purchase_requirement_id == requirement)
            free_net = sum(-move.quantity if move.location_dest_id.usage == 'supplier' else move.quantity
                           for move in moves if not move.sab_purchase_requirement_id)
            self.assertEqual((project_net, free_net), (project_qty, free_qty))
            check_allocations()

        order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        check_allocations()
        entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(set(entry.line_ids.member_line_ids), set(lines.ids))
        self.assertEqual((entry.line_ids.ordered_qty, entry.line_ids.received_qty,
                          entry.line_ids.open_qty), (7, 0, 7))
        self.assertIn('Lager', entry.line_ids.allocation_label)
        self.assertIn(requirement.source_cabinet_bom_id.name, entry.line_ids.allocation_label)
        entry.delivery_note = 'SYN-MIXED-1'
        entry.line_ids.delivery_qty = 3
        preview = entry.line_ids.allocation_preview
        self.assertIn(f'[{bound.id}]: 2 jetzt / 0 danach offen', preview)
        self.assertIn(f'Lager [{free.id}]: 1 jetzt / 4 danach offen', preview)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            entry.line_ids.write({'allocation_parts': []})
        entry.line_ids.delivery_qty = 8
        self.assertEqual(entry.booking_kind, 'invalid')
        self.assertIn('Zuordnung prüfen', entry.line_ids.allocation_preview)
        entry.line_ids.delivery_qty = 3
        if not merged:
            individual = self.env['sab.receipt.entry'].browse(entry.action_show_individual()['res_id'])
            self.assertEqual({row.purchase_line_id.id: row.delivery_qty for row in individual.line_ids},
                             {bound.id: 2, free.id: 1})
            entry = self.env['sab.receipt.entry'].browse(individual.action_show_grouped()['res_id'])
        self.assertEqual(entry.line_ids.delivery_qty, 3)
        self.assertEqual(entry.delivery_note, 'SYN-MIXED-1')
        # A deferred group remains one undo operation after switching views.
        entry.line_ids.action_skip_delivery()
        self.assertTrue(entry.can_undo_skip)
        previous_entry = entry
        entry = self.env['sab.receipt.entry'].browse(entry.action_show_individual()['res_id'])
        self.assertTrue(previous_entry.superseded)
        self.assertTrue(entry.can_undo_skip)
        self.assertEqual(sum(entry.line_ids.mapped('delivery_qty')), 0)
        entry.action_undo_last_skip()
        self.assertEqual(sum(entry.line_ids.mapped('delivery_qty')), 3)
        self.assertFalse(any(entry.line_ids.mapped('is_skipped')))
        self.assertFalse(entry.can_undo_skip)
        if not merged:
            # Two independent deferrals combined into one visible row must
            # undo only the last native position, reopening the split view.
            project_row = entry.line_ids.filtered(lambda row: row.purchase_line_id == bound)
            free_row = entry.line_ids.filtered(lambda row: row.purchase_line_id == free)
            project_row.action_skip_delivery()
            free_row.action_skip_delivery()
            entry = self.env['sab.receipt.entry'].browse(entry.action_show_grouped()['res_id'])
            self.assertTrue(entry.can_undo_skip)
            entry = self.env['sab.receipt.entry'].browse(entry.action_undo_last_skip()['res_id'])
            self.assertFalse(entry.group_compatible)
            self.assertEqual({row.purchase_line_id.id: row.delivery_qty for row in entry.line_ids},
                             {bound.id: 0, free.id: 1})
            self.assertTrue(entry.can_undo_skip)
            entry.action_undo_last_skip()
            self.assertEqual({row.purchase_line_id.id: row.delivery_qty for row in entry.line_ids},
                             {bound.id: 2, free.id: 1})
            self.assertFalse(entry.can_undo_skip)
        entry = self.env['sab.receipt.entry'].browse(entry.action_show_grouped()['res_id'])
        self.assertEqual(entry.delivery_note, 'SYN-MIXED-1')
        self.assertEqual(entry.line_ids.delivery_qty, 3)
        self.assertEqual(sum(lines.mapped('qty_received')), 0)
        entry.action_book()
        check_received(2, 1)
        self.assertEqual(order.sab_dashboard_full_lines, 0 if merged else 1)
        self.assertEqual(order.sab_dashboard_open_lines, 1)
        self.assertEqual(requirement.project_reserved_quantity, 2)
        self.assertFalse(order.invoice_ids)
        entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(entry.line_ids.purchase_line_id, free)
        self.assertEqual(entry.line_ids.open_member_count, 1)
        self.assertEqual((entry.line_ids.ordered_qty, entry.line_ids.received_qty,
                          entry.line_ids.open_qty, entry.line_ids.delivery_qty), (7, 3, 4, 4))
        self.assertIn(f'Lager [{free.id}]: 4 jetzt / 0 danach offen', entry.line_ids.allocation_preview)
        entry.delivery_note = 'SYN-MIXED-2'
        entry.action_book()
        check_received(2, 5)
        self.assertEqual(order.sab_dashboard_full_lines, native_count)
        self.assertEqual(order.sab_dashboard_open_lines, 0)
        requirement.invalidate_recordset()
        product.invalidate_recordset()
        template.invalidate_recordset()
        self.assertEqual(requirement.project_reserved_quantity, 2)
        self.assertEqual(product.with_context(location=location.id).qty_available, native_before + 7)
        self.assertEqual(template.sab_stock_on_hand, ledger_before + 7)
        assignments = order.picking_ids.mapped('sab_receipt_assignment_list_ids.line_ids')
        free_assignments = assignments.filtered(lambda row: not row.stock_move_id.sab_purchase_requirement_id)
        project_assignments = assignments.filtered(lambda row: row.stock_move_id.sab_purchase_requirement_id == requirement)
        self.assertEqual(sum(free_assignments.mapped('quantity_free_stock')), 5)
        self.assertFalse(free_assignments.mapped('project_id'))
        self.assertEqual(sum(project_assignments.mapped('quantity_project')), 2)
        self.assertEqual(project_assignments.mapped('project_id'), requirement.project_id)
        origin = free.move_ids.filtered(lambda move: move.state == 'done' and move.quantity == 1
                                        and not move.sab_purchase_requirement_id)
        self.assertEqual(len(origin), 1)
        receipt = origin.picking_id
        returned = Form(self.env['stock.return.picking'].with_context(
            active_ids=receipt.ids, active_id=receipt.id, active_model='stock.picking')).save()
        for row in returned.product_return_moves:
            row.write({'quantity': 1 if row.move_id == origin else 0, 'to_refund': True})
        picking = self.env['stock.picking'].browse(returned.action_create_returns()['res_id'])
        picking.move_line_ids.write({'quantity': 1})
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.move_ids.purchase_line_id, free)
        self.assertFalse(picking.move_ids.mapped('sab_purchase_requirement_id'))
        check_received(2, 4)
        self.assertEqual(order.sab_dashboard_full_lines, 0 if merged else 1)
        self.assertEqual(order.sab_dashboard_open_lines, 1)
        self.assertEqual(order.sab_dashboard_usage_code, 'mixed')
        requirement.invalidate_recordset()
        product.invalidate_recordset()
        template.invalidate_recordset()
        self.assertEqual(requirement.project_reserved_quantity, 2)
        self.assertEqual(product.with_context(location=location.id).qty_available, native_before + 6)
        self.assertEqual(template.sab_stock_on_hand, ledger_before + 6)
        self.assertFalse(order.invoice_ids)
        return native_count

    def test_receipt_entry_preserves_project_requirement_on_partial_and_rest(self):
        _cabinet, _total, _package, requirement, purchase_order = self._confirm_standard_purchase_order()
        # Review the commercial snapshot with a real, unbooked synthetic order.
        # An authorized price edit must not be silently accepted by an old dialog.
        stale = self.env['sab.receipt.entry'].browse(purchase_order.action_sab_receipt_entry()['res_id'])
        stale.delivery_note = 'SYN-STALE-TERMS'
        line = purchase_order.order_line
        price = line.price_unit
        line.write({'price_unit': price + 1.0})
        self.env.flush_all()
        fresh = self.env['sab.receipt.entry'].browse(purchase_order.action_sab_receipt_entry()['res_id'])
        old_snapshot = stale.snapshot
        self.assertNotEqual(old_snapshot, fresh.snapshot)
        # Readonly form attributes alone do not protect the RPC/ORM boundary.
        for vals in ({'snapshot': fresh.snapshot}, {'order_id': fresh.order_id.id},
                     {'picking_id': fresh.picking_id.id}, {'group_compatible': False},
                     {'line_ids': [Command.clear()]}):
            with self.subTest(vals=list(vals)), self.assertRaisesRegex(ValidationError, 'serverseitig'):
                with self.env.cr.savepoint():
                    stale.write(vals)
        with self.assertRaisesRegex(ValidationError, 'serverseitig'):
            self.env['sab.receipt.entry'].with_context(sab_receipt_entry_review_creation=True).create({
                'order_id': fresh.order_id.id, 'picking_id': fresh.picking_id.id,
                'snapshot': fresh.snapshot, 'delivery_date': fresh.delivery_date,
            })
        with self.assertRaisesRegex(ValidationError, 'serverseitig'):
            self.env['sab.receipt.entry.line'].create({
                'wizard_id': fresh.id, 'purchase_line_id': line.id,
            })
        with self.assertRaisesRegex(ValidationError, 'serverseitig'):
            stale.line_ids.write({'wizard_id': fresh.id})
        with self.assertRaisesRegex(ValidationError, 'serverseitig'):
            stale.write({'line_ids': [Command.update(stale.line_ids.id, {'open_qty': 0})]})
        self.assertEqual(stale.snapshot, old_snapshot)
        # The real native inline-update command and reversible skip remain usable.
        fresh.write({'delivery_note': 'SYN-REVIEWED',
                     'line_ids': [Command.update(fresh.line_ids.id, {'delivery_qty': 2})]})
        self.assertEqual(fresh.line_ids.delivery_qty, 2)
        fresh.line_ids.action_skip_delivery()
        self.assertEqual(fresh.line_ids.delivery_qty, 0)
        fresh.line_ids.action_restore_delivery()
        self.assertEqual(fresh.line_ids.delivery_qty, 2)
        for action in (stale.action_show_individual, stale.action_restore_all, stale.action_book):
            with self.assertRaisesRegex(ValidationError, 'zwischenzeitlich geändert'):
                with self.env.cr.savepoint():
                    action()
        self.assertEqual(line.qty_received, 0)
        self.assertFalse(purchase_order.invoice_ids)
        self.assertFalse(stale.superseded)
        line.write({'price_unit': price})
        for quantity, note in ((2, 'SYN-WE-PROJECT-1'), (4, 'SYN-WE-PROJECT-2')):
            wizard = self.env['sab.receipt.entry'].browse(purchase_order.action_sab_receipt_entry()['res_id'])
            wizard.delivery_note = note
            wizard.line_ids.delivery_qty = quantity
            wizard.action_book()
            self.assertFalse(purchase_order.invoice_ids)
            self.assertEqual(requirement.odoo_purchase_line_id, purchase_order.order_line)
            if quantity == 2:
                # A real native partial receipt must reconcile its movements.
                # Fault injection into the read-only resolver: no posted move
                # is changed, deleted or rewritten to simulate missing history.
                from unittest.mock import patch
                line = purchase_order.order_line
                self.assertEqual(line.product_uom_id, line.product_id.uom_id)
                self.assertEqual(line.qty_received, 2)
                with patch.object(type(line), '_get_po_line_moves',
                                  return_value=self.env['stock.move']):
                    with self.assertRaisesRegex(ValidationError, 'Bestell- und Lagerhistorie'):
                        purchase_order.action_sab_receipt_entry()
                self.assertTrue(line.sab_material_allocation_tracked)
                done = line.move_ids.filtered(lambda move: move.state == 'done')
                self.assertEqual(len(done), 1)
                self.assertEqual(done.sab_purchase_requirement_id, requirement)
                # Fault injection into the quantity reader only. The actual
                # completed synthetic move and its allocation stay unchanged.
                class WrongAllocation:
                    sab_source_cabinet_bom_id = False

                    def __getattr__(self, name):
                        return getattr(done, name)

                with patch.object(type(line), '_get_po_line_moves',
                                  return_value=[WrongAllocation()]):
                    with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'):
                        purchase_order.action_sab_receipt_entry()
                self.assertEqual(done.sab_source_cabinet_bom_id, requirement.source_cabinet_bom_id)

                # A positive receipt may be a return of a return. Even when
                # its current allocation is correct, a foreign ancestor or
                # cyclic source must not enter the commercial receipt total.
                # Only reader proxies: never alter completed stock records.
                class WrongReturnOrigin:
                    id = -1
                    sab_source_cabinet_bom_id = False

                    def _is_purchase_return(self):
                        return True

                    def __getattr__(self, name):
                        return getattr(done, name)

                class ReturnedReceipt:
                    to_refund = True
                    origin_returned_move_id = WrongReturnOrigin()

                    def __getattr__(self, name):
                        return getattr(done, name)

                class CyclicReceipt:
                    origin_returned_move_id = done

                    def __getattr__(self, name):
                        return getattr(done, name)

                for bad_receipt in (ReturnedReceipt(), CyclicReceipt()):
                    with self.subTest(bad_receipt=type(bad_receipt).__name__):
                        with patch.object(type(line), '_get_po_line_moves', return_value=[bad_receipt]):
                            with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'):
                                purchase_order.action_sab_receipt_entry()
                self.assertEqual(done.sab_source_cabinet_bom_id, requirement.source_cabinet_bom_id)
        self.assertEqual(purchase_order.order_line.qty_received, 6)
        self.assertEqual(requirement.odoo_quantity_received, 6)
        self.assertEqual(requirement.shortage_quantity, 0)
        self.assertEqual(requirement.state, 'received')

    def test_receipt_entry_rejected_delivery_is_not_a_booking(self):
        from odoo.exceptions import AccessError

        _cabinet, _total, _package, requirement, order = self._confirm_standard_purchase_order()
        line = order.order_line
        picking = order.picking_ids
        entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        snapshot = entry.snapshot
        reservations = requirement.project_reserved_quantity
        entry.write({'delivery_note': 'SYN-REJECTED',
                     'delivery_file': b'YWJj', 'delivery_filename': 'rejected.pdf',
                     'discrepancy_note': 'Falsche Ware, vollständig abgelehnt'})
        with self.assertRaisesRegex(ValidationError, 'exakt 0'):
            entry.action_record_rejected_delivery()
        entry.action_clear_delivery_quantities()
        entry.discrepancy_note = ' '
        with self.assertRaisesRegex(ValidationError, 'Begründung'):
            entry.action_record_rejected_delivery()
        entry.discrepancy_note = 'Falsche Ware, vollständig abgelehnt'
        with self.assertRaises(AccessError):
            entry.with_user(self.env.ref('base.public_user')).action_record_rejected_delivery()
        with self.assertRaisesRegex(ValidationError, 'positive Liefermenge'):
            entry.action_book()
        entry.action_record_rejected_delivery()
        self.assertTrue(entry.superseded)
        self.assertEqual(order._sab_receipt_entry_data()[2], snapshot)
        self.assertEqual(requirement.project_reserved_quantity, reservations)
        self.assertEqual(line.qty_received, 0)
        self.assertFalse(order.invoice_ids)
        self.assertFalse(picking.sab_supplier_delivery_note_number)
        self.assertFalse(picking.sab_supplier_delivery_note_file)
        self.assertFalse(picking.sab_supplier_receipt_discrepancy)
        messages = self.env['mail.message'].sudo().search([
            ('model', '=', 'stock.picking'), ('res_id', '=', picking.id),
            ('subject', '=', 'Lieferung vollständig abgelehnt'),
        ])
        self.assertEqual(len(messages), 1)
        self.assertTrue(messages.is_internal)
        self.assertEqual(messages.author_id, self.env.user.partner_id)
        self.assertIn('SYN-REJECTED', messages.body)
        self.assertIn('Falsche Ware', messages.body)
        self.assertEqual(messages.attachment_ids.name, 'rejected.pdf')
        self.assertEqual(messages.attachment_ids.res_model, 'stock.picking')
        self.assertEqual(messages.attachment_ids.res_id, picking.id)
        self.assertFalse(messages.attachment_ids.public)
        self.assertFalse(messages.notification_ids)
        self.assertFalse(self.env['mail.mail'].sudo().search_count([
            ('mail_message_id', '=', messages.id),
        ]))
        with self.assertRaisesRegex(ValidationError, 'bereits ersetzt'):
            entry.action_record_rejected_delivery()
        next_entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(next_entry.line_ids.open_qty, 6)
        next_entry.delivery_note = 'SYN-ACCEPTED'
        next_entry.action_book_full()
        self.assertEqual(line.qty_received, 6)
        self.assertEqual(picking.sab_supplier_delivery_note_number, 'SYN-ACCEPTED')
        self.assertFalse(picking.sab_supplier_delivery_note_file)
        self.assertFalse(picking.sab_supplier_receipt_discrepancy)
        self.assertFalse(order.invoice_ids)

    def test_receipt_entry_two_native_moves_one_requirement(self):
        _cabinet, _total, _package, requirement, order = self._confirm_standard_purchase_order()
        line = order.order_line
        picking = order.picking_ids
        move = picking.move_ids
        self.assertEqual(move.product_uom_qty, 6)
        # Split only the unbooked synthetic demand. Do not edit done moves.
        move.write({'product_uom_qty': 2, 'quantity': 0, 'picked': False})
        split = self.env['stock.move'].create(
            line._prepare_stock_move_vals(picking, move.price_unit, 4, move.product_uom)
        )
        split._action_confirm(merge=False)
        split.write({'quantity': 0, 'picked': False})
        self.assertEqual(len(line.move_ids), 2)
        self.assertEqual(line.move_ids.mapped('sab_purchase_requirement_id'), requirement)

        entry = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(entry.line_ids), 1)
        self.assertEqual(entry.line_ids.open_qty, 6)
        entry.delivery_note = 'SYN-WE-MULTI-1'
        entry.line_ids.write({'delivery_qty': 7, 'confirm_overdelivery': True})
        with self.assertRaisesRegex(ValidationError, 'Überlieferung bei mehreren'):
            entry.action_book()
        self.assertEqual(line.qty_received, 0)
        self.assertFalse(order.invoice_ids)
        entry.line_ids.delivery_qty = 3
        entry.action_book_partial()
        self.assertEqual(line.qty_received, 3)
        self.assertEqual(picking.state, 'done')
        self.assertFalse(order.invoice_ids)
        assigned = picking.sab_receipt_assignment_list_ids.line_ids
        self.assertEqual(sum(assigned.mapped('quantity_received')), 3)
        self.assertEqual(sum(assigned.mapped('quantity_project')), 3)
        self.assertEqual(assigned.mapped('purchase_requirement_id'), requirement)
        rest = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        self.assertEqual(len(rest), 1)
        self.assertEqual(sum(rest.move_ids.mapped('product_uom_qty')), 3)
        self.assertEqual(rest.move_ids.mapped('sab_purchase_requirement_id'), requirement)
        second = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual((second.line_ids.received_qty, second.line_ids.open_qty), (3, 3))
        second.delivery_note = 'SYN-WE-MULTI-2'
        second.action_book_full()
        self.assertEqual(line.qty_received, 6)
        self.assertEqual(requirement.odoo_quantity_received, 6)
        self.assertEqual(requirement.shortage_quantity, 0)
        self.assertEqual(requirement.state, 'received')
        self.assertEqual(line.product_qty, 6)
        self.assertFalse(order.invoice_ids)
        assigned = order.picking_ids.sab_receipt_assignment_list_ids.line_ids
        self.assertEqual(sum(assigned.mapped('quantity_received')), 6)
        self.assertEqual(sum(assigned.mapped('quantity_project')), 6)
        self.assertEqual(assigned.mapped('purchase_requirement_id'), requirement)

    def test_direct_receipt_rejects_lost_single_move_assignment(self):
        _cabinet, _total, _package, requirement, order = self._confirm_standard_purchase_order()
        line = order.order_line
        picking = order.picking_ids
        move = picking.move_ids
        self.assertEqual(len(move), 1)
        self.assertEqual(move.sab_purchase_requirement_id, requirement)
        self.assertTrue(move.sab_source_cabinet_bom_id)
        wizard = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        wizard.delivery_note = 'SYN-WE-ALLOCATION-GUARD'
        ledger = self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', move.id)])
        before = line.product_id.with_context(location=picking.location_dest_id.id).qty_available

        # Simulate lost forward metadata with a surviving inverse demand.
        # All three real entry points must reject it, not treat it as free stock.
        for entry_point in ('open', 'wizard', 'native'):
            with self.subTest(entry_point=entry_point):
                with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'), self.env.cr.savepoint():
                    self.env.flush_all()
                    self.env.cr.execute(
                        'UPDATE purchase_order_line SET sab_purchase_requirement_id = NULL WHERE id = %s',
                        [line.id])
                    self.env.cr.execute(
                        'UPDATE stock_move SET sab_purchase_requirement_id = NULL, sab_project_id = NULL, '
                        'sab_procurement_bom_id = NULL, sab_source_cabinet_bom_id = NULL WHERE id = %s',
                        [move.id])
                    self.env.invalidate_all(flush=False)
                    self.assertEqual(requirement.odoo_purchase_line_id, line)
                    if entry_point == 'open':
                        order.action_sab_receipt_entry()
                    elif entry_point == 'wizard':
                        wizard.action_book_full()
                    else:
                        picking.write({'sab_supplier_delivery_note_number': 'SYN-WE-ALLOCATION-GUARD',
                                       'sab_supplier_delivery_note_date': fields.Date.today()})
                        move.quantity = 6
                        picking.button_validate()
                self.env.invalidate_all(flush=False)
                self.assertEqual(line.sab_purchase_requirement_id, requirement)
                self.assertEqual(move.sab_purchase_requirement_id, requirement)
                self.assertNotEqual(picking.state, 'done')
                self.assertEqual(line.qty_received, 0)
                self.assertEqual(self.env['sab.stock.movement'].search([
                    ('odoo_stock_move_id', '=', move.id)]), ledger)
                self.assertEqual(line.product_id.with_context(location=picking.location_dest_id.id).qty_available, before)
                self.assertFalse(order.invoice_ids)

        # Fault injection into the unbooked synthetic move only.
        move.write({'sab_purchase_requirement_id': False})
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'), self.env.cr.savepoint():
            order.action_sab_receipt_entry()
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'), self.env.cr.savepoint():
            wizard.action_book_full()
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'), self.env.cr.savepoint():
            picking.write({'sab_supplier_delivery_note_number': 'SYN-WE-ALLOCATION-GUARD',
                           'sab_supplier_delivery_note_date': fields.Date.today()})
            move.quantity = 6
            picking.button_validate()
        self.assertNotEqual(picking.state, 'done')
        self.assertEqual(line.qty_received, 0)
        self.assertEqual(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', '=', move.id)]), ledger)
        self.assertEqual(line.product_id.with_context(location=picking.location_dest_id.id).qty_available, before)
        self.assertFalse(order.invoice_ids)

        move.write({'sab_purchase_requirement_id': requirement.id,
                    'sab_source_cabinet_bom_id': False})
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'), self.env.cr.savepoint():
            order.action_sab_receipt_entry()
        move.write({'sab_source_cabinet_bom_id': requirement.source_cabinet_bom_id.id})
        # The same synthetic original movement is now correct, no new order
        # or historical repair was necessary.
        self._receive_full_purchase_order(order, 'SYN-WE-ALLOCATION-GUARD-OK')
        self.assertEqual(line.qty_received, 6)
        self.assertEqual(requirement.odoo_quantity_received, 6)
        self.assertEqual(requirement.project_reserved_quantity, 6)
        self.assertEqual(picking.sab_receipt_assignment_list_ids.line_ids.purchase_requirement_id, requirement)
        self.assertFalse(order.invoice_ids)

    def test_registry_init_preserves_synthetic_stock_move_history(self):
        from ..models.sab_odoo_stock_bridge import StockMoveSabAssignmentBridge
        _cabinet, _total, _package, requirement, order = self._confirm_standard_purchase_order()
        picking = order.picking_ids
        picking.write({
            'sab_supplier_delivery_note_number': 'SYN-WE-UPGRADE-GUARD',
            'sab_supplier_delivery_note_date': fields.Date.today(),
        })
        picking.move_ids.quantity = 2.0
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        backorder = picking.backorder_ids.filtered(lambda p: p.state != 'cancel')
        self.assertEqual(len(backorder), 1)
        moves = picking.move_ids | backorder.move_ids
        self.assertEqual(len(moves), 2)
        self.assertEqual(moves.mapped('sab_purchase_requirement_id'), requirement)
        # Simulate incomplete legacy metadata on these two synthetic test moves
        # only. No repair, migration or production data access is involved.
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE stock_move SET sab_purchase_requirement_id = NULL "
            "WHERE id IN %s", (tuple(moves.ids),),
        )
        self.env.invalidate_all(flush=False)
        fields_to_check = ['state', 'quantity', 'product_uom_qty',
                           'sab_purchase_requirement_id', 'sab_project_id',
                           'sab_procurement_bom_id', 'sab_source_cabinet_bom_id']
        before = moves.read(fields_to_check)
        ledger = self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', 'in', moves.ids)])
        self.assertTrue(ledger)
        self.assertFalse(moves.mapped('sab_purchase_requirement_id'))
        StockMoveSabAssignmentBridge.init(moves)
        self.env.invalidate_all(flush=False)
        self.assertEqual(moves.read(fields_to_check), before)
        self.assertEqual(self.env['sab.stock.movement'].search([
            ('odoo_stock_move_id', 'in', moves.ids)]), ledger)
        self.assertEqual(order.order_line.qty_received, 2.0)
        self.assertFalse(order.invoice_ids)
        with self.assertRaisesRegex(ValidationError, 'Materialzuordnung'), self.env.cr.savepoint():
            order.action_sab_receipt_entry()

    def test_standard_purchase_partial_receipt_creates_backorder(self):
        _cabinet, _total, _package, requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        first_receipt = purchase_order.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state != "cancel"
        )
        self.assertEqual(len(first_receipt), 1)
        from ..models.sab_minimum_stock_native_receipts import read_confirmed_native_receipts
        warehouse = purchase_order.picking_type_id.warehouse_id
        product = purchase_order.order_line.product_id
        initial = read_confirmed_native_receipts(warehouse, product)
        self.assertEqual([(row.source_id, row.remaining) for row in initial],
                         [(first_receipt.move_ids.id, 6)])
        first_receipt.write(
            {
                "sab_supplier_delivery_note_number": "LS-TEIL-0001",
                "sab_supplier_delivery_note_date": fields.Date.today(),
            }
        )
        first_receipt.move_ids.quantity = 2.0
        self.assertFalse(purchase_order.invoice_ids)
        action = first_receipt.button_validate()
        if isinstance(action, dict):
            self.assertNotEqual(action.get("res_model"), "stock.backorder.confirmation")
        self.assertFalse(purchase_order.invoice_ids)

        first_receipt.invalidate_recordset()
        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(first_receipt.state, "done")
        self.assertEqual(purchase_order.order_line.qty_received, 2.0)
        self.assertEqual(requirement.state, "ordered")
        self.assertEqual(requirement.stock_status, "partial_received")

        backorder = first_receipt.backorder_ids.filtered(
            lambda picking: picking.state != "cancel"
        )
        self.assertEqual(len(backorder), 1)
        self.assertTrue(backorder.sab_is_suite_receipt)
        self.assertFalse(backorder.sab_supplier_delivery_note_number)
        self.assertEqual(
            backorder.move_ids.sab_purchase_requirement_id,
            requirement,
        )
        self.assertEqual(backorder.move_ids.product_uom_qty, 4.0)
        outstanding = read_confirmed_native_receipts(warehouse, product)
        self.assertEqual([(row.source_id, row.remaining) for row in outstanding],
                         [(backorder.move_ids.id, 4)])

        backorder.write(
            {
                "sab_supplier_delivery_note_number": "LS-TEIL-0002",
                "sab_supplier_delivery_note_date": fields.Date.today(),
            }
        )
        backorder.move_ids.quantity = 4.0
        backorder.button_validate()
        self.assertFalse(purchase_order.invoice_ids)

        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertEqual(requirement.odoo_quantity_received, 6.0)
        self.assertEqual(requirement.state, "received")
        self.assertEqual(requirement.stock_status, "received")
        self.assertEqual(requirement.shortage_quantity, 0.0)
        self.assertEqual(read_confirmed_native_receipts(warehouse, product), ())

    def test_deleted_receipt_row_is_kept_as_zero_for_the_next_receipt(self):
        _cabinet, _total, _package, requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        receipt = purchase_order.picking_ids.filtered(
            lambda picking: picking.picking_type_id.code == "incoming"
            and picking.state != "cancel"
        )
        move = receipt.move_ids
        self.assertEqual(len(move), 1)
        ordered_quantity = move.product_uom_qty

        receipt.write({"move_ids": [Command.delete(move.id)]})

        move.invalidate_recordset()
        purchase_order.order_line.invalidate_recordset()
        self.assertTrue(move.exists())
        self.assertEqual(move.picking_id, receipt)
        self.assertEqual(move.quantity, 0.0)
        self.assertEqual(move.product_uom_qty, ordered_quantity)
        self.assertEqual(purchase_order.order_line.product_qty, ordered_quantity)
        self.assertEqual(purchase_order.order_line.qty_received, 0.0)
        self.assertEqual(requirement.odoo_purchase_line_id, purchase_order.order_line)

    def test_explicit_recovery_repairs_a_previously_deleted_open_receipt_move(self):
        _cabinet, _total, _package, requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        deleted_move = purchase_order.picking_ids.move_ids
        ordered_quantity = purchase_order.order_line.product_qty
        deleted_move.unlink()
        self.assertFalse(deleted_move.exists())

        purchase_order.invalidate_recordset()
        self.assertTrue(purchase_order.sab_receipt_recovery_needed)
        line = purchase_order.order_line
        line.invalidate_recordset()
        self.assertTrue(line.sab_receipt_line_recovery_needed)
        scope = [('id', '=', line.id)]
        self.assertEqual(line.search(scope + [('sab_receipt_line_recovery_needed', '=', True)]), line)
        self.assertFalse(line.search(scope + [('sab_receipt_line_recovery_needed', '=', False)]))
        purchase_order.action_sab_recover_receipt()

        purchase_order.invalidate_recordset()
        repaired_moves = purchase_order.picking_ids.filtered(
            lambda picking: picking.state not in ("done", "cancel")
        ).move_ids.filtered(
            lambda move: move.purchase_line_id == purchase_order.order_line
        )
        self.assertEqual(len(repaired_moves), 1)
        self.assertEqual(repaired_moves.product_uom_qty, ordered_quantity)
        self.assertEqual(repaired_moves.quantity, 0.0)
        self.assertEqual(requirement.odoo_purchase_line_id, purchase_order.order_line)
        line.invalidate_recordset()
        self.assertFalse(line.sab_receipt_line_recovery_needed)
        self.assertFalse(line.search(scope + [('sab_receipt_line_recovery_needed', '=', True)]))
        self.assertEqual(line.search(scope + [('sab_receipt_line_recovery_needed', '=', False)]), line)

    def test_three_way_mismatch_requires_current_explicit_approval(self):
        _cabinet, _total, _package, _requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        self._receive_full_purchase_order(purchase_order, "LS-3WAY-0001")
        purchase_order.invalidate_recordset()
        purchase_order.action_create_invoice()
        bill = purchase_order.invoice_ids
        self.assertEqual(len(bill), 1)
        bill.invoice_date = fields.Date.today()
        invoice_line = bill.invoice_line_ids.filtered("purchase_line_id")
        self.assertEqual(len(invoice_line), 1)

        invoice_line.write({"quantity": 7.0, "price_unit": 30.0})
        bill.invalidate_recordset()
        self.assertEqual(bill.sab_three_way_match_state, "mismatch")
        self.assertTrue(bill.sab_three_way_quantity_mismatch)
        self.assertTrue(bill.sab_three_way_price_mismatch)
        with self.assertRaises(ValidationError):
            bill.action_post()

        bill.action_sab_approve_three_way_deviation()
        approved_fingerprint = bill.sab_three_way_approved_fingerprint
        self.assertTrue(bill.sab_three_way_override_approved)
        self.assertTrue(approved_fingerprint)

        invoice_line.price_unit = 31.0
        bill.invalidate_recordset()
        with self.assertRaises(ValidationError):
            bill.action_post()

        bill.action_sab_approve_three_way_deviation()
        self.assertNotEqual(
            bill.sab_three_way_approved_fingerprint,
            approved_fingerprint,
        )
        bill.action_post()
        self.assertEqual(bill.state, "posted")

    def test_three_way_native_post_and_approval_metadata_protection(self):
        _cabinet, _total, _package, _requirement, order = self._confirm_standard_purchase_order()
        self._receive_full_purchase_order(order, "LS-3WAY-NATIVE-POST")
        order.action_create_invoice()
        bill = order.invoice_ids
        bill.write({"invoice_date": fields.Date.today(), "ref": "RE-3WAY-NATIVE-POST"})
        line = bill.invoice_line_ids.filtered("purchase_line_id")
        line.quantity = 7
        self.assertTrue(bill.sab_three_way_quantity_mismatch)
        # Native posting, not the public form action, used to bypass this check.
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bill._post(soft=False)
        self.assertEqual(bill.state, "draft")
        for field in ("sab_three_way_override_approved", "sab_three_way_override_by_id",
                      "sab_three_way_override_at", "sab_three_way_approved_fingerprint"):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                bill.write({field: False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["account.move"].with_context(
                default_sab_three_way_override_approved=True).create({})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["account.move"].create({"sab_three_way_override_approved": True})
        self.assertFalse(bill.sab_three_way_override_approved)
        bill.action_sab_approve_three_way_deviation()
        self.assertTrue(bill.sab_three_way_override_approved)
        bill._post(soft=False)
        self.assertEqual(bill.state, "posted")
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bill.action_sab_approve_three_way_deviation()
        self.assertEqual(order.order_line.qty_received, 6)

    def test_three_way_soft_post_checks_only_due_bills(self):
        _cabinet, _total, _package, _requirement, order = self._confirm_standard_purchase_order()
        self._receive_full_purchase_order(order, "LS-3WAY-AUTO-POST")
        order.action_create_invoice()
        bill = order.invoice_ids
        today = fields.Date.context_today(bill)
        bill.write({"invoice_date": today, "ref": "RE-3WAY-AUTO-POST",
                    "date": today + timedelta(days=2)})
        self.assertGreater(bill.date, today)
        bill.invoice_line_ids.filtered("purchase_line_id").quantity = 7
        self.assertTrue(bill.sab_three_way_quantity_mismatch)
        self.assertFalse(bill._post(soft=True))
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.auto_post, "at_date")
        # Simulate the due accounting date using only this synthetic draft.
        bill.write({"date": today})
        self.assertLessEqual(bill.date, today)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            bill._post(soft=True)
        self.assertEqual(bill.state, "draft")
        bill.invoice_line_ids.filtered("purchase_line_id").quantity = 6
        bill._post(soft=True)
        self.assertEqual(bill.state, "posted")

    def test_three_way_separate_bills_use_posted_history(self):
        _cabinet, _total, _package, _requirement, order = self._confirm_standard_purchase_order()
        self._receive_full_purchase_order(order, 'LS-3WAY-CUMULATIVE')
        order.action_create_invoice()
        first = order.invoice_ids
        first.write({'invoice_date': fields.Date.today(), 'ref': 'RE-3WAY-CUM-1'})
        first.invoice_line_ids.filtered('purchase_line_id').quantity = 4
        first.action_post()
        self.assertEqual(first.state, 'posted')

        order.invalidate_recordset()
        order.action_create_invoice()
        second = order.invoice_ids - first
        self.assertEqual(len(second), 1)
        second.write({'invoice_date': fields.Date.today(), 'ref': 'RE-3WAY-CUM-2'})
        line = second.invoice_line_ids.filtered('purchase_line_id')
        self.assertEqual(len(line), 1)
        line.quantity = 4
        self.assertTrue(second.sab_three_way_quantity_mismatch)
        self.assertAlmostEqual(second._sab_three_way_details()[0]['cumulative_invoiced_qty'], 8)
        with self.assertRaises(ValidationError):
            second.action_post()
        self.assertEqual(second.state, 'draft')
        line.quantity = 2
        self.assertFalse(second.sab_three_way_quantity_mismatch)
        second.action_post()
        self.assertEqual(second.state, 'posted')
        self.assertEqual(first.invoice_line_ids.filtered('purchase_line_id').quantity, 4)
        self.assertEqual(order.order_line.qty_received, 6)

    def test_three_way_selected_batch_cannot_overbill(self):
        _cabinet, _total, _package, _requirement, order = self._confirm_standard_purchase_order()
        self._receive_full_purchase_order(order, 'LS-3WAY-BATCH')
        order.action_create_invoice()
        first = order.invoice_ids
        first.write({'invoice_date': fields.Date.today(), 'ref': 'RE-3WAY-BATCH-1'})
        first.invoice_line_ids.filtered('purchase_line_id').quantity = 4
        order.invalidate_recordset()
        order.action_create_invoice()
        second = order.invoice_ids - first
        self.assertEqual(len(second), 1)
        second.write({'invoice_date': fields.Date.today(), 'ref': 'RE-3WAY-BATCH-2'})
        line = second.invoice_line_ids.filtered('purchase_line_id')
        line.quantity = 4
        self.assertFalse(first.sab_three_way_quantity_mismatch)
        self.assertFalse(second.sab_three_way_quantity_mismatch)
        with self.assertRaises(ValidationError):
            (first | second).action_post()
        self.assertEqual(set((first | second).mapped('state')), {'draft'})
        line.quantity = 2
        (first | second).action_post()
        self.assertEqual(set((first | second).mapped('state')), {'posted'})
        self.assertEqual(order.order_line.qty_received, 6)

    def test_three_way_split_invoice_quantity_is_checked_as_total(self):
        _cabinet, _total, _package, _requirement, order = self._confirm_standard_purchase_order()
        self._receive_full_purchase_order(order, 'LS-3WAY-SPLIT')
        order.action_create_invoice()
        bill = order.invoice_ids
        bill.write({'invoice_date': fields.Date.today(), 'ref': 'RE-3WAY-SPLIT'})
        line = bill.invoice_line_ids.filtered('purchase_line_id')
        self.assertEqual(len(line), 1)
        line.quantity = 4
        bill.write({'invoice_line_ids': [Command.create({
            'name': line.name, 'product_id': line.product_id.id,
            'purchase_line_id': line.purchase_line_id.id,
            'product_uom_id': line.product_uom_id.id,
            'quantity': 4, 'price_unit': line.price_unit,
            'discount': line.discount, 'account_id': line.account_id.id,
            'tax_ids': [Command.set(line.tax_ids.ids)],
        })]})
        other = bill.invoice_line_ids.filtered('purchase_line_id') - line
        self.assertEqual(len(other), 1)
        self.assertEqual(bill.sab_three_way_match_state, 'mismatch')
        self.assertTrue(bill.sab_three_way_quantity_mismatch)
        with self.assertRaises(ValidationError):
            bill.action_post()
        other.quantity = 2
        self.assertEqual(bill.sab_three_way_match_state, 'matched')
        bill.action_post()
        self.assertEqual(bill.state, 'posted')
        self.assertEqual(order.order_line.product_qty, 6)
        self.assertEqual(order.order_line.qty_received, 6)

    def test_three_way_pack_purchase_piece_invoice_and_partial_receipt(self):
        _cabinet, _total, _package, _requirement, order = self._create_standard_purchase_order()
        purchase_line = order.order_line
        unit = purchase_line.product_id.uom_id
        pack = self.env['uom.uom'].sudo().create({
            'name': 'Three way six-pack', 'relative_uom_id': unit.id,
            'relative_factor': 6,
        })
        purchase_line.write({'product_uom_id': pack.id, 'product_qty': 1,
                             'price_unit': 187.5, 'discount': 20})
        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, 'purchase')
        receipt = order.picking_ids.filtered(lambda p: p.picking_type_id.code == 'incoming'
                                             and p.state not in ('done', 'cancel'))
        receipt.write({'sab_supplier_delivery_note_number': 'LS-3WAY-PACK',
                       'sab_supplier_delivery_note_date': fields.Date.today()})
        move = receipt.move_ids
        move.quantity = unit._compute_quantity(2, move.product_uom, round=False)
        move.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        self.assertTrue(receipt.backorder_ids.filtered(lambda p: p.state not in ('done', 'cancel')))
        order.action_create_invoice()
        bill = order.invoice_ids
        bill.write({'invoice_date': fields.Date.today(), 'ref': 'RE-3WAY-PACK'})
        line = bill.invoice_line_ids.filtered('purchase_line_id')
        line.write({'product_uom_id': unit.id, 'quantity': 2,
                    'price_unit': 25, 'discount': 0})
        self.assertEqual(bill.sab_three_way_match_state, 'matched')
        detail = bill._sab_three_way_details()[0]
        self.assertAlmostEqual(detail['received_qty'], 2 / 6)
        self.assertAlmostEqual(detail['invoice_net'], 150)
        line.quantity = 3
        self.assertTrue(bill.sab_three_way_quantity_mismatch)
        with self.assertRaises(ValidationError):
            bill.action_post()
        line.quantity = 2
        line.price_unit = 26
        self.assertTrue(bill.sab_three_way_price_mismatch)
        line.price_unit = 25
        self.assertEqual(bill.sab_three_way_match_state, 'matched')
        bill.action_post()
        self.assertEqual(bill.state, 'posted')
        self.assertEqual(purchase_line.product_qty, 1)
        self.assertEqual(purchase_line.product_uom_id, pack)

    def test_standard_purchase_receipt_and_vendor_bill_flow(self):
        _cabinet, _total, _package, requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        self.assertEqual(requirement.state, "ordered")

        receipt = self._receive_full_purchase_order(
            purchase_order,
            "LS-STD-0001",
        )
        self.assertTrue(receipt.sab_is_suite_receipt)
        self.assertIn(self.project, receipt.sab_project_ids)
        self.assertIn(
            requirement.source_cabinet_bom_id,
            receipt.sab_source_cabinet_bom_ids,
        )
        self.assertEqual(
            receipt.move_ids.sab_purchase_requirement_id,
            requirement,
        )

        purchase_order.order_line.invalidate_recordset()
        requirement.invalidate_recordset()
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertEqual(requirement.odoo_quantity_received, 6.0)
        self.assertEqual(requirement.state, "received")
        self.assertEqual(requirement.stock_status, "received")
        self.assertEqual(requirement.shortage_quantity, 0.0)

        purchase_order.invalidate_recordset()
        self.assertFalse(purchase_order.invoice_ids)
        self.assertEqual(purchase_order.invoice_status, "to invoice")
        purchase_order.action_create_invoice()
        bill = purchase_order.invoice_ids
        self.assertEqual(len(bill), 1)
        bill.write(
            {
                "ref": "RE-STD-0001",
                "invoice_date": fields.Date.today(),
            }
        )
        self.assertEqual(bill.sab_three_way_match_state, "matched")
        allocation = purchase_order.order_line._sab_allocation_rows()
        self.assertEqual(len(allocation), 1)
        with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('DELETE FROM sab_purchase_material_allocation WHERE id = %s', [allocation.id])
            self.env.invalidate_all(flush=False)
            bill.action_post()
        self.env.invalidate_all(flush=False)
        self.assertEqual(bill.state, "draft")
        self.assertEqual(receipt.state, "done")
        self.assertEqual(purchase_order.order_line.qty_received, 6.0)
        self.assertEqual(purchase_order.order_line._sab_allocation_rows(), allocation)
        bill.action_post()

        self.assertEqual(bill.state, "posted")
        self.assertTrue(bill.sab_is_suite_vendor_bill)
        self.assertIn(purchase_order, bill.sab_purchase_order_ids)
        self.assertIn(self.project, bill.sab_project_ids)
        linked_lines = bill.invoice_line_ids.filtered("purchase_line_id")
        self.assertEqual(
            linked_lines.sab_purchase_requirement_id,
            requirement,
        )
        self.assertEqual(
            linked_lines.sab_source_cabinet_bom_id,
            requirement.source_cabinet_bom_id,
        )

    def test_explicit_requirement_scope_is_read_only(self):
        from odoo.addons.sab_project.models.sab_minimum_stock_requirement_scope import (
            resolve_unbound_requirement_scope,
        )

        _cabinet, _total, _package, requirement = self._create_released_package()
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', requirement.order_id.company_id.id),
            ('reception_steps', '=', 'one_step'),
        ], limit=1)
        self.assertTrue(warehouse)
        self.assertFalse(requirement.stock_movement_ids)
        before = (requirement.state, requirement.quantity_to_order,
                  requirement.project_reserved_quantity, requirement.odoo_purchase_line_id.id)
        candidate = resolve_unbound_requirement_scope(requirement, warehouse)
        self.assertEqual(candidate.scope.company_id, requirement.order_id.company_id.id)
        self.assertEqual(candidate.scope.warehouse_id, warehouse.id)
        self.assertEqual(candidate.scope.product_id, requirement.odoo_product_id.id)
        self.assertEqual(candidate.scope.uom_id, requirement.odoo_product_id.uom_id.id)
        self.assertEqual(candidate.incoming_type_id, warehouse.in_type_id.id)
        self.assertEqual(candidate.required, 6)
        requirement.invalidate_recordset()
        self.assertEqual(before, (requirement.state, requirement.quantity_to_order,
                                  requirement.project_reserved_quantity, requirement.odoo_purchase_line_id.id))
        requirement.action_create_standard_purchase_orders()
        self.assertTrue(requirement.odoo_purchase_line_id)
        with self.assertRaises(ValueError):
            resolve_unbound_requirement_scope(requirement, warehouse)

    def test_persistent_requirement_scope_candidate(self):
        from odoo.exceptions import AccessError
        from ..models.sab_minimum_stock_scope_current import read_current_requirement_scope

        _cabinet, _total, _package, requirement = self._create_released_package()
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', requirement.order_id.company_id.id),
            ('reception_steps', '=', 'one_step'),
        ], limit=1)
        self.assertTrue(warehouse)
        self.assertFalse(requirement.stock_movement_ids)
        before = (requirement.state, requirement.quantity_to_order,
                  requirement.project_reserved_quantity, requirement.odoo_purchase_line_id.id)
        store = self.env['sab.minimum.stock.scope.binding']
        with self.assertRaises(ValidationError):
            read_current_requirement_scope(requirement, 0)
        binding = store.sudo().browse(store._sab_capture_scope_candidate(requirement, warehouse))
        current = read_current_requirement_scope(requirement, 0)
        self.assertEqual((current.binding_id, current.revision, current.candidate.scope.warehouse_id),
                         (binding.id, 0, warehouse.id))
        self.assertEqual(binding.requirement_snapshot_id, requirement.id)
        self.assertEqual(binding.company_snapshot_id, requirement.order_id.company_id.id)
        self.assertEqual(binding.warehouse_snapshot_id, warehouse.id)
        self.assertEqual(binding.location_snapshot_id, warehouse.lot_stock_id.id)
        self.assertEqual(binding.product_snapshot_id, requirement.odoo_product_id.id)
        self.assertEqual(binding.uom_snapshot_id, requirement.odoo_product_id.uom_id.id)
        self.assertEqual(binding.incoming_type_snapshot_id, warehouse.in_type_id.id)
        self.assertEqual(binding.captured_by_uid, self.env.uid)
        self.assertEqual(binding.required_snapshot, '6')
        self.assertTrue(binding.captured_at)
        with self.assertRaises(ValidationError):
            store._sab_capture_scope_candidate(requirement, warehouse)
        with self.assertRaises(AccessError):
            store.sudo().create({'requirement_snapshot_id': requirement.id})
        with self.assertRaises(AccessError):
            binding.write({'warehouse_snapshot_id': warehouse.id + 1})
        with self.assertRaises(AccessError):
            binding.unlink()
        # Explicit second warehouse: fixture only; the private action uses caller rights.
        other = self.env['stock.warehouse'].sudo().create({
            'name': 'SAB Scope Revision Test',
            'code': 'SR169',
            'company_id': requirement.order_id.company_id.id,
            'reception_steps': 'one_step',
        }).with_env(self.env)
        revisions = self.env['sab.minimum.stock.scope.revision']
        with self.assertRaises(ValidationError):
            revisions._sab_revise_scope_candidate(requirement, warehouse, 0, 'Unverändert')
        with self.assertRaises(ValidationError):
            revisions._sab_revise_scope_candidate(requirement, other, 0, ' ')
        first = revisions.sudo().browse(
            revisions._sab_revise_scope_candidate(requirement, other, 0, 'Lagerwechsel'))
        self.assertEqual((first.binding_snapshot_id, first.revision_no, first.warehouse_snapshot_id),
                         (binding.id, 1, other.id))
        self.assertEqual(first.reason, 'Lagerwechsel')
        self.assertEqual(first.captured_by_uid, self.env.uid)
        self.assertEqual(read_current_requirement_scope(requirement, 1).candidate.scope.warehouse_id,
                         other.id)
        with self.assertRaises(ValidationError):
            read_current_requirement_scope(requirement, 0)
        with self.assertRaises(ValidationError):
            revisions._sab_revise_scope_candidate(requirement, warehouse, 0, 'Veralteter Stand')
        second = revisions.sudo().browse(
            revisions._sab_revise_scope_candidate(requirement, warehouse, 1, 'Rückwechsel'))
        self.assertEqual((second.revision_no, second.warehouse_snapshot_id), (2, warehouse.id))
        self.assertEqual(read_current_requirement_scope(requirement, 2).candidate.scope.warehouse_id,
                         warehouse.id)
        with self.assertRaises(ValidationError):
            read_current_requirement_scope(requirement, 0)
        self.assertEqual(first.warehouse_snapshot_id, other.id)
        self.assertEqual(binding.warehouse_snapshot_id, warehouse.id)
        with self.assertRaises(AccessError):
            revisions.sudo().create({'revision_no': 3})
        with self.assertRaises(AccessError):
            first.write({'reason': 'Manipulation'})
        with self.assertRaises(AccessError):
            second.unlink()
        requirement.invalidate_recordset()
        self.assertEqual(before, (requirement.state, requirement.quantity_to_order,
                                  requirement.project_reserved_quantity, requirement.odoo_purchase_line_id.id))
        requirement.action_create_standard_purchase_orders()
        self.assertTrue(requirement.odoo_purchase_line_id)
        with self.assertRaises(ValidationError):
            read_current_requirement_scope(requirement, 2)

    def test_native_quant_reservation_assignment_and_release(self):
        """Use actual stock moves and quants, not synthetic reservation balances."""
        from ..models.sab_minimum_stock_native_quants import read_native_quant_evidence
        from ..models.sab_minimum_stock_reservation_audit import read_legacy_reservation_audit
        from ..models.sab_minimum_stock_reservation_match import read_native_reservation_match

        _cabinet, _total, _package, requirement, purchase_order = (
            self._confirm_standard_purchase_order()
        )
        self._receive_full_purchase_order(purchase_order, "LS-RESERVATION-EVIDENCE")
        # Stock manager fixture access, not a proof of purchaser record rules.
        warehouse = purchase_order.picking_type_id.warehouse_id.sudo()
        product = purchase_order.order_line.product_id.with_env(warehouse.env)
        Move = warehouse.env['stock.move']
        source = warehouse.lot_stock_id
        destination = warehouse.env.ref('stock.stock_location_customers')
        self.assertTrue(product.is_storable)
        initial = read_native_quant_evidence(warehouse, product)
        self.assertEqual((initial.on_hand, initial.native_reserved, initial.native_free), (6, 0, 6))
        legacy_before = read_legacy_reservation_audit(product)

        def make_move(req_id=False):
            # Odoo 19 stock.move no longer accepts the legacy name field.
            move = Move.create({
                'product_id': product.id,
                'product_uom_qty': 4.0,
                'product_uom': product.uom_id.id,
                'location_id': source.id,
                'location_dest_id': destination.id,
                'company_id': warehouse.company_id.id,
                'sab_purchase_requirement_id': req_id,
            })
            move._action_confirm(merge=False)
            move._action_assign()
            return move

        def check(reserved, free, owners, unrelated):
            evidence = read_native_quant_evidence(warehouse, product)
            match = read_native_reservation_match(warehouse, product)
            self.assertEqual((evidence.on_hand, evidence.native_reserved, evidence.native_free),
                             (6, reserved, free))
            self.assertFalse(match.differences)
            self.assertEqual(match.matched_requirements, owners)
            self.assertEqual(match.unrelated, unrelated)
            self.assertEqual(read_legacy_reservation_audit(product), legacy_before)

        bound = make_move(requirement.id)
        check(4, 2, ((requirement.id, 4),), 0)
        unrelated = make_move()
        self.assertEqual(unrelated.state, 'partially_available')
        check(6, 0, ((requirement.id, 4),), 2)
        bound._action_cancel()
        check(2, 4, (), 2)
        unrelated._action_assign()
        check(4, 2, (), 4)
        unrelated._action_cancel()
        check(0, 6, (), 0)

    def test_sab_order_header_distinguishes_draft_from_inquiry(self):
        from odoo.tools.safe_eval import safe_eval

        view = self.env['purchase.order'].get_view(
            view_id=self.env.ref('purchase.purchase_order_form').id, view_type='form')
        arch = etree.fromstring(view['arch'].encode())
        native_status, = arch.xpath("//form/header/field[@name='state']")
        native_title, = arch.xpath("//sheet/div[contains(@class,'oe_title')]/span[1]")
        print_rfq, = arch.xpath("//form/header/button[@name='print_quotation']")
        order_status, = arch.xpath("//form/header/field[@name='sab_dashboard_status_code']")
        draft_title, = arch.xpath("//span[@name='sab_order_draft_label']")
        origin, = arch.xpath("//div[@name='sab_order_material_origin']")

        def visible(node, suite=True, inquiry=False, state='draft', packages=None):
            return not safe_eval(node.get('invisible', 'False'), {
                'sab_is_suite_order': suite, 'state': state, 'sab_procurement_bom_ids': packages or [],
                'context': {'sab_supplier_inquiry_mode': True} if inquiry else {},
            })

        for node in (native_status, native_title, print_rfq):
            self.assertFalse(visible(node))
            self.assertTrue(visible(node, suite=False))
            self.assertTrue(visible(node, inquiry=True))
        for node in (order_status, draft_title):
            self.assertTrue(visible(node))
            self.assertFalse(visible(node, suite=False))
            self.assertFalse(visible(node, inquiry=True))
        self.assertFalse(visible(draft_title, state='purchase'))
        self.assertTrue(visible(order_status, state='purchase'))
        self.assertFalse(visible(origin))
        self.assertTrue(visible(origin, packages=[1]))

    def test_order_catalog_alternative_requires_consent_and_reuses_link(self):
        vendor = self.env['sab.supplier'].create({'name': 'SYN Zweitlieferant'})
        order = self.env['purchase.order'].browse(vendor.action_sab_create_free_purchase_order()['res_id'])
        product = self.product.odoo_product_id
        articles = self.env['sab.supplier.product']
        domain = [('supplier_id', '=', vendor.id), ('odoo_product_id', '=', product.id)]
        wizard = self.env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        wizard.catalog_product_id = product
        wizard._onchange_catalog_product_id()
        self.assertEqual(wizard.catalog_mode, 'alternative')
        self.assertFalse(wizard.article_id)
        wizard.write({'usage': 'stock', 'new_supplier_number': 'SYN-ALT-7', 'price_unit': 12.3456})
        self.assertFalse(articles.search(domain))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_add()
        self.assertFalse(order.order_line or articles.search(domain))
        wizard.confirm_alternative = True
        wizard.price_unit = 0.0
        with self.assertRaisesRegex(ValidationError, 'Nullpreis'), self.env.cr.savepoint():
            wizard.action_add()
        self.assertFalse(order.order_line or articles.search(domain) or wizard.completed)
        wizard.price_unit = 12.3456
        wizard.action_add()
        linked = articles.search(domain)
        self.assertEqual(len(linked), 1)
        self.assertEqual(linked.supplier_article_number, 'SYN-ALT-7')
        selector = articles.with_context(sab_order_article_search=True)
        for key in ('leistungsschalter', 'std-100', 'syn-alt-7'):
            hits = selector.web_name_search(key, {'display_name': {}}, domain=[('supplier_id', '=', vendor.id)])
            self.assertEqual([row['id'] for row in hits], [linked.id])
            self.assertIn(product.name, hits[0]['display_name'])
        self.assertAlmostEqual(linked.net_purchase_price, 12.3456, places=4)
        self.assertFalse(linked.preferred)
        self.assertTrue(self.supplier_product.preferred)
        self.assertEqual(order.order_line.sab_free_stock_article_id, linked)
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)

        again = self.env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        again.catalog_product_id = product
        again._onchange_catalog_product_id()
        self.assertEqual(again.catalog_mode, 'existing')
        self.assertEqual(again.article_id, linked)
        again.usage = 'stock'
        again.action_add()
        self.assertEqual(articles.search(domain), linked)

    def test_order_catalog_first_supplier_replaces_stale_selection(self):
        from odoo.tests import Form

        product = self.env['sab.product'].create({
            'name': 'SYN Material ohne Lieferant', 'manufacturer_article_number': 'SYN-NEW-8',
        }).odoo_product_id
        order = self.env['purchase.order'].browse(self.supplier.action_sab_create_free_purchase_order()['res_id'])
        wizard = self.env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        with Form(wizard, view='sab_project.view_sab_native_stock_extra_form') as form:
            form.catalog_product_id = self.product.odoo_product_id
            self.assertEqual(form.article_id, self.supplier_product)
            form.catalog_product_id = product
            self.assertFalse(form.article_id)
            self.assertEqual(form.catalog_mode, 'primary')
            self.assertFalse(form.confirm_primary)
            if not form.usage:
                form.usage = 'stock'
            form.new_supplier_number = 'SYN-PRIMARY-8'
            form.price_unit = 7.25
            form.confirm_primary = True
        self.assertFalse(product.sab_supplier_product_ids)
        wizard.price_unit = -1
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_add()
        self.assertFalse(product.sab_supplier_product_ids or order.order_line)
        wizard.price_unit = 7.25
        wizard.action_add()
        linked = product.sab_supplier_product_ids
        self.assertEqual(len(linked), 1)
        self.assertTrue(linked.preferred)
        self.assertEqual(linked.supplier_id, self.supplier)
        self.assertEqual(order.order_line.sab_free_stock_article_id, linked)
        self.assertEqual(order.order_line.product_id, product)

    def test_order_vendor_choice_only_on_empty_draft(self):
        from odoo.tests import Form

        original = self.env['sab.supplier'].create({
            'name': 'SYN Ursprünglicher Lieferant', 'supplier_number': 'SYN-OLD-9',
        })
        term = self.env.ref('account.account_payment_term_immediate')
        self.supplier.partner_id.property_supplier_payment_term_id = term
        order = self.env['purchase.order'].browse(original.action_sab_create_free_purchase_order()['res_id'])

        def choose(supplier):
            action = order.action_sab_choose_supplier()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            with Form(wizard) as form:
                form.supplier_id = supplier
            return wizard

        # Reproduce a legacy draft with a different contact and SAB-P supplier.
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.write({'partner_id': self.supplier.partner_id.id})
        original.partner_id = self.env['res.partner'].create({'name': 'SYN Korrigierter Kontakt'})
        self.assertTrue(order.sab_vendor_link_error)
        self.assertIn('SYN-OLD-9', order.sab_order_vendor_label)
        with self.assertRaises(ValidationError):
            order.action_sab_add_material()
        choice = choose(self.supplier)
        self.assertEqual(order.sab_supplier_id, original)
        choice.action_apply()
        self.assertFalse(order.sab_vendor_link_error)
        self.assertEqual(order.sab_supplier_id, self.supplier)
        self.assertEqual(order.partner_id, self.supplier.partner_id)
        self.assertEqual(order.payment_term_id, term)

        stale = choose(original)
        extra = self.env['sab.native.stock.extra'].browse(order.action_sab_add_material()['res_id'])
        extra.write({'usage': 'stock', 'article_id': self.supplier_product.id, 'quantity': 2})
        extra.action_add()
        for action in (stale.action_apply, order.action_sab_choose_supplier):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                action()
        self.assertEqual(order.sab_supplier_id, self.supplier)
        self.assertEqual(order.partner_id, self.supplier.partner_id)
        self.assertEqual(order.payment_term_id, term)
        self.assertEqual(order.order_line.sab_free_stock_article_id, self.supplier_product)
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)


from odoo.tests import tagged


@tagged('-standard', 'sab_purchase_aggregation_pending')
class TestSabNativeAggregationPending(TestSabStandardPurchaseBridge):
    def test_pending_native_mixed_project_stock(self):
        import logging
        native_count = self._exercise_mixed_project_free_stock_receipt(automatic=True)
        logging.getLogger(__name__).info(
            'SAB_MIXED_AGGREGATION_E2E: project-stock-receipt-return verified')
        self.assertEqual(native_count, 1,
                         'SAB_MIXED_AGGREGATION: expected 1, observed %s' % native_count)

    def test_pending_native_seven_to_three(self):
        # Synthetic products and source lines only; never use P00130 itself.
        from .native_material_allocation_assertions import assert_project_allocation_snapshot
        products = {}
        for code, price in (('1SL1920A00', 34.70), ('1SL1921A00', 68.50), ('1SL1931A00', 24.30)):
            product = self.env['sab.product'].create({
                'name': 'Synthetischer Aggregationsartikel ' + code,
                'manufacturer_article_number': 'SYN-' + code,
            })
            supplier_product = self.env['sab.supplier.product'].create({
                'supplier_id': self.supplier.id, 'product_id': product.id,
                'supplier_article_number': 'SYN-' + code, 'purchase_price': price,
                'packaging_quantity': 1.0, 'minimum_order_quantity': 1.0,
                'delivery_time_days': 7, 'preferred': True,
            })
            products[code] = (product, supplier_product, price)
        cabinets = self.env['sab.project.bom']
        total_commands = []
        for index, (label, codes) in enumerate((
                ('UV1', ('1SL1920A00', '1SL1921A00', '1SL1931A00')),
                ('UV3', ('1SL1920A00', '1SL1920A00', '1SL1920A00', '1SL1931A00')))):
            heading = self.env['sab.offer.calculation.line'].create({
                'order_id': self.sale_order.id, 'line_type': 'cabinet',
                'description': label, 'sequence': (index + 1) * 10,
            })
            commands = []
            for sequence, code in enumerate(codes, 1):
                product, supplier_product, price = products[code]
                vals = {'sequence': sequence * 10, 'product_id': product.id,
                        'odoo_product_id': product.odoo_product_id.id, 'quantity': 1.0,
                        'unit': 'pcs', 'supplier_product_id': supplier_product.id,
                        'unit_purchase_price': price}
                commands.append(Command.create(dict(vals)))
                total_commands.append(Command.create(dict(vals)))
            cabinets |= self.env['sab.project.bom'].create({
                'name': 'SYN Aggregation / ' + label, 'order_id': self.sale_order.id,
                'project_id': self.project.id, 'bom_scope': 'cabinet',
                'cabinet_line_id': heading.id, 'line_ids': commands,
            })
        total = self.env['sab.project.bom'].create({
            'name': 'SYN Aggregation / GESAMT', 'order_id': self.sale_order.id,
            'project_id': self.project.id, 'bom_scope': 'total', 'line_ids': total_commands,
        })
        total.action_release()
        self.sale_order.write({'state': 'sale'})
        wizard = self.env['sab.procurement.package.wizard'].create({
            'order_id': self.sale_order.id, 'cabinet_bom_ids': [Command.set(cabinets.ids)],
            'require_individual_cabinet_release': False,
        })
        package = self.env['sab.project.bom'].browse(wizard.action_create_procurement_package()['res_id'])
        package.action_release_for_purchase()
        requirements = package.purchase_requirement_ids
        self.assertEqual(len(requirements), 7)
        requirements._sab_prepare_order_quantities(force=True)
        self.assertEqual(requirements.mapped('quantity_to_order'), [1.0] * 7)
        allocation_expected = {r.id: r.quantity_to_order for r in requirements}
        original = {r.id: (r.source_cabinet_line_id.id, r.source_cabinet_bom_id.id,
                           r.unit_purchase_price, r.quantity) for r in requirements}
        action = requirements.action_create_standard_purchase_orders()
        order = self.env['purchase.order'].browse(action['domain'][0][2])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.state, 'draft')
        lines = order.order_line.filtered(lambda line: not line.display_type)
        allocation_snapshot = assert_project_allocation_snapshot(self, lines, requirements, allocation_expected)

        def check_allocations():
            assert_project_allocation_snapshot(self, lines, requirements, allocation_expected,
                                               snapshot=allocation_snapshot)
        self.assertEqual(set(requirements.mapped('odoo_purchase_line_id').ids), set(lines.ids))
        for line in lines:
            linked = requirements.filtered(lambda r: r.odoo_purchase_line_id == line)
            self.assertEqual(line.product_qty, sum(linked.mapped('quantity_to_order')))
            self.assertTrue(all(r.odoo_product_id == line.product_id for r in linked))
        for code, quantity in (('1SL1920A00', 4.0), ('1SL1921A00', 1.0), ('1SL1931A00', 2.0)):
            product, supplier_product, price = products[code]
            matching = lines.filtered(lambda l: l.product_id == product.odoo_product_id)
            self.assertEqual(sum(matching.mapped('product_qty')), quantity)
            self.assertTrue(all(l.price_unit == price for l in matching))
            self.assertTrue(all(supplier_product.supplier_article_number in l.name for l in matching))
            if code == '1SL1920A00' and len(matching) == 1:
                self.assertIn('%s / SYN Aggregation / UV1: 1' % self.project.display_name,
                              matching.sab_grouped_allocation_summary)
                self.assertIn('%s / SYN Aggregation / UV3: 3' % self.project.display_name,
                              matching.sab_grouped_allocation_summary)
                self.assertEqual(set(matching.action_sab_view_line_material_requirements()['domain'][0][2]),
                                 set(requirements.filtered(lambda r: r.odoo_purchase_line_id == matching).ids))
        self.assertAlmostEqual(sum(lines.mapped('price_subtotal')), 255.90, places=2)
        self.assertEqual({r.id: (r.source_cabinet_line_id.id, r.source_cabinet_bom_id.id,
                               r.unit_purchase_price, r.quantity) for r in requirements}, original)
        self.assertFalse(order.invoice_ids)
        # Verify the full native lifecycle before reporting the line-count gap.
        # This must also work on the seven-line baseline; a future three-line
        # implementation may not pass merely by deleting or merging rows.
        from odoo.tests import Form
        import logging

        expected_totals = {'1SL1920A00': 4.0, '1SL1921A00': 1.0, '1SL1931A00': 2.0}
        partial_totals = {'1SL1920A00': 2.0, '1SL1921A00': 0.0, '1SL1931A00': 1.0}
        product_ids = {code: product.odoo_product_id.id
                       for code, (product, _supplier, _price) in products.items()}
        location = order.picking_type_id.warehouse_id.lot_stock_id
        baseline = {code: product.odoo_product_id.with_context(location=location.id).qty_available
                    for code, (product, _supplier, _price) in products.items()}
        for product, _supplier, _price in products.values():
            template = product.odoo_product_id.product_tmpl_id.sudo().with_company(order.company_id)
            template.write({'purchase_method': 'receive',
                            'property_account_expense_id': self.product.odoo_product_id.product_tmpl_id.property_account_expense_id.id})

        def assert_balances(expected):
            check_allocations()
            requirements.invalidate_recordset()
            lines.invalidate_recordset()
            for code, quantity in expected.items():
                product, _supplier, _price = products[code]
                linked = requirements.filtered(lambda r: r.odoo_product_id.id == product_ids[code])
                native = lines.filtered(lambda row: row.product_id.id == product_ids[code])
                self.assertAlmostEqual(sum(native.mapped('qty_received')), quantity)
                self.assertAlmostEqual(sum(linked.mapped('odoo_quantity_received')), quantity)
                self.assertAlmostEqual(sum(linked.mapped('sab_native_received_requirement_qty')), quantity)
                self.assertAlmostEqual(sum(linked.mapped('project_reserved_quantity')), quantity)
                self.assertTrue(all(not r.sab_native_quantity_issue for r in linked))
                self.assertTrue(all(0 <= r.odoo_quantity_received <= r.quantity for r in linked))
                self.assertAlmostEqual(sum(linked.mapped('shortage_quantity')), expected_totals[code] - quantity)
                native_product = product.odoo_product_id.with_context(location=location.id)
                native_product.invalidate_recordset()
                self.assertAlmostEqual(native_product.qty_available, baseline[code] + quantity)
            self.assertEqual({r.id: (r.source_cabinet_line_id.id, r.source_cabinet_bom_id.id,
                                   r.unit_purchase_price, r.quantity) for r in requirements}, original)
            self.assertFalse(order.invoice_ids)

        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, 'purchase')
        check_allocations()
        self.assertEqual(order.sab_requirement_count, 7)
        self.assertEqual(set(order.sab_source_cabinet_bom_ids.ids), set(cabinets.ids))
        self.assertEqual(set(order._sab_confirmation_lines().ids), set(lines.ids))
        production = self.env['sab.production.order'].sudo().create({
            'name': 'SYN Originalmappe Aggregation', 'bom_id': total.id,
        })
        for cabinet, expected_codes in zip(cabinets, (
                {'SYN-1SL1920A00', 'SYN-1SL1921A00', 'SYN-1SL1931A00'},
                {'SYN-1SL1920A00', 'SYN-1SL1931A00'})):
            document = self.env['sab.production.document'].sudo().create({
                'production_order_id': production.id, 'cabinet_bom_id': cabinet.id,
                'document_type': 'nameplate',
            }).with_env(self.env)
            rows = document._sab_original_material()
            self.assertEqual(len(rows), len(expected_codes))
            self.assertEqual({row[1] for row in rows}, expected_codes)
        # A direct stock.picking form must show the same three articles as
        # the PO while all seven project allocations remain separately usable.
        from lxml import html
        receipt = order.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        groups = receipt._sab_receipt_article_groups()
        self.assertEqual({product.id: sum(moves.mapped('product_uom_qty'))
                          for (product, unit), moves in groups.items()},
                         {product_ids[code]: qty for code, qty in expected_totals.items()})
        self.assertEqual(len(groups), 3)
        rows = html.fromstring(receipt.sab_receipt_articles_html).xpath('//tbody/tr')
        self.assertEqual(len(rows), 3)
        self.assertTrue(any('UV1' in row.text_content() and 'UV3' in row.text_content() for row in rows))
        self.assertEqual(set(receipt.move_ids.sab_purchase_requirement_id.ids), set(requirements.ids))
        for line in lines:
            self.assertEqual(line.sab_ordered_quantity_snapshot, line.product_qty)
            self.assertEqual(line.sab_ordered_price_snapshot, line.price_unit)
        entry = self.env['sab.receipt.entry'].browse(receipt.action_sab_open_grouped_receipt()['res_id'])
        entry.delivery_note = 'SYN-AGG-PARTIAL'
        remaining = {product_ids[code]: quantity for code, quantity in partial_totals.items()}
        for row in entry.line_ids.sorted(lambda row: row.purchase_line_id.id):
            product_id = row.purchase_line_id.product_id.id
            quantity = min(row.open_qty, remaining[product_id])
            row.delivery_qty = quantity
            remaining[product_id] -= quantity
        self.assertEqual(sum(remaining.values()), 0)
        entry.action_book_partial()
        assert_balances(partial_totals)
        received = order.picking_ids.filtered(lambda p: p.state == 'done' and p.picking_type_id.code == 'incoming')
        self.assertEqual(len(received), 1)
        assignments = received.sab_receipt_assignment_list_ids.line_ids
        self.assertAlmostEqual(sum(assignments.mapped('quantity_project')), 3)
        self.assertFalse(assignments.filtered(lambda row: row.quantity_free_stock))
        for requirement in requirements:
            allocated = assignments.filtered(lambda row: row.purchase_requirement_id == requirement)
            self.assertAlmostEqual(sum(allocated.mapped('quantity_project')), requirement.odoo_quantity_received)

        rest = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertAlmostEqual(sum(rest.line_ids.mapped('open_qty')), 4)
        self.assertTrue(all(row.open_qty > 0 and row.delivery_qty == row.open_qty for row in rest.line_ids))
        rest.delivery_note = 'SYN-AGG-REST'
        rest.action_book_full()
        assert_balances(expected_totals)
        self.assertTrue(all(r.odoo_quantity_received == 1 for r in requirements))

        # Return one specific original allocation, never the whole grouped row.
        origin = received.move_ids.filtered(lambda move: move.state == 'done'
                    and move.product_id.id == product_ids['1SL1920A00'] and move.quantity > 0).sorted('id')[:1]
        self.assertTrue(origin)
        returned_requirement = origin.sab_purchase_requirement_id
        self.assertTrue(returned_requirement in requirements)
        return_wizard = Form(self.env['stock.return.picking'].with_context(
            active_ids=received.ids, active_id=received.id, active_model='stock.picking')).save()
        for row in return_wizard.product_return_moves:
            row.write({'quantity': 1 if row.move_id == origin else 0, 'to_refund': True})
        returned = self.env['stock.picking'].browse(return_wizard.action_create_returns()['res_id'])
        self.assertEqual(returned.move_ids.sab_purchase_requirement_id, returned_requirement)
        returned.move_line_ids.write({'quantity': 1})
        returned.move_ids.picked = True
        returned.button_validate()
        self.assertEqual(returned.state, 'done')
        assert_balances(dict(expected_totals, **{'1SL1920A00': 3.0}))
        self.assertEqual(returned_requirement.odoo_quantity_received, 0)
        self.assertTrue(all(r.odoo_quantity_received == 1 for r in requirements - returned_requirement))

        self.assertTrue(order.sab_receipt_recovery_needed)
        before_pickings = order.picking_ids
        replacement = self.env['stock.picking'].browse(order.action_sab_recover_receipt()['res_id'])
        self.assertEqual(order.picking_ids - before_pickings, replacement)
        self.assertEqual(replacement.move_ids.sab_purchase_requirement_id, returned_requirement)
        self.assertAlmostEqual(sum(replacement.move_ids.mapped('product_uom_qty')), 1)
        self.assertAlmostEqual(sum(replacement.move_ids.mapped('quantity')), 0)
        check_allocations()
        refill = self.env['sab.receipt.entry'].browse(order.action_sab_receipt_entry()['res_id'])
        self.assertEqual(len(refill.line_ids), 1)
        self.assertEqual(refill.line_ids.open_qty, 1)
        refill.delivery_note = 'SYN-AGG-REPLACEMENT'
        refill.action_book_full()
        assert_balances(expected_totals)
        self.assertFalse(order.sab_receipt_recovery_needed)

        # Invoice explicitly from purchase, never from an incoming picking.
        order.action_create_invoice()
        bill = order.invoice_ids
        self.assertEqual(len(bill), 1)
        bill.write({'ref': 'SYN-AGG-BILL', 'invoice_date': fields.Date.today()})
        linked = bill.invoice_line_ids.filtered('purchase_line_id')
        self.assertEqual(set(linked.purchase_line_id.ids), set(lines.ids))
        self.assertAlmostEqual(sum(linked.mapped('quantity')), 7)
        self.assertAlmostEqual(sum(linked.mapped('price_subtotal')), 255.90, places=2)
        self.assertEqual(bill.sab_three_way_match_state, 'matched')
        self.assertEqual(bill.state, 'draft')
        check_allocations()
        logging.getLogger(__name__).info('SAB_NATIVE_AGGREGATION_E2E: receipt-return-recovery-bill verified')
        self.assertEqual(len(lines), 3, 'SAB_NATIVE_AGGREGATION: expected 3, observed %s' % len(lines))
