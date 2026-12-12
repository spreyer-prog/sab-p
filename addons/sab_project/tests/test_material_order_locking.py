"""Native ordering must refresh decisions after acquiring material-edit locks.

These tests need Odoo + PostgreSQL. SQL writes model a committed update that
the action's ORM cache has not seen; they do not claim to test two live workers.
"""
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase


class TestMaterialOrderLocking(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Native ordering lock customer'})
        cls.project = cls.env['project.project'].create({'name': 'Native ordering lock project'})
        cls.product = cls.env['sab.product'].create({
            'name': 'Native ordering lock material', 'price_mode': 'fixed', 'fixed_purchase_price': 10,
        })
        cls.item = cls.env['sab.calculation.item'].create({
            'name': 'Native ordering lock item', 'quotation_text': 'Material',
            'product_line_ids': [Command.create({'product_id': cls.product.id, 'quantity': 2, 'unit': 'pcs'})],
        })
        supplier = cls.env['sab.supplier'].create({'name': 'Native ordering lock supplier'})
        cls.supplier_product = cls.env['sab.supplier.product'].create({
            'supplier_id': supplier.id, 'product_id': cls.product.id,
            'supplier_article_number': 'NATIVE-LOCK', 'purchase_price': 10,
        })

    def _requirement(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'sab_project_id': self.project.id,
            'sab_calculation_source': 'schematic',
        })
        Line = self.env['sab.offer.calculation.line']
        Line.create({'order_id': order.id, 'line_type': 'cabinet', 'description': 'UV1', 'sequence': 10})
        Line.create({'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 3, 'sequence': 20})
        Line.create({'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': 30})
        order.action_sab_release_offer()
        order.write({'state': 'sale'})
        order.action_generate_sab_cabinet_boms()
        cabinet = order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet')
        cabinet.line_ids.supplier_product_id = self.supplier_product
        cabinet.action_release()
        wizard = self.env['sab.procurement.package.wizard'].create({
            'order_id': order.id, 'sab_cabinet_first': True,
            'cabinet_bom_ids': [Command.set(cabinet.ids)],
        })
        package = self.env['sab.project.bom'].browse(wizard.action_create_procurement_package()['res_id'])
        package.action_release_for_purchase()
        return package.purchase_requirement_ids

    def test_native_entries_use_refreshed_quantity_and_reviewed_price(self):
        for action in ('action_create_standard_purchase_orders',
                       'action_create_standard_purchase_orders_from_selection'):
            with self.subTest(action=action):
                requirement = self._requirement()
                self.assertEqual((requirement.quantity_to_order, requirement.unit_purchase_price), (6, 10))
                self.env.flush_all()
                # Keep the pre-existing ORM cache intentionally stale. The
                # ordering boundary must refresh it after obtaining its locks.
                self.env.cr.execute(
                    'UPDATE sab_purchase_requirement SET quantity_to_order = %s, unit_purchase_price = %s WHERE id = %s',
                    [4, 13, requirement.id],
                )
                getattr(requirement, action)()
                self.assertEqual(requirement.odoo_purchase_order_id.state, 'draft')
                self.assertEqual(requirement.odoo_purchase_line_id.product_qty, 4)
                self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 13)

    def test_native_entries_reject_requirement_cancelled_after_prefetch(self):
        for action in ('action_create_standard_purchase_orders',
                       'action_create_standard_purchase_orders_from_selection'):
            with self.subTest(action=action):
                requirement = self._requirement()
                self.assertEqual(requirement.state, 'open')
                self.env.flush_all()
                self.env.cr.execute('UPDATE sab_purchase_requirement SET state = %s WHERE id = %s',
                                    ['cancel', requirement.id])
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    getattr(requirement, action)()
                self.assertFalse(requirement.odoo_purchase_line_id)
