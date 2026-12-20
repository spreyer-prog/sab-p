"""Native RFQ creation must not duplicate a material requirement."""
from odoo import fields
from odoo.exceptions import AccessError, ValidationError

from ..models.sab_odoo_purchase_project_status import _project_native_purchase_progress

from .test_standard_purchase_selection_and_supplier_choice import (
    TestSabStandardPurchaseSelectionAndSupplierChoice,
)


class TestSabNativePurchaseRequirementIdentity(TestSabStandardPurchaseSelectionAndSupplierChoice):
    test_only_explicitly_selected_requirement_is_ordered = None
    test_multiple_suppliers_require_explicit_choice = None
    test_draft_purchase_proposal_accepts_manual_product_and_text_lines = None
    test_native_creation_rechecks_selected_supplier_article = None
    test_native_description_uses_selected_supplier_not_inherited_context = None

    def _order_and_requirements(self):
        first, second = self._create_released_requirements()
        action = second.action_create_standard_purchase_orders_from_selection()
        order = self.env['purchase.order'].browse(action['domain'][0][2])
        self.assertEqual(len(order), 1)
        self.assertEqual(order.state, 'draft')
        self.assertFalse(first.odoo_purchase_line_id)
        self.assertEqual(second.odoo_purchase_line_id, order.order_line)
        return order, first, second

    def _line_values(self, order, requirement):
        product = requirement.odoo_product_id
        return {
            'order_id': order.id,
            'product_id': product.id,
            'name': 'Synthetische Materialposition',
            'product_qty': 1.0,
            'product_uom_id': (product.uom_po_id or product.uom_id).id,
            'price_unit': 10.0,
            'date_planned': fields.Datetime.now(),
            'sab_purchase_requirement_id': requirement.id,
        }

    def test_persisted_native_material_allocation(self):
        order, first, second = self._order_and_requirements()
        line = order.order_line
        row = line._sab_allocation_rows()
        self.assertEqual(len(row), 1)
        self.assertTrue(line.sab_material_allocation_tracked)
        self.assertEqual(row.requirement_id, second)
        self.assertEqual(line._sab_requirement_for_new_stock_move(), second)
        self.assertFalse(line._sab_requirement_for_new_stock_move().env.su != line.env.su)
        self.assertFalse(row.stock_article_id)
        self.assertEqual(row.product_id, line.product_id)
        self.assertEqual(row.quantity, line.product_qty)
        initial = row.quantity
        initial_uom = row.uom_id
        line.write({'product_qty': initial + 2.0})
        self.assertEqual(row.quantity, line.product_qty)
        self.assertEqual(row.initial_quantity, initial)
        self.assertEqual(row.initial_uom_id, initial_uom)
        self.assertEqual(line.sab_material_allocation_status, 'valid')
        self.assertTrue(order._sab_check_bound_purchase_sources())
        self.assertFalse(first.odoo_purchase_line_id)
        # Simulate malformed old draft terms only on this synthetic fixture.
        # Both release and open dispatch must refuse before any stock change.
        for price, discount in ((-1, 0), (10, 101)):
            with self.assertRaisesRegex(ValidationError, 'Einkaufspreis oder Rabatt'), self.env.cr.savepoint():
                line.flush_recordset(['price_unit', 'discount'])
                self.env.cr.execute('UPDATE purchase_order_line SET price_unit = %s, discount = %s WHERE id = %s',
                                    [price, discount, line.id])
                line.invalidate_recordset(['price_unit', 'discount'], flush=False)
                with self.assertRaisesRegex(ValidationError, 'Einkaufspreis oder Rabatt'):
                    order._sab_check_bound_purchase_sources()
                order._sab_check_nonempty_purchase()
            line.invalidate_recordset()
            self.assertEqual(order.state, 'draft')
            self.assertFalse(order.picking_ids)
            self.assertFalse(order.invoice_ids)
            self.assertEqual(second.odoo_purchase_line_id, line)
            self.assertEqual(row.quantity, line.product_qty)
            self.assertTrue(order._sab_check_bound_purchase_sources())
        for operation in (lambda: row.write({'quantity': 999}),
                          lambda: row.unlink(),
                          lambda: line.write({'sab_material_allocation_tracked': False})):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                operation()
        self.assertTrue(order._sab_check_bound_purchase_sources())

    def test_missing_persisted_allocation_blocks_native_approval(self):
        order, first, second = self._order_and_requirements()
        line = order.order_line
        row = line._sab_allocation_rows()
        with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('DELETE FROM sab_purchase_material_allocation WHERE id = %s', [row.id])
            self.env.invalidate_all(flush=False)
            with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'):
                line._sab_requirement_for_new_stock_move()
            order._sab_check_bound_purchase_sources()
        self.env.invalidate_all()
        self.assertEqual(line._sab_allocation_rows(), row)
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        self.assertEqual(second.odoo_purchase_line_id, line)
        self.assertFalse(first.odoo_purchase_line_id)
        self.assertTrue(order._sab_check_bound_purchase_sources())

    def test_batch_and_context_defaults_cannot_duplicate_unbound_requirement(self):
        order, first, second = self._order_and_requirements()
        lines = self.env['purchase.order.line']
        before = order.order_line.ids
        values = self._line_values(order, first)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            lines.create([dict(values), dict(values)])
        context_values = dict(values)
        context_values.pop('sab_purchase_requirement_id')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            lines.with_context(default_sab_purchase_requirement_id=first.id).create([
                dict(context_values), dict(context_values),
            ])
        order.invalidate_recordset()
        (first | second).invalidate_recordset()
        self.assertEqual(order.order_line.ids, before)
        self.assertFalse(first.odoo_purchase_line_id)
        self.assertEqual(second.odoo_purchase_line_id, order.order_line)
        # Distinct needs still work; no blanket product/order restriction.
        first_line = lines.create(values)
        self.assertEqual(first.odoo_purchase_line_id, first_line)
        self.assertEqual(len(order.order_line), 2)

    def test_active_forward_link_blocks_duplicate_even_if_inverse_is_missing(self):
        order, _first, second = self._order_and_requirements()
        line = order.order_line
        before = line.read(['product_qty', 'price_unit', 'sab_purchase_requirement_id'])
        # Deliberately simulate a pre-existing inconsistent inverse link on the
        # synthetic test database; no automatic historical repair is expected.
        self.env.flush_all()
        self.env.cr.execute('UPDATE sab_purchase_requirement SET odoo_purchase_line_id = NULL WHERE id = %s',
                            [second.id])
        second.invalidate_recordset(['odoo_purchase_line_id'], flush=False)
        self.assertFalse(second.odoo_purchase_line_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env['purchase.order.line'].create(self._line_values(order, second))
        order.invalidate_recordset()
        line.invalidate_recordset()
        second.invalidate_recordset()
        self.assertEqual(order.order_line, line)
        self.assertEqual(line.read(['product_qty', 'price_unit', 'sab_purchase_requirement_id']), before)
        self.assertFalse(second.odoo_purchase_line_id)

    def test_active_requirement_cannot_be_reused_in_another_native_draft(self):
        order, first, second = self._order_and_requirements()
        other = self.env['purchase.order'].create({
            'partner_id': order.partner_id.id,
            'company_id': order.company_id.id,
            'sab_is_suite_order': True,
            'sab_supplier_id': order.sab_supplier_id.id,
        })
        lines = self.env['purchase.order.line']
        original = order.order_line
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            lines.create(self._line_values(other, second))
        other.invalidate_recordset()
        order.invalidate_recordset()
        (first | second).invalidate_recordset()
        self.assertFalse(other.order_line)
        self.assertEqual(order.order_line, original)
        self.assertEqual(second.odoo_purchase_line_id, original)
        # A distinct requirement may still be linked in the other header.
        new_line = lines.create(self._line_values(other, first))
        self.assertEqual(first.odoo_purchase_line_id, new_line)
        self.assertEqual(other.order_line, new_line)
        self.assertEqual(order.order_line, original)


    def test_existing_line_material_identity_is_immutable(self):
        order, first, second = self._order_and_requirements()
        line = order.order_line
        for new_id in (False, first.id):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                line.write({'sab_purchase_requirement_id': new_id})
        line.write({'sab_purchase_requirement_id': second.id})
        line.invalidate_recordset()
        (first | second).invalidate_recordset()
        self.assertEqual(line.sab_purchase_requirement_id, second)
        self.assertEqual(second.odoo_purchase_line_id, line)
        self.assertFalse(first.odoo_purchase_line_id)

    def test_manual_line_cannot_be_retroactively_bound(self):
        order, first, second = self._order_and_requirements()
        values = self._line_values(order, first)
        values.pop('sab_purchase_requirement_id')
        manual = self.env['purchase.order.line'].create(values)
        self.assertFalse(manual.sab_purchase_requirement_id)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            manual.write({'sab_purchase_requirement_id': first.id})
        manual.invalidate_recordset()
        (first | second).invalidate_recordset()
        self.assertFalse(manual.sab_purchase_requirement_id)
        self.assertFalse(first.odoo_purchase_line_id)
        self.assertEqual(second.odoo_purchase_line_id.sab_purchase_requirement_id, second)

    def test_bound_native_product_and_uom_are_validated_before_ordering(self):
        order, first, second = self._order_and_requirements()
        lines = self.env['purchase.order.line']
        line = order.order_line
        before = line.read(['product_id', 'product_uom_id', 'product_qty', 'price_unit'])
        invalid = self._line_values(order, first)
        invalid['product_id'] = second.odoo_product_id.id
        with self.assertRaisesRegex(ValidationError, 'Materialbedarfs'), self.env.cr.savepoint():
            lines.create(invalid)
        with self.assertRaisesRegex(ValidationError, 'Materialbedarfs'), self.env.cr.savepoint():
            line.write({'product_id': first.odoo_product_id.id})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            line.write({'product_uom_id': self.env.ref('uom.product_uom_kgm').id})
        order.invalidate_recordset()
        line.invalidate_recordset()
        (first | second).invalidate_recordset()
        self.assertEqual(order.order_line, line)
        self.assertFalse(first.odoo_purchase_line_id)
        self.assertEqual(second.odoo_purchase_line_id, line)
        self.assertEqual(line.read(['product_id', 'product_uom_id', 'product_qty', 'price_unit']), before)
        reference = line.product_id.uom_id
        pack = self.env['uom.uom'].create({
            'name': 'Synthetische Verpackung Identitätsprüfung',
            'relative_uom_id': reference.id, 'relative_factor': 6,
        })
        line.write({'product_uom_id': pack.id, 'product_qty': 0.5, 'price_unit': 120.0})
        self.assertEqual(line.product_uom_id, pack)
        self.assertAlmostEqual(second.sab_native_ordered_requirement_qty, 3.0)
        self.assertAlmostEqual(second.sab_native_received_requirement_qty, 0.0)
        self.assertFalse(second.sab_native_quantity_issue)
        # Simulate an existing inconsistent synthetic draft without changing
        # any historical record outside this rolled-back test savepoint.
        with self.assertRaisesRegex(ValidationError, 'Materialbedarfs'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('UPDATE purchase_order_line SET product_id = %s WHERE id = %s',
                                [first.odoo_product_id.id, line.id])
            line.invalidate_recordset(['product_id'], flush=False)
            order._sab_check_nonempty_purchase()
        line.invalidate_recordset()
        self.assertEqual(line.product_id, second.odoo_product_id)
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)

    def _assert_identity_issue_in_material_views(self, requirement):
        from ..models.sab_native_purchase_material_validation import _requirement_display_quantities
        from ..models.sab_material_matrix_procurement import collect_procurement_details, procurement_cells

        line = requirement.odoo_purchase_line_id
        for ordered, received, issue in (
                _requirement_display_quantities(requirement),
                _project_native_purchase_progress(requirement, line, requirement.quantity)):
            self.assertEqual((ordered, received), (0.0, 0.0))
            self.assertIn('eindeutige Materialzuordnung', issue)
        details = collect_procurement_details(requirement.bom_line_id, requirement.bom_id.line_ids)
        cells = procurement_cells(requirement.bom_line_id.ids, details)
        self.assertEqual(cells[2:], ['Nicht erfasst', 'Nicht erfasst', 'Nicht erfasst'])

    def test_pending_preflight_rejects_missing_or_extra_inverse(self):
        order, first, second = self._order_and_requirements()
        line = order.order_line
        self.assertTrue(order._sab_check_bound_purchase_sources())
        # Synthetic inconsistency only, rolled back separately for each case.
        for requirement, target in ((second, None), (first, line.id)):
            with self.subTest(requirement=requirement.id, target=target):
                with self.assertRaisesRegex(ValidationError, 'eindeutige Materialzuordnung'), self.env.cr.savepoint():
                    self.env.flush_all()
                    self.env.cr.execute(
                        'UPDATE sab_purchase_requirement SET odoo_purchase_line_id = %s WHERE id = %s',
                        [target, requirement.id])
                    (first | second).invalidate_recordset(['odoo_purchase_line_id'], flush=False)
                    if target:
                        self._assert_identity_issue_in_material_views(second)
                    order._sab_check_bound_purchase_sources()
                (first | second).invalidate_recordset(['odoo_purchase_line_id'], flush=False)
                self.assertTrue(order._sab_check_bound_purchase_sources())
        # The real release entry must also refuse a broken reciprocal link.
        with self.assertRaisesRegex(ValidationError, 'eindeutige Materialzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('UPDATE sab_purchase_requirement SET odoo_purchase_line_id = NULL WHERE id = %s',
                                [second.id])
            second.invalidate_recordset(['odoo_purchase_line_id'], flush=False)
            order.button_approve()
        order.invalidate_recordset()
        (first | second).invalidate_recordset()
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        self.assertFalse(first.odoo_purchase_line_id)
        self.assertEqual(second.odoo_purchase_line_id, line)

    def test_pending_preflight_rejects_duplicate_forward_in_other_order(self):
        order, first, second = self._order_and_requirements()
        other = self.env['purchase.order'].create({
            'partner_id': order.partner_id.id,
            'company_id': order.company_id.id,
            'sab_is_suite_order': True,
            'sab_supplier_id': order.sab_supplier_id.id,
        })
        values = self._line_values(other, second)
        values.pop('sab_purchase_requirement_id')
        duplicate = self.env['purchase.order.line'].create(values)
        self.assertTrue(order._sab_check_bound_purchase_sources())
        with self.assertRaisesRegex(ValidationError, 'eindeutige Materialzuordnung'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('UPDATE purchase_order_line SET sab_purchase_requirement_id = %s WHERE id = %s',
                                [second.id, duplicate.id])
            duplicate.invalidate_recordset(['sab_purchase_requirement_id'], flush=False)
            self._assert_identity_issue_in_material_views(second)
            order._sab_check_bound_purchase_sources()
        duplicate.invalidate_recordset()
        self.assertFalse(duplicate.sab_purchase_requirement_id)
        self.assertTrue(order._sab_check_bound_purchase_sources())
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        self.assertEqual(second.odoo_purchase_line_id, order.order_line)
        self.assertFalse(first.odoo_purchase_line_id)

    def test_pending_preflight_rejects_foreign_requirement_bom(self):
        order, first, second = self._order_and_requirements()
        source_bom = second.bom_id
        other_project = self.env['project.project'].create({
            'name': 'Synthetisches fremdes Projekt', 'partner_id': self.customer.id,
        })
        other_order = self.env['sale.order'].create({
            'partner_id': self.customer.id, 'sab_project_id': other_project.id,
            'sab_calculation_source': 'schematic',
        })
        other = self.env['sab.project.bom'].create({
            'name': 'Synthetische fremde Materialanforderung',
            'order_id': other_order.id,
            'project_id': other_project.id,
        })
        # A historically inconsistent synthetic origin must not be approved,
        # sent, or used to create another RFQ. Never repair it automatically.
        with self.assertRaisesRegex(ValidationError, 'gehört nicht'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('UPDATE sab_purchase_requirement SET bom_id = %s WHERE id = %s',
                                [other.id, second.id])
            second.invalidate_recordset(['bom_id'], flush=False)
            progress = _project_native_purchase_progress(second, order.order_line, second.quantity)
            self.assertEqual(progress[:2], (0.0, 0.0))
            self.assertIn('Stücklistenposition', progress[2])
            order._sab_check_open_order_dispatch()
        second.invalidate_recordset()
        with self.assertRaisesRegex(ValidationError, 'gehört nicht'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('UPDATE sab_purchase_requirement SET bom_id = %s WHERE id = %s',
                                [other.id, second.id])
            second.invalidate_recordset(['bom_id'], flush=False)
            order.button_approve()
        second.invalidate_recordset()
        with self.assertRaisesRegex(ValidationError, 'gehört nicht'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute('UPDATE sab_purchase_requirement SET bom_id = %s WHERE id = %s',
                                [other.id, first.id])
            first.invalidate_recordset(['bom_id'], flush=False)
            first._sab_check_native_purchase_company()
        (first | second).invalidate_recordset()
        order.invalidate_recordset()
        self.assertEqual(second.bom_id, source_bom)
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.picking_ids)
        self.assertTrue(order._sab_check_bound_purchase_sources())

    def test_direct_native_batch_rolls_back_after_second_supplier_order(self):
        """A caller catching a late validation error must not keep partial RFQs."""
        from unittest.mock import patch

        requirements = self._create_released_requirements()
        first, second = requirements
        first.write({
            'supplier_product_id': self.supplier_b_product_a.id,
            'unit_purchase_price': 9.0,
        })
        self.assertNotEqual(first.supplier_product_id.supplier_id,
                            second.supplier_product_id.supplier_id)
        orders = self.env['purchase.order']
        domain = [('sab_is_suite_order', '=', True)]
        before_orders = orders.search(domain).ids
        tracked = ['odoo_purchase_line_id', 'quantity_to_order', 'state']
        before_requirements = requirements.read(tracked)
        original_create = type(orders).create
        created = []

        def create_then_fail(recordset, values):
            result = original_create(recordset, values)
            if result.filtered('sab_is_suite_order'):
                created.extend(result.ids)
                if len(created) == 2:
                    raise ValidationError('synthetic late RFQ failure')
            return result

        # No caller-side savepoint: the operative entry must roll back itself.
        with patch.object(type(orders), 'create', create_then_fail):
            with self.assertRaisesRegex(ValidationError, 'synthetic late RFQ failure'):
                requirements.action_create_standard_purchase_orders()
        self.assertEqual(len(created), 2)
        self.env.invalidate_all()
        self.assertEqual(orders.search(domain).ids, before_orders)
        self.assertFalse(orders.browse(created).exists())
        self.assertEqual(requirements.read(tracked), before_requirements)
        action = requirements.action_create_standard_purchase_orders()
        result = orders.browse(action['domain'][0][2])
        self.assertEqual(len(result), 2)
        self.assertEqual(set(result.mapped('partner_id').ids),
                         {self.supplier_a.partner_id.id, self.supplier_b.partner_id.id})
        self.assertEqual(set(result.order_line.mapped('sab_purchase_requirement_id').ids),
                         set(requirements.ids))
        self.assertEqual(len(result.order_line), 2)

    def test_merge_preflight_rejects_broken_target_before_relocation(self):
        from unittest.mock import patch
        from ..models import sab_purchase_bulk_and_merge as merge_module

        target, first, second = self._order_and_requirements()
        action = first.action_create_standard_purchase_orders()
        source = self.env['purchase.order'].browse(action['domain'][0][2])
        self.assertEqual(len(source), 1)
        self.assertLess(target.id, source.id)
        self.assertEqual(merge_module._sab_merge_group_key(target),
                         merge_module._sab_merge_group_key(source))
        target_line, source_line = target.order_line, source.order_line
        self.assertEqual(second.odoo_purchase_line_id, target_line)
        self.assertEqual(first.odoo_purchase_line_id, source_line)
        orders = target | source
        with patch.object(merge_module, 'relocate_nonstock_draft_lines',
                          wraps=merge_module.relocate_nonstock_draft_lines) as relocate:
            # Synthetic inconsistent target only; the valid source must not
            # be moved and no order cancelled before the rejection.
            with self.assertRaisesRegex(ValidationError, 'eindeutige Materialzuordnung'), self.env.cr.savepoint():
                self.env.flush_all()
                self.env.cr.execute('UPDATE sab_purchase_requirement SET odoo_purchase_line_id = NULL WHERE id = %s',
                                    [second.id])
                second.invalidate_recordset(['odoo_purchase_line_id'], flush=False)
                orders.action_sab_merge_selected_orders()
            relocate.assert_not_called()
        orders.invalidate_recordset()
        (first | second).invalidate_recordset()
        self.assertEqual(target.order_line, target_line)
        self.assertEqual(source.order_line, source_line)
        self.assertEqual(orders.mapped('state'), ['draft', 'draft'])
        self.assertFalse(orders.picking_ids)
        self.assertEqual(second.odoo_purchase_line_id, target_line)
        # A valid retry still merges both headers, preserving both identities.
        result = orders.action_sab_merge_selected_orders()
        self.assertEqual(result['domain'][0][2], [target.id])
        self.assertEqual(set(target.order_line.ids), set((target_line | source_line).ids))
        self.assertFalse(source.order_line)
        self.assertEqual(source.state, 'cancel')
        self.assertEqual(first.odoo_purchase_line_id, source_line)
        self.assertEqual(second.odoo_purchase_line_id, target_line)
        self.assertFalse(orders.picking_ids)
