from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestPurchaseSignalLineRevision(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({'name': 'Ampel Test Lieferant'})
        cls.product = cls.env['product.product'].create({'name': 'Ampel Test Artikel', 'type': 'service'})
        cls.order = cls.env['purchase.order'].create({'partner_id': cls.vendor.id})

    def _line(self, **vals):
        return self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'product_id': self.product.id,
            'name': self.product.name, 'product_qty': 1.0,
            'product_uom_id': self.product.uom_id.id, 'price_unit': 10.0,
            'date_planned': fields.Datetime.now(), **vals,
        })

    def test_quantity_restoration_and_no_op(self):
        line = self._line()
        self.assertEqual(line.sab_purchase_line_revision, 1)
        line.write({'product_qty': 2.0})
        self.assertEqual(line.sab_purchase_line_revision, 2)
        line.write({'product_qty': 1.0})
        self.assertEqual(line.sab_purchase_line_revision, 3)
        line.write({'product_qty': 1.0, 'name': 'Text geändert'})
        self.assertEqual(line.sab_purchase_line_revision, 3)

    def test_revision_is_not_client_writable(self):
        line = self._line(sab_purchase_line_revision=999)
        self.assertEqual(line.sab_purchase_line_revision, 1)
        with self.assertRaises(AccessError):
            line.sudo().with_context(sab_purchase_signal_revision=True).write({'sab_purchase_line_revision': 999})
        self.assertEqual(line.sab_purchase_line_revision, 1)

    def test_multi_record_edit_has_individual_revisions(self):
        first, second = self._line(), self._line()
        first.write({'product_qty': 2.0})
        (first | second).write({'product_qty': 3.0})
        self.assertEqual(first.sab_purchase_line_revision, 3)
        self.assertEqual(second.sab_purchase_line_revision, 2)
