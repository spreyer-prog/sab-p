from unittest.mock import patch

from lxml import etree

from odoo.fields import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestSabOperationalProcurementAndPrintPath(TransactionCase):
    """Protect the exact operator path used in the SAB-P UI.

    This test intentionally creates its own master data. It must not depend on
    customer, supplier or material imports performed manually in a test database.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # A real active purchasing user is required because the procurement
        # release deliberately checks that purchasing is staffed, not only that
        # the current superuser technically has access.
        cls.purchasing_user = cls.env["res.users"].create(
            {
                "name": "E2E Bedienweg Einkauf",
                "login": "e2e-bedienweg-einkauf@example.invalid",
            }
        )
        cls.env.ref("sab_project.group_sab_purchasing").write(
            {
                "user_ids": [
                    Command.link(cls.env.user.id),
                    Command.link(cls.purchasing_user.id),
                ]
            }
        )
        cls.env.ref("sab_project.group_sab_purchase_approver").write(
            {"user_ids": [Command.link(cls.env.user.id)]}
        )

        cls.customer = cls.env["res.partner"].create(
            {"name": "E2E Bedienweg Kunde"}
        )
        cls.project = cls.env["project.project"].create(
            {"name": "E2E Bedienweg Projekt", "partner_id": cls.customer.id}
        )
        # Kalkulations- und Schrankpositionen müssen wie im echten Bedienweg
        # vor der Auftragsbestätigung angelegt werden. Die bestätigte
        # Auftrags-Sperre darf im Test nicht umgangen werden.
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "sab_project_id": cls.project.id,
                "sab_calculation_source": "schematic",
            }
        )

        cls.supplier = cls.env["sab.supplier"].create(
            {"name": "E2E Bedienweg Lieferant", "supplier_number": "E2E-OP"}
        )
        cls.material = cls.env["sab.product"].create(
            {
                "name": "E2E Bedienweg Material",
                "manufacturer_article_number": "E2E-OP-MAT",
            }
        )
        cls.supplier_product = cls.env["sab.supplier.product"].create(
            {
                "supplier_id": cls.supplier.id,
                "product_id": cls.material.id,
                "supplier_article_number": "E2E-OP-SUP",
                "purchase_price": 42.0,
                "preferred": True,
            }
        )

        cls.cabinet_line = cls.env["sab.offer.calculation.line"].create(
            {
                "order_id": cls.order.id,
                "line_type": "cabinet",
                "description": "UV E2E BEDIENWEG",
                "quantity": 1.0,
                "sequence": 10,
            }
        )
        common_line = {
            "sequence": 10,
            "product_id": cls.material.id,
            "odoo_product_id": cls.material.odoo_product_id.id,
            "quantity": 1.0,
            "unit": "pcs",
            "supplier_product_id": cls.supplier_product.id,
            "unit_purchase_price": 42.0,
        }
        cls.cabinet_bom = cls.env["sab.project.bom"].create(
            {
                "name": "STL E2E / UV E2E BEDIENWEG",
                "order_id": cls.order.id,
                "project_id": cls.project.id,
                "bom_scope": "cabinet",
                "cabinet_line_id": cls.cabinet_line.id,
                "line_ids": [Command.create(common_line)],
            }
        )
        cls.total_bom = cls.env["sab.project.bom"].create(
            {
                "name": "STL E2E / GESAMT",
                "order_id": cls.order.id,
                "project_id": cls.project.id,
                "bom_scope": "total",
                "line_ids": [Command.create(common_line)],
            }
        )
        cls.cabinet_bom.action_release()
        cls.total_bom.action_release()
        # Erst jetzt ist der Auftrag bestätigt; ab hier prüft der Test den
        # operativen Übergabe-/Einkaufsweg eines echten Auftrags.
        cls.order.write({"state": "sale"})

    def test_01_all_operator_buttons_are_declared_on_the_real_views(self):
        handover_view = self.env.ref(
            "sab_project.view_sab_project_bom_form_explicit_procurement_handover"
        )
        handover_arch = etree.fromstring(handover_view.arch_db.encode())
        handover_button = handover_arch.xpath(
            ".//button[@name='action_open_procurement_package_from_bom']"
        )
        self.assertTrue(handover_button)
        self.assertEqual(
            handover_button[0].get("string"), "Stückliste an Einkauf übergeben"
        )
        self.assertIn("base.group_system", handover_button[0].get("groups", ""))

        release_button = handover_arch.xpath(
            ".//button[@name='action_release_for_purchase']"
        )
        self.assertTrue(release_button)
        self.assertEqual(
            release_button[0].xpath("./attribute[@name='string']")[0].text,
            "An Einkauf freigeben",
        )

        requirement_view = self.env.ref(
            "sab_project.view_sab_purchase_requirement_list"
        )
        requirement_arch = etree.fromstring(requirement_view.arch_db.encode())
        selection_button = requirement_arch.xpath(
            ".//header/button[@name='action_create_standard_purchase_orders_from_selection']"
        )
        self.assertTrue(selection_button)
        self.assertEqual(selection_button[0].get("string"), "Bestellen")
        self.assertIn("base.group_system", selection_button[0].get("groups", ""))

        # The list node itself is the XML root, so the row button is a direct
        # child of that root rather than a descendant of another <list> node.
        row_button = requirement_arch.xpath(
            "./button[@name='action_create_standard_purchase_orders_from_selection']"
        )
        self.assertTrue(row_button)
        self.assertEqual(row_button[0].get("string"), "Bestellen")
        self.assertIn("base.group_system", row_button[0].get("groups", ""))

    def test_01b_purchase_order_form_opens_with_german_language(self):
        """Reproduce the browser get_views call with the real German context.

        View inheritance must never depend on translated visible text, otherwise
        the form can install in English but fail for German users at runtime.
        """
        purchase_form = self.env.ref("purchase.purchase_order_form")
        result = self.env["purchase.order"].with_context(lang="de_DE").get_views(
            [(purchase_form.id, "form")],
            {"toolbar": False},
        )
        self.assertTrue(result["views"]["form"]["arch"])

    def test_02_full_handover_to_real_purchase_order_without_manual_imports(self):
        handover = self.total_bom.action_open_procurement_package_from_bom()
        self.assertEqual(handover["res_model"], "sab.procurement.package.wizard")
        self.assertEqual(handover["target"], "new")

        Wizard = self.env["sab.procurement.package.wizard"].with_context(
            **handover["context"]
        )
        values = Wizard.default_get(["order_id", "cabinet_bom_ids"])
        wizard = Wizard.create(values)
        self.assertEqual(wizard.order_id, self.order)
        self.assertIn(self.cabinet_bom, wizard.cabinet_bom_ids)

        package_action = wizard.action_create_procurement_package()
        package = self.env["sab.project.bom"].browse(package_action["res_id"])
        self.assertEqual(package.bom_scope, "procurement")
        self.assertEqual(package.state, "released")
        self.assertIn(self.cabinet_bom, package.source_cabinet_bom_ids)
        self.assertEqual(package.purchase_release_state, "not_released")

        # The dashboard is one row per procurement package, with separate
        # project identity, not a second material or project data source.
        self.assertEqual(package.sab_dashboard_project_reference, self.project.sab_project_reference)
        self.assertEqual(package.sab_dashboard_project_name, self.project.name)
        self.assertEqual(package.source_cabinet_count, 1)
        dashboard = self.env.ref("sab_project.view_sab_procurement_dashboard_list")
        result = package.with_context(lang="de_DE").get_views(
            [(dashboard.id, "list")], {"toolbar": False}
        )
        arch = etree.fromstring(result["views"]["list"]["arch"].encode())
        names = arch.xpath("./field/@name")
        self.assertEqual(names[:2], [
            "sab_dashboard_project_reference", "sab_dashboard_project_name"
        ])
        self.assertEqual(arch.xpath("./field[@name='project_id']/@optional"), ["hide"])
        for name in ("procurement_reference", "source_cabinet_count", "picking_user_id",
                     "purchase_requirement_count", "sab_material_available_percent",
                     "sab_material_missing_percent", "purchase_release_state"):
            self.assertIn(name, names)
        self.assertTrue(arch.xpath("./button[@name='action_open_procurement_workspace']"))

        order_queue = self.env["purchase.order"]
        self.assertNotIn(package.id, [row["id"] for row in order_queue.sab_procurement_worklist()["rows"]])
        workspace_action = package.action_release_for_purchase()
        self.assertEqual(package.purchase_release_state, "released")
        self.assertEqual(workspace_action["res_model"], "sab.purchase.requirement")

        requirements = package.purchase_requirement_ids.filtered(
            lambda requirement: requirement.state == "open"
            and not requirement.optional
        )
        self.assertEqual(len(requirements), 1)
        queue_row = next(row for row in order_queue.sab_procurement_worklist()["rows"] if row["id"] == package.id)
        self.assertEqual(queue_row["procurement_reference"], package.procurement_reference)
        self.assertEqual(queue_row["uncovered_lines"], 1)
        self.assertEqual(queue_row["material_lines"], len(requirements))
        self.assertEqual(queue_row["available_percent"], package.sab_material_available_percent)
        self.assertEqual(queue_row["missing_percent"], package.sab_material_missing_percent)
        self.assertEqual(queue_row["scope_issue_count"], 0)
        self.assertEqual(package.sab_buy_scope_issue_count, 0)
        # Reproduce inconsistent imported source evidence using ONLY the
        # fresh synthetic, unbooked requirement. Roll back the entire probe.
        probe = requirements[0]
        self.assertFalse(probe.stock_movement_ids or probe.odoo_purchase_line_id)
        # The public write guard must remain effective; recompute through the ORM.
        with self.assertRaises(AccessError):
            package.write({"sab_buy_done": True})
        with self.assertRaisesRegex(RuntimeError, "rollback synthetic scope probe"), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute("UPDATE sab_purchase_requirement SET quantity=%s WHERE id=%s",
                                (probe.quantity + 1.0, probe.id))
            probe.invalidate_recordset(["quantity"])
            probe.modified(["quantity"])
            self.env.flush_all()
            self.assertEqual(package.sab_buy_scope_issue_count, 1)
            with patch.object(type(package), "_sab_demand_covered", return_value=True):
                self.env.add_to_compute(package._fields["sab_buy_done"], package)
                package.flush_recordset(["sab_buy_done"])
                package.invalidate_recordset(["sab_buy_done"])
                self.assertFalse(package.sab_buy_done)
            issue_row = next(row for row in order_queue.sab_procurement_worklist(
                query=package.procurement_reference)["rows"] if row["id"] == package.id)
            self.assertEqual(issue_row["scope_issue_count"], 1)
            self.assertIsNone(issue_row["available_percent"])
            self.assertIsNone(issue_row["missing_percent"])
            self.assertEqual(issue_row["uncovered_lines"], 0)
            review_action = package.action_sab_review_worklist_scope()
            self.assertEqual(review_action["res_id"], package.id)
            self.assertEqual(review_action["views"], [
                (self.env.ref("sab_project.view_sab_worklist_scope_review").id, "form")])
            self.assertEqual(package.sab_worklist_issue_line_ids, probe.bom_line_id)
            self.assertEqual(package.sab_worklist_issue_requirement_ids, probe)
            self.assertFalse(probe.search(package.action_sab_open_uncovered_worklist()["domain"]))
            raise RuntimeError("rollback synthetic scope probe")
        self.assertEqual(package.sab_buy_scope_issue_count, 0)
        for query in (package.procurement_reference, self.project.sab_project_reference):
            filtered = order_queue.sab_procurement_worklist(query=query, sort="reference")
            self.assertIn(package.id, [row["id"] for row in filtered["rows"]])
        self.assertEqual(order_queue.sab_procurement_worklist(query="SAB-NO-MATCH-9768")["total"], 0)
        self.assertFalse(queue_row["procurement_acknowledged"])
        self.assertFalse(package.procurement_acknowledged_at)
        self.assertFalse(package.procurement_acknowledged_by_id)
        # A dual-role user only acknowledges the package by explicitly opening it.
        self.assertEqual(package.action_open_procurement_workspace(), workspace_action)
        self.assertTrue(package.procurement_acknowledged)
        self.assertTrue(package.procurement_acknowledged_at)
        self.assertEqual(package.procurement_acknowledged_by_id, self.env.user)
        requirement = requirements[0]
        requirement._sab_prepare_order_quantities(force=True)
        self.assertGreater(requirement.quantity_to_order, 0)

        purchase_action = requirement.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(purchase_action["res_model"], "purchase.order")
        purchase_orders = self.env["purchase.order"].browse(
            purchase_action["domain"][0][2]
        )
        self.assertEqual(len(purchase_orders), 1)
        self.assertEqual(purchase_orders.state, "draft")
        product_lines = purchase_orders.order_line.filtered(
            lambda line: not line.display_type
        )
        self.assertEqual(len(product_lines), 1)
        self.assertEqual(product_lines.sab_purchase_requirement_id, requirement)
        queue_row = next(row for row in order_queue.sab_procurement_worklist()["rows"] if row["id"] == package.id)
        self.assertEqual(queue_row["uncovered_lines"], 1)
        self.assertIn(purchase_orders.name, queue_row["sab_order_overview"])
        self.assertTrue(queue_row["sab_has_orders"])
        self.assertEqual(queue_row["linked_orders"], [{
            "id": purchase_orders.id, "name": purchase_orders.name,
            "status": purchase_orders.sab_dashboard_order_status,
        }])
        self.assertIn(package.id, [row['id'] for row in order_queue.sab_procurement_worklist(
            query=purchase_orders.name)['rows']])
        buyer_queue = order_queue.with_user(self.purchasing_user)
        self.assertIn(package.id, [row['id'] for row in buyer_queue.sab_procurement_worklist(
            query=purchase_orders.name)['rows']])
        # A hidden purchase order OR hidden line must never be discoverable via the upper queue.
        for model, records in (('purchase.order', purchase_orders), ('purchase.order.line', product_lines)):
            with self.assertRaisesRegex(RuntimeError, 'rollback synthetic order search rule'), self.env.cr.savepoint():
                self.env['ir.rule'].create({
                    'name': 'SYN Worklist search visibility',
                    'model_id': self.env['ir.model']._get_id(model),
                    'domain_force': "[('id', 'not in', %r)]" % records.ids,
                    'perm_read': True, 'perm_write': False, 'perm_create': False, 'perm_unlink': False,
                })
                self.assertFalse(records.with_user(self.purchasing_user).has_access('read'))
                self.assertNotIn(package.id, [row['id'] for row in buyer_queue.sab_procurement_worklist(
                    query=purchase_orders.name)['rows']])
                raise RuntimeError('rollback synthetic order search rule')
        direct = package.action_sab_open_linked_orders(purchase_orders.id)
        self.assertEqual(direct["res_id"], purchase_orders.id)
        self.assertEqual(direct["views"], [(False, "form")])
        self.assertEqual(package.action_sab_open_linked_orders()["domain"], [("id", "in", purchase_orders.ids)])
        with self.assertRaises(ValidationError):
            package.action_sab_open_linked_orders(purchase_orders.id + 1000000)
        uncovered = package.action_sab_open_uncovered_worklist()
        self.assertEqual(requirement.search(uncovered["domain"]), requirement)
        self.assertNotIn("search_default_open", uncovered["context"])
        self.assertFalse(package.sab_buy_done)

        # A warehouse user may read the package without being invited into a
        # private project. The additional columns must neither crash nor leak.
        viewer = self.env["res.users"].create({
            "name": "E2E Beschaffungs-Dashboard Lager",
            "login": "e2e-dashboard-lager@example.invalid",
            "company_id": self.env.company.id,
            "company_ids": [Command.set([self.env.company.id])],
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("sab_project.group_sab_warehouse").id,
            ])],
        })
        with self.assertRaises(AccessError):
            order_queue.with_user(viewer).sab_procurement_worklist(query=package.procurement_reference, sort="oldest")
        with self.assertRaises(AccessError):
            package.with_user(viewer).action_sab_open_uncovered_worklist()
        with self.assertRaises(AccessError):
            package.with_user(viewer).action_sab_review_worklist_scope()
        columns = ["sab_dashboard_project_reference", "sab_dashboard_project_name"]
        self.project.write({"privacy_visibility": "employees"})
        visible = package.with_user(viewer).read(columns)[0]
        self.assertEqual(visible[columns[0]], self.project.sab_project_reference)
        self.assertEqual(visible[columns[1]], self.project.name)
        self.project.write({"privacy_visibility": "followers"})
        self.assertFalse(self.project.with_user(viewer).has_access("read"))
        restricted = package.with_user(viewer).with_context(lang="en_US").read(columns)[0]
        self.assertFalse(restricted[columns[0]])
        self.assertEqual(restricted[columns[1]], "Projekt nicht lesbar")

    def test_03_production_document_selection_and_direct_print_are_reachable(self):
        production_action = self.cabinet_bom.action_create_production_order()
        production = self.env["sab.production.order"].browse(
            production_action["res_id"]
        )
        production.action_prepare_production_documents()
        self.assertTrue(production.document_ids)

        print_action = production.action_open_production_print_wizard()
        self.assertEqual(print_action["res_model"], "sab.production.print.wizard")
        self.assertEqual(print_action["target"], "new")

        print_context = dict(print_action.get("context", {}))
        print_context.update(
            {
                "active_id": production.id,
                "default_production_order_id": production.id,
            }
        )
        Wizard = self.env["sab.production.print.wizard"].with_context(
            print_context
        )
        values = Wizard.default_get(["production_order_id", "line_ids"])
        wizard = Wizard.create(values)
        self.assertEqual(len(wizard.line_ids), 1)
        wizard.line_ids.write(
            {
                "print_run_card": True,
                "print_production_test": True,
                "print_final_inspection": True,
                "print_nameplate": True,
            }
        )
        report_action = wizard.action_print_selected()
        self.assertEqual(report_action["type"], "ir.actions.client")
        self.assertEqual(report_action["tag"], "sab_production_multi_print")
        jobs = report_action["params"]["jobs"]
        self.assertEqual(len(jobs), 4)
        self.assertEqual(
            {job["action"]["context"]["active_id"] for job in jobs},
            set(wizard._selected_documents().ids),
        )
        self.assertTrue(
            all(job["action"]["type"] == "ir.actions.report" for job in jobs)
        )

        run_card = production.document_ids.filtered(
            lambda document: document.document_type == "run_card"
        )[:1]
        self.assertTrue(run_card)
        direct_action = run_card.action_print_document()
        self.assertEqual(direct_action["type"], "ir.actions.report")
