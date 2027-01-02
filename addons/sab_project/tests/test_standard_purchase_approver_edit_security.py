from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestSabStandardPurchaseApproverEditSecurity(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.purchasing_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Einkauf Änderungssperre",
                "login": "einkauf-aenderungssperre@example.invalid",
                "email": "einkauf-aenderungssperre@example.invalid",
                "mobile_access": False,
                "purchasing_access": True,
            }
        )
        cls.purchasing_profile.action_create_or_update_user()
        cls.purchasing_user = cls.purchasing_profile.user_id

        cls.approver_profile = cls.env["sab.employee.profile"].create(
            {
                "name": "Freigabe Änderungssperre",
                "login": "freigabe-aenderungssperre@example.invalid",
                "email": "freigabe-aenderungssperre@example.invalid",
                "mobile_access": False,
                "purchase_approval_access": True,
            }
        )
        cls.approver_profile.action_create_or_update_user()
        cls.approver_user = cls.approver_profile.user_id

        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Lieferant Änderungssperre",
                "supplier_rank": 1,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Prüfposition Änderungssperre",
                "type": "service",
                "purchase_ok": True,
                "sale_ok": False,
            }
        )

    def test_pure_approver_cannot_change_order_but_can_approve(self):
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "sab_is_suite_order": True,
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
        order.with_user(self.purchasing_user).button_confirm()
        self.assertEqual(order.state, "to approve")

        with self.assertRaises(AccessError):
            order.with_user(self.approver_user).write(
                {"partner_ref": "UNZULÄSSIGE ÄNDERUNG"}
            )
        with self.assertRaises(AccessError):
            order.order_line.with_user(self.approver_user).write(
                {"product_qty": 2.0}
            )

        order.with_user(self.approver_user).button_approve()
        self.assertEqual(order.state, "purchase")

    def _draft_order(self, suite=True):
        return self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "sab_is_suite_order": suite,
            "order_line": [(0, 0, self._line_values())],
        })

    def _line_values(self):
        return {
            "product_id": self.product.id,
            "name": self.product.display_name,
            "product_qty": 1.0,
            "product_uom_id": self.product.uom_id.id,
            "price_unit": 100.0,
            "date_planned": fields.Datetime.now(),
        }

    def test_context_cannot_grant_order_write_before_or_after_approval(self):
        order = self._draft_order()
        order.with_user(self.purchasing_user).button_confirm()
        forged = order.with_user(self.approver_user).with_context(
            sab_purchase_approval_transition=True)
        for values in ({"partner_ref": "FORGED"}, {"state": "purchase"},
                       {"sab_is_suite_order": False}):
            with self.assertRaises(AccessError):
                forged.write(values)
        self.assertEqual(order.state, "to approve")
        self.assertTrue(order.sab_is_suite_order)
        self.assertNotEqual(order.partner_ref, "FORGED")
        forged.button_approve()
        self.assertEqual(order.state, "purchase")
        with self.assertRaises(AccessError):
            forged.write({"partner_ref": "FORGED AFTER APPROVAL"})

    def test_pure_approver_cannot_create_suite_order_from_default_or_delete_draft(self):
        order = self._draft_order()
        model = self.env["purchase.order"].with_user(self.approver_user)
        with self.assertRaises(AccessError):
            model.with_context(default_sab_is_suite_order=True).create({
                "partner_id": self.vendor.id,
                "order_line": [(0, 0, self._line_values())],
            })
        with self.assertRaises(AccessError):
            order.with_user(self.approver_user).unlink()
        self.assertTrue(order.exists())

    def test_pure_approver_cannot_move_or_add_line_using_protected_destination(self):
        protected = self._draft_order()
        regular = self._draft_order(suite=False)
        model = self.env["purchase.order.line"].with_user(self.approver_user)
        with self.assertRaises(AccessError):
            model.with_context(default_order_id=protected.id).create(self._line_values())
        with self.assertRaises(AccessError):
            regular.order_line.with_user(self.approver_user).write({"order_id": protected.id})
        with self.assertRaises(AccessError):
            regular.with_user(self.approver_user).write({"sab_is_suite_order": True})
        self.assertEqual(len(protected.order_line), 1)
        self.assertEqual(len(regular.order_line), 1)
        self.assertFalse(regular.sab_is_suite_order)
