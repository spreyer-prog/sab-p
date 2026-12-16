from odoo.exceptions import ValidationError

from .test_standard_purchase_selection_and_supplier_choice import (
    TestSabStandardPurchaseSelectionAndSupplierChoice,
)


class TestSabNativePurchaseCompanyScope(TestSabStandardPurchaseSelectionAndSupplierChoice):
    test_only_explicitly_selected_requirement_is_ordered = None
    test_multiple_suppliers_require_explicit_choice = None
    test_draft_purchase_proposal_accepts_manual_product_and_text_lines = None
    test_native_creation_rechecks_selected_supplier_article = None
    test_native_description_uses_selected_supplier_not_inherited_context = None

    def _assert_company_rejection(self, requirements, context):
        before = requirements.read(["odoo_purchase_line_id", "quantity_to_order", "state"])
        orders_before = self.env["purchase.order"].search_count([("sab_is_suite_order", "=", True)])
        selected = requirements.with_context(**context)
        for method in ("action_create_standard_purchase_orders_from_selection",
                       "action_create_standard_purchase_orders"):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                getattr(selected, method)()
            requirements.invalidate_recordset()
            self.assertEqual(requirements.read(["odoo_purchase_line_id", "quantity_to_order", "state"]), before)
            self.assertEqual(self.env["purchase.order"].search_count([("sab_is_suite_order", "=", True)]), orders_before)

    def test_foreign_active_company_rejected_before_supplier_dialog_or_order(self):
        requirements = self._create_released_requirements()
        original = self.env.company
        other = self.env["res.company"].create({"name": "SAB RFQ company guard B"})
        context = {"allowed_company_ids": [other.id, original.id]}
        self.assertEqual(requirements.with_context(**context).env.company, other)
        self._assert_company_rejection(requirements, context)

    def test_foreign_default_rejected_and_valid_company_order_preserved(self):
        requirement = self._create_released_requirements()[1]
        company = self.env.company
        other = self.env["res.company"].create({"name": "SAB RFQ context default B"})
        self._assert_company_rejection(requirement, {"default_company_id": other.id})
        action = requirement.with_context(default_company_id=company.id).action_create_standard_purchase_orders_from_selection()
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.company_id, company)
        self.assertEqual(order.picking_type_id.warehouse_id.company_id, company)
        self.assertEqual(order.order_line.sab_purchase_requirement_id, requirement)
        self.assertEqual(order.order_line.product_qty, 3.0)

    def test_native_supplierinfo_keeps_company_price_rows(self):
        requirement = self._create_released_requirements()[1]
        article = self.supplier_a_product_b
        company = self.env.company
        other = self.env["res.company"].create({"name": "SAB RFQ supplierinfo company B"})
        # The article and vendor are shared synthetic master data.
        product = article.odoo_product_id
        product.product_tmpl_id.sudo().write({"company_id": False})
        article.supplier_id.partner_id.sudo().write({"company_id": False})
        article._sab_sync_supplierinfo()
        first = article.odoo_supplierinfo_id.sudo()
        self.assertEqual(first.company_id, company)
        tracked = ["company_id", "currency_id", "partner_id", "product_id",
                   "product_code", "price"]
        before = first.read(tracked)

        scoped = article.sudo().with_company(other)
        scoped._sab_sync_supplierinfo()
        article.invalidate_recordset(["odoo_supplierinfo_id"])
        second = article.odoo_supplierinfo_id.sudo()
        self.assertNotEqual(first, second)
        self.assertEqual(second.company_id, other)
        self.assertEqual(first.read(tracked), before)
        second_before = second.read(tracked)

        # The shared article must remain selectable in A even when its
        # last-synchronized pointer currently references B. This is read-only.
        assignment = self.env["sab.supplier.assignment.wizard"]
        self.assertIn(article, assignment._candidates(product, company))
        self.assertEqual(article.odoo_supplierinfo_id, second)
        self.assertEqual(first.read(tracked), before)
        self.assertEqual(second.read(tracked), second_before)

        # The actual native RFQ path must find the original company row again.
        action = requirement.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(action["res_model"], "purchase.order")
        order = self.env["purchase.order"].browse(action["domain"][0][2])
        article.invalidate_recordset(["odoo_supplierinfo_id"])
        self.assertEqual(article.odoo_supplierinfo_id, first)
        self.assertEqual(second.read(tracked), second_before)
        self.assertEqual(order.company_id, company)
        self.assertEqual(order.order_line.product_qty, 3.0)
        self.assertEqual(order.order_line.price_unit, 20.0)
        self.assertEqual(order.order_line.sab_purchase_requirement_id, requirement)
        self.assertEqual(order.order_line.name.splitlines()[-1], "Lieferanten-Art.-Nr.: A-PB")
        domain = [
            ("partner_id", "=", article.supplier_id.partner_id.id),
            ("product_id", "=", product.id),
            ("product_code", "=", article.supplier_article_number),
            ("company_id", "in", [company.id, other.id]),
        ]
        self.assertEqual(self.env["product.supplierinfo"].sudo().search_count(domain), 2)

    def test_native_supplierinfo_reference_collision_and_wrong_pointer(self):
        requirement = self._create_released_requirements()[1]
        article = self.supplier_a_product_b
        company = self.env.company
        article._sab_sync_supplierinfo()
        original = article.odoo_supplierinfo_id.sudo()
        other_product = self.supplier_a_product_a.odoo_supplierinfo_id.sudo()
        values = article._sab_supplierinfo_values()
        occupied = self.env['product.supplierinfo'].sudo().create({
            **values, 'product_code': 'SYN-OCCUPIED-PB', 'price': 91.0,
        })
        tier = self.env['product.supplierinfo'].sudo().create({
            **values, 'min_qty': 50.0, 'price': 17.0,
        })
        tracked = ['company_id', 'partner_id', 'product_id', 'product_code', 'price', 'min_qty']
        rows = original | other_product | occupied | tier
        before = rows.read(tracked)

        # Existing exact link remains usable even with a separate native tier.
        self.assertIn(article, self.env['sab.supplier.assignment.wizard']._candidates(
            article.odoo_product_id, company))
        article._sab_sync_supplierinfo()
        self.assertEqual(rows.read(tracked), before)
        with self.assertRaisesRegex(ValidationError, 'widersprüchliche'), self.env.cr.savepoint():
            article.write({'supplier_article_number': 'SYN-OCCUPIED-PB'})
        article.invalidate_recordset()
        rows.invalidate_recordset()
        self.assertEqual(article.supplier_article_number, 'A-PB')
        self.assertEqual(rows.read(tracked), before)

        # Deliberately corrupt only a synthetic pointer, not a historical order.
        scoped = article.with_context(skip_sab_supplierinfo_sync=True)
        scoped.write({'odoo_supplierinfo_id': other_product.id})
        self.assertNotIn(article, self.env['sab.supplier.assignment.wizard']._candidates(
            article.odoo_product_id, company))
        order_model = self.env['purchase.order']
        order_count = order_model.search_count([('sab_is_suite_order', '=', True)])
        with self.assertRaisesRegex(ValidationError, 'anderen Lieferanten oder Artikel'), self.env.cr.savepoint():
            requirement.action_create_standard_purchase_orders()
        self.assertEqual(order_model.search_count([('sab_is_suite_order', '=', True)]), order_count)
        self.assertFalse(requirement.odoo_purchase_line_id)
        rows.invalidate_recordset()
        self.assertEqual(rows.read(tracked), before)

        scoped.write({'odoo_supplierinfo_id': original.id})
        action = requirement.action_create_standard_purchase_orders()
        order = order_model.browse(action['domain'][0][2])
        self.assertEqual(len(order.order_line), 1)
        self.assertEqual(order.order_line.price_unit, 20.0)
        self.assertEqual(order.order_line.product_qty, 3.0)
        self.assertEqual(order.order_line.sab_purchase_requirement_id, requirement)
        self.assertEqual(order.order_line.name.splitlines()[-1], 'Lieferanten-Art.-Nr.: A-PB')
        rows.invalidate_recordset()
        self.assertEqual(rows.read(tracked), before)
