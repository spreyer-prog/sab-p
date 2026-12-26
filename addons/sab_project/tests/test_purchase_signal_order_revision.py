from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestPurchaseSignalOrderRevision(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({'name': 'Ampel Bestellrevision Lieferant'})
        cls.first = cls.env.company
        cls.second = cls.env['res.company'].sudo().create({'name': 'Ampel Revisionsfirma'})
        cls.Order = cls.env['purchase.order'].sudo().with_context(
            allowed_company_ids=[cls.first.id, cls.second.id],
        )

    def _order(self, **vals):
        return self.Order.create({'partner_id': self.vendor.id, 'company_id': self.first.id, **vals})

    def test_company_restoration_and_no_op(self):
        order = self._order()
        self.assertEqual(order.sab_purchase_order_revision, 1)
        order.write({'company_id': self.second.id})
        self.assertEqual(order.sab_purchase_order_revision, 2)
        order.write({'company_id': self.first.id})
        self.assertEqual(order.sab_purchase_order_revision, 3)
        order.write({'company_id': self.first.id, 'partner_ref': 'Test'})
        self.assertEqual(order.sab_purchase_order_revision, 3)

    def test_revision_is_not_client_writable(self):
        order = self._order(sab_purchase_order_revision=99)
        self.assertEqual(order.sab_purchase_order_revision, 1)
        with self.assertRaises(AccessError):
            order.with_context(sab_purchase_signal_revision=True).write({'sab_purchase_order_revision': 99})
        self.assertEqual(order.sab_purchase_order_revision, 1)
        self.assertEqual(order.copy().sab_purchase_order_revision, 1)

    def test_multi_record_edit_has_individual_revisions(self):
        first, second = self._order(), self._order()
        first.write({'company_id': self.second.id})
        (first | second).write({'company_id': self.first.id})
        self.assertEqual(first.sab_purchase_order_revision, 3)
        self.assertEqual(second.sab_purchase_order_revision, 1)
