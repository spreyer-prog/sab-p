from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase


class TestSabStandardPurchaseSelectionAndSupplierChoice(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("sab_project.group_sab_purchasing").write(
            {"user_ids": [Command.link(cls.env.user.id)]}
        )
        cls.env.ref("sab_project.group_sab_purchase_approver").write(
            {"user_ids": [Command.link(cls.env.user.id)]}
        )

        cls.customer = cls.env["res.partner"].create({"name": "Kunde Einkauf Auswahl"})
        cls.project = cls.env["project.project"].create(
            {"name": "Projekt Einkauf Auswahl", "partner_id": cls.customer.id}
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.customer.id,
                "sab_project_id": cls.project.id,
                "sab_calculation_source": "schematic",
            }
        )

        cls.supplier_a = cls.env["sab.supplier"].create(
            {"name": "Lieferant Auswahl A", "supplier_number": "SEL-A"}
        )
        cls.supplier_b = cls.env["sab.supplier"].create(
            {"name": "Lieferant Auswahl B", "supplier_number": "SEL-B"}
        )

        cls.product_a = cls.env["sab.product"].create(
            {"name": "Produkt Auswahl A", "manufacturer_article_number": "SEL-PA"}
        )
        cls.product_b = cls.env["sab.product"].create(
            {"name": "Produkt Auswahl B", "manufacturer_article_number": "SEL-PB"}
        )

        cls.supplier_a_product_a = cls.env["sab.supplier.product"].create(
            {
                "supplier_id": cls.supplier_a.id,
                "product_id": cls.product_a.id,
                "supplier_article_number": "A-PA",
                "purchase_price": 10.0,
                "delivery_time_days": 3,
                "preferred": True,
            }
        )
        cls.supplier_a_product_b = cls.env["sab.supplier.product"].create(
            {
                "supplier_id": cls.supplier_a.id,
                "product_id": cls.product_b.id,
                "supplier_article_number": "A-PB",
                "purchase_price": 20.0,
                "delivery_time_days": 4,
                "preferred": True,
            }
        )
        cls.supplier_b_product_a = cls.env["sab.supplier.product"].create(
            {
                "supplier_id": cls.supplier_b.id,
                "product_id": cls.product_a.id,
                "supplier_article_number": "B-PA",
                "purchase_price": 9.0,
                "delivery_time_days": 6,
                "preferred": False,
            }
        )

    def _create_released_requirements(self):
        bom = self.env["sab.project.bom"].create(
            {
                "name": "STL Auswahl / GESAMT",
                "order_id": self.order.id,
                "project_id": self.project.id,
                "bom_scope": "total",
                "line_ids": [
                    Command.create(
                        {
                            "sequence": 10,
                            "product_id": self.product_a.id,
                            "odoo_product_id": self.product_a.odoo_product_id.id,
                            "quantity": 2.0,
                            "unit": "pcs",
                            "supplier_product_id": self.supplier_a_product_a.id,
                            "unit_purchase_price": 10.0,
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 20,
                            "product_id": self.product_b.id,
                            "odoo_product_id": self.product_b.odoo_product_id.id,
                            "quantity": 3.0,
                            "unit": "pcs",
                            "supplier_product_id": self.supplier_a_product_b.id,
                            "unit_purchase_price": 20.0,
                        }
                    ),
                ],
            }
        )
        bom.action_release()
        bom.write({"purchase_release_state": "released"})
        requirements = self.env["sab.purchase.requirement"]
        for line in bom.line_ids:
            requirements |= self.env["sab.purchase.requirement"].create(
                {"bom_line_id": line.id}
            )
        requirements._sab_prepare_order_quantities(force=True)
        return requirements.sorted("sequence")

    def test_supplier_master_sync_rolls_back_caught_errors(self):
        from unittest.mock import patch

        def fail_after_sync(model, method_name):
            original = getattr(type(model), method_name)

            def failing(records):
                original(records)
                records.env.flush_all()
                raise ValidationError('SAB synthetic supplier sync failure')

            return patch.object(type(model), method_name, failing)

        supplier = self.supplier_a
        partner = supplier.partner_id
        old_names = (supplier.name, partner.name)
        with fail_after_sync(supplier, '_sab_ensure_partner'):
            # No caller savepoint: the bridge must roll back caught errors.
            with self.assertRaisesRegex(ValidationError, 'SAB synthetic supplier sync failure'):
                supplier.write({'name': 'SAB synthetic changed supplier'})
            with self.assertRaisesRegex(ValidationError, 'SAB synthetic supplier sync failure'):
                self.env['sab.supplier'].create([
                    {'name': 'SAB synthetic atomic supplier 1', 'supplier_number': 'SAB-AT-S1'},
                    {'name': 'SAB synthetic atomic supplier 2', 'supplier_number': 'SAB-AT-S2'},
                ])
        self.env.flush_all()
        self.assertEqual((supplier.name, partner.name), old_names)
        self.assertFalse(self.env['sab.supplier'].sudo().search_count([
            ('supplier_number', 'in', ['SAB-AT-S1', 'SAB-AT-S2'])]))
        self.assertFalse(self.env['res.partner'].sudo().search_count([
            ('ref', 'in', ['SAB-AT-S1', 'SAB-AT-S2'])]))

        article = self.supplier_a_product_b
        info = article.odoo_supplierinfo_id.sudo()
        self.assertTrue(info)
        old_prices = (article.purchase_price, info.price)
        codes = ['SAB-AT-P1', 'SAB-AT-P2']
        extra_product = self.env['sab.product'].create({
            'name': 'SAB synthetic atomic extra product',
            'manufacturer_article_number': 'SAB-AT-PROD',
        })
        with fail_after_sync(article, '_sab_sync_supplierinfo'):
            with self.assertRaisesRegex(ValidationError, 'SAB synthetic supplier sync failure'):
                article.write({'purchase_price': 43.0})
            with self.assertRaisesRegex(ValidationError, 'SAB synthetic supplier sync failure'):
                self.env['sab.supplier.product'].create([
                    {'supplier_id': self.supplier_b.id, 'product_id': product.id,
                     'supplier_article_number': code, 'purchase_price': 17.0}
                    for code, product in zip(codes, (self.product_b, extra_product))
                ])
        self.env.flush_all()
        self.assertEqual((article.purchase_price, info.price), old_prices)
        self.assertFalse(self.env['sab.supplier.product'].sudo().search_count([
            ('supplier_article_number', 'in', codes)]))
        self.assertFalse(self.env['product.supplierinfo'].sudo().search_count([
            ('product_code', 'in', codes)]))

    def test_only_explicitly_selected_requirement_is_ordered(self):
        requirements = self._create_released_requirements()
        first, second = requirements[0], requirements[1]

        # Product A deliberately has two suppliers; select the unambiguous product B
        # to prove that an individual row can be ordered without touching the other.
        action = second.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(action["res_model"], "purchase.order")
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(len(order), 1)
        self.assertEqual(len(order.order_line), 1)
        self.assertEqual(order.order_line.sab_purchase_requirement_id, second)
        self.assertFalse(first.odoo_purchase_line_id)
        self.assertTrue(second.odoo_purchase_line_id)
        self.assertEqual(first.state, "open")

    def test_multiple_suppliers_require_explicit_choice(self):
        requirement = self._create_released_requirements()[0]
        action = requirement.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(action["type"], "ir.actions.act_window")
        self.assertEqual(action["res_model"], "sab.supplier.choice.wizard")

        Wizard = self.env["sab.supplier.choice.wizard"].with_context(
            **action["context"]
        )
        values = Wizard.default_get(["line_ids"])
        wizard = Wizard.create(values)
        self.assertEqual(len(wizard.line_ids), 1)
        wizard.line_ids.supplier_product_id = self.supplier_b_product_a

        purchase_action = wizard.action_continue()
        order = self.env["purchase.order"].browse(purchase_action["domain"][0][2])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.partner_id, self.supplier_b.partner_id)
        self.assertEqual(order.order_line.price_unit, 9.0)
        self.assertEqual(requirement.supplier_product_id, self.supplier_b_product_a)
        self.assertEqual(order.order_line.sab_supplier_article_number, "B-PA")
        self.assertEqual(order.order_line.name.splitlines()[-1], "Lieferanten-Art.-Nr.: B-PA")
        self.assertNotIn("A-PA", order.order_line.name)

    def test_draft_purchase_proposal_accepts_manual_product_and_text_lines(self):
        requirement = self._create_released_requirements()[1]
        action = requirement.action_create_standard_purchase_orders_from_selection()
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(order.state, "draft")

        section = self.env["purchase.order.line"].create(
            {
                "order_id": order.id,
                "display_type": "line_section",
                "name": "Manuelle Zusatzpositionen",
            }
        )
        note = self.env["purchase.order.line"].create(
            {
                "order_id": order.id,
                "display_type": "line_note",
                "name": "Freie Bestelltextzeile",
            }
        )
        manual = self.env["purchase.order.line"].create(
            {
                "order_id": order.id,
                "product_id": self.product_a.odoo_product_id.id,
                "name": "Manuell ergänzter Lagerartikel",
                "product_qty": 1.0,
                "product_uom_id": self.product_a.odoo_product_id.uom_po_id.id,
                "price_unit": 12.5,
                "date_planned": fields.Datetime.now(),
            }
        )

        self.assertIn(section, order.order_line)
        self.assertIn(note, order.order_line)
        self.assertIn(manual, order.order_line)
        self.assertFalse(manual.sab_purchase_requirement_id)
        self.assertEqual(manual.price_unit, 12.5)

    def test_native_creation_rechecks_selected_supplier_article(self):
        requirements = self._create_released_requirements()
        article = self.supplier_a_product_b.with_context(skip_sab_supplierinfo_sync=True)
        self.assertEqual(requirements[1].supplier_product_id, article)
        today = fields.Date.today()
        orders = self.env["purchase.order"]
        domain = [("sab_is_suite_order", "=", True)]
        count = orders.search_count(domain)
        tracked = ["odoo_purchase_line_id", "quantity_to_order", "state"]
        before = requirements.read(tracked)
        cases = [
            ("active", False, True, "inaktiv"),
            ("valid_from", today + timedelta(days=1), False, "nicht aktuell gültig"),
            ("valid_until", today - timedelta(days=1), False, "nicht aktuell gültig"),
            ("supplier_article_number", "A-PB\nLieferanten-Art.-Nr.: 1", "A-PB", "Lieferantenartikelnummer"),
            ("odoo_product_id", self.product_a.odoo_product_id.id,
             self.product_b.odoo_product_id.id, "gehört nicht"),
        ]
        for field, invalid, original, message in cases:
            with self.subTest(field=field):
                article.write({field: invalid})
                try:
                    with self.assertRaisesRegex(ValidationError, message), self.env.cr.savepoint():
                        requirements.action_create_standard_purchase_orders()
                    requirements.invalidate_recordset()
                    self.assertEqual(requirements.read(tracked), before)
                    self.assertEqual(orders.search_count(domain), count)
                finally:
                    article.write({field: original})
        # A previously selected source can be archived after the selection.
        for source in (article.supplier_id, article.supplier_id.partner_id,
                       requirements[1].odoo_product_id):
            with self.subTest(model=source._name):
                source.write({"active": False})
                try:
                    with self.assertRaisesRegex(ValidationError, "inaktiv"), self.env.cr.savepoint():
                        requirements.action_create_standard_purchase_orders()
                    self.assertEqual(orders.search_count(domain), count)
                    self.assertFalse(requirements.mapped("odoo_purchase_line_id"))
                finally:
                    source.write({"active": True})
        requirements.invalidate_recordset()
        self.assertEqual(requirements.read(tracked), before)
        company_currency = self.env.company.currency_id
        foreign = self.env.ref('base.USD') if company_currency != self.env.ref('base.USD') else self.env.ref('base.EUR')
        foreign.active = True
        partner = self.supplier_a.partner_id.with_company(self.env.company)
        old_currency = partner.property_purchase_currency_id
        try:
            partner.property_purchase_currency_id = foreign
            # No caller savepoint: the real RFQ action must restore the batch.
            with self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
                requirements.action_create_standard_purchase_orders()
            self.assertEqual(orders.search_count(domain), count)
            self.assertEqual(requirements.read(tracked), before)
        finally:
            partner.property_purchase_currency_id = old_currency
        # Both selected lines can be ordered normally after correcting the source.
        # A foreign context default must not re-label reviewed company EK.
        action = requirements.with_context(default_currency_id=foreign.id).action_create_standard_purchase_orders()
        order = orders.browse(action["domain"][0][2])
        self.assertEqual(order.currency_id, company_currency)
        self.assertEqual(sorted(order.order_line.mapped('price_unit')), [10.0, 20.0])
        self.assertEqual(len(order), 1)
        self.assertEqual(len(order.order_line), 2)
        self.assertEqual(set(order.order_line.mapped("sab_supplier_article_number")),
                         {"A-PA", "A-PB"})

    def test_native_description_uses_selected_supplier_not_inherited_context(self):
        requirement = self._create_released_requirements()[0]
        foreign = self.supplier_b_product_a.odoo_supplierinfo_id
        self.assertTrue(foreign)
        action = requirement.with_context(
            partner_id=self.supplier_b.partner_id.id, seller_id=foreign.id,
        ).action_create_standard_purchase_orders()
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(order.partner_id, self.supplier_a.partner_id)
        self.assertEqual(len(order.order_line), 1)
        line = order.order_line
        self.assertEqual(line.sab_supplier_product_id, self.supplier_a_product_a)
        self.assertEqual(line.sab_supplier_article_number, "A-PA")
        self.assertEqual(line.sab_ordered_supplier_article_number, "A-PA")
        self.assertEqual(line.name.splitlines()[-1], "Lieferanten-Art.-Nr.: A-PA")
        self.assertEqual(line.name.count("Lieferanten-Art.-Nr.:"), 1)
        self.assertNotIn("B-PA", line.name)

    def test_pending_order_rejects_supplier_header_drift_before_dispatch_and_approval(self):
        requirement = self._create_released_requirements()[1]
        action = requirement.action_create_standard_purchase_orders_from_selection()
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        line = order.order_line
        original_name = line.name
        original_partner = order.partner_id
        currency = order.company_id.currency_id
        foreign = self.env.ref('base.USD') if currency != self.env.ref('base.USD') else self.env.ref('base.EUR')
        foreign.active = True
        original_price = line.price_unit
        order.write({'currency_id': foreign.id})
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'), self.env.cr.savepoint():
            order._sab_check_open_order_dispatch()
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'), self.env.cr.savepoint():
            order.button_approve()
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        self.assertEqual(requirement.odoo_purchase_line_id, line)
        order.write({'currency_id': currency.id})
        line.write({'name': original_name, 'price_unit': original_price})
        order.write({"partner_id": self.supplier_b.partner_id.id})
        with self.assertRaisesRegex(ValidationError, "Lieferant der Bestellposition"), self.env.cr.savepoint():
            order._sab_check_open_order_dispatch()
        with self.assertRaisesRegex(ValidationError, "Lieferant der Bestellposition"), self.env.cr.savepoint():
            order.button_approve()
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.picking_ids)
        self.assertEqual(requirement.odoo_purchase_line_id, line)
        order.write({"partner_id": original_partner.id})
        line.write({"name": original_name})
        supplier = requirement.supplier_product_id.supplier_id
        for source in (supplier, supplier.partner_id):
            with self.subTest(model=source._name):
                source.write({"active": False})
                try:
                    with self.assertRaisesRegex(ValidationError, "inaktiv"), self.env.cr.savepoint():
                        order._sab_check_open_order_dispatch()
                    with self.assertRaisesRegex(ValidationError, "inaktiv"), self.env.cr.savepoint():
                        order.button_approve()
                    self.assertEqual(order.state, "draft")
                    self.assertFalse(order.picking_ids)
                    self.assertEqual(requirement.odoo_purchase_line_id, line)
                finally:
                    source.write({"active": True})
        order._sab_check_open_order_dispatch()
        order.button_approve()
        self.assertEqual(order.state, "purchase")

    def test_pending_order_rejects_wrong_or_changed_supplier_code(self):
        requirement = self._create_released_requirements()[1]
        action = requirement.action_create_standard_purchase_orders_from_selection()
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        line = order.order_line
        original_name = line.name
        line.write({"name": original_name + "\nLieferanten-Art.-Nr.: 1"})
        self.assertFalse(line.sab_ordered_supplier_article_number)
        line.write({"name": original_name.replace("A-PB", "1")})
        self.assertEqual(line.sab_ordered_supplier_article_number, "1")
        with self.assertRaisesRegex(ValidationError, "Lieferantenartikelnummer im Bestelltext"), self.env.cr.savepoint():
            order._sab_check_open_order_dispatch()
        with self.assertRaisesRegex(ValidationError, "Lieferantenartikelnummer im Bestelltext"), self.env.cr.savepoint():
            order.button_confirm()
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.picking_ids)
        line.write({"name": original_name})
        article = self.supplier_a_product_b.with_context(skip_sab_supplierinfo_sync=True)
        article.write({"supplier_article_number": "A-PB-NEW"})
        self.assertEqual(line.sab_supplier_article_number, "A-PB-NEW")
        self.assertEqual(line.sab_ordered_supplier_article_number, "A-PB")
        with self.assertRaisesRegex(ValidationError, "Lieferantenartikelnummer im Bestelltext"), self.env.cr.savepoint():
            order.button_approve()
        self.assertEqual(line.name, original_name)
        self.assertEqual(order.state, "draft")
        article.write({"supplier_article_number": "A-PB"})
        order.button_approve()
        self.assertEqual(order.state, "purchase")
        self.assertEqual(requirement.odoo_purchase_line_id, line)

    def test_pending_order_keeps_reference_unit_and_rejects_supplier_unit_drift(self):
        requirement = self._create_released_requirements()[1]
        action = requirement.action_create_standard_purchase_orders_from_selection()
        order = self.env['purchase.order'].browse(action['domain'][0][2])
        line = order.order_line
        product = line.product_id
        article = self.supplier_a_product_b.with_context(skip_sab_supplierinfo_sync=True)
        original_unit = product.uom_id
        original_values = (line.product_uom_id, line.product_qty, line.price_unit)
        self.assertEqual(original_unit, self.env.ref('uom.product_uom_unit'))
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        article.write({'unit': 'm'})
        article._sab_sync_product_uom()
        self.assertEqual(product.uom_id, original_unit)
        self.assertEqual((line.product_uom_id, line.product_qty, line.price_unit), original_values)
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit des Lieferantenartikels'), self.env.cr.savepoint():
            order._sab_check_open_order_dispatch()
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit des Lieferantenartikels'), self.env.cr.savepoint():
            order.button_approve()
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        self.assertEqual(requirement.odoo_purchase_line_id, line)
        article.write({'unit': 'pcs'})
        order.button_approve()
        self.assertEqual(order.state, 'purchase')
        self.assertTrue(order.picking_ids)
        self.assertEqual((line.product_uom_id, line.product_qty, line.price_unit), original_values)

    def test_native_creation_rejects_mismatched_unit_before_product_sync(self):
        requirements = self._create_released_requirements()
        article = self.supplier_a_product_b.with_context(skip_sab_supplierinfo_sync=True)
        original_unit = self.product_b.odoo_product_id.uom_id
        article.write({'unit': 'm'})
        before = self.env['purchase.order'].search_count([('sab_is_suite_order', '=', True)])
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheiten widersprüchlich'), self.env.cr.savepoint():
            requirements.action_create_standard_purchase_orders()
        self.assertEqual(self.product_b.odoo_product_id.uom_id, original_unit)
        self.assertFalse(requirements.mapped('odoo_purchase_line_id'))
        self.assertEqual(self.env['purchase.order'].search_count([('sab_is_suite_order', '=', True)]), before)
        article.write({'unit': 'pcs'})
        action = requirements.action_create_standard_purchase_orders()
        order = self.env['purchase.order'].browse(action['domain'][0][2])
        self.assertEqual(len(order.order_line), 2)
