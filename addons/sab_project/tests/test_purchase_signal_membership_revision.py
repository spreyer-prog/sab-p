from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestPurchaseSignalMembershipRevision(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({'name': 'Ampel Mitgliedschaft Lieferant'})
        cls.product = cls.env['product.product'].create({'name': 'Ampel Mitgliedschaft Artikel', 'type': 'service'})
        cls.Order = cls.env['purchase.order']
        cls.Line = cls.env['purchase.order.line']

    def _order(self, **vals):
        return self.Order.create({'partner_id': self.vendor.id, **vals})

    def _values(self, **vals):
        return {'product_id': self.product.id, 'name': self.product.name,
                'product_qty': 1.0, 'product_uom_id': self.product.uom_id.id,
                'price_unit': 10.0, 'date_planned': fields.Datetime.now(), **vals}

    def test_create_delete_and_no_op(self):
        order = self._order()
        start = order.sab_purchase_membership_revision
        lines = self.Line.with_context(default_order_id=order.id).create([
            self._values(), self._values(),
        ])
        added = order.sab_purchase_membership_revision
        self.assertGreater(added, start)
        lines.write({'order_id': order.id})
        lines.write({'name': 'Text', 'product_qty': 2.0})
        self.assertEqual(order.sab_purchase_membership_revision, added)
        lines.unlink()
        self.assertGreater(order.sab_purchase_membership_revision, added)

    def test_move_restore_and_note(self):
        first, second = self._order(), self._order()
        note = self.Line.create({'order_id': first.id, 'display_type': 'line_note', 'name': 'Notiz'})
        before = (first.sab_purchase_membership_revision, second.sab_purchase_membership_revision)
        note.write({'order_id': second.id})
        moved = (first.sab_purchase_membership_revision, second.sab_purchase_membership_revision)
        self.assertTrue(all(new > old for old, new in zip(before, moved)))
        note.write({'order_id': first.id})
        restored = (first.sab_purchase_membership_revision, second.sab_purchase_membership_revision)
        self.assertTrue(all(new > old for old, new in zip(moved, restored)))

    def test_revision_is_not_client_writable(self):
        order = self._order(sab_purchase_membership_revision=999)
        self.assertEqual(order.sab_purchase_membership_revision, 1)
        with self.assertRaises(AccessError):
            order.sudo().with_context(sab_purchase_signal_revision=True).write({
                'sab_purchase_membership_revision': 999,
            })
        self.assertEqual(order.copy().sab_purchase_membership_revision, 1)

    def test_dispatch_snapshot_green_quantity_and_restore(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'green'})
        order = self._order()
        line = self.Line.create(self._values(order_id=order.id))
        keys, original = order._sab_locked_dispatch_signal_snapshot()
        self.assertEqual(keys, {})
        self.assertEqual(order._sab_locked_dispatch_signal_snapshot(), (keys, original))
        line.write({'product_qty': 2.0})
        keys, changed = order._sab_locked_dispatch_signal_snapshot()
        self.assertEqual(keys, {})
        self.assertNotEqual(changed, original)
        line.write({'product_qty': 1.0})
        self.assertNotIn(order._sab_locked_dispatch_signal_snapshot()[1], (original, changed))

    def test_dispatch_snapshot_empty_and_red_groups(self):
        order = self._order()
        keys, empty = order._sab_locked_dispatch_signal_snapshot()
        self.assertEqual(keys, {})
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        line = self.Line.create(self._values(order_id=order.id))
        keys, populated = order._sab_locked_dispatch_signal_snapshot()
        self.assertEqual(keys, order._sab_locked_signal_group_keys())
        self.assertEqual(len(keys), 1)
        self.assertNotEqual(populated, empty)
        line.unlink()
        keys, restored = order._sab_locked_dispatch_signal_snapshot()
        self.assertEqual(keys, {})
        self.assertNotIn(restored, (empty, populated))

    def test_dispatch_document_snapshot_price_note_and_header(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'green'})
        order = self._order()
        line = self.Line.create(self._values(order_id=order.id))
        note = self.Line.create({'order_id': order.id, 'display_type': 'line_note', 'name': 'Notiz'})
        keys, signal, original = order._sab_locked_dispatch_document_snapshot()
        self.assertEqual((keys, signal), order._sab_locked_dispatch_signal_snapshot())
        self.assertEqual(keys, {})
        self.assertEqual(len(original), 64)
        line.write({'price_unit': 12.5})
        new_keys, new_signal, priced = order._sab_locked_dispatch_document_snapshot()
        self.assertEqual((new_keys, new_signal), (keys, signal))
        self.assertNotEqual(priced, original)
        note.write({'name': 'Neuer Hinweis'})
        changed = order._sab_locked_dispatch_document_snapshot()[2]
        self.assertNotEqual(changed, priced)
        order.write({'partner_ref': 'Neue Referenz'})
        self.assertNotEqual(order._sab_locked_dispatch_document_snapshot()[2], changed)

    def test_dispatch_document_snapshot_empty_and_red(self):
        order = self._order()
        empty_keys, empty_signal, empty_doc = order._sab_locked_dispatch_document_snapshot()
        self.assertEqual(empty_keys, {})
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        self.Line.create(self._values(order_id=order.id))
        keys, signal, document = order._sab_locked_dispatch_document_snapshot()
        self.assertEqual((keys, signal), order._sab_locked_dispatch_signal_snapshot())
        self.assertEqual(len(keys), 1)
        self.assertNotEqual(signal, empty_signal)
        self.assertNotEqual(document, empty_doc)
