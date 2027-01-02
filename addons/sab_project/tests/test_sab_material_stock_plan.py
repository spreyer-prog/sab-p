"""Stock preview is read-only. The ordinary package release must reserve once."""
from odoo.tests.common import TransactionCase

from . import test_bom_material_control as fixture


class TestSabMaterialStockPlan(TransactionCase):
    order = fixture.TestMaterialControl.order
    cabinets = fixture.TestMaterialControl.cabinets
    package = fixture.TestMaterialControl.package
    receive = fixture.TestMaterialControl.receive

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Lagerbedarf Kunde'})
        cls.project = cls.env['project.project'].create({'name': 'Lagerbedarf Projekt', 'partner_id': cls.partner.id})
        cls.product = cls.env['sab.product'].create({
            'name': 'Lagerbedarf Artikel', 'price_mode': 'fixed', 'fixed_purchase_price': 1,
            'minimum_stock_quantity': 800})
        cls.item = cls.env['sab.calculation.item'].create({
            'name': 'Lagerbedarf', 'quotation_text': 'Lagerbedarf',
            'product_line_ids': [(0, 0, {'product_id': cls.product.id, 'quantity': 1, 'unit': 'pcs'})]})

    def test_preview_and_release_reserve_only_the_repeated_demand(self):
        self.receive(self.product, 1000)
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets.line_ids.write({'quantity': 250})
        package = self.package(order, cabinets)
        self.assertIn('1000', package.sab_material_stock_plan_html)
        before, = package._sab_material_stock_plan()
        self.assertEqual((before['demand'], before['free'], before['planned'],
                          before['free_after'], before['to_order']), (500, 1000, 500, 500, 0))
        self.assertFalse(package.purchase_requirement_ids)
        self.assertEqual(len(self.product.stock_movement_ids), 1)
        package.action_release_for_purchase()
        requirements = package.purchase_requirement_ids
        self.assertEqual(len(requirements), 2)
        self.assertEqual(sum(requirements.mapped('project_reserved_quantity')), 500)
        self.assertEqual(sum(requirements.mapped('quantity_to_order')), 0)
        self.assertFalse(any(requirements.mapped('include_minimum_stock_replenishment')))
        self.assertFalse(requirements.odoo_purchase_line_id)
        after, = package._sab_material_stock_plan()
        self.assertEqual((after['reserved'], after['free'], after['shortage'], after['to_order']), (500, 500, 0, 0))
        self.assertIn('Hier reserviert', package.sab_material_stock_plan_html)
        cabinet, = cabinets[0]._sab_material_stock_plan()
        self.assertEqual((cabinet['reserved'], cabinet['free'], cabinet['to_order']), (250, 500, 0))

    def test_stock_not_reused_for_another_cabinet(self):
        self.receive(self.product, 300)
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets.line_ids.write({'quantity': 250})
        package = self.package(order, cabinets)
        before, = package._sab_material_stock_plan()
        self.assertEqual((before['planned'], before['free_after'], before['to_order']), (300, 0, 200))
        package.action_release_for_purchase()
        after, = package._sab_material_stock_plan()
        self.assertEqual((after['reserved'], after['free'], after['to_order']), (300, 0, 200))
