"""Synthetic purchasing selections. Local records only, without supplier communication."""
from copy import deepcopy

from odoo.exceptions import AccessError, ValidationError
from odoo import fields
from odoo.fields import Command
from odoo.tests.common import TransactionCase

from . import test_material_supplier_selection as fixtures
from .material_purchase_test_security import restrict_sales_access


class TestSabPurchaseCostReview(TransactionCase):
    # Reuse the two-supplier fixture without inheriting the supplier test suite.
    _package = fixtures.TestMaterialSupplierSelection._package

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Kostenprüfung Kunde'})
        cls.project = cls.env['project.project'].create({
            'name': 'Kostenprüfung Projekt', 'partner_id': cls.customer.id,
        })
        def material(name, price):
            product = cls.env['sab.product'].create({
                'name': name, 'price_mode': 'fixed', 'fixed_purchase_price': price})
            supplier = cls.env['sab.supplier'].create({'name': 'Lieferant ' + name})
            article = cls.env['sab.supplier.product'].create({
                'supplier_id': supplier.id, 'product_id': product.id,
                'supplier_article_number': 'REV-' + name, 'purchase_price': price})
            return product, article

        cls.product, cls.current_supplier = material('A', 10)
        cls.other_product, cls.other_supplier = material('B', 17)
        cls.item = cls.env['sab.calculation.item'].create({
            'name': 'Kostenprüfung', 'quotation_text': 'Kostenprüfung',
            'product_line_ids': [Command.create({
                'product_id': cls.product.id, 'quantity': 2, 'unit': 'pcs',
            })],
        })

    def _review(self, selected):
        action = selected.action_sab_review_order_costs()
        self.assertEqual(action['res_model'], 'sab.purchase.cost.review')
        return selected.env[action['res_model']].browse(action['res_id'])

    def test_cost_review_separates_references_and_drafts_by_supplier(self):
        cabinet, package, requirements = self._package(quantity=8, second_product=True)
        frozen = deepcopy((cabinet.sab_material_baseline, cabinet.sab_material_release_rows))
        req = requirements.filtered(lambda r: r.supplier_product_id == self.current_supplier)
        req._sab_apply_supplier_costs({req.id: {
            'supplier_product_id': self.current_supplier.id, 'unit_purchase_price': 9}})
        review = self._review(package)
        self.assertFalse(requirements.odoo_purchase_line_id)
        for value in ('60,00', '114,00', '106,00', '46,00', '8,00', 'höher', 'niedriger'):
            self.assertIn(value, review.review_html)
        with self.assertRaises(AccessError):
            review.write({'selection': []})
        action = review.action_order()
        orders = requirements.odoo_purchase_order_id
        self.assertEqual(len(orders), 2)
        self.assertEqual(set(orders.mapped('state')), {'draft'})
        self.assertFalse(orders.picking_ids)
        self.assertEqual(self.env['purchase.order'].search(action['domain']), orders)
        self.assertIs(action['context']['sab_order_dashboard'], True)
        self.assertEqual(action['views'][0][0], self.env.ref('sab_project.view_sab_order_dashboard_list').id)
        self.assertEqual((cabinet.sab_material_baseline, cabinet.sab_material_release_rows), frozen)
        with self.assertRaises(ValidationError):
            review.action_order()

    def test_cost_review_preserves_selection_and_rejects_stale_quantity(self):
        _, package, requirements = self._package(second_product=True)
        buyer = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Bestellprüfung Einkauf', 'login': 'sab-review-purchaser',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sab_project.group_sab_purchasing').id])]})
        restrict_sales_access(self, buyer, package.order_id)
        req = requirements.filtered(lambda r: r.supplier_product_id == self.current_supplier)
        group = package.sab_material_group_ids.filtered(lambda g: req.bom_line_id in g.line_ids)
        review = self._review(group.with_user(buyer))
        req.write({'quantity_to_order': 3})
        with self.assertRaises(ValidationError):
            review.action_order()
        self.assertFalse(requirements.odoo_purchase_line_id)
        reviewed = self._review(req.with_user(buyer))
        self.assertIn('30,00', reviewed.review_html)
        reviewed.action_order()
        self.assertEqual(req.odoo_purchase_line_id.product_qty, 3)
        self.assertFalse((requirements - req).odoo_purchase_line_id)

    def test_cost_review_requires_release_and_never_guesses_supplier(self):
        _, package, _ = self._package(release_purchase=False)
        with self.assertRaises(ValidationError):
            package.action_sab_review_order_costs()
        _, missing, requirements = self._package(source_values={'supplier_product_id': False})
        action = missing.action_sab_review_order_costs()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        self.assertEqual(action['views'], [(self.env.ref('sab_project.view_sab_supplier_choice_wizard_form').id, 'form')])
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['context']['sab_requirement_ids'], requirements.ids)
        self.assertTrue(self.env[action['res_model']].browse(action['res_id']).review_only)
        self.assertFalse(requirements.odoo_purchase_line_id)

    def test_matrix_missing_supplier_after_production_order(self):
        cabinet, package, reqs = self._package(
            second_product=True, source_values={'supplier_product_id': False})
        order = package.order_id
        cabinet.action_create_production_order()
        frozen = deepcopy((cabinet.sab_material_baseline, cabinet.sab_material_release_rows))
        self.assertFalse(any(reqs.mapped('sab_commission_ready_qty')))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            package.action_sab_start_prepick()
        self.assertEqual(package.sab_prepick_state, 'none')
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_linked_orders()
        action = order.action_sab_matrix_order_requirements()
        scope = self.env['sab.purchase.requirement'].with_context(**action['context'], active_domain=action['domain'])
        supplier_action = scope.action_sab_matrix_prepare_order()
        self.assertEqual(supplier_action['views'], [(self.env.ref('sab_project.view_sab_supplier_choice_wizard_form').id, 'form')])
        choice = self.env[supplier_action['res_model']].browse(supplier_action['res_id'])
        self.assertEqual(choice.line_ids.requirement_id, reqs.filtered(lambda r: not r.supplier_product_id))
        review_action = choice.action_apply_without_order()
        self.assertEqual(review_action['res_model'], 'sab.purchase.cost.review')
        review = self.env[review_action['res_model']].browse(review_action['res_id'])
        self.assertEqual(set(review.selection[1]), set(reqs.ids))
        self.assertFalse(reqs.odoo_purchase_order_id)
        self.assertEqual((cabinet.sab_material_baseline, cabinet.sab_material_release_rows), frozen)
        # An untouched automatically planned job is not manufacturing history.
        production = cabinet.production_order_ids
        self.assertEqual(len(production), 1)
        self.assertTrue(production.sab_planned_from_release)
        self.assertEqual(production.state, 'planned')
        self.assertFalse(cabinet._sab_production_blocked_bom_ids())
        self.assertEqual(package._sab_check_changeable_material(package.line_ids), reqs)
        review.action_order()
        orders = reqs.odoo_purchase_order_id
        self.assertEqual(len(orders), 2)
        self.assertEqual(set(orders.mapped('state')), {'draft'})
        self.assertFalse(orders.picking_ids)
        linked = scope.action_sab_matrix_linked_orders()
        self.assertEqual(orders.search(linked['domain']), orders)
        # A real linked order still blocks rewriting material, even in draft.
        with self.assertRaisesRegex(ValidationError, 'Bestellung'):
            package._sab_check_changeable_material(package.line_ids)
        # Actual production evidence, unlike mere planning, independently locks the cabinet.
        production.action_prepare_production_documents()
        self.assertTrue(production.document_ids)
        self.assertEqual(cabinet._sab_production_blocked_bom_ids(), set(cabinet.ids))
        with self.assertRaisesRegex(ValidationError, 'Fertigungsauftrag'):
            package._sab_check_material_production(cabinet)

    def test_minimum_stock_opt_in_once_per_product(self):
        self.product.write({'minimum_stock_quantity': 5})
        self.other_product.write({'minimum_stock_quantity': 9})
        _, package, demands = self._package(second_product=True, cabinet_names=('UV1', 'UV2'))
        review = self._review(package)
        self.assertFalse(review.topup_ids)
        self.assertEqual(review.eligible_product_ids, demands.odoo_product_id)
        self.assertIn('188,00', review.review_html)
        review.write({'topup_ids': [Command.set(self.product.odoo_product_id.ids)]})
        self.assertIn('238,00', review.review_html)
        self.assertFalse(any(demands.mapped('include_minimum_stock_replenishment')))
        self.assertFalse(demands.odoo_purchase_line_id)
        review.action_order()
        a = demands.filtered(lambda r: r.odoo_product_id == self.product.odoo_product_id)
        b = demands - a
        self.assertEqual(sum(a.mapped('quantity')), 12)
        self.assertEqual(sum(a.mapped('quantity_to_order')), 17)
        self.assertEqual(sum(a.mapped('include_minimum_stock_replenishment')), 1)
        self.assertEqual(sum(b.mapped('quantity_to_order')), 4)
        self.assertFalse(any(b.mapped('include_minimum_stock_replenishment')))
        self.assertEqual(sum(a.odoo_purchase_line_id.mapped('product_qty')), 17)
        self.assertEqual(sum(b.odoo_purchase_line_id.mapped('product_qty')), 4)

    def test_minimum_stock_needs_explicit_consent(self):
        self.product.write({'minimum_stock_quantity': 5})
        _, package, req = self._package()
        review = self._review(package)
        self.assertEqual(review.eligible_product_ids, self.product.odoo_product_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.write({'topup_ids': [Command.set(self.other_product.odoo_product_id.ids)]})
        review.action_order()
        self.assertEqual(req.odoo_purchase_line_id.product_qty, 6)
        self.assertFalse(req.include_minimum_stock_replenishment)

    def test_direct_route_reserves_stock_orders_only_shortfall_and_links_draft(self):
        def user(login, group):
            return self.env['res.users'].with_context(no_reset_password=True).create({
                'name': login, 'login': login + '@example.invalid',
                'group_ids': [Command.set([self.env.ref('base.group_user').id, self.env.ref(group).id])],
            })
        buyer = user('direct-purchase', 'sab_project.group_sab_purchasing')
        warehouse = user('direct-warehouse', 'sab_project.group_sab_warehouse')
        self.env['sab.stock.movement'].create({
            'odoo_product_id': self.product.odoo_product_id.id, 'movement_type': 'receipt',
            'quantity': 100, 'unit': 'pcs', 'unit_cost': 10})
        cabinet, package, _req = self._package(quantity=500, release_purchase=False)
        for role in (buyer, warehouse):
            for records in (package | cabinet, package.line_ids | cabinet.line_ids, package.sab_material_group_ids):
                self.assertFalse(records.with_user(role).search_count([('id', 'in', records.ids)]))
        package.action_release_for_purchase()
        req = package.purchase_requirement_ids
        self.assertEqual((req.project_reserved_quantity, req.shortage_quantity), (100, 400))
        self.assertEqual(package.sab_prepick_state, 'none')
        with self.assertRaises(AccessError):
            package.with_user(warehouse).action_sab_review_order_costs()
        action = self._review(package.with_user(buyer)).action_order()
        order = req.odoo_purchase_order_id
        self.assertEqual(req.odoo_purchase_line_id.product_qty, 400)
        self.assertFalse(order.sab_order_sent_at)
        self.assertFalse(order.picking_ids)
        self.assertEqual((req.project_reserved_quantity, req.commissioned_quantity), (100, 0))
        self.assertEqual(package.sab_prepick_state, 'none')
        self.assertIn(order.name, package.with_user(buyer).sab_order_overview)
        linked = package.with_user(buyer).action_sab_open_linked_orders()
        self.assertEqual(order.search(linked['domain']), order.search(action['domain']))
        self.assertFalse(package.sab_buy_done)
        with self.assertRaises(ValidationError):
            package.with_user(buyer).action_sab_start_prepick()
        with self.assertRaises(ValidationError):
            order.action_view_picking()
        order.button_approve()
        self.assertFalse(package.sab_buy_done)
        self.assertEqual(req.stock_status, 'approved')
        self.assertEqual(self.project.sab_procurement_state, 'preparing')
        with self.assertRaises(ValidationError):
            order.action_view_picking()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(req.stock_status, 'ordered')
        self.assertEqual(self.project.sab_procurement_state, 'ordered')
        self.assertTrue(package.sab_buy_done)
        self.assertIn('Bestellt', package.with_user(buyer).sab_order_overview)
        with self.assertRaises(AccessError):
            req.with_user(buyer).action_sab_commission_selection()
