"""Supplier choices must preserve the controlled material/cost history.

These are real Odoo ORM regression cases, not isolated helper tests.
"""
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase

from .material_purchase_test_security import restrict_sales_access


class TestMaterialSupplierSelection(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Supplier material customer'})
        cls.project = cls.env['project.project'].create({
            'name': 'Supplier material project', 'partner_id': cls.customer.id,
        })
        cls.product = cls.env['sab.product'].create({
            'name': 'Supplier material A', 'price_mode': 'fixed', 'fixed_purchase_price': 10,
        })
        cls.other_product = cls.env['sab.product'].create({
            'name': 'Supplier material B', 'price_mode': 'fixed', 'fixed_purchase_price': 17,
        })
        cls.item = cls.env['sab.calculation.item'].create({
            'name': 'Supplier material calculation', 'quotation_text': 'Material',
            'product_line_ids': [Command.create({
                'product_id': cls.product.id, 'quantity': 2, 'unit': 'pcs',
            })],
        })
        supplier_a = cls.env['sab.supplier'].create({'name': 'Supplier material current'})
        supplier_b = cls.env['sab.supplier'].create({'name': 'Supplier material alternative'})
        cls.current_supplier = cls.env['sab.supplier.product'].create({
            'supplier_id': supplier_a.id, 'product_id': cls.product.id,
            'supplier_article_number': 'CURRENT-A', 'purchase_price': 10,
        })
        cls.alternative_supplier = cls.env['sab.supplier.product'].create({
            'supplier_id': supplier_b.id, 'product_id': cls.product.id,
            'supplier_article_number': 'ALTERNATIVE-A', 'purchase_price': 8,
        })
        cls.other_supplier = cls.env['sab.supplier.product'].create({
            'supplier_id': supplier_b.id, 'product_id': cls.other_product.id,
            'supplier_article_number': 'ALTERNATIVE-B', 'purchase_price': 17,
        })

    def _package(self, quantity=6, unit_price=10, second_product=False, cabinet_names=('UV1',),
                 source_values=None, release_purchase=True):
        calculation_lines = []
        for index, name in enumerate(cabinet_names):
            sequence = index * 30
            calculation_lines.extend([
                Command.create({'line_type': 'cabinet', 'description': name, 'sequence': sequence + 10}),
                Command.create({'calculation_item_id': self.item.id, 'quantity': 3, 'sequence': sequence + 20}),
                Command.create({'line_type': 'cabinet_end', 'sequence': sequence + 30}),
            ])
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id, 'sab_project_id': self.project.id,
            'sab_calculation_source': 'schematic',
            'sab_calculation_line_ids': calculation_lines,
        })
        order.action_sab_release_offer()
        order.state = 'sale'
        order.action_generate_sab_cabinet_boms()
        cabinet = order.sab_bom_ids.filtered(lambda bom: bom.bom_scope == 'cabinet')
        cabinet.line_ids.write({
            'quantity': quantity, 'unit_purchase_price': unit_price,
            'supplier_product_id': self.current_supplier.id,
            **(source_values or {}),
        })
        for source in cabinet:
            if second_product:
                self.env['sab.project.bom.line'].create({
                    'bom_id': source.id, 'product_id': self.other_product.id,
                    'quantity': 2, 'unit': 'pcs', 'unit_purchase_price': 17,
                    'supplier_product_id': self.other_supplier.id,
                })
            technical_review = self.env['sab.bom.material.review'].browse(
                source.action_review_material_costs()['res_id'])
            technical_review.acknowledge_unknown = True
            technical_review.action_confirm()
        package_wizard = self.env['sab.procurement.package.wizard'].create({
            'order_id': order.id, 'sab_cabinet_first': True,
            'cabinet_bom_ids': [Command.set(cabinet.ids)],
        })
        package = self.env['sab.project.bom'].browse(
            package_wizard.action_create_procurement_package()['res_id'])
        if release_purchase:
            purchase_review = self.env['sab.bom.material.review'].browse(
                package.action_review_purchase_costs()['res_id'])
            purchase_review.acknowledge_unknown = True
            purchase_review.action_confirm()
        return cabinet, package, package.purchase_requirement_ids

    def _unassigned_package(self, unit='pcs', **kwargs):
        uom = self.env.ref({
            'pcs': 'uom.product_uom_unit', 'm': 'uom.product_uom_meter',
            'kg': 'uom.product_uom_kgm',
        }[unit])
        product = self.env['product.product'].create({
            'name': 'Native material without supplier %s' % unit, 'uom_id': uom.id,
        })
        return self._package(source_values={
            'product_id': False, 'odoo_product_id': product.id,
            'supplier_product_id': False, 'unit': unit,
        }, **kwargs)

    def _assignment(self, requirements, user=None):
        requirements = requirements.with_user(user) if user else requirements
        action = requirements.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(action['res_model'], 'sab.supplier.assignment.wizard')
        wizard = requirements.env[action['res_model']].browse(action['res_id']).exists()
        self.assertEqual(len(wizard), 1)
        return wizard

    def _fill_assignment(self, wizard, price=7.5):
        wizard.ensure_one()
        for line in wizard.line_ids:
            line.write({
                'supplier_id': self.alternative_supplier.supplier_id.id,
                'supplier_article_number': 'ASSIGNED-%s' % line.odoo_product_id.id,
                'purchase_price': price,
            })

    def _choice(self, requirements, user=None):
        requirements = requirements.with_user(user) if user else requirements
        action = requirements.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        Wizard = requirements.env['sab.supplier.choice.wizard'].with_context(**action['context'])
        # Continue the dialog whose immutable snapshots were captured when the
        # order action opened it, just as the client does.
        wizard = Wizard.browse(action['res_id']).exists()
        self.assertEqual(len(wizard), 1)
        return wizard

    def _state(self, cabinet, package, requirements):
        cabinet.invalidate_recordset()
        package.invalidate_recordset()
        requirements.invalidate_recordset()
        return {
            'cabinet_rows': cabinet._sab_material_rows(),
            'package_rows': package._sab_material_rows(),
            'requirements': [(row.id, row.quantity, row.unit_purchase_price,
                              row.supplier_product_id.id, row.state,
                              row.quantity_to_order, row.quantity_to_order_manual,
                              row.odoo_purchase_line_id.id) for row in requirements.sorted('id')],
            'revisions': (cabinet.sab_material_revision, package.sab_material_revision),
            'audit_ids': package.sab_material_change_ids.ids,
            'movement_ids': requirements.stock_movement_ids.ids,
            'offer': deepcopy(cabinet.sab_material_baseline),
            'technical': deepcopy(cabinet.sab_material_release_rows),
        }

    def test_choice_updates_source_package_requirement_and_native_order_atomically(self):
        cabinet, package, requirement = self._package()
        baseline = deepcopy(cabinet.sab_material_baseline)
        technical = deepcopy(cabinet.sab_material_release_rows)
        wizard = self._choice(requirement)
        wizard.line_ids.supplier_product_id = self.alternative_supplier
        wizard.action_continue()
        for line in cabinet.line_ids | package.line_ids:
            self.assertEqual(line.supplier_product_id, self.alternative_supplier)
            self.assertEqual(line.unit_purchase_price, 8)
        self.assertEqual(requirement.unit_purchase_price, 8)
        self.assertEqual(requirement.supplier_product_id, self.alternative_supplier)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 8)
        self.assertEqual(package.sab_material_current_ek, 48)
        self.assertEqual(package.sab_material_calculated_ek, 60)
        self.assertEqual(cabinet.sab_material_baseline, baseline)
        self.assertEqual(cabinet.sab_material_release_rows, technical)
        audit = package.sab_material_change_ids
        self.assertEqual(len(audit), 1)
        self.assertIn('Lieferantenauswahl', audit.reason)
        self.assertEqual((audit.before_ek, audit.after_ek), (60, 48))
        self.assertEqual(audit.changed_by_id, self.env.user)

    def test_supplier_preview_uses_full_material_quantity_and_three_cost_references(self):
        cabinet, package, requirement = self._package(quantity=8)
        requirement.quantity_to_order = 3
        wizard = self._choice(requirement)
        line = wizard.line_ids
        line.supplier_product_id = self.alternative_supplier
        self.assertEqual(line.original_total_ek, 80)
        self.assertEqual(line.selected_total_ek, 64)
        self.assertEqual(line.edit_delta_ek, -16)
        self.assertTrue(line.offer_line_known)
        self.assertEqual(line.offer_line_ek, 60)
        self.assertEqual(line.offer_line_delta_ek, 4)
        self.assertTrue(line.technical_line_known)
        self.assertEqual(line.technical_line_ek, 80)
        self.assertEqual(line.technical_line_delta_ek, -16)
        self.assertEqual(requirement.quantity_to_order, 3)
        self.assertEqual(package.sab_material_current_ek, 80)

    def test_price_choice_preserves_reservations_and_manual_order_quantity(self):
        self.env['sab.stock.movement'].create({
            'product_id': self.product.id, 'odoo_product_id': self.product.odoo_product_id.id,
            'movement_type': 'receipt', 'quantity': 4, 'unit': 'pcs', 'unit_cost': 10,
        })
        cabinet, package, requirement = self._package()
        requirement.quantity_to_order = 1
        movements = requirement.stock_movement_ids
        wizard = self._choice(requirement)
        wizard.line_ids.supplier_product_id = self.alternative_supplier
        wizard.action_continue()
        requirement.invalidate_recordset()
        self.assertEqual(requirement.stock_movement_ids, movements)
        self.assertEqual(requirement.project_reserved_quantity, 4)
        self.assertEqual(requirement.quantity_to_order, 1)
        self.assertTrue(requirement.quantity_to_order_manual)
        self.assertEqual(requirement.odoo_purchase_line_id.product_qty, 1)
        self.assertEqual(package.sab_material_current_ek, 48)

    def test_partial_historical_references_preserve_known_cabinet_and_added_position(self):
        cabinets, package, requirements = self._package(
            second_product=True, cabinet_names=('UV1', 'UV2'))
        unknown_cabinet, known_cabinet = cabinets.sorted('id')
        # Simulate an older cabinet whose detailed snapshots were never
        # recorded. Public writes must continue to protect these fields.
        self.env.flush_all()
        self.env.cr.execute(
            'UPDATE sab_project_bom SET sab_material_baseline = NULL, '
            'sab_material_baseline_known = FALSE, sab_material_release_rows = NULL, '
            'sab_material_release_rows_known = FALSE WHERE id = %s',
            [unknown_cabinet.id])
        snapshot_fields = ['sab_material_baseline', 'sab_material_baseline_known',
                           'sab_material_release_rows', 'sab_material_release_rows_known']
        unknown_cabinet.invalidate_recordset(snapshot_fields)
        unknown_cabinet.modified(snapshot_fields)
        self.assertFalse(package._sab_material_baseline_rows()[0])
        self.assertFalse(package._sab_material_technical_rows()[0])

        wizard = self._choice(requirements)
        wizard.line_ids.filtered(
            lambda line: line.odoo_product_id == self.product.odoo_product_id
        ).write({'supplier_product_id': self.alternative_supplier.id})
        known_lines = wizard.line_ids.filtered(
            lambda line: line.original_values['line']['cabinet_id'] == known_cabinet.id)
        known_material = known_lines.filtered(
            lambda line: line.odoo_product_id == self.product.odoo_product_id)
        self.assertEqual(len(known_material), 1)
        self.assertEqual(known_material.original_total_ek, 60)
        self.assertEqual(known_material.selected_total_ek, 48)
        self.assertEqual(known_material.edit_delta_ek, -12)
        for prefix in ('offer', 'technical'):
            self.assertTrue(known_material[prefix + '_line_known'])
            self.assertEqual(known_material[prefix + '_line_ek'], 60)
            self.assertEqual(known_material[prefix + '_line_delta_ek'], -12)

        # Added during engineering: its complete offer snapshot has a genuine
        # reference of zero, while its initial technical release contains 34.
        added_material = known_lines.filtered(
            lambda line: line.odoo_product_id == self.other_product.odoo_product_id)
        self.assertEqual(len(added_material), 1)
        added_material.selected_unit_purchase_price = 20
        self.assertEqual(added_material.original_total_ek, 34)
        self.assertEqual(added_material.selected_total_ek, 40)
        self.assertTrue(added_material.offer_line_known)
        self.assertEqual(added_material.offer_line_ek, 0)
        self.assertEqual(added_material.offer_line_delta_ek, 40)
        self.assertTrue(added_material.technical_line_known)
        self.assertEqual(added_material.technical_line_ek, 34)
        self.assertEqual(added_material.technical_line_delta_ek, 6)

        unknown_lines = wizard.line_ids - known_lines
        self.assertEqual(len(unknown_lines), 2)
        for line in unknown_lines:
            self.assertTrue(line.preview_valid)
            for prefix in ('offer', 'technical'):
                self.assertFalse(line[prefix + '_line_known'])
                self.assertEqual(line[prefix + '_line_ek'], 0)
                self.assertEqual(line[prefix + '_line_delta_ek'], 0)
        self.assertEqual(package.sab_material_current_ek, 188)
        self.assertFalse(package.sab_material_change_ids)

    def test_unchanged_supplier_preserves_explicit_zero_ek(self):
        cabinet, package, requirement = self._package(unit_price=0)
        wizard = self._choice(requirement)
        self.assertEqual(wizard.line_ids.supplier_product_id, self.current_supplier)
        self.assertEqual(self.current_supplier.net_purchase_price, 10)
        self.assertEqual(wizard.line_ids.original_total_ek, 0)
        self.assertEqual(wizard.line_ids.selected_total_ek, 0)
        self.assertEqual(wizard.line_ids.edit_delta_ek, 0)
        wizard.action_continue()
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 0)
        self.assertEqual(requirement.unit_purchase_price, 0)
        self.assertEqual(package.sab_material_current_ek, 0)
        self.assertFalse(package.sab_material_change_ids)

    def test_stale_quantity_product_and_price_dialogs_make_no_further_changes(self):
        changes = (
            {'quantity': 9},
            # ORM writes do not run the product onchange that clears the old
            # supplier article in the form.
            {'odoo_product_id': self.other_product.odoo_product_id.id,
             'unit_purchase_price': 17, 'supplier_product_id': False},
            {'unit_purchase_price': 12},
        )
        for change in changes:
            with self.subTest(change=change):
                cabinet, package, requirement = self._package()
                wizard = self._choice(requirement)
                wizard.line_ids.supplier_product_id = self.alternative_supplier
                material = self.env['sab.bom.material.edit'].create({
                    'group_id': package.sab_material_group_ids.id,
                    'reason': 'Material vor Lieferantenwahl geändert',
                })
                material.line_ids.write(change)
                material.confirm_allocation = True
                material.action_apply()
                before = self._state(cabinet, package, requirement)
                with self.assertRaises(ValidationError):
                    wizard.action_continue()
                self.assertEqual(self._state(cabinet, package, requirement), before)

    def test_already_ordered_requirement_cannot_be_repriced_by_stale_choice(self):
        cabinet, package, requirement = self._package()
        wizard = self._choice(requirement)
        wizard.line_ids.supplier_product_id = self.alternative_supplier
        requirement.action_create_standard_purchase_orders()
        before = self._state(cabinet, package, requirement)
        with self.assertRaises(ValidationError):
            wizard.action_continue()
        self.assertEqual(self._state(cabinet, package, requirement), before)

    def test_mismatching_or_no_longer_valid_supplier_is_rejected(self):
        for invalid in ('different_product', 'expired', 'future'):
            with self.subTest(invalid=invalid), self.env.cr.savepoint():
                cabinet, package, requirement = self._package()
                wizard = self._choice(requirement)
                chosen = self.other_supplier if invalid == 'different_product' else self.alternative_supplier
                before = self._state(cabinet, package, requirement)
                if invalid == 'expired':
                    chosen.valid_until = fields.Date.today() - timedelta(days=1)
                elif invalid == 'future':
                    chosen.valid_from = fields.Date.today() + timedelta(days=1)
                with self.assertRaises(ValidationError):
                    wizard.line_ids.supplier_product_id = chosen
                    wizard.action_continue()
                self.assertEqual(self._state(cabinet, package, requirement), before)
                # Each candidate's date alteration belongs to this subcase.
                if invalid != 'different_product':
                    chosen.write({'valid_from': False, 'valid_until': False})

    def test_failure_creating_native_order_rolls_back_supplier_material_and_audit(self):
        cabinet, package, requirement = self._package()
        wizard = self._choice(requirement)
        wizard.line_ids.supplier_product_id = self.alternative_supplier
        before = self._state(cabinet, package, requirement)
        with patch.object(type(requirement), 'action_create_standard_purchase_orders',
                          side_effect=ValidationError('Native order rejected')):
            with self.assertRaisesRegex(ValidationError, 'Native order rejected'):
                wizard.action_continue()
        self.assertEqual(self._state(cabinet, package, requirement), before)
        wizard.action_continue()
        self.assertEqual(len(package.sab_material_change_ids), 1)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 8)

    def test_changed_single_candidate_is_previewed_before_any_material_write(self):
        cabinet, package, requirement = self._package()
        self.current_supplier.active = False
        before = self._state(cabinet, package, requirement)
        wizard = self._choice(requirement)
        self.assertEqual(self._state(cabinet, package, requirement), before)
        self.assertEqual(wizard.line_ids.supplier_product_id, self.alternative_supplier)
        self.assertEqual(wizard.line_ids.selected_total_ek, 48)
        wizard.action_continue()
        self.assertEqual(cabinet.line_ids.supplier_product_id, self.alternative_supplier)
        self.assertEqual(package.line_ids.unit_purchase_price, 8)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 8)
        self.assertEqual(len(package.sab_material_change_ids), 1)

    def test_unchanged_single_candidate_fast_path_preserves_explicit_zero_ek(self):
        cabinet, package, requirement = self._package(unit_price=0)
        self.alternative_supplier.active = False
        action = requirement.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(action['res_model'], 'purchase.order')
        self.assertEqual(cabinet.line_ids.supplier_product_id, self.current_supplier)
        self.assertEqual(package.line_ids.unit_purchase_price, 0)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 0)
        self.assertFalse(package.sab_material_change_ids)

    def test_missing_supplier_in_batch_does_not_change_other_selected_material(self):
        cabinet, package, requirements = self._package(second_product=True)
        self.current_supplier.active = False
        self.other_supplier.active = False
        before = self._state(cabinet, package, requirements)
        wizard = self._assignment(requirements)
        self.assertEqual(wizard.state, 'confirm')
        self.assertEqual(wizard.requirement_ids, requirements)
        self.assertEqual(wizard.line_ids.odoo_product_id, self.other_product.odoo_product_id)
        self.assertEqual(self._state(cabinet, package, requirements), before)
        wizard.action_start_assignment()
        # A buyer can select a supplier article that became available after
        # opening the confirmation; the existing article is not overwritten.
        self.other_supplier.active = True
        supplier_count = self.env['sab.supplier.product'].search_count([])
        wizard.line_ids.existing_supplier_product_id = self.other_supplier
        action = wizard.action_apply()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        choice = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(set(choice.line_ids.requirement_id.ids), set(requirements.ids))
        self.assertEqual(len(choice.line_ids), len(requirements))
        self.assertEqual(self.env['sab.supplier.product'].search_count([]), supplier_count)
        self.assertEqual(self.other_supplier.net_purchase_price, 17)
        self.assertEqual(self._state(cabinet, package, requirements), before)
        choice.action_continue()
        self.assertEqual(len(requirements.odoo_purchase_line_id), len(requirements))

    def test_missing_native_supplier_confirmation_and_cancel_leave_material_untouched(self):
        cabinet, package, requirement = self._unassigned_package()
        product = requirement.odoo_product_id
        self.assertFalse(requirement.product_id)
        self.assertFalse(self.env['sab.supplier.product'].search_count([
            ('odoo_product_id', '=', product.id),
        ]))
        before = self._state(cabinet, package, requirement)
        purchase_count = self.env['purchase.order'].search_count([])
        wizard = self._assignment(requirement)
        self.assertEqual(wizard.state, 'confirm')
        self.assertEqual(wizard.requirement_ids, requirement)
        self.assertEqual(wizard.line_ids.odoo_product_id, product)
        self.assertFalse(wizard.line_ids.supplier_id)
        self.assertFalse(wizard.line_ids.supplier_article_number)
        self.assertEqual(self._state(cabinet, package, requirement), before)

        action = wizard.action_start_assignment()
        self.assertEqual(action['res_model'], wizard._name)
        self.assertEqual(action['res_id'], wizard.id)
        self.assertEqual(wizard.state, 'assign')
        self.assertEqual(wizard.line_ids.odoo_product_id, product)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        # Cancelling closes the modal without an apply RPC. The unfinished
        # transient row must have no effect on suppliers, material or orders.
        self.assertEqual(self._state(cabinet, package, requirement), before)
        self.assertEqual(self.env['purchase.order'].search_count([]), purchase_count)
        self.assertFalse(self.env['sab.supplier.product'].search_count([
            ('odoo_product_id', '=', product.id),
        ]))

    def test_inactive_only_supplier_opens_assignment_and_replacement_can_be_ordered(self):
        cabinet, package, requirement = self._unassigned_package()
        inactive = self.env['sab.supplier'].create({'name': 'Archived supplier candidate'})
        stale = self.env['sab.supplier.product'].create({
            'supplier_id': inactive.id, 'odoo_product_id': requirement.odoo_product_id.id,
            'supplier_article_number': 'STALE', 'purchase_price': 9,
        })
        inactive.active = False
        before = self._state(cabinet, package, requirement)
        wizard = self._assignment(requirement)
        wizard.action_start_assignment()
        self._fill_assignment(wizard)
        action = wizard.action_apply()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        review = self.env[action['res_model']].browse(action['res_id'])
        self.assertNotEqual(review.line_ids.supplier_product_id, stale)
        self.assertEqual(self._state(cabinet, package, requirement), before)
        review.action_continue()
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 7.5)
        self.assertEqual(requirement.odoo_purchase_line_id.product_qty, 6)
        self.assertTrue(stale.active)
        self.assertFalse(inactive.active)

    def test_archived_supplier_not_preselected_and_stale_dialog_rejected(self):
        cabinet, package, requirement = self._package()
        self.current_supplier.supplier_id.active = False
        before = self._state(cabinet, package, requirement)
        wizard = self._choice(requirement)
        self.assertEqual(wizard.line_ids.supplier_product_id, self.alternative_supplier)
        with self.assertRaises(ValidationError):
            wizard.line_ids.supplier_product_id = self.current_supplier
            wizard.action_continue()
        self.assertEqual(self._state(cabinet, package, requirement), before)
        wizard.line_ids.supplier_product_id = self.alternative_supplier
        wizard.action_continue()
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 8)

    def test_new_supplier_assignment_returns_cost_review_before_order(self):
        cabinet, package, requirement = self._unassigned_package()
        before = self._state(cabinet, package, requirement)
        wizard = self._assignment(requirement)
        wizard.action_start_assignment()
        self._fill_assignment(wizard)
        action = wizard.action_apply()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        choice = self.env[action['res_model']].browse(action['res_id'])
        supplier = choice.line_ids.supplier_product_id
        self.assertEqual(len(supplier), 1)
        self.assertEqual(supplier.odoo_product_id, requirement.odoo_product_id)
        self.assertFalse(supplier.product_id)
        self.assertEqual(supplier.supplier_article_number,
                         'ASSIGNED-%s' % requirement.odoo_product_id.id)
        self.assertEqual(supplier.net_purchase_price, 7.5)
        self.assertEqual(choice.line_ids.selected_unit_purchase_price, 7.5)
        self.assertEqual(self._state(cabinet, package, requirement), before)
        self.assertFalse(requirement.odoo_purchase_line_id)

        choice.action_continue()
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 7.5)
        self.assertEqual(requirement.odoo_purchase_line_id.product_qty, 6)
        self.assertEqual(cabinet.line_ids.supplier_product_id, supplier)
        self.assertEqual(package.line_ids.supplier_product_id, supplier)
        self.assertEqual(cabinet.sab_material_baseline, before['offer'])
        self.assertEqual(cabinet.sab_material_release_rows, before['technical'])
        self.assertEqual(package.sab_material_change_ids.changed_by_id, self.env.user)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual(self.env['sab.supplier.product'].search_count([
            ('odoo_product_id', '=', requirement.odoo_product_id.id),
        ]), 1)

    def test_direct_group_assignment_needs_no_order_quantity_or_purchase_release(self):
        for release_purchase in (False, True):
            with self.subTest(release_purchase=release_purchase):
                cabinet, package, requirements = self._unassigned_package(
                    release_purchase=release_purchase)
                if release_purchase:
                    requirements.quantity_to_order = 0
                else:
                    self.assertNotEqual(package.purchase_release_state, 'released')
                before = self._state(cabinet, package, requirements)
                purchase_count = self.env['purchase.order'].search_count([])
                group = package.sab_material_group_ids
                self.assertEqual(len(group), 1)
                action = group.action_assign_suppliers()
                self.assertEqual(action['res_model'], 'sab.supplier.assignment.wizard')
                wizard = self.env[action['res_model']].browse(action['res_id'])
                self.assertEqual(wizard.state, 'assign')
                self.assertFalse(wizard.resume_order)
                self.assertEqual(wizard.line_ids.odoo_product_id, group.odoo_product_id)
                self._fill_assignment(wizard)
                self.assertEqual(wizard.action_apply()['type'], 'ir.actions.act_window_close')
                self.assertEqual(self._state(cabinet, package, requirements), before)
                self.assertEqual(self.env['purchase.order'].search_count([]), purchase_count)
                self.assertEqual(self.env['sab.supplier.product'].search_count([
                    ('odoo_product_id', '=', group.odoo_product_id.id),
                ]), 1)

    def test_group_assignment_opens_prefilled_material_review_without_order(self):
        cabinet, package, requirement = self._unassigned_package()
        requirement.quantity_to_order = 0
        before = self._state(cabinet, package, requirement)
        purchase_count = self.env['purchase.order'].search_count([])
        group = package.sab_material_group_ids
        action = group.action_assign_suppliers()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertTrue(wizard.can_review_material)
        self._fill_assignment(wizard, price=7.5)
        action = wizard.action_apply_and_review_material()
        self.assertEqual(action['res_model'], 'sab.bom.material.edit')
        editor = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(editor.group_id, group)
        self.assertEqual(editor.line_ids.package_line_id, package.line_ids)
        supplier = editor.line_ids.supplier_product_id
        self.assertEqual(supplier.odoo_product_id, requirement.odoo_product_id)
        self.assertEqual(editor.line_ids.unit_purchase_price, 7.5)
        self.assertEqual(editor.line_ids.quantity, requirement.quantity)
        self.assertEqual(self._state(cabinet, package, requirement), before)
        self.assertEqual(self.env['purchase.order'].search_count([]), purchase_count)
        editor.confirm_allocation = True
        editor.action_apply()
        self.assertEqual(cabinet.line_ids.supplier_product_id, supplier)
        self.assertEqual(package.line_ids.supplier_product_id, supplier)
        self.assertEqual(requirement.supplier_product_id, supplier)
        self.assertEqual(requirement.unit_purchase_price, 7.5)
        self.assertEqual(cabinet.sab_material_baseline, before['offer'])
        self.assertEqual(cabinet.sab_material_release_rows, before['technical'])
        self.assertEqual(self.env['purchase.order'].search_count([]), purchase_count)
        self.assertFalse(requirement.odoo_purchase_line_id)
        with self.assertRaises(ValidationError):
            wizard.action_apply_and_review_material()

    def test_group_review_preserves_same_supplier_negotiated_price(self):
        cabinet, package, requirement = self._package(unit_price=6.25)
        before = self._state(cabinet, package, requirement)
        action = package.sab_material_group_ids.action_assign_suppliers()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.line_ids.existing_supplier_product_id = self.current_supplier
        action = wizard.action_apply_and_review_material()
        editor = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(editor.line_ids.supplier_product_id, self.current_supplier)
        self.assertEqual(editor.line_ids.unit_purchase_price, 6.25)
        self.assertEqual(self._state(cabinet, package, requirement), before)

    def test_multiple_groups_review_exact_selection_one_by_one(self):
        cabinet, package, requirements = self._package(second_product=True)
        groups = package.sab_material_group_ids
        self.assertEqual(len(groups), 2)
        before = self._state(cabinet, package, requirements)
        purchase_count = self.env['purchase.order'].search_count([])
        action = groups.action_assign_suppliers()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertTrue(wizard.can_review_material)
        self._fill_assignment(wizard, price=7.5)
        action = wizard.action_apply_and_review_material()
        self.assertEqual(action['res_model'], 'sab.bom.material.group')
        self.assertEqual(action['domain'], [('id', 'in', sorted(groups.ids))])
        self.assertEqual(self._state(cabinet, package, requirements), before)
        context = action['context']
        with self.assertRaises(ValidationError):
            wizard.write({'review_group_scope': {}})
        with self.assertRaises(ValidationError):
            groups[0].action_sab_review_assigned_supplier()
        for group in groups.sorted('id'):
            dialog = group.with_context(**context).action_sab_review_assigned_supplier()
            editor = self.env[dialog['res_model']].browse(dialog['res_id'])
            self.assertEqual(editor.group_id, group)
            self.assertEqual(editor.line_ids.package_line_id, group.line_ids)
            self.assertEqual(editor.line_ids.unit_purchase_price, 7.5)
            self.assertEqual(editor.line_ids.supplier_product_id.supplier_id,
                             self.alternative_supplier.supplier_id)
            editor.confirm_allocation = True
            editor.action_apply()
            with self.assertRaises(ValidationError):
                group.with_context(**context).action_sab_review_assigned_supplier()
        self.assertEqual(set(requirements.mapped('unit_purchase_price')), {7.5})
        self.assertEqual(set(cabinet.line_ids.mapped('unit_purchase_price')), {7.5})
        self.assertEqual(cabinet.sab_material_baseline, before['offer'])
        self.assertEqual(cabinet.sab_material_release_rows, before['technical'])
        self.assertEqual(self.env['purchase.order'].search_count([]), purchase_count)
        self.assertFalse(requirements.mapped('odoo_purchase_line_id'))

    def test_group_review_queue_rejects_foreign_group_and_changed_supplier_price(self):
        cabinet, package, requirements = self._package(second_product=True)
        groups = package.sab_material_group_ids
        action = groups.action_assign_suppliers()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self._fill_assignment(wizard, price=7.5)
        action = wizard.action_apply_and_review_material()
        context = action['context']
        _, foreign_package, _ = self._package()
        with self.assertRaises(ValidationError):
            foreign_package.sab_material_group_ids.with_context(**context).action_sab_review_assigned_supplier()
        group = groups[0]
        supplier_id, _price = wizard.review_supplier_snapshot[str(group.odoo_product_id.id)]
        supplier = self.env['sab.supplier.product'].browse(supplier_id)
        supplier.purchase_price = 9.0
        with self.assertRaises(ValidationError):
            group.with_context(**context).action_sab_review_assigned_supplier()
        self.assertFalse(requirements.mapped('odoo_purchase_line_id'))

    def test_pure_purchaser_can_assign_supplier_without_sales_access(self):
        cabinet, package, requirement = self._unassigned_package()
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Supplier assignment purchaser', 'login': 'sab-supplier-assignment-purchaser',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('sab_project.group_sab_purchasing').id,
            ])],
        })
        self.assertFalse(user.has_group('base.group_system'))
        self.assertFalse(user.has_group('project.group_project_manager'))
        self.assertFalse(user.has_group('sab_project.group_sab_purchase_approver'))
        restrict_sales_access(self, user, package.order_id)
        before = self._state(cabinet, package, requirement)
        wizard = self._assignment(requirement, user=user)
        wizard.action_start_assignment()
        self._fill_assignment(wizard)
        action = wizard.action_apply()
        choice = wizard.env['sab.supplier.choice.wizard'].browse(action['res_id'])
        self.assertEqual(choice.line_ids.supplier_product_id.create_uid, user)
        self.assertEqual(self._state(cabinet, package, requirement), before)
        choice.action_continue()
        self.assertEqual(package.sab_material_change_ids.changed_by_id, user)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 7.5)

    def test_matrix_checks_supplier_eligibility_as_pure_purchaser(self):
        from ..models.sab_material_matrix_procurement import collect_procurement_details
        cabinet, package, requirement = self._package()
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Matrix supplier eligibility purchaser', 'login': 'sab-matrix-supplier-eligibility',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('sab_project.group_sab_purchasing').id,
            ])],
        })
        restrict_sales_access(self, user, package.order_id)
        lines = package.with_user(user).line_ids
        self.assertEqual(len(lines), 1)
        before = self._state(cabinet, package, requirement)
        details = collect_procurement_details(lines, lines)
        self.assertEqual(set(details[lines.id]['supplier_statuses']), {'valid'})
        self.assertEqual(self._state(cabinet, package, requirement), before)
        self.current_supplier.active = False
        before = self._state(cabinet, package, requirement)
        details = collect_procurement_details(lines, lines)
        self.assertEqual(set(details[lines.id]['supplier_statuses']), {'invalid'})
        self.assertEqual(details[lines.id]['suppliers'], [self.current_supplier.supplier_id.name])
        self.assertEqual(self._state(cabinet, package, requirement), before)
        self.assertFalse(requirement.odoo_purchase_line_id)

    def test_assignment_scope_and_products_cannot_be_forged(self):
        cabinet, package, requirement = self._unassigned_package()
        before = self._state(cabinet, package, requirement)
        wizard = self._assignment(requirement)
        wizard.action_start_assignment()
        line = wizard.line_ids
        for values in ({'odoo_product_id': self.other_product.odoo_product_id.id},
                       {'unit': 'kg'}, {'wizard_id': False}):
            with self.subTest(values=values):
                with self.assertRaises(ValidationError):
                    line.with_context(sab_supplier_assignment_build=True).write(values)
        for values in ({'requirement_ids': [Command.clear()]},
                       {'group_ids': [Command.set(package.sab_material_group_ids.ids)]},
                       {'resume_order': False}, {'expected_fingerprint': 'forged'}):
            with self.subTest(values=values):
                with self.assertRaises(ValidationError):
                    wizard.with_context(sab_supplier_assignment_build=True).write(values)
        for context in ({'sab_supplier_assignment_build': True},
                        {'default_resume_order': True, 'default_requirement_ids': requirement.ids}):
            with self.subTest(context=context):
                with self.assertRaises(AccessError):
                    self.env['sab.supplier.assignment.wizard'].with_context(**context).create({})
        with self.assertRaises(AccessError):
            self.env['sab.supplier.assignment.wizard.line'].with_context(
                sab_supplier_assignment_build=True).create({
                    'wizard_id': wizard.id, 'odoo_product_id': self.other_product.odoo_product_id.id,
                    'unit': 'pcs',
                })
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            line.existing_supplier_product_id = self.other_supplier
            wizard.action_apply()
        self.assertEqual(line.odoo_product_id, requirement.odoo_product_id)
        self.assertEqual(wizard.requirement_ids, requirement)
        self.assertEqual(self._state(cabinet, package, requirement), before)

    def test_stale_or_other_company_assignment_cannot_create_supplier_article(self):
        cabinet, package, requirement = self._unassigned_package()
        wizard = self._assignment(requirement)
        wizard.action_start_assignment()
        self._fill_assignment(wizard)
        company = self.env['res.company'].create({'name': 'Supplier assignment other company'})
        before = self._state(cabinet, package, requirement)
        with self.assertRaises(AccessError):
            wizard.with_context(allowed_company_ids=company.ids).action_apply()
        self.assertEqual(self._state(cabinet, package, requirement), before)

        material = self.env['sab.bom.material.edit'].create({
            'group_id': package.sab_material_group_ids.id,
            'reason': 'Materialmenge nach Öffnen der Lieferantenzuordnung geändert',
        })
        material.line_ids.write({'quantity': 9})
        material.confirm_allocation = True
        material.action_apply()
        current = self._state(cabinet, package, requirement)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual(self._state(cabinet, package, requirement), current)
        self.assertFalse(self.env['sab.supplier.product'].search_count([
            ('odoo_product_id', '=', requirement.odoo_product_id.id),
        ]))

    def test_assignment_preserves_meter_kilogram_and_explicit_zero_ek(self):
        for unit in ('m', 'kg'):
            with self.subTest(unit=unit):
                cabinet, package, requirement = self._unassigned_package(unit=unit, unit_price=0)
                requirement.odoo_product_id.standard_price = 99
                before = self._state(cabinet, package, requirement)
                wizard = self._assignment(requirement)
                self.assertEqual(wizard.line_ids.unit, unit)
                self.assertEqual(wizard.line_ids.purchase_price, 0)
                wizard.action_start_assignment()
                self._fill_assignment(wizard, price=0)
                action = wizard.action_apply()
                choice = self.env['sab.supplier.choice.wizard'].browse(action['res_id'])
                supplier = choice.line_ids.supplier_product_id
                self.assertEqual(supplier.unit, unit)
                self.assertTrue(supplier.sab_purchase_price_explicit)
                supplier._sab_sync_supplierinfo()
                self.assertEqual(supplier.odoo_supplierinfo_id.price, 0)
                self.assertEqual(supplier.odoo_supplierinfo_id.product_uom_id,
                                 requirement._sab_expected_odoo_uom())
                self.assertEqual(choice.line_ids.selected_unit_purchase_price, 0)
                self.assertEqual(self._state(cabinet, package, requirement), before)
                choice.action_continue()
                self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 0)
                self.assertEqual(requirement.odoo_purchase_line_id.product_qty, 6)
                self.assertEqual(requirement.odoo_purchase_line_id.product_uom_id,
                                 requirement._sab_expected_odoo_uom())
                self.assertEqual(requirement.unit, unit)
                self.assertEqual(requirement.unit_purchase_price, 0)
                self.assertEqual(cabinet.sab_material_baseline, before['offer'])
                self.assertEqual(cabinet.sab_material_release_rows, before['technical'])

    def test_pure_purchaser_applies_choice_with_actual_actor_and_no_sales_access(self):
        self._exercise_pure_purchaser_choice(restrict_sales=True)

    def test_pure_purchaser_applies_choice_with_native_stock_role(self):
        self._exercise_pure_purchaser_choice(restrict_sales=False)

    def _exercise_pure_purchaser_choice(self, restrict_sales):
        cabinet, package, requirement = self._package()
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Supplier choice purchaser', 'login': 'sab-supplier-choice-purchaser',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('sab_project.group_sab_purchasing').id,
            ])],
        })
        self.assertTrue(user.has_group('sab_project.group_sab_purchasing'))
        for group in ('base.group_system', 'project.group_project_manager',
                      'sab_project.group_sab_purchase_approver',
                      'sales_team.group_sale_salesman', 'sales_team.group_sale_manager'):
            self.assertFalse(user.has_group(group))
        if restrict_sales:
            restrict_sales_access(self, user, package.order_id)
        wizard = self._choice(requirement, user=user)
        wizard.line_ids.supplier_product_id = self.alternative_supplier
        wizard.action_continue()
        self.assertEqual(package.sab_material_change_ids.changed_by_id, user)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 8)

    def test_line_identity_and_original_snapshot_are_immutable(self):
        cabinet, package, requirement = self._package()
        wizard = self._choice(requirement)
        other_cabinet, other_package, other_requirement = self._package()
        other_wizard = self._choice(other_requirement)
        line = wizard.line_ids
        original = deepcopy(line.original_values)
        fingerprint = line.expected_fingerprint
        attempts = (
            {'requirement_id': other_requirement.id},
            {'odoo_product_id': self.other_product.odoo_product_id.id},
            {'wizard_id': other_wizard.id},
            {'original_values': {'quantity': 999, 'unit_purchase_price': 0}},
            {'expected_fingerprint': 'forged'},
        )
        for values in attempts:
            with self.subTest(values=values):
                with self.assertRaises(ValidationError):
                    line.with_context(sab_supplier_choice_service=True).write(values)
        self.assertEqual(line.requirement_id, requirement)
        self.assertEqual(line.original_values, original)
        self.assertEqual(line.expected_fingerprint, fingerprint)
        self.assertFalse(package.sab_material_change_ids)
        self.assertFalse(other_package.sab_material_change_ids)

    def test_direct_line_create_cannot_inject_requirement_or_cost_snapshot(self):
        cabinet, package, requirement = self._package()
        wizard = self._choice(requirement)
        with self.assertRaises(AccessError):
            self.env['sab.supplier.choice.wizard.line'].with_context(
                sab_supplier_choice_service=True).create({
                    'wizard_id': wizard.id, 'requirement_id': requirement.id,
                    'odoo_product_id': requirement.odoo_product_id.id,
                    'supplier_product_id': self.alternative_supplier.id,
                    'expected_fingerprint': 'forged', 'original_values': {'quantity': 999},
                })
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertFalse(package.sab_material_change_ids)

    def test_original_snapshot_cannot_be_injected_through_default_context(self):
        cabinet, package, requirement = self._package()
        Wizard = self.env['sab.supplier.choice.wizard'].with_context(active_ids=requirement.ids)
        values = Wizard.default_get(['line_ids'])
        contexts = (
            {'default_expected_fingerprint': 'forged'},
            {'default_original_values': {'quantity': 999, 'unit_purchase_price': 0}},
        )
        for context in contexts:
            with self.subTest(context=context):
                with self.assertRaises(ValidationError):
                    Wizard.with_context(**context).create(deepcopy(values))
        self.assertEqual(requirement.unit_purchase_price, 10)
        self.assertFalse(package.sab_material_change_ids)

    def test_negotiated_supplier_cost_is_previewed_and_carried_into_order(self):
        cabinet, package, requirement = self._package()
        wizard = self._choice(requirement)
        wizard.line_ids.write({
            'supplier_product_id': self.alternative_supplier.id,
            'selected_unit_purchase_price': 7.5,
        })
        self.assertEqual(wizard.line_ids.selected_total_ek, 45)
        self.assertEqual(wizard.line_ids.edit_delta_ek, -15)
        wizard.action_continue()
        self.assertEqual(cabinet.line_ids.unit_purchase_price, 7.5)
        self.assertEqual(package.sab_material_current_ek, 45)
        self.assertEqual(requirement.unit_purchase_price, 7.5)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 7.5)
        self.assertEqual(self.alternative_supplier.net_purchase_price, 8)
