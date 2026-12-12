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
