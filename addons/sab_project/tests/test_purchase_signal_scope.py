from decimal import Decimal

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase

from ..models.sab_purchase_signal_storage import encode_key


class TestPurchaseSignalScope(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({'name': 'Ampel Geltungsbereich Lieferant'})
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.pack = cls.env['uom.uom'].create({
            'name': 'Ampel 6er-Pack', 'relative_uom_id': cls.unit.id, 'relative_factor': 6,
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Ampel Geltungsbereich', 'type': 'service', 'uom_id': cls.unit.id,
        })
        cls.order = cls.env['purchase.order'].create({'partner_id': cls.vendor.id})

    def _line(self, quantity=1, uom=None):
        return self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'product_id': self.product.id,
            'name': self.product.name, 'product_qty': quantity,
            'product_uom_id': (uom or self.unit).id, 'price_unit': 10,
            'date_planned': fields.Datetime.now(),
        })

    def test_green_and_yellow_boundary(self):
        line = self._line(2, self.pack)
        self.assertIsNone(line._sab_current_signal_scope())
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 12})
        self.assertIsNone(line._sab_current_signal_scope())
        line.write({'product_qty': 3})
        key = line._sab_current_signal_scope()
        self.assertEqual(key[8:12], (Decimal('3'), Decimal('18'), 'yellow', Decimal('12')))
        self.assertEqual(key[:6], (self.order.company_id.id, self.order.id, line.id,
                                   self.product.id, self.pack.id, self.unit.id))

    def test_red_and_changed_revision(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        line = self._line()
        old = encode_key(line._sab_current_signal_scope())
        line.write({'product_qty': 2})
        line.write({'product_qty': 1})
        self.assertNotEqual(old, encode_key(line._sab_current_signal_scope()))
        self.assertEqual(line._sab_current_signal_scope()[10], 'red')

    def test_text_line_and_invalid_quantity(self):
        note = self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'display_type': 'line_note', 'name': 'Hinweis',
        })
        self.assertIsNone(note._sab_current_signal_scope())
        line = self._line(0)
        with self.assertRaises(ValidationError):
            line._sab_current_signal_scope()

    def test_v2_scope_contains_order_revision_and_both_chains(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        line = self._line(2, self.pack)
        key = line._sab_current_signal_scope()
        self.assertEqual(key[12:], (self.order.sab_purchase_order_revision,
                                   self.pack._sab_signal_revision_chain(),
                                   self.unit._sab_signal_revision_chain()))
        self.assertIn('sab-purchase-signal-v2', encode_key(key))

    def test_ancestor_factor_restoration_invalidates_v2_scope(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        case = self.env['uom.uom'].create({
            'name': 'Ampel Karton', 'relative_uom_id': self.pack.id, 'relative_factor': 4,
        })
        line = self._line(2, case)
        original = line._sab_current_signal_scope()
        self.pack.write({'relative_factor': 8})
        self.assertNotEqual(original, line._sab_current_signal_scope())
        self.pack.write({'relative_factor': 6})
        restored = line._sab_current_signal_scope()
        self.assertEqual(original[:12], restored[:12])
        self.assertNotEqual(encode_key(original), encode_key(restored))

    def test_locked_scope_batch_refreshes_and_preserves_notes(self):
        line = self._line(2, self.pack)
        note = self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'display_type': 'line_note', 'name': 'Hinweis',
        })
        batch = line | note
        self.assertEqual(batch._sab_locked_signal_scopes(), {line.id: None, note.id: None})
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'red'})
        original = batch._sab_locked_signal_scopes()
        self.assertEqual(original[line.id], line._sab_current_signal_scope())
        self.assertIsNone(original[note.id])
        self.pack.write({'relative_factor': 8})
        changed = batch._sab_locked_signal_scopes()
        self.assertNotEqual(original[line.id], changed[line.id])
        self.assertEqual(changed[line.id], line._sab_current_signal_scope())

    def test_locked_scope_invalid_quantity_and_empty_batch(self):
        self.assertEqual(self.env['purchase.order.line']._sab_locked_signal_scopes(), {})
        line = self._line(0)
        with self.assertRaises(ValidationError):
            line._sab_locked_signal_scopes()

    def test_complete_order_groups_include_all_products_and_notes(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 10})
        first = self._line(1, self.pack)
        second = self._line(6)
        self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'display_type': 'line_note', 'name': 'Hinweis',
        })
        other = self.env['purchase.order'].create({'partner_id': self.vendor.id})
        self._line(9).write({'order_id': other.id})
        groups = (self.order | other)._sab_locked_signal_groups()
        key = (self.order.company_id.id, self.order.id, self.product.id)
        self.assertEqual(groups[key].total, 12)
        self.assertEqual(groups[key].line_ids, tuple(sorted((first.id, second.id))))
        self.assertEqual(groups[key].required_role, 'purchasing_manager')
        other_key = (other.company_id.id, other.id, self.product.id)
        self.assertIsNone(groups[other_key].required_role)
        second.write({'product_qty': 4})
        self.assertIsNone(self.order._sab_locked_signal_groups()[key].required_role)

    def test_complete_order_groups_empty_and_invalid_quantity(self):
        self.assertEqual(self.order._sab_locked_signal_groups(), {})
        self.assertEqual(self.env['purchase.order']._sab_locked_signal_groups(), {})
        self._line(0)
        with self.assertRaises(ValidationError):
            self.order._sab_locked_signal_groups()

    def test_group_key_uses_membership_revision_even_after_restoration(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 10})
        self._line(1, self.pack)
        self._line(6)
        identity = (self.order.company_id.id, self.order.id, self.product.id)
        groups, keys = self.order._sab_locked_signal_group_snapshot()
        original = keys[identity]
        self.assertEqual(groups[identity].total, 12)
        self.assertEqual(original[0], 'purchasing_manager')
        self.assertEqual(keys, self.order._sab_locked_signal_group_keys())
        note = self.env['purchase.order.line'].create({
            'order_id': self.order.id, 'display_type': 'line_note', 'name': 'Hinweis',
        })
        self.assertNotEqual(original, self.order._sab_locked_signal_group_keys()[identity])
        note.unlink()
        restored_groups, restored_keys = self.order._sab_locked_signal_group_snapshot()
        self.assertEqual(groups, restored_groups)
        self.assertNotEqual(original, restored_keys[identity])

    def test_group_key_uses_all_lines_and_quantity_revisions(self):
        self.product.product_tmpl_id.write({'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 10})
        first = self._line(6)
        second = self._line(6)
        original = self.order._sab_locked_signal_group_keys()
        self.assertTrue(original)
        first.write({'product_qty': 5})
        second.write({'product_qty': 7})
        self.assertNotEqual(original, self.order._sab_locked_signal_group_keys())
        first.write({'product_qty': 6})
        second.write({'product_qty': 6})
        self.assertNotEqual(original, self.order._sab_locked_signal_group_keys())
        second.write({'product_qty': 4})
        self.assertEqual(self.order._sab_locked_signal_group_keys(), {})
