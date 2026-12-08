from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user


class TestPurchaseSignalRequest(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.buyer = new_test_user(cls.env, login='signal_audit_buyer', groups='sab_project.group_sab_purchasing')
        cls.manager = new_test_user(cls.env, login='signal_audit_manager', groups='sab_project.group_sab_purchasing_manager')
        cls.director = new_test_user(cls.env, login='signal_audit_director', groups='sab_project.group_sab_management')
        cls.vendor = cls.env['res.partner'].create({'name': 'Ampel Antrag Lieferant'})
        cls.product = cls.env['product.product'].create({'name': 'Ampel Antrag Artikel', 'type': 'service'})
        cls.order = cls.env['purchase.order'].create({'partner_id': cls.vendor.id})

    def _line(self, signal):
        self.product.product_tmpl_id.write({'sab_purchase_signal': signal, 'sab_purchase_max_quantity': 1})
        return self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'product_id': self.product.id,
            'name': self.product.name, 'product_qty': 2,
            'product_uom_id': self.product.uom_id.id, 'price_unit': 10,
            'date_planned': fields.Datetime.now(),
        })

    def _request(self, line, reason='Ersatzbedarf'):
        return self.env['sab.purchase.signal.request'].with_user(self.buyer)._sab_create_signal_request(line.id, reason)

    def test_request_snapshot_and_generic_crud_protection(self):
        line = self._line('yellow')
        record = self._request(line, '  Ersatzbedarf  ').sudo()
        self.assertEqual(record.requested_by_uid, self.buyer.id)
        self.assertEqual(record.line_snapshot_id, line.id)
        self.assertEqual(record.reason, 'Ersatzbedarf')
        self.assertEqual(record.state, 'pending')
        self.assertTrue(record.requested_at)
        with self.assertRaises(ValidationError):
            self._request(line)
        with self.assertRaises(AccessError):
            record.write({'state': 'approved'})
        with self.assertRaises(AccessError):
            record.create({'reason': 'Falsch'})
        with self.assertRaises(AccessError):
            record.unlink()

    def test_red_requires_management_and_decision_is_terminal(self):
        record = self._request(self._line('red'))
        with self.assertRaises(AccessError):
            record.with_user(self.manager)._sab_decide_signal_request('approved')
        record.with_user(self.director)._sab_decide_signal_request('approved')
        self.assertEqual(record.sudo().state, 'approved')
        self.assertEqual(record.sudo().decided_by_uid, self.director.id)
        self.assertTrue(record.sudo().decided_at)
        with self.assertRaises(ValidationError):
            record.with_user(self.director)._sab_decide_signal_request('denied')

    def test_yellow_stale_request_and_missing_reason(self):
        line = self._line('yellow')
        with self.assertRaises(ValidationError):
            self._request(line, ' ')
        record = self._request(line)
        line.write({'product_qty': 3})
        with self.assertRaises(ValidationError):
            record.with_user(self.manager)._sab_decide_signal_request('approved')
        self.assertEqual(record.sudo().state, 'pending')
        fresh = self._request(line)
        fresh.with_user(self.manager)._sab_decide_signal_request('denied')
        self.assertEqual(fresh.sudo().state, 'denied')
