"""These regression cases need Odoo 19 + PostgreSQL; not isolated helper tests."""
from copy import deepcopy
from unittest.mock import patch

from lxml import etree
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase

from .material_purchase_test_security import restrict_sales_access


class TestMaterialControl(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Material control customer'})
        cls.project = cls.env['project.project'].create({'name': 'Material control project', 'partner_id': cls.partner.id})
        cls.product = cls.env['sab.product'].create({'name': 'Material A', 'price_mode': 'fixed', 'fixed_purchase_price': 10})
        cls.replacement = cls.env['sab.product'].create({'name': 'Material B', 'price_mode': 'fixed', 'fixed_purchase_price': 17})
        cls.item = cls.env['sab.calculation.item'].create({'name': 'Material calculation', 'quotation_text': 'Material',
            'product_line_ids': [Command.create({'product_id': cls.product.id, 'quantity': 2, 'unit': 'pcs'})]})

    def order(self, names=('UV1', 'UV2'), **values):
        order = self.env['sale.order'].create(dict({'partner_id': self.partner.id, 'sab_project_id': self.project.id,
            'sab_calculation_source': 'schematic'}, **values))
        Line = self.env['sab.offer.calculation.line']
        for i, name in enumerate(names):
            Line.create({'order_id': order.id, 'line_type': 'cabinet', 'description': name, 'sequence': i*100+10})
            Line.create({'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 3, 'sequence': i*100+20})
            Line.create({'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': i*100+30})
        order.action_sab_release_offer(); order.write({'state': 'sale'})
        return order

    def cabinets(self, order):
        order.action_generate_sab_cabinet_boms()
        return order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet').sorted('id')

    def package(self, order, cabinets):
        cabinets.action_release()
        wizard = self.env['sab.procurement.package.wizard'].create({'order_id': order.id,
            'sab_cabinet_first': True, 'cabinet_bom_ids': [Command.set(cabinets.ids)]})
        return self.env['sab.project.bom'].browse(wizard.action_create_procurement_package()['res_id'])

    def edit(self, group):
        return self.env['sab.bom.material.edit'].create({'group_id': group.id, 'reason': 'Technischer Mengenabgleich'})

    def apply(self, wizard):
        wizard.confirm_allocation = True
        return wizard.action_apply()

    def supplier_product(self, product):
        supplier = self.env['sab.supplier'].create({'name': 'Material test supplier'})
        return self.env['sab.supplier.product'].create({
            'supplier_id': supplier.id, 'product_id': product.id,
            'supplier_article_number': 'MATERIAL-%s' % product.id,
            'purchase_price': product.fixed_purchase_price,
        })

    def receive(self, product, quantity):
        return self.env['sab.stock.movement'].create({
            'product_id': product.id, 'odoo_product_id': product.odoo_product_id.id,
            'movement_type': 'receipt', 'quantity': quantity, 'unit': 'pcs',
            'unit_cost': product.fixed_purchase_price,
        })

    def test_signal_dependency_paths_are_searchable(self):
        import warnings

        for model in ('sab.project.bom.line', 'sab.bom.material.group'):
            for name in ('sab_purchase_signal', 'sab_purchase_max_quantity'):
                field = self.env[model]._fields[name]
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always')
                    paths = list(field.resolve_depends(self.env.registry))
                self.assertFalse([str(w.message) for w in caught
                                  if 'should be searchable' in str(w.message)])
                self.assertTrue(any(path[-1].model_name == 'product.template'
                                    and path[-1].name == name for path in paths))

    def test_signal_cache_tracks_master_color_and_limit_changes(self):
        template = self.product.odoo_product_id.product_tmpl_id
        template.write({'sab_purchase_signal': 'green', 'sab_purchase_max_quantity': 0})
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        lines = cabinets.mapped('line_ids') | package.line_ids
        group = package.sab_material_group_ids
        self.assertEqual(len(group), 1)
        baseline = package.sab_material_calculated_ek
        for color, limit in [('green', 0), ('yellow', 5), ('yellow', 9), ('red', 9), ('green', 0)]:
            template.write({'sab_purchase_signal': color, 'sab_purchase_max_quantity': limit})
            # Keep cached recordsets; do not mask missing invalidation with a reload.
            self.assertEqual(set(lines.mapped('sab_purchase_signal')), {color})
            self.assertEqual(set(lines.mapped('sab_purchase_max_quantity')), {limit})
            self.assertEqual(group.sab_purchase_signal, color)
            self.assertEqual(group.sab_purchase_max_quantity, limit)
            self.assertEqual(package.sab_material_calculated_ek, baseline)

    def test_signal_cache_tracks_technical_product_substitution(self):
        self.product.odoo_product_id.product_tmpl_id.write({'sab_purchase_signal': 'green'})
        self.replacement.odoo_product_id.product_tmpl_id.write({
            'sab_purchase_signal': 'yellow', 'sab_purchase_max_quantity': 3})
        cabinet = self.cabinets(self.order(names=('UV1',)))[0]
        row = cabinet.line_ids
        self.assertEqual(row.sab_purchase_signal, 'green')
        row.write({'odoo_product_id': self.replacement.odoo_product_id.id})
        self.assertEqual(row.sab_signal_product_id, self.replacement.odoo_product_id)
        self.assertEqual(row.sab_purchase_signal, 'yellow')
        self.assertEqual(row.sab_purchase_max_quantity, 3)
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)

    def test_cost_preview_shows_offer_and_current_edit_deltas(self):
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        wizard = self.edit(package.sab_material_group_ids)
        self.assertTrue(wizard.comparison_known)
        self.assertEqual(wizard.base_ek, 120)
        self.assertTrue(wizard.technical_known)
        self.assertEqual(wizard.technical_ek, 120)
        self.assertEqual(wizard.offer_delta_ek, 0)
        first = wizard.line_ids.filtered(lambda l: l.cabinet_bom_id == cabinets[0])
        first.quantity = 9
        self.assertEqual(first.before_line_ek, 60)
        self.assertEqual(first.after_line_ek, 90)
        self.assertEqual(first.line_delta_ek, 30)
        self.assertEqual(wizard.preview_total_ek, 150)
        self.assertEqual(wizard.edit_delta_ek, 30)
        self.assertEqual(wizard.offer_delta_ek, 30)
        self.assertEqual(wizard.offer_delta_percent, 25.0)
        self.assertEqual(wizard.technical_delta_ek, 30)
        self.assertEqual(first.offer_line_ek, 60)
        self.assertEqual(first.technical_line_ek, 60)
        self.assertEqual(first.offer_line_delta_ek, 30)
        self.assertEqual(first.technical_line_delta_ek, 30)
        self.apply(wizard)
        following = self.edit(package.sab_material_group_ids)
        self.assertEqual(following.base_ek, 120)
        self.assertEqual(following.current_total_ek, 150)
        self.assertEqual(following.edit_delta_ek, 0)
        self.assertEqual(following.offer_delta_ek, 30)
        self.assertEqual(following.technical_delta_ek, 30)

    def test_purchase_preview_missing_price_is_not_a_saving(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        technical = deepcopy(cabinets.mapped('sab_material_release_rows'))
        wizard = self.edit(package.sab_material_group_ids)
        first = wizard.line_ids.filtered(lambda l: l.cabinet_bom_id == cabinets[0])
        currency = order.company_id.currency_id.name
        self.assertTrue(wizard.preview_prices_complete)
        first.unit_purchase_price = 0
        self.assertTrue(wizard.preview_valid)
        self.assertFalse(wizard.preview_prices_complete)
        tree = etree.HTML(str(wizard.cost_comparison_html))
        def summary(label):
            cells = tree.xpath("(//table)[1]//tr[td[1]=$label]/td", label=label)
            self.assertEqual(len(cells), 7)
            return [''.join(cell.itertext()) for cell in cells]
        self.assertEqual(summary('UV1')[3:6], ['Nicht erfasst'] * 3)
        self.assertEqual(summary('UV2')[3], '60,00 ' + currency)
        self.assertEqual(summary('Projekt: alle erzeugten Schrankstücklisten')[3:6],
                         ['Nicht erfasst'] * 3)
        details = tree.xpath('(//table)[2]//tr[td[1][starts-with(string(.), "UV1")]]/td')
        self.assertEqual(len(details), 6)
        self.assertIn('Nicht erfasst', ''.join(details[3].itertext()))
        self.assertEqual([''.join(cell.itertext()) for cell in details[4:]], ['Nicht erfasst'] * 2)
        first.unit_purchase_price = 12
        self.assertTrue(wizard.preview_prices_complete)
        self.assertEqual(wizard.offer_delta_ek, 12)
        self.assertEqual(wizard.technical_delta_ek, 12)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_release_rows'), technical)
        self.assertEqual(cabinets[0].line_ids.unit_purchase_price, 10)

    def test_01_original_material_ek_is_frozen(self):
        cabinet = self.cabinets(self.order())[0]
        self.assertTrue(cabinet.sab_material_baseline_known)
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)
        self.assertEqual(cabinet.sab_material_current_ek, 60)
        cabinet.line_ids.quantity = 9
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)
        self.assertEqual(cabinet.sab_material_current_ek, 90)
        self.assertEqual(cabinet.sab_material_delta, 30)
        self.assertEqual(cabinet.sab_material_delta_percent, 50)

    def test_02_replacement_changes_current_ek_only(self):
        cabinet = self.cabinets(self.order())[0]
        cabinet.line_ids.odoo_product_id = self.replacement.odoo_product_id
        self.assertEqual(cabinet.sab_material_current_ek, 102)
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)
        cabinet.action_release()
        self.assertEqual(cabinet.sab_material_release_ek, 102)

    def test_03_repeat_generation_does_not_reset_cost_basis(self):
        order = self.order(); cabinets = self.cabinets(order)
        cabinets[0].line_ids.quantity = 12
        self.cabinets(order)
        self.assertEqual(cabinets[0].sab_material_calculated_ek, 60)
        self.assertEqual(cabinets[0].sab_material_current_ek, 120)

    def test_04_native_article_is_one_group_with_both_cabinets(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        self.assertEqual(len(package.sab_material_group_ids),1)
        group=package.sab_material_group_ids
        self.assertEqual(group.quantity,12)
        self.assertEqual(group.purchase_total,120)
        self.assertIn('UV1: 6',group.allocation_text);self.assertIn('UV2: 6',group.allocation_text)
        self.assertEqual(len(package.line_ids),2)  # provenance, not duplicated purchasing display

    def test_05_optional_lv_survives_handover(self):
        order=self.order(); cabinets=self.cabinets(order)
        cabinets[0].line_ids.sab_lv_position='1.1.1'
        cabinets[1].line_ids.sab_lv_position='NTG 2'
        package=self.package(order,cabinets)
        self.assertEqual(set(package.line_ids.mapped('sab_lv_position')),{'1.1.1','NTG 2'})
        self.assertIn('1.1.1',package.sab_material_group_ids.allocation_text)
        self.assertIn('NTG 2',package.sab_material_group_ids.allocation_text)

    def test_06_missing_lv_is_not_a_release_error(self):
        order=self.order(); cabinets=self.cabinets(order)
        self.assertFalse(any(cabinets.mapped('line_ids.sab_lv_position')))
        package=self.package(order,cabinets)
        self.assertEqual(package.sab_material_current_ek,120)

    def test_07_quantity_change_updates_exact_source_and_costs(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids)
        first=wizard.line_ids.filtered(lambda r:r.cabinet_bom_id==cabinets[0])
        first.quantity=9; self.apply(wizard)
        self.assertEqual(cabinets[0].line_ids.quantity,9)
        self.assertEqual(cabinets[1].line_ids.quantity,6)
        self.assertEqual(package.sab_material_group_ids.quantity,15)
        self.assertEqual(package.sab_material_current_ek,150)
        self.assertEqual(package.sab_material_calculated_ek,120)
        self.assertFalse(cabinets[0].sab_material_recheck)
        self.assertFalse(cabinets[1].sab_material_recheck)
        self.assertFalse(package.sab_material_recheck_required)
        self.assertNotEqual(cabinets[0].sab_engineering_status,'recheck')
        self.assertEqual(len(package.sab_material_change_ids),1)

    def test_08_product_exchange_splits_display_without_losing_provenance(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids)
        first=wizard.line_ids.filtered(lambda r:r.cabinet_bom_id==cabinets[0])
        first.write({'odoo_product_id':self.replacement.odoo_product_id.id,'unit_purchase_price':17})
        self.apply(wizard)
        self.assertEqual(cabinets[0].line_ids.odoo_product_id,self.replacement.odoo_product_id)
        self.assertEqual(cabinets[1].line_ids.odoo_product_id,self.product.odoo_product_id)
        self.assertEqual(len(package.sab_material_group_ids),2)
        self.assertEqual(package.sab_material_current_ek,162)
        self.assertEqual(package.sab_material_calculated_ek,120)

    def test_09_noop_dialog_has_no_revision_side_effect(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids); self.apply(wizard)
        self.assertEqual(package.sab_material_revision,0)
        self.assertFalse(package.sab_material_change_ids)
        self.assertFalse(package.sab_material_recheck_required)

    def test_10_missing_acknowledgement_is_rejected(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids);wizard.line_ids[0].quantity=9
        with self.assertRaises(ValidationError),self.env.cr.savepoint():wizard.action_apply()
        self.assertEqual(sum(cabinets.mapped('line_ids.quantity')),12)

    def test_11_existing_assignment_cannot_be_redirected(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids)
        wizard.line_ids[0].cabinet_bom_id=cabinets[1]
        with self.assertRaises(ValidationError),self.env.cr.savepoint():self.apply(wizard)

    def test_12_explicit_new_allocation_in_selected_cabinet(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids)
        wizard.write({'line_ids':[Command.create({'cabinet_bom_id':cabinets[0].id,
            'odoo_product_id':self.product.odoo_product_id.id,'quantity':4,'unit':'pcs','unit_purchase_price':10,
            'lv_position':'1.1.7'})]})
        self.apply(wizard)
        self.assertEqual(sum(cabinets[0].line_ids.mapped('quantity')),10)
        self.assertEqual(package.sab_material_group_ids.quantity,16)
        self.assertIn('1.1.7',package.sab_material_group_ids.allocation_text)
        self.assertEqual(cabinets[0].sab_material_calculated_ek,60)

    def test_13_stale_dialog_does_not_overwrite_new_revision(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        first=self.edit(package.sab_material_group_ids);second=self.edit(package.sab_material_group_ids)
        first.line_ids[0].quantity=9;self.apply(first)
        second.line_ids[0].quantity=14
        with self.assertRaises(ValidationError),self.env.cr.savepoint():self.apply(second)
        self.assertEqual(package.sab_material_group_ids.quantity,15)

    def test_14_public_release_guards_stay_closed(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        for row in (cabinets[0].line_ids | package.line_ids):
            with self.assertRaises(ValidationError),self.env.cr.savepoint():row.write({'quantity':99})
            with self.assertRaises(AccessError),self.env.cr.savepoint():row._sab_apply_controlled_values({'quantity':99})

    def test_15_base_ek_cannot_be_forged(self):
        cabinet=self.cabinets(self.order())[0]
        with self.assertRaises(ValidationError),self.env.cr.savepoint():
            cabinet.with_context(sab_material_control_service=True).write({'sab_material_baseline':[]})
        self.assertEqual(cabinet.sab_material_calculated_ek,60)

    def test_16_audit_record_is_immutable(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids);wizard.line_ids[0].quantity=9;self.apply(wizard)
        audit=package.sab_material_change_ids
        with self.assertRaises(AccessError),self.env.cr.savepoint():audit.sudo().write({'reason':'erase'})
        with self.assertRaises(AccessError),self.env.cr.savepoint():audit.sudo().unlink()

    def test_17_purchasing_change_does_not_require_a_second_technical_release(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids);wizard.line_ids[0].quantity=9;self.apply(wizard)
        package.action_release_for_purchase()
        self.assertEqual(package.purchase_release_state, 'released')
        self.assertEqual(set(cabinets.mapped('state')), {'released'})
        self.assertFalse(package.sab_material_recheck_required)

    def test_18_price_only_change_preserves_technical_approval(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        wizard=self.edit(package.sab_material_group_ids);wizard.line_ids[0].unit_purchase_price=12;self.apply(wizard)
        self.assertFalse(package.sab_material_recheck_required)
        self.assertEqual(package.sab_material_current_ek,132)
        self.assertEqual(package.sab_material_calculated_ek,120)

    def test_19_cost_review_rejects_stale_material(self):
        cabinet=self.cabinets(self.order())[0]
        review=self.env['sab.bom.material.review'].create({'bom_id':cabinet.id})
        cabinet.line_ids.quantity=9
        with self.assertRaises(ValidationError),self.env.cr.savepoint():review.action_confirm()
        self.assertEqual(cabinet.state,'draft')

    def test_20_zero_price_requires_explicit_cost_acknowledgement(self):
        cabinet=self.cabinets(self.order())[0]
        cabinet.line_ids.unit_purchase_price=0
        review=self.env['sab.bom.material.review'].create({'bom_id':cabinet.id})
        with self.assertRaises(ValidationError),self.env.cr.savepoint():review.action_confirm()
        review.acknowledge_unknown=True;review.action_confirm()
        self.assertEqual(cabinet.state,'released')

    def test_release_review_price_visibility_tracks_binding_material(self):
        cabinet = self.cabinets(self.order())[0]
        review = self.env['sab.bom.material.review'].create({'bom_id': cabinet.id})
        self.assertTrue(review.offer_price_complete)
        self.assertTrue(review.current_price_complete)
        self.assertTrue(review.delta_price_complete)
        self.assertEqual((review.calculated_ek, review.current_ek), (60, 60))
        spec = {name: {} for name in ('offer_price_complete', 'current_price_complete',
            'delta_price_complete', 'source_changed', 'comparison_known', 'zero_price_count',
            'calculated_ek', 'current_ek', 'delta')}
        expected = review.expected_fingerprint
        self.assertFalse(review.web_read(spec)[0]['source_changed'])
        cabinet.line_ids.unit_purchase_price = 0
        self.assertEqual(cabinet.line_ids.unit_purchase_price, 0)
        self.assertEqual(cabinet.sab_material_current_ek, 0)
        # Odoo intentionally does not propagate persistent-model dependency
        # triggers into an already cached transient. Exercise the real form
        # re-read without clearing the ORM cache from the test.
        displayed = review.web_read(spec)[0]
        self.assertTrue(displayed['offer_price_complete'])
        self.assertFalse(displayed['current_price_complete'])
        self.assertFalse(displayed['delta_price_complete'])
        self.assertTrue(displayed['comparison_known'])
        self.assertEqual(displayed['zero_price_count'], 1)
        self.assertTrue(displayed['source_changed'])
        self.assertEqual(review.expected_fingerprint, expected)
        review.acknowledge_unknown = True
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_confirm()
        fresh = self.env['sab.bom.material.review'].create({'bom_id': cabinet.id})
        displayed = fresh.web_read(spec)[0]
        self.assertFalse(displayed['delta_price_complete'])
        self.assertFalse(displayed['source_changed'])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            fresh.action_confirm()
        self.assertEqual(cabinet.state, 'draft')
        cabinet.line_ids.unit_purchase_price = 12
        displayed = review.web_read(spec)[0]
        self.assertTrue(displayed['current_price_complete'])
        self.assertTrue(displayed['delta_price_complete'])
        self.assertTrue(displayed['source_changed'])
        self.assertEqual((displayed['calculated_ek'], displayed['current_ek'], displayed['delta']), (60, 72, 12))
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)
        self.assertEqual(cabinet.state, 'draft')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            fresh.action_confirm()
        latest = self.env['sab.bom.material.review'].create({'bom_id': cabinet.id})
        self.assertFalse(latest.web_read(spec)[0]['source_changed'])
        latest.action_confirm()
        self.assertEqual(cabinet.state, 'released')
        self.assertEqual(cabinet.sab_material_release_ek, 72)
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)

    def test_release_review_stale_warning_in_compiled_view(self):
        arch = etree.fromstring(self.env['sab.bom.material.review'].get_view(
            view_id=self.env.ref('sab_project.sab_material_cost_review_form').id,
            view_type='form')['arch'].encode())
        self.assertTrue(arch.xpath("//field[@name='source_changed']"))
        # Stale data must hide both the regular release and the optional
        # handover. On fresh data exactly one confirmation is visible.
        actions = arch.xpath("//button[@name='action_confirm']")
        self.assertEqual(len(actions), 2)
        self.assertEqual({button.get('invisible') for button in actions}, {
            "source_changed or context.get('sab_matrix_handover')",
            "source_changed or not context.get('sab_matrix_handover')",
        })
        self.assertTrue(arch.xpath("//div[@invisible='not source_changed']"))

    def test_21_quote_and_catalogue_are_not_changed_by_purchasing(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        before=[(r.id,r.quantity,r.recommended_net_price,r.lv_position) for r in order.sab_calculation_line_ids]
        wizard=self.edit(package.sab_material_group_ids);wizard.line_ids[0].quantity=9;self.apply(wizard)
        self.assertEqual(before,[(r.id,r.quantity,r.recommended_net_price,r.lv_position) for r in order.sab_calculation_line_ids])
        self.assertEqual(self.item.product_line_ids.quantity,2)
        self.assertEqual(self.product.fixed_purchase_price,10)

    def test_22_existing_production_blocks_retroactive_revision(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        cabinets[0].action_create_production_order()
        with self.assertRaises(ValidationError),self.env.cr.savepoint():self.edit(package.sab_material_group_ids)

    def test_23_display_and_release_actions_are_in_compiled_view(self):
        arch=etree.fromstring(self.env['sab.project.bom'].get_view(
            view_id=self.env.ref('sab_project.view_sab_project_bom_form').id,view_type='form')['arch'].encode())
        for name in ('sab_material_current_ek','sab_material_calculated_ek','sab_material_delta','sab_material_group_ids'):
            self.assertTrue(arch.xpath("//field[@name='%s']"%name))
        for name in ('action_review_material_costs','action_review_purchase_costs'):
            self.assertTrue(arch.xpath("//button[@name='%s']"%name))

    def test_24_new_user_without_purchasing_role_cannot_open_edit(self):
        order=self.order(); cabinets=self.cabinets(order); package=self.package(order,cabinets)
        user=self.env['res.users'].with_context(no_reset_password=True).create({'name':'Material read only',
            'login':'sab-material-read-only','group_ids':[Command.set([self.env.ref('base.group_user').id])]})
        with self.assertRaises(AccessError):package.sab_material_group_ids.with_user(user).action_edit_allocations()

    def test_25_old_bom_without_captured_baseline_is_explicitly_unknown(self):
        order=self.order();order.action_generate_sab_bom()
        cabinet=order.sab_bom_ids.filtered(lambda b:b.bom_scope=='cabinet')[0]
        self.assertFalse(cabinet.sab_material_comparison_known)
        self.assertEqual(cabinet.sab_material_current_ek,60)

    def test_26_total_keeps_original_ek_when_a_source_line_is_deleted_in_draft(self):
        order=self.order();cabinets=self.cabinets(order)
        row=cabinets[0].line_ids
        self.env['sab.project.bom.line'].create({'bom_id':cabinets[0].id,'product_id':self.replacement.id,
            'quantity':2,'unit':'pcs','unit_purchase_price':17})
        row.unlink()
        self.assertEqual(cabinets[0].sab_material_current_ek,34)
        self.assertEqual(cabinets[0].sab_material_calculated_ek,60)

    def test_27_lv_reference_is_copied_from_generated_offer_position(self):
        lv=self.env['sale.order'].create({'partner_id':self.partner.id,'sab_project_id':self.project.id,
            'sab_calculation_source':'lv','sab_calculation_line_ids':[Command.create({
                'calculation_item_id':self.item.id,'quantity':1,'lv_position':'1.1.1'})]})
        lv.action_sab_release_offer()
        cabinets=self.cabinets(self.order())
        self.assertEqual(set(cabinets.mapped('line_ids.sab_lv_position')),{'1.1.1'})

    def test_28_after_handover_open_requirement_tracks_revised_cabinet(self):
        order=self.order();cabinets=self.cabinets(order)
        cabinets[0].line_ids.supplier_product_id = self.supplier_product(self.product)
        package=self.package(order,cabinets)
        action = package.action_release_for_purchase()
        self.assertEqual(action['tag'], 'reload')
        self.assertFalse(package.procurement_acknowledged)
        self.assertEqual(package.action_open_procurement_workspace()['res_model'], 'sab.bom.material.group')
        wizard=self.edit(package.sab_material_group_ids)
        first=wizard.line_ids.filtered(lambda r:r.cabinet_bom_id==cabinets[0])
        first.quantity=9;self.apply(wizard)
        req=package.purchase_requirement_ids.filtered(lambda r:r.source_cabinet_bom_id==cabinets[0])
        self.assertEqual(req.quantity,9)
        self.assertEqual(req.shortage_quantity, 9)
        self.assertEqual(req.quantity_to_order, 9)
        order_action = req.action_create_purchase_orders()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        self.assertEqual(req.odoo_purchase_line_id.product_qty, 9)
        self.assertFalse(req.purchase_order_line_id)
        self.assertFalse(package.sab_material_recheck_required)
        self.assertEqual(package.sab_material_current_ek,150)

    def test_29_reservations_are_rebuilt_immediately_after_purchasing_edit(self):
        self.receive(self.product, 20)
        order=self.order();cabinets=self.cabinets(order);package=self.package(order,cabinets)
        package.action_release_for_purchase()
        wizard=self.edit(package.sab_material_group_ids)
        first=wizard.line_ids.filtered(lambda r:r.cabinet_bom_id==cabinets[0])
        req=package.purchase_requirement_ids.filtered(lambda r:r.source_cabinet_bom_id==cabinets[0])
        self.assertEqual(req.project_reserved_quantity,6)
        first.quantity=9;self.apply(wizard)
        req.invalidate_recordset()
        self.assertEqual(req.project_reserved_quantity,9)
        self.assertEqual(req.shortage_quantity, 0)
        self.assertEqual(req.quantity_to_order, 0)
        self.assertFalse(package.sab_material_recheck_required)

    def test_30_empty_lv_survives_flush_and_purchasing_quantity_edit(self):
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets[0].line_ids.sab_lv_position = ''
        cabinets[1].line_ids.sab_lv_position = False
        package = self.package(order, cabinets)
        rows = cabinets.mapped('line_ids') | package.line_ids
        rows.flush_recordset()
        rows.invalidate_recordset()
        self.assertFalse(any(rows.mapped('sab_lv_position')))
        wizard = self.edit(package.sab_material_group_ids)
        edit = wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0])
        edit.quantity = 9
        self.apply(wizard)
        copied = package.line_ids.filtered(lambda line: line.source_cabinet_bom_id == cabinets[0])
        self.assertEqual(copied.source_cabinet_line_id, cabinets[0].line_ids)
        self.assertEqual((copied.quantity, cabinets[0].line_ids.quantity), (9, 9))
        self.assertEqual(cabinets[1].line_ids.quantity, 6)
        self.assertFalse(any(rows.mapped('sab_lv_position')))
        self.assertEqual(package.sab_material_calculated_ek, 120)
        self.assertEqual(package.sab_material_current_ek, 150)
        self.assertEqual(len(package.sab_material_change_ids), 1)

    def test_31_empty_lv_allows_price_only_revision_without_technical_recheck(self):
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets[0].line_ids.sab_lv_position = ''
        package = self.package(order, cabinets)
        wizard = self.edit(package.sab_material_group_ids)
        edit = wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0])
        edit.unit_purchase_price = 12
        self.apply(wizard)
        copied = package.line_ids.filtered(lambda line: line.source_cabinet_bom_id == cabinets[0])
        self.assertEqual(copied.unit_purchase_price, 12)
        self.assertEqual(cabinets[0].line_ids.unit_purchase_price, 12)
        self.assertFalse(package.sab_material_recheck_required)
        self.assertEqual(package.sab_material_calculated_ek, 120)
        self.assertEqual(package.sab_material_current_ek, 132)

    def test_32_genuine_preexisting_source_differences_still_block_revision(self):
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        copied = package.line_ids.filtered(lambda line: line.source_cabinet_bom_id == cabinets[0])
        cases = (('quantity', 7.0), ('unit', 'm'), ('optional', True),
                 ('unit_purchase_price', 11.0), ('sab_lv_position', 'DIFFERENT-LV'))
        for field, value in cases:
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValidationError, 'Abweichendes Feld'), self.env.cr.savepoint():
                    # Test-only corruption: simulate a real divergence *before*
                    # the dialog opens. Production CRUD guards stay unchanged.
                    copied.flush_recordset()
                    self.env.cr.execute(
                        'UPDATE sab_project_bom_line SET ' + field + ' = %s WHERE id = %s',
                        [value, copied.id])
                    copied.invalidate_recordset([field])
                    copied.modified([field])
                    wizard = self.edit(package.sab_material_group_ids)
                    edit = wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0])
                    edit.quantity = 9
                    self.apply(wizard)
                copied.invalidate_recordset()
                self.assertEqual(cabinets[0].line_ids.quantity, 6)
                self.assertEqual(copied.quantity, 6)
                self.assertFalse(package.sab_material_change_ids)
                self.assertEqual(package.sab_material_revision, 0)

    def test_33_existing_lv_and_ntg_are_preserved_during_purchasing_edit(self):
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets[0].line_ids.sab_lv_position = '1.1.1'
        cabinets[1].line_ids.sab_lv_position = 'NTG 2'
        package = self.package(order, cabinets)
        wizard = self.edit(package.sab_material_group_ids)
        wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0]).quantity = 9
        self.apply(wizard)
        for cabinet, code in zip(cabinets, ('1.1.1', 'NTG 2')):
            copied = package.line_ids.filtered(lambda line: line.source_cabinet_bom_id == cabinet)
            self.assertEqual(cabinet.line_ids.sab_lv_position, code)
            self.assertEqual(copied.sab_lv_position, code)
        self.assertEqual(package.sab_material_group_ids.quantity, 15)

    def test_34_noop_with_empty_lv_keeps_frozen_material_and_history(self):
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets[0].line_ids.sab_lv_position = ''
        package = self.package(order, cabinets)
        before = package._sab_material_rows()
        source_before = [cabinet._sab_material_rows() for cabinet in cabinets]
        self.apply(self.edit(package.sab_material_group_ids))
        self.assertEqual(package._sab_material_rows(), before)
        self.assertEqual([cabinet._sab_material_rows() for cabinet in cabinets], source_before)
        self.assertEqual(package.sab_material_revision, 0)
        self.assertFalse(package.sab_material_change_ids)

    def test_35_first_technical_release_is_still_required(self):
        order = self.order()
        cabinets = self.cabinets(order)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard = self.env['sab.procurement.package.wizard'].create({
                'order_id': order.id, 'sab_cabinet_first': True,
                'cabinet_bom_ids': [Command.set(cabinets.ids)],
            })
            wizard.action_create_procurement_package()
        self.assertEqual(set(cabinets.mapped('state')), {'draft'})
        self.assertFalse(order.sab_bom_ids.filtered(lambda b: b.bom_scope == 'procurement'))

    def test_36_offer_technical_and_edit_cost_bases_are_distinct_and_frozen(self):
        order = self.order()
        cabinets = self.cabinets(order)
        cabinets[0].line_ids.quantity = 8
        package = self.package(order, cabinets)
        release_rows = deepcopy(cabinets[0].sab_material_release_rows)
        self.assertTrue(cabinets[0].sab_material_release_rows_known)
        known, all_rows = package._sab_material_technical_rows()
        self.assertTrue(known)
        self.assertEqual(sum(row['quantity'] for row in all_rows), 14)
        wizard = self.edit(package.sab_material_group_ids)
        edit = wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0])
        edit.quantity = 9
        self.assertEqual((edit.offer_line_ek, edit.technical_line_ek, edit.before_line_ek), (60, 80, 80))
        self.assertEqual((edit.offer_line_delta_ek, edit.technical_line_delta_ek, edit.line_delta_ek), (30, 10, 10))
        self.assertEqual((wizard.offer_delta_ek, wizard.technical_delta_ek, wizard.edit_delta_ek), (30, 10, 10))
        self.apply(wizard)
        cabinets[0].action_release()
        self.assertEqual(cabinets[0].sab_material_release_ek, 80)
        self.assertEqual(cabinets[0].sab_material_release_rows, release_rows)
        following = self.edit(package.sab_material_group_ids)
        self.assertEqual((following.base_ek, following.technical_ek, following.current_total_ek), (120, 140, 150))
        self.assertEqual((following.offer_delta_ek, following.technical_delta_ek, following.edit_delta_ek), (30, 10, 0))

    def test_37_technical_release_snapshot_cannot_be_forged(self):
        cabinet = self.cabinets(self.order())[0]
        cabinet.action_release()
        original = deepcopy(cabinet.sab_material_release_rows)
        for values in ({'sab_material_release_rows': []}, {'sab_material_release_rows_known': False}):
            with self.subTest(values=values):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    cabinet.with_context(sab_material_control_service=True).write(values)
        self.assertEqual(cabinet.sab_material_release_rows, original)
        self.assertTrue(cabinet.sab_material_release_rows_known)

    def test_38_pure_purchaser_can_replace_material_and_create_order_proposal(self):
        self._exercise_pure_purchaser_material(restrict_sales=True)

    def test_38_native_stock_role_can_replace_material_and_create_order_proposal(self):
        self._exercise_pure_purchaser_material(restrict_sales=False)

    def _exercise_pure_purchaser_material(self, restrict_sales):
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Material purchaser', 'login': 'sab-material-purchaser',
            'company_id': self.env.company.id,
            'company_ids': [Command.set(self.env.company.ids)],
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
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        supplier_product = self.supplier_product(self.replacement)
        if restrict_sales:
            restrict_sales_access(self, user, order)
        action = package.sab_material_group_ids.with_user(user).action_edit_allocations()
        wizard = self.env['sab.bom.material.edit'].with_user(user).browse(action['res_id'])
        wizard.line_ids.write({
            'odoo_product_id': self.replacement.odoo_product_id.id,
            'supplier_product_id': supplier_product.id,
            'unit_purchase_price': 17, 'quantity': 9,
        })
        wizard.write({'reason': 'Verfügbaren Alternativartikel verwenden', 'confirm_allocation': True})
        wizard.action_apply()
        req = package.purchase_requirement_ids
        self.assertEqual(req.odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual(req.quantity_to_order, 9)
        self.assertEqual(package.sab_material_change_ids.changed_by_id, user)
        self.assertFalse(package.sab_material_recheck_required)
        order_action = package.sab_material_group_ids.with_user(user).action_prepare_purchase()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        self.assertEqual(req.odoo_purchase_line_id.product_id, self.replacement.odoo_product_id)
        self.assertEqual(req.odoo_purchase_line_id.product_qty, 9)
        self.assertEqual(req.odoo_purchase_order_id.state, 'draft')
        self.assertFalse(req.purchase_order_line_id)

    def test_39_product_swap_releases_old_article_and_reserves_new_article_only(self):
        self.receive(self.product, 20)
        self.receive(self.replacement, 4)
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        first_req = package.purchase_requirement_ids.filtered(lambda req: req.source_cabinet_bom_id == cabinets[0])
        other_req = package.purchase_requirement_ids - first_req
        other_movements = other_req.stock_movement_ids
        wizard = self.edit(package.sab_material_group_ids)
        edit = wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0])
        edit.write({'odoo_product_id': self.replacement.odoo_product_id.id, 'unit_purchase_price': 17})
        self.apply(wizard)
        first_req.invalidate_recordset()
        other_req.invalidate_recordset()
        released = first_req.stock_movement_ids.filtered(lambda move: move.movement_type == 'release')
        self.assertEqual(released.mapped('odoo_product_id'), self.product.odoo_product_id)
        self.assertEqual(sum(released.mapped('quantity')), 6)
        reserved_new = first_req.stock_movement_ids.filtered(
            lambda move: move.movement_type == 'reserve' and move.odoo_product_id == self.replacement.odoo_product_id)
        self.assertEqual(sum(reserved_new.mapped('quantity')), 4)
        self.assertEqual((first_req.project_reserved_quantity, first_req.shortage_quantity, first_req.quantity_to_order), (4, 2, 2))
        self.assertEqual(other_req.project_reserved_quantity, 6)
        self.assertEqual(other_req.stock_movement_ids, other_movements)
        self.assertEqual(package.sab_material_current_ek, 162)

    def test_40_new_allocation_after_handover_creates_exact_requirement(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original_req = package.purchase_requirement_ids
        wizard = self.edit(package.sab_material_group_ids)
        wizard.write({'line_ids': [Command.create({
            'cabinet_bom_id': cabinets.id, 'lv_position': 'NTG 3',
            'odoo_product_id': self.replacement.odoo_product_id.id,
            'quantity': 4, 'unit': 'pcs', 'unit_purchase_price': 17,
        })]})
        new_edit = wizard.line_ids.filtered(lambda line: not line.package_line_id)
        self.assertTrue(new_edit.offer_line_known)
        self.assertTrue(new_edit.technical_line_known)
        self.assertEqual((new_edit.offer_line_ek, new_edit.technical_line_ek), (0, 0))
        self.apply(wizard)
        req = package.purchase_requirement_ids - original_req
        self.assertEqual(len(req), 1)
        self.assertEqual(req.odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual(req.source_cabinet_bom_id, cabinets)
        self.assertEqual(req.bom_line_id.sab_lv_position, 'NTG 3')
        self.assertEqual((req.quantity, req.shortage_quantity, req.quantity_to_order), (4, 4, 4))
        self.assertEqual(package.sab_material_calculated_ek, 60)
        self.assertFalse(package.sab_material_recheck_required)

    def test_package_extra_material_before_native_purchase(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        article = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': article.id, 'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            package.action_open_extra_line_wizard()
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        baseline = (package.sab_material_calculated_ek, package.sab_material_technical_ek)
        current = package.sab_material_current_ek
        old_audit = len(package.sab_material_change_ids)
        action = package.action_open_extra_line_wizard()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(wizard.source_package_id, package)
        self.assertFalse(wizard.order_id or wizard.package_usage)
        with self.assertRaisesRegex(ValidationError, 'Materialverwendung'), self.env.cr.savepoint():
            wizard.action_add()
        wizard.write({'package_usage': 'project_internal', 'cabinet_id': cabinets[0].id,
                      'article_id': article.id, 'quantity': 2, 'price_unit': 10,
                      'reason': 'SYN interner Mehrbedarf ohne Bestellung'})
        wizard.price_unit = 0.0
        with self.assertRaisesRegex(ValidationError, 'Nullpreis'), self.env.cr.savepoint():
            wizard.action_add()
        self.assertEqual(package.purchase_requirement_ids, original)
        self.assertEqual(package.sab_material_current_ek, current)
        self.assertEqual(len(package.sab_material_change_ids), old_audit)
        self.assertFalse(wizard.completed)
        wizard.price_unit = 10
        wizard.action_add()
        wizard.action_add()
        internal = wizard.result_requirement_id
        self.assertEqual(internal.bom_line_id.sab_extra_material_usage, 'internal')
        self.assertEqual(internal.source_cabinet_bom_id, cabinets[0])
        self.assertFalse(internal.odoo_purchase_line_id)
        self.assertFalse(order.sab_purchase_ntg_open_review_id)
        second = self.env[action['res_model']].browse(package.action_open_extra_line_wizard()['res_id'])
        second.write({'package_usage': 'project_ntg', 'cabinet_id': cabinets[1].id,
                      'article_id': article.id, 'quantity': 2, 'price_unit': 10,
                      'reason': 'SYN Nachtrag ohne Bestellung'})
        second.action_add()
        second.action_add()
        ntg = second.result_requirement_id
        self.assertEqual(ntg.bom_line_id.sab_extra_material_usage, 'ntg')
        self.assertEqual(ntg.bom_line_id.sab_purchase_ntg_revision_id, order.sab_purchase_ntg_open_review_id)
        self.assertTrue(order.sab_purchase_ntg_open_review_id.sab_purchase_ntg_review)
        self.assertEqual(package.purchase_requirement_ids - original, internal | ntg)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        self.assertEqual(package.sab_material_current_ek, current + 40)
        self.assertEqual(len(package.sab_material_change_ids), old_audit + 2)
        self.assertFalse((internal | ntg).mapped('odoo_purchase_line_id'))
        self.assertFalse(order.invoice_ids)
        key = material_key(internal.bom_line_id._sab_material_row())
        self.assertIn('#sab-matrix/purchase-details/0/' + key, str(package.sab_material_summary))
        group = package.sab_material_group_ids.filtered(lambda g: g.material_key == key)
        for record in (package, order):
            detail = record.action_sab_matrix_cell('purchase-details', 0, key)
            self.assertEqual(detail['res_model'], 'sab.purchase.requirement')
            self.assertEqual(set(self.env[detail['res_model']].search(detail['domain']).ids),
                             set(package.purchase_requirement_ids.filtered(lambda req: req.bom_line_id in group.line_ids).ids))
            with self.assertRaises(ValidationError):
                record.action_sab_matrix_cell('purchase-details', cabinets[0].id, key)
        # A stock-covered addition remains demand, not a compulsory supplier order.
        stock_article = self.supplier_product(self.replacement)
        self.receive(self.replacement, 3)
        stock = self.env[action['res_model']].browse(package.action_open_extra_line_wizard()['res_id'])
        stock.write({'package_usage': 'project_internal', 'cabinet_id': cabinets[0].id,
                     'article_id': stock_article.id, 'quantity': 2, 'price_unit': 17,
                     'reason': 'SYN lagergedeckter Zusatzbedarf'})
        stock.action_add()
        covered = stock.result_requirement_id
        self.assertEqual((covered.quantity, covered.project_reserved_quantity, covered.shortage_quantity,
                          covered.quantity_to_order), (2, 2, 0, 0))
        self.assertFalse(covered.odoo_purchase_line_id)
        self.assertEqual(package.sab_material_current_ek, current + 74)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        (internal | ntg).action_create_standard_purchase_orders()
        self.assertFalse(covered.odoo_purchase_line_id)
        self.assertTrue(internal.odoo_purchase_line_id and ntg.odoo_purchase_line_id)
        self.assertEqual(internal.odoo_purchase_order_id, ntg.odoo_purchase_order_id)
        self.assertEqual(internal.odoo_purchase_order_id.state, 'draft')

    def test_free_purchase_explicit_project_extra_from_unlinked_package(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        supplier_product = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': supplier_product.id,
                                  'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        baseline = (package.sab_material_calculated_ek, package.sab_material_technical_ek)
        current = package.sab_material_current_ek
        purchase = self.env['purchase.order'].browse(
            supplier_product.supplier_id.action_sab_create_free_purchase_order()['res_id'])
        self.assertFalse(purchase.sab_project_ids or purchase.sab_procurement_bom_ids)
        wizard = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        self.assertIn(package, wizard.available_package_ids)
        wizard.catalog_product_id = self.product.odoo_product_id
        wizard._onchange_catalog_product_id()
        self.assertFalse(wizard.usage)
        wizard.catalog_product_id = False
        wizard._onchange_catalog_product_id()
        wizard.article_id = supplier_product
        wizard._onchange_article_id()
        self.assertFalse(wizard.usage)
        with self.assertRaisesRegex(ValidationError, 'Materialverwendung'), self.env.cr.savepoint():
            wizard.action_add()
        wizard.write({'usage': 'project_internal', 'package_id': package.id,
                      'cabinet_id': cabinets[1].id, 'article_id': supplier_product.id,
                      'quantity': 2, 'price_unit': 10, 'reason': False})
        with self.assertRaisesRegex(ValidationError, 'Begründung'), self.env.cr.savepoint():
            wizard.action_add()
        purchase.invalidate_recordset()
        package.invalidate_recordset()
        self.assertFalse(purchase.sab_project_ids or purchase.sab_procurement_bom_ids or purchase.order_line)
        self.assertEqual(package.purchase_requirement_ids, original)
        from odoo import fields
        from datetime import timedelta
        requested = fields.Datetime.now() + timedelta(days=7)
        wizard.write({'reason': 'SYN interner Mehrbedarf aus freier Bestellung',
                      'requested_delivery_at': requested})
        wizard.action_add()
        wizard.action_add()
        req = package.purchase_requirement_ids - original
        self.assertEqual(len(req), 1)
        self.assertEqual(req.source_cabinet_bom_id, cabinets[1])
        self.assertEqual(req.odoo_purchase_line_id, wizard.result_line_id)
        self.assertEqual(req.odoo_purchase_order_id, purchase)
        self.assertEqual(purchase.sab_project_ids, package.project_id)
        self.assertEqual(purchase.sab_procurement_bom_ids, package)
        self.assertEqual(wizard.result_line_id.sab_extra_material_usage, 'internal')
        self.assertEqual(wizard.result_line_id.product_qty, 2)
        self.assertEqual(wizard.result_line_id.date_planned, requested)
        self.assertTrue(wizard.result_line_id._sab_check_persisted_material_allocations())
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        self.assertEqual(package.sab_material_current_ek, current + 20)
        self.assertEqual(purchase.state, 'draft')
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids)

    def test_native_purchase_extra_internal_material_workflow(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        supplier_product = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': supplier_product.id,
                                  'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        first = original.filtered(lambda req: req.source_cabinet_bom_id == cabinets[0])
        first.action_create_standard_purchase_orders()
        purchase = first.odoo_purchase_order_id
        self.assertEqual(purchase.state, 'draft')
        self.assertEqual(len(purchase.order_line), 1)
        baseline = package.sab_material_calculated_ek
        technical = package.sab_material_technical_ek
        current = package.sab_material_current_ek
        old_audit = len(package.sab_material_change_ids)
        wizard = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        self.assertFalse(wizard.usage)
        with self.assertRaisesRegex(ValidationError, 'Materialverwendung'), self.env.cr.savepoint():
            wizard.action_add()
        wizard.write({'usage': 'project_internal', 'package_id': package.id,
                      'cabinet_id': cabinets[1].id, 'article_id': supplier_product.id,
                      'quantity': 2, 'reason': 'SYN interner Mehrbedarf'})
        self.assertEqual(package.purchase_requirement_ids, original)
        wizard.action_add()
        wizard.action_add()
        req = package.purchase_requirement_ids - original
        self.assertEqual(len(req), 1)
        self.assertEqual(req.source_cabinet_bom_id, cabinets[1])
        self.assertEqual(req.bom_line_id.source_cabinet_line_id.bom_id, cabinets[1])
        self.assertEqual(req.bom_line_id.sab_extra_material_usage, 'internal')
        self.assertEqual(req.bom_line_id.source_cabinet_line_id.sab_extra_material_usage, 'internal')
        self.assertEqual((req.quantity, req.shortage_quantity, req.quantity_to_order), (2, 2, 2))
        self.assertEqual(req.odoo_purchase_line_id, wizard.result_line_id)
        self.assertEqual(wizard.result_line_id.sab_extra_material_usage, 'internal')
        self.assertEqual(wizard.result_line_id.product_qty, 2)
        self.assertEqual(len(purchase.order_line), 2)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek),
                         (baseline, technical))
        self.assertEqual(package.sab_material_current_ek, current + 20)
        self.assertEqual(len(package.sab_material_change_ids), old_audit + 1)
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            req.bom_line_id.write({'sab_extra_material_usage': False})
        # A stock-covered new need must not produce an extra purchase or a
        # half-created cabinet/requirement after the explicit rejection.
        self.receive(self.product, 3)
        retry = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        retry.write({'usage': 'project_internal', 'package_id': package.id,
                     'cabinet_id': cabinets[1].id, 'article_id': supplier_product.id,
                     'quantity': 2, 'reason': 'SYN bereits lagergedeckter Bedarf'})
        with self.assertRaisesRegex(ValidationError, 'Lagerbestand verfügbar'), self.env.cr.savepoint():
            retry.action_add()
        self.assertEqual(package.purchase_requirement_ids, original | req)
        self.assertEqual(len(purchase.order_line), 2)
        self.assertEqual(package.sab_material_current_ek, current + 20)
        self.assertEqual(len(package.sab_material_change_ids), old_audit + 1)
        self.assertFalse(retry.completed)

    def test_native_purchase_extra_ntg_review_workflow(self):
        order = self.order(names=('UV1', 'UV2'), sab_additional_order_factor=1.2)
        cabinets = self.cabinets(order)
        supplier_product = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': supplier_product.id, 'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        original_calculation = [(r.id, r.quantity, r.unit_recommended_net_price)
                                for r in order.sab_calculation_line_ids]
        original_order_lines = [(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line]
        baseline = (package.sab_material_calculated_ek, package.sab_material_technical_ek)
        current = package.sab_material_current_ek
        original[:1].action_create_standard_purchase_orders()
        purchase = original[:1].odoo_purchase_order_id
        other = self.env['sab.calculation.item'].create({
            'name': 'SYN zweiter Kalkulationstreffer', 'quotation_text': 'SYN Material',
            'product_line_ids': [Command.create({'product_id': self.product.id, 'quantity': 1, 'unit': 'pcs'})]})
        for cabinet in cabinets:
            wizard = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
            wizard.write({'usage': 'project_ntg', 'package_id': package.id,
                          'cabinet_id': cabinet.id, 'article_id': supplier_product.id,
                          'quantity': 2, 'price_unit': 13, 'reason': 'SYN technisch veranlasster Zusatzbedarf'})
            wizard.action_add()
            wizard.action_add()
            self.assertTrue(wizard.result_line_id.sab_purchase_ntg_revision_id)
            self.assertEqual(wizard.result_line_id.sab_extra_material_usage, 'ntg')
        revision = order.sab_purchase_ntg_open_review_id
        self.assertTrue(revision.sab_purchase_ntg_review)
        self.assertEqual(order.sab_purchase_ntg_review_ids, revision)
        self.assertEqual(revision.sab_revision_of_id, order)
        self.assertEqual(revision.state, 'draft')
        self.assertEqual(revision.sab_offer_release_state, 'draft')
        self.assertFalse(revision.sab_bom_ids or revision.invoice_ids)
        additions = package.purchase_requirement_ids - original
        self.assertEqual(len(additions), 2)
        self.assertEqual(additions.bom_line_id, revision.sab_purchase_ntg_source_ids)
        self.assertEqual(additions.source_cabinet_bom_id, cabinets)
        self.assertEqual(len(purchase.order_line), 3)
        self.assertEqual(package.sab_material_current_ek, current + 52)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        self.assertEqual([(r.id, r.quantity, r.unit_recommended_net_price) for r in order.sab_calculation_line_ids],
                         original_calculation)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertEqual(order.state, 'sale')
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or order.invoice_ids)
        action = additions.bom_line_id[:1].action_sab_find_purchase_ntg_calculation_items()
        found = self.env['sab.calculation.item.line'].search(action['domain']).mapped('calculation_item_id')
        self.assertIn(self.item, found)
        self.assertIn(other, found)
        catalogue = additions.bom_line_id[:1].action_sab_open_ntg_catalogue()
        exact = other.with_context(**catalogue['context']).action_sab_ntg_choose_item()
        self.assertEqual(self.env[exact['res_model']].search(exact['domain']), other.product_line_ids)
        self.assertFalse(additions.bom_line_id.sab_purchase_ntg_calculation_ids)
        self.assertEqual(set(revision.sab_calculation_line_ids.sab_purchase_ntg_origin_line_id.ids),
                         set(order.sab_calculation_line_ids.ids))
        before_purchase_ids = purchase.order_line.ids
        before_requirement_ids = package.purchase_requirement_ids.ids
        source_rows = additions.bom_line_id.sorted(lambda row: row.source_cabinet_bom_id.id)
        wrong = self.env['sab.calculation.item'].create({
            'name': 'SYN weiterer Materialbedarf', 'quotation_text': 'SYN komplex',
            'product_line_ids': [Command.create({'product_id': self.product.id, 'quantity': 1, 'unit': 'pcs'}),
                                 Command.create({'product_id': self.replacement.id, 'quantity': 1, 'unit': 'pcs'})]})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wrong.product_line_ids[:1].with_context(sab_ntg_source_id=source_rows[0].id).action_sab_select_purchase_ntg_candidate()
        purchaser = self.env['res.users'].create({
            'name': 'SYN NTG only purchaser', 'login': 'sab-ntg-only-purchaser',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sab_project.group_sab_purchasing').id])]})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.item.product_line_ids.with_user(purchaser).with_context(
                sab_ntg_source_id=source_rows[0].id).action_sab_select_purchase_ntg_candidate()
        selected_rows = self.env['sab.offer.calculation.line']
        for material, candidate in zip(source_rows, (self.item.product_line_ids, other.product_line_ids), strict=True):
            candidate = candidate.with_context(sab_ntg_source_id=material.id)
            self.assertEqual(candidate.action_sab_select_purchase_ntg_candidate()['res_id'], revision.id)
            line = material.sab_purchase_ntg_selected_line_id
            self.assertTrue(line)
            self.assertEqual(line.parent_cabinet_id.sab_purchase_ntg_origin_line_id,
                             material.source_cabinet_bom_id.cabinet_line_id)
            self.assertFalse(line.parent_section_id)
            self.assertTrue(line.is_ntg and line.sab_ntg_factor_v1)
            self.assertEqual(line.quantity, material.quantity / candidate.quantity)
            self.assertEqual(line.unit_material_purchase, 13 * candidate.quantity)
            self.assertEqual(line.material_purchase_total, 26)
            self.assertEqual(line.unit_total_minutes, candidate.calculation_item_id.total_time_minutes)
            self.assertEqual(line.component_snapshot_ids.unit_purchase_price, 13)
            currency = revision.currency_id
            base = currency.round((line.unit_material_purchase * revision.sab_material_factor
                + line.unit_auxiliary_purchase * revision.sab_material_factor * revision.sab_aux_material_factor
                + line.unit_total_minutes / 60 * revision.sab_hourly_rate * revision.sab_time_factor
                * revision.sab_difficulty_factor) * revision.sab_packaging_factor * revision.sab_skonto_factor
                * revision.sab_margin_factor * revision.sab_rebate_factor)
            self.assertEqual(line.unit_recommended_net_price, currency.round(base * 1.2))
            self.assertEqual(line.recommended_net_price, currency.round(line.unit_recommended_net_price * line.quantity))
            candidate.action_sab_select_purchase_ntg_candidate()
            self.assertEqual(material.sab_purchase_ntg_calculation_ids, line)
            selected_rows |= line
            options = line.sab_position_dialog_options({
                'order_id': revision.id, 'line_id': line.id,
                'calculation_item_id': line.calculation_item_id.id,
            })
            self.assertFalse(options['positions'] or options['can_new_lv'] or options['can_new_ntg'])
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                line.write({'sab_position_choice': 'new_ntg'})
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                line.write({'quantity': 99})
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                line.write({'sab_purchase_ntg_material_line_id': False})
        self.assertEqual(len(set(selected_rows.mapped('lv_position'))), 2)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            other.product_line_ids.with_context(sab_ntg_source_id=source_rows[0].id).action_sab_select_purchase_ntg_candidate()
        self.assertEqual(purchase.order_line.ids, before_purchase_ids)
        self.assertEqual(package.purchase_requirement_ids.ids, before_requirement_ids)
        self.assertEqual(package.sab_material_current_ek, current + 52)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        self.assertEqual([(r.id, r.quantity, r.unit_recommended_net_price) for r in order.sab_calculation_line_ids],
                         original_calculation)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertFalse(revision.sab_bom_ids or revision.invoice_ids)
        for operation in (revision.action_sab_release_offer, revision.action_confirm,
                          revision.action_quotation_send, revision._create_invoices,
                          revision.copy, revision.unlink):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                operation()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            revision.with_context(sab_offer_release_write=True).write({'state': 'sale'})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.write({'sab_purchase_ntg_review': False})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            additions.bom_line_id.write({'sab_purchase_ntg_revision_id': False})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            order.write({'sab_purchase_ntg_open_review_id': False})
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        for method in ('delivered', 'percentage', 'fixed'):
            wizard = self.env['sale.advance.payment.inv'].create({
                'sale_order_ids': [Command.set(revision.ids)],
                'advance_payment_method': method, 'amount': 10, 'fixed_amount': 10,
            })
            with self.assertRaisesRegex(ValidationError, 'Technischer Nachtragsentwurf'), self.env.cr.savepoint():
                wizard._create_invoices(revision)
        self.assertFalse(revision.invoice_ids or revision.order_line.filtered('is_downpayment'))
        revision.write({'state': 'cancel'})
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)

        # Cancellation alone has not resolved this real two-cabinet material scope.
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.with_user(purchaser).action_sab_purchase_ntg_no_bill()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.with_user(purchaser).write({'sab_purchase_ntg_no_bill_reason': 'SYN unauthorized'})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.write({'sab_purchase_ntg_no_bill_snapshot': [[1]]})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            revision.action_sab_purchase_ntg_no_bill()
        manager = self.env['res.users'].create({
            'name': 'SYN NTG sales manager', 'login': 'sab-ntg-sales-manager',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sales_team.group_sale_manager').id,
                                       self.env.ref('project.group_project_manager').id])]})
        commercial = revision.with_user(manager)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            commercial.action_sab_purchase_ntg_reassess_no_bill()
        commercial.write({'sab_purchase_ntg_no_bill_reason': 'SYN intern entschieden: nicht abrechnen'})
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        proposal = revision.sab_purchase_ntg_no_bill_proposal
        self.assertEqual(proposal['reason'], 'SYN intern entschieden: nicht abrechnen')
        self.assertEqual(len(proposal['snapshot']), 2)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            commercial.write({'sab_purchase_ntg_no_bill_proposal': False})
        # Synthetic scope drift between saving the first reason and deciding:
        # only a descriptive field changes, never stock or commercial history.
        changed = source_rows[0] | source_rows[0].source_cabinet_line_id
        changed.flush_recordset(['note'])
        self.env.cr.execute('UPDATE sab_project_bom_line SET note = %s WHERE id IN %s',
                            ['SYN changed before initial decision', tuple(changed.ids)])
        changed.invalidate_recordset(['note'])
        changed.modified(['note'])
        with self.assertRaisesRegex(ValidationError, 'seit Erfassung'), self.env.cr.savepoint():
            commercial.action_sab_purchase_ntg_no_bill()
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        self.assertFalse(revision.sab_purchase_ntg_no_bill_at)
        self.assertEqual(revision.sab_purchase_ntg_no_bill_proposal, proposal)
        commercial.write({'sab_purchase_ntg_no_bill_reason': 'SYN aktualisiert: nicht abrechnen'})
        commercial.action_sab_purchase_ntg_no_bill()
        self.assertFalse(revision.sab_purchase_ntg_no_bill_proposal)
        self.assertEqual(revision.state, 'cancel')
        self.assertTrue(revision.sab_purchase_ntg_no_bill_current)
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'no_bill')
        self.assertEqual(order.sab_purchase_ntg_documented_current_net, 0)
        self.assertEqual(order.sab_purchase_ntg_open_count, 0)
        self.assertFalse(order.sab_purchase_ntg_pending_billing)
        self.assertEqual(revision.sab_purchase_ntg_no_bill_by_id, manager)
        self.assertTrue(revision.sab_purchase_ntg_no_bill_at)
        self.assertEqual(len(revision.sab_purchase_ntg_no_bill_snapshot), 2)
        decision = (revision.sab_purchase_ntg_no_bill_at, revision.sab_purchase_ntg_no_bill_snapshot)
        # Isolated corruption fixture: the physical cabinet quantity changes
        # while the procurement row and commercial snapshot remain identical.
        physical = source_rows[0].source_cabinet_line_id
        with self.assertRaisesRegex(ValidationError, 'eindeutig zugeordnetes'), self.env.cr.savepoint():
            physical.flush_recordset(['quantity'])
            self.env.cr.execute('UPDATE sab_project_bom_line SET quantity = quantity + 1 WHERE id = %s', [physical.id])
            physical.invalidate_recordset(['quantity'])
            physical.modified(['quantity'])
            self.assertFalse(revision.sab_purchase_ntg_no_bill_current)
            self.assertTrue(order.sab_purchase_ntg_pending_billing)
            self.assertEqual(revision.sab_purchase_ntg_overview_status, 'open')
            self.assertEqual(revision.sab_purchase_ntg_no_bill_snapshot, decision[1])
            commercial.action_sab_purchase_ntg_no_bill()
        self.assertTrue(revision.sab_purchase_ntg_no_bill_current)
        self.assertFalse(order.sab_purchase_ntg_pending_billing)
        commercial.action_sab_purchase_ntg_no_bill()
        self.assertEqual((revision.sab_purchase_ntg_no_bill_at, revision.sab_purchase_ntg_no_bill_snapshot), decision)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            commercial.write({'sab_purchase_ntg_no_bill_reason': 'SYN overwrite'})
        # Synthetic evidence drift: change both descriptions, not quantities,
        # bookings or frozen commercial values. Reassessment requires a fresh
        # explicit reason bound to the exact current source snapshot.
        changed_rows = source_rows[0] | physical
        def change_note(note):
            changed_rows.flush_recordset(['note'])
            self.env.cr.execute('UPDATE sab_project_bom_line SET note = %s WHERE id IN %s',
                                [note, tuple(changed_rows.ids)])
            changed_rows.invalidate_recordset(['note'])
            changed_rows.modified(['note'])

        change_note('SYN material review updated')
        self.assertFalse(revision.sab_purchase_ntg_no_bill_current)
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.with_user(purchaser).action_sab_purchase_ntg_reassess_no_bill()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.with_user(purchaser).write({'sab_purchase_ntg_no_bill_reassessment_reason': 'SYN unauthorized'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            commercial.action_sab_purchase_ntg_reassess_no_bill()
        commercial.write({'sab_purchase_ntg_no_bill_reassessment_reason': 'SYN erneut geprüft'})
        change_note('SYN material review updated again')
        with self.assertRaisesRegex(ValidationError, 'seit Erfassung'), self.env.cr.savepoint():
            commercial.action_sab_purchase_ntg_reassess_no_bill()
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        commercial.write({'sab_purchase_ntg_no_bill_reassessment_reason': 'SYN aktueller Stand erneut geprüft'})
        commercial.action_sab_purchase_ntg_reassess_no_bill()
        self.assertTrue(revision.sab_purchase_ntg_no_bill_current)
        self.assertFalse(order.sab_purchase_ntg_pending_billing)
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'no_bill')
        self.assertEqual(order.sab_purchase_ntg_open_count, 0)
        history = revision.sab_purchase_ntg_no_bill_reassessments
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['actor_id'], manager.id)
        self.assertEqual(history[0]['reason'], 'SYN aktueller Stand erneut geprüft')
        self.assertIn('SYN material review updated again', next(row for row in history[0]['snapshot'] if row[0] == source_rows[0].id))
        self.assertEqual((revision.sab_purchase_ntg_no_bill_at, revision.sab_purchase_ntg_no_bill_snapshot), decision)
        self.assertFalse(revision.sab_purchase_ntg_no_bill_reassessment_reason)
        self.assertFalse(revision.sab_purchase_ntg_no_bill_reassessment_proposal)
        commercial.action_sab_purchase_ntg_reassess_no_bill()
        self.assertEqual(revision.sab_purchase_ntg_no_bill_reassessments, history)
        for key in ('sab_purchase_ntg_no_bill_reassessments', 'sab_purchase_ntg_no_bill_reassessment_proposal'):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                commercial.write({key: False})
        self.assertEqual(purchase.order_line.ids, before_purchase_ids)
        self.assertEqual(package.purchase_requirement_ids.ids, before_requirement_ids)
        self.assertEqual(package.sab_material_current_ek, current + 52)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertFalse(revision.invoice_ids or revision.sab_bom_ids)
        # A later extra creates a separate review, never inherits the decision.
        wizard = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        wizard.write({'usage': 'project_ntg', 'package_id': package.id, 'cabinet_id': cabinets[0].id,
                      'article_id': supplier_product.id, 'quantity': 1, 'price_unit': 13,
                      'reason': 'SYN neuer technischer Zusatzbedarf'})
        wizard.action_add()
        next_review = order.sab_purchase_ntg_open_review_id
        self.assertNotEqual(next_review, revision)
        self.assertEqual(next_review.state, 'draft')
        self.assertFalse(next_review.sab_purchase_ntg_no_bill_at)
        self.assertTrue(revision.sab_purchase_ntg_no_bill_current)
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        next_review.with_user(manager).write({'sab_purchase_ntg_no_bill_reason': 'SYN neuer Nachtrag nicht abrechnen'})
        next_review.with_user(manager).action_sab_purchase_ntg_no_bill()
        self.assertTrue(next_review.sab_purchase_ntg_no_bill_current)
        self.assertFalse(order.sab_purchase_ntg_pending_billing)
        self.assertEqual((revision.sab_purchase_ntg_no_bill_at, revision.sab_purchase_ntg_no_bill_snapshot), decision)
        self.assertEqual([(r.id, r.quantity, r.unit_recommended_net_price) for r in order.sab_calculation_line_ids],
                         original_calculation)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or order.invoice_ids or next_review.invoice_ids)

    def test_controlling_excludes_unconfirmed_offer_copy(self):
        self.item.additional_time_minutes = 20
        self.project.write({'company_id': False})
        self.assertFalse(self.project.company_id)
        order = self.order(names=('UV1',))
        draft = self.env['sale.order'].browse(order.action_create_sab_revision()['res_id'])
        self.assertEqual(draft.state, 'draft')
        self.assertGreater(draft.amount_untaxed, 0)
        base = sum(row.price_subtotal for row in order.order_line
                   if not row.display_type and not row.is_downpayment)
        self.assertGreater(base, 0)
        manager = self.env['res.users'].create({
            'name': 'SYN Controlling manager', 'login': 'sab-controlling-project-manager',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('project.group_project_manager').id])]})
        project = order.sab_project_id.with_user(manager)
        model = self.env['sab.project.controlling'].sudo()
        domain = [('project_id', '=', project.id)]
        before = model.search_count(domain)
        new_action = project.action_open_sab_controlling()
        self.assertNotIn('res_id', new_action)
        self.assertEqual(new_action['context']['default_project_id'], project.id)
        self.assertEqual(new_action['domain'], domain)
        self.assertEqual(model.search_count(domain), before)
        controlling = model.create({'project_id': project.id})
        action = project.action_open_sab_controlling()
        self.assertEqual(action['res_id'], controlling.id)
        self.assertEqual(action['res_model'], 'sab.project.controlling')
        self.assertFalse(action['context']['edit'])
        self.assertFalse(action['context']['delete'])
        self.assertEqual(project.action_open_sab_controlling()['res_id'], controlling.id)
        self.assertEqual(model.search_count(domain), before + 1)
        with self.assertRaises(AccessError):
            project.with_user(self.env.ref('base.public_user')).action_open_sab_controlling()
        self.assertEqual(controlling.contract_basis_status, 'confirmed')
        self.assertAlmostEqual(controlling.offer_amount, base, places=2)
        self.assertEqual(controlling.currency_id, order.company_id.currency_id)
        self.project.write({'company_id': order.company_id.id})
        self.assertEqual(controlling.contract_basis_status, 'confirmed')
        self.assertAlmostEqual(controlling.offer_amount, base, places=2)
        self.assertEqual(controlling.currency_id, order.company_id.currency_id)
        self.assertGreater(order.sab_calculated_hours, 0)
        self.assertGreater(draft.sab_calculated_hours, 0)
        self.assertTrue(controlling.hours_basis_available)
        self.assertAlmostEqual(controlling.calculated_hours, order.sab_calculated_hours, places=7)
        self.assertEqual(controlling.actual_cost_basis_status, 'booked')
        self.assertEqual(controlling.actual_direct_cost, 0)
        self.assertEqual(controlling.billing_history_status, 'available')
        self.assertEqual(controlling.billed_net, 0)
        self.assertAlmostEqual(controlling.billing_delta, base, places=2)
        self.assertEqual(controlling.action_open_billing_history()['domain'], [('id', 'in', [])])
        with self.assertRaises(AccessError):
            controlling.with_user(self.env.ref('base.public_user')).action_open_billing_history()
        entry = self.env['sab.time.entry'].sudo().create({
            'name': 'SYN controlling time', 'project_id': self.project.id,
            'hours': 2, 'hourly_cost': 80})
        self.assertEqual(controlling.actual_hours, 0)
        entry.action_confirm()
        self.assertEqual(controlling.actual_hours, 2)
        self.assertEqual(controlling.actual_labor_cost, 160)
        self.receive(self.product, 3)
        self.assertEqual(controlling.material_issue_cost, 0)
        issue = self.env['sab.stock.movement'].sudo().create({
            'product_id': self.product.id, 'odoo_product_id': self.product.odoo_product_id.id,
            'project_id': self.project.id, 'movement_type': 'issue', 'quantity': 1, 'unit': 'pcs'})
        self.assertGreater(issue.total_value, 0)
        self.assertAlmostEqual(controlling.material_issue_cost, issue.total_value, places=4)
        self.assertAlmostEqual(controlling.actual_direct_cost, 160 + issue.total_value, places=4)
        self.assertAlmostEqual(controlling.hours_variance, 2 - order.sab_calculated_hours, places=7)
        self.assertAlmostEqual(controlling.contribution_margin, base - 160 - issue.total_value, places=4)

        # The cost drill-down uses exactly the same scope as the totals.
        draft_entry = self.env['sab.time.entry'].sudo().create({
            'name': 'SYN not yet booked', 'project_id': self.project.id,
            'hours': 7, 'hourly_cost': 80})
        other_project = self.env['project.project'].sudo().create({'name': 'SYN other cost scope'})
        other_entry = self.env['sab.time.entry'].sudo().create({
            'name': 'SYN other project booked', 'project_id': other_project.id,
            'hours': 3, 'hourly_cost': 80})
        other_entry.action_confirm()
        self.assertEqual(controlling.actual_hours, 2)
        time_action = controlling.action_open_booked_time()
        self.assertEqual(time_action['res_model'], 'sab.time.entry')
        self.assertEqual(time_action['domain'], [('id', 'in', entry.ids)])
        self.assertNotIn(draft_entry.id, time_action['domain'][0][2])
        self.assertNotIn(other_entry.id, time_action['domain'][0][2])
        material_action = controlling.action_open_booked_material()
        self.assertEqual(material_action['res_model'], 'sab.stock.movement')
        self.assertEqual(material_action['domain'], [('id', 'in', issue.ids)])
        for action in (time_action, material_action):
            self.assertEqual(action['context'], {'create': False, 'edit': False, 'delete': False})
        for method in ('action_open_booked_time', 'action_open_booked_material'):
            with self.assertRaises(AccessError):
                getattr(controlling.with_user(self.env.ref('base.public_user')), method)()

        # Posted vendor service costs only: allocate the native journal
        # balance, not the full bill or a duplicate material invoice.
        company = self.env.company
        if not self.project.account_id:
            self.project._create_analytic_account()
        analytic = self.project.account_id
        Account = self.env['account.account'].sudo().with_company(company)
        expense = Account.search([('company_ids', 'in', company.ids), ('account_type', '=', 'expense')], limit=1)
        if not expense:
            expense = Account.create({'name': 'SYN Fremdleistungen', 'code': 'SBP3410',
                'account_type': 'expense', 'company_ids': [Command.set(company.ids)]})
        payable = Account.search([('company_ids', 'in', company.ids), ('account_type', '=', 'liability_payable')], limit=1)
        if not payable:
            payable = Account.create({'name': 'SYN Verbindlichkeiten', 'code': 'SBP1601',
                'account_type': 'liability_payable', 'reconcile': True, 'company_ids': [Command.set(company.ids)]})
        vendor = self.env['res.partner'].create({'name': 'SYN Fremdleistung Lieferant'})
        vendor.sudo().with_company(company).property_account_payable_id = payable
        Journal = self.env['account.journal'].sudo().with_company(company)
        journal = Journal.search([('company_id', '=', company.id), ('type', '=', 'purchase')], limit=1)
        if not journal:
            journal = Journal.create({'name': 'SYN Fremdleistungsrechnungen', 'code': 'SBFRE',
                'type': 'purchase', 'company_id': company.id, 'default_account_id': expense.id})
        service = self.env['product.product'].create({'name': 'SYN Externe Montage', 'type': 'service'})
        def bill(move_type, price, product, share, post):
            row = {'name': product.name if product else 'SYN Aufwand ohne Artikel',
                'product_id': product.id if product else False, 'quantity': 1,
                'price_unit': price, 'account_id': expense.id, 'tax_ids': [Command.clear()],
                'analytic_distribution': {str(analytic.id): share} if share is not None else {}}
            move = self.env['account.move'].sudo().with_company(company).create({
                'move_type': move_type, 'partner_id': vendor.id, 'company_id': company.id,
                'journal_id': journal.id, 'currency_id': company.currency_id.id,
                'invoice_date': order.date_order.date(), 'invoice_line_ids': [Command.create(row)]})
            if post:
                move.action_post()
            return move
        invoice = bill('in_invoice', 100, service, 50, True)
        credit = bill('in_refund', 20, service, 50, True)
        material_bill = bill('in_invoice', 200, self.product.odoo_product_id, 100, True)
        draft_bill = bill('in_invoice', 999, service, 100, False)
        controlling.invalidate_recordset()
        self.assertEqual(controlling.external_service_status, 'available')
        self.assertAlmostEqual(controlling.external_service_cost, 40, places=2)
        self.assertTrue(controlling.external_service_result_available)
        self.assertAlmostEqual(controlling.external_service_result, controlling.contribution_margin - 40, places=2)
        action = controlling.action_open_external_service_lines()
        self.assertEqual(set(action['domain'][0][2]), set((invoice | credit).invoice_line_ids.ids))
        self.assertNotIn(material_bill.invoice_line_ids.id, action['domain'][0][2])
        self.assertNotIn(draft_bill.invoice_line_ids.id, action['domain'][0][2])
        self.assertAlmostEqual(controlling.actual_direct_cost, 160 + issue.total_value, places=4)
        with self.assertRaises(AccessError):
            controlling.with_user(self.env.ref('base.public_user')).action_open_external_service_lines()

        productless_bill = bill('in_invoice', 30, False, 100, True)
        unallocated_bill = bill('in_invoice', 70, service, None, True)
        controlling.invalidate_recordset()
        self.assertEqual(controlling.accounting_expense_status, 'available')
        self.assertAlmostEqual(controlling.accounting_expense_total, 270, places=2)
        self.assertTrue(controlling.accounting_expense_delta_available)
        self.assertAlmostEqual(controlling.accounting_expense_delta,
            270 - controlling.actual_direct_cost - 40, places=2)
        action = controlling.action_open_accounting_expense_lines()
        self.assertEqual(set(action['domain'][0][2]),
            set((invoice | credit | material_bill | productless_bill).invoice_line_ids.ids))
        self.assertNotIn(unallocated_bill.invoice_line_ids.id, action['domain'][0][2])
        self.assertNotIn(draft_bill.invoice_line_ids.id, action['domain'][0][2])
        self.assertAlmostEqual(controlling.external_service_cost, 40, places=2)
        self.assertAlmostEqual(controlling.actual_direct_cost, 160 + issue.total_value, places=4)
        with self.assertRaises(AccessError):
            controlling.with_user(self.env.ref('base.public_user')).action_open_accounting_expense_lines()

    def _ntg_invoice_accounts(self, order):
        company = self.env.company
        Account = self.env['account.account'].sudo().with_company(company)
        income = Account.search([('company_ids', 'in', company.ids), ('account_type', '=', 'income')], limit=1)
        if not income:
            income = Account.create({'name': 'SYN NTG Erlöse', 'code': 'SBP8401',
                'account_type': 'income', 'company_ids': [Command.set(company.ids)]})
        receivable = Account.search([('company_ids', 'in', company.ids),
                                     ('account_type', '=', 'asset_receivable')], limit=1)
        if not receivable:
            receivable = Account.create({'name': 'SYN NTG Forderungen', 'code': 'SBP1411',
                'account_type': 'asset_receivable', 'reconcile': True,
                'company_ids': [Command.set(company.ids)]})
        Journal = self.env['account.journal'].sudo().with_company(company)
        if not Journal.search([('company_id', '=', company.id), ('type', '=', 'sale')], limit=1):
            Journal.create({'name': 'SYN NTG Prüfentwürfe', 'code': 'SBND',
                'type': 'sale', 'company_id': company.id, 'default_account_id': income.id})
        order.partner_invoice_id.sudo().with_company(company).property_account_receivable_id = receivable
        return income

    def _single_dispatch_supplement(self, names=('UV1',), work_minutes=15, **values):
        for xmlid in ('project.group_project_manager', 'stock.group_stock_user', 'account.group_account_invoice'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=names, **values)
        cabinet = self.cabinets(order).filtered(lambda bom: bom.cabinet_line_id.description == names[-1]).ensure_one()
        package = self.package(order, cabinet)
        package.action_release_for_purchase()
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinet.id,
                     'article_id': self.supplier_product(self.replacement).id, 'quantity': 2,
                     'price_unit': 19, 'reason': 'SYN zusätzliches Material zur Lieferung'})
        extra.action_add()
        source = extra.result_requirement_id.bom_line_id
        review = order.sab_purchase_ntg_open_review_id
        manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN Nachtrag UV1 zur Lieferung', 'work_minutes': work_minutes})
        manual.action_apply()
        return order, cabinet, review, source

    def test_direct_delivery_reconciles_sent_supplement(self):
        self.env.ref('stock.group_stock_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        order, cabinet, review, _source = self._single_dispatch_supplement()
        income = self._ntg_invoice_accounts(order)
        rows = (order | review).order_line.filtered(lambda row: not row.display_type)
        rows.product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
            'property_account_income_id': income.id, 'invoice_policy': 'order'})
        external = self.env['sab.ntg.offer.external'].browse(review.action_sab_ntg_external()['res_id'])
        external.reference = 'SYN Brief zum Nachtrag'
        external.action_record()
        job = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
        for step in job.step_ids.sorted('sequence'):
            step.action_done()
        job.action_mark_done()
        with self.assertRaises(ValidationError):
            job.action_sab_dispatch_document()
        job.action_sab_release_for_dispatch()
        self.assertIn(('order_id', '=', order.id), review.action_sab_choose_dispatch()['domain'])
        job.invalidate_recordset()
        self.assertTrue(job.sab_can_open_finished_output)
        action = job.action_sab_open_finished_output()
        output_wizard = self.env[action['res_model']].with_context(action['context']).create({
            'production_id': job.id})
        picking = self.env['stock.picking'].browse(job.action_sab_dispatch_document()['res_id'])
        self.assertEqual(job.action_sab_dispatch_document()['res_id'], picking.id)
        job.invalidate_recordset()
        self.assertFalse(job.sab_can_open_finished_output)
        with self.assertRaisesRegex(ValidationError, 'bereits Lieferbelege'):
            job.action_sab_open_finished_output()
        output_wizard.action_refresh_costs()
        self.assertFalse(output_wizard.direct_known)
        self.assertIn('bereits Lieferbelege', output_wizard.cost_status)
        with self.assertRaises(ValidationError):
            picking.action_sab_dispatch_proposal()
        picking.action_sab_confirm_direct_delivery()
        self.assertEqual(job.action_sab_dispatch_document()['res_id'], picking.id)

        def proposal():
            return self.env['sab.dispatch.proposal'].browse(picking.action_sab_dispatch_proposal()['res_id'])

        pending = proposal()
        self.assertIn(review.name, pending.summary)
        self.assertTrue(pending.blocked)
        self.assertGreater(pending.proposal_net, pending.contract_net)
        with self.assertRaises(ValidationError):
            pending.action_prepare()
        self.assertFalse((order | review).invoice_ids)
        review.write({'sab_purchase_ntg_approval_reference': 'SYN Kunde bestätigt Nachtrag'})
        review.action_sab_purchase_ntg_approve_customer()
        with self.assertRaises(ValidationError):
            pending.action_prepare()
        checked = self.env['sab.dispatch.proposal'].browse(picking.action_sab_final_proposal()['res_id'])
        self.assertTrue(checked.final)
        self.assertFalse(checked.blocked, checked.blocked)
        self.assertAlmostEqual(checked.contract_net, order.amount_untaxed + review.sab_purchase_ntg_approved_net, places=2)
        self.assertAlmostEqual(checked.proposal_net, checked.contract_net, places=2)
        checked.write({'confirmed': True, 'reason': 'SYN Beauftragung geprüft'})
        invoice = self.env['account.move'].browse(checked.action_prepare()['res_id'])
        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(invoice.sab_purchase_ntg_final_origin_id, order)
        self.assertAlmostEqual(invoice.amount_untaxed, checked.contract_net, places=2)
        invoice.action_sab_book_ntg_final()
        self.assertEqual(invoice.state, 'posted')
        self.env.invalidate_all()
        self.assertEqual(review.sab_overview_dispatch, 'external')

    def test_supplement_proof_tracks_contact_not_accounting_updates(self):
        from ..models.sab_dispatch_proposal import _sent_revision

        _order, _cabinet, review, _source = self._single_dispatch_supplement()
        wizard = self.env['sab.ntg.offer.external'].browse(review.action_sab_ntg_external()['res_id'])
        wizard.reference = 'SYN Kundenversand vor Rechnungsbuchung'
        wizard.action_record()
        proof = _sent_revision(review)
        self.assertTrue(proof and proof[2].startswith('v2:'))
        review.partner_id.write({'customer_rank': review.partner_id.customer_rank + 1})
        self.env.invalidate_all()
        self.assertEqual(_sent_revision(review), proof)
        self.assertEqual(review.sab_overview_dispatch, 'external')
        review.partner_id.write({'street': 'SYN Neue Straße 2', 'email': 'neu@example.invalid'})
        self.env.invalidate_all()
        self.assertFalse(_sent_revision(review))
        self.assertEqual(review.sab_overview_dispatch, 'changed')

    def test_supplement_legacy_proof_still_checked(self):
        from ..models.sab_dispatch_proposal import _sent_revision

        _order, _cabinet, review, _source = self._single_dispatch_supplement()
        current = review._sab_ntg_offer_fingerprint()
        legacy = review._sab_ntg_offer_fingerprint(legacy=True)
        self.assertNotEqual(legacy, current)
        with patch.object(type(review), '_sab_ntg_offer_fingerprint', return_value=legacy):
            wizard = self.env['sab.ntg.offer.external'].browse(review.action_sab_ntg_external()['res_id'])
            wizard.reference = 'SYN Alter Versandnachweis'
            wizard.action_record()
        self.env.invalidate_all()
        self.assertEqual(_sent_revision(review)[2], legacy)
        self.assertEqual(review.sab_overview_dispatch, 'external')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_ntg_external()
        review.client_order_ref = 'SYN Geänderte Kundenreferenz'
        self.env.invalidate_all()
        self.assertFalse(_sent_revision(review))

    def _uv66_invoice_fixture(self, *, increase=False, delivery_terms=None):
        """One approved revision contains work for both cabinets. No finished-goods stock."""
        from .material_xrechnung import prepare_xrechnung

        prepare_xrechnung(self, self.partner)
        for xmlid in ('project.group_project_manager', 'stock.group_stock_manager', 'account.group_account_invoice'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        order = self.order(names=('UV 5', 'UV 66'), **(delivery_terms or {'sab_transport_cost': 40}))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        first = cabinets.filtered(lambda c: c.cabinet_line_id.description == 'UV 66').ensure_one()
        last = (cabinets - first).ensure_one()

        if increase:
            # One extra material component means 0.5 of the original offer line.
            # The revision contains 3.5, but only the delta is an invoiceable NTG.
            matrix = package.with_user(self._matrix_buyer())
            matrix.action_sab_open_buyer_matrix()
            grid = matrix.action_sab_buyer_grid()
            source = package.line_ids.filtered(lambda l: l.source_cabinet_bom_id == first).ensure_one()
            changes = [dict(key=grid['rows'][0]['key'], bom_id=first.id, line_id=source.id, qty=7, price=10)]
            review = matrix.action_sab_buyer_review(grid['version'], first.id, changes)
            matrix.action_sab_buyer_apply(
                grid['version'], first.id, changes, review['token'], 'SYN Mehrmenge UV 66', True,
                [dict(bom_id=first.id, key=str(source.id), usage='project_quantity')])

        article = self.supplier_product(self.replacement)
        for cabinet, quantity in ((first, 2), (last, 1)):
            extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
            name = cabinet.cabinet_line_id.description
            extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinet.id,
                         'article_id': article.id, 'quantity': quantity, 'price_unit': 19,
                         'reason': 'SYN Material ' + name})
            extra.action_add()
            source = extra.result_requirement_id.bom_line_id
            manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
            manual.write({'description': 'SYN Zusatz ' + name, 'work_minutes': 15})
            manual.action_apply()

        revision = order.sab_purchase_ntg_open_review_id
        revision.write({'sab_purchase_ntg_approval_reference': 'SYN Kundenauftrag UV 66 und UV 5'})
        revision.action_sab_purchase_ntg_approve_customer()
        entries = revision.sab_purchase_ntg_approved_snapshot['lines']
        self.assertEqual(len(entries), 3 if increase else 2)
        income = self._ntg_invoice_accounts(order)
        (order | revision).order_line.filtered(lambda r: not r.display_type).product_id.product_tmpl_id.sudo().with_company(
            order.company_id).write({'property_account_income_id': income.id, 'invoice_policy': 'order'})
        contract = order.order_line.filtered(lambda line: not line.display_type)
        freight = contract.filtered('sab_generated_freight')
        self.assertEqual(len(freight), 0 if delivery_terms else 1)

        def scope(cabinet):
            header = cabinet.cabinet_line_id
            base = contract.filtered(lambda l: l.sab_calculation_source_line_id.parent_cabinet_id == header)
            approved = [row for row in entries if row['cabinet_origin_id'] == header.id]
            ids = {row['calculation_line_id'] for row in approved}
            added = revision.order_line.filtered(lambda l: l.sab_calculation_source_line_id.id in ids)
            self.assertEqual(len(added), len(approved))
            return base | added, sum(base.mapped('price_subtotal')) + sum(r['net'] for r in approved)

        def dispatch(cabinet):
            job = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
            for step in job.step_ids.sorted('sequence'):
                step.action_done()
            job.action_mark_done()
            job.action_sab_release_for_dispatch()
            picking = self.env['stock.picking'].browse(job.action_sab_dispatch_document()['res_id'])
            picking.action_sab_confirm_direct_delivery()
            self.assertTrue(picking.sab_direct_dispatch)
            self.assertEqual(picking.sab_billing_status, 'open')
            self.assertFalse(picking.sab_billing_document_id)
            return picking

        return order, revision, first, last, freight, scope, dispatch

    def _uv66_prepare_invoice(self, action, *, final, expected):
        proposal = self.env['sab.dispatch.proposal'].browse(action['res_id'])
        self.assertFalse(proposal.blocked, proposal.blocked)
        self.assertEqual(proposal.final, final)
        self.assertAlmostEqual(proposal.contract_net, expected, places=2)
        if proposal.requires_confirmation:
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                proposal.action_prepare()
        proposal.write({'confirmed': True, 'reason': 'SYN Lieferumfang und Abweichungen geprüft'})
        invoice = self.env['account.move'].browse(proposal.action_prepare()['res_id'])
        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(proposal.action_prepare()['res_id'], invoice.id)
        return proposal, invoice

    def _uv66_open_billing_notes(self, action):
        from ast import literal_eval

        view = self.env['ir.ui.view'].browse(action['search_view_id'][0])
        filters = etree.fromstring(view.arch_db.encode()).xpath(
            "//filter[@name='sab_dispatch_billing_open']")
        self.assertEqual(len(filters), 1)
        return self.env['stock.picking'].search(action['domain'] + literal_eval(filters[0].get('domain')))

    def _assert_uv66_offer_layout(self, invoice, revision, cabinets):
        """Check the selected part of the customer revision in the form and the normal invoice report."""
        from lxml import html

        source = revision.sab_calculation_line_ids.sorted(lambda line: (line.sequence, line.id))
        expected = source.filtered(lambda line:
            (line.line_type == 'cabinet' and line.description in cabinets)
            or (line.line_type == 'item' and line.parent_cabinet_id.description in cabinets))
        self.assertEqual(len(expected), 3 * len(cabinets))  # Header, base (including extra quantity), NTG.
        layout = invoice._sab_offer_invoice_layout()
        self.assertTrue(layout)
        rows = layout['rows']
        self.assertEqual([row['description'] for row in rows if row['kind'] == 'cabinet'], list(cabinets))
        self.assertEqual([row['description'] for row in rows[:len(expected)]], expected.mapped('description'))
        for row, line in zip(rows, expected):
            self.assertEqual(row['kind'], line.line_type)
            if line.line_type == 'cabinet':
                self.assertAlmostEqual(row['amount'], line.cabinet_total, places=2)
                continue
            self.assertEqual(row['quantity'], line.quantity)
            self.assertAlmostEqual(row['unit_price'], line.unit_recommended_net_price, places=2)
            self.assertAlmostEqual(row['amount'], line.recommended_net_price, places=2)
            if line.sab_purchase_ntg_material_line_id:
                self.assertTrue(row['ntg'])
                self.assertEqual(row['position'], line.lv_position)
            if line.sab_increase_material_id:
                self.assertEqual((row['base_quantity'], row['increase'], row['quantity']), (3, 0.5, 3.5))
        content, kind = self.env['ir.actions.report']._render_qweb_html('account.account_invoices', invoice.ids)
        self.assertEqual(kind, 'html')
        for label, document in [('preview', invoice.sab_offer_invoice_preview), ('invoice', content)]:
            with self.subTest(view=label, state=invoice.state, cabinets=cabinets):
                root = html.fromstring(document)
                tables = root.xpath("//table[contains(concat(' ', normalize-space(@class), ' '), ' sab-offer-items ')]")
                self.assertEqual(len(tables), 1)
                table = tables[0]
                self.assertNotIn('SAB-CALC', table.text_content())
                for other in {'UV 5', 'UV 66'} - set(cabinets):
                    self.assertNotIn(other, table.text_content())
                self.assertEqual([x.text_content().strip() for x in table.xpath('.//th')],
                                 ['Pos.', 'Menge', 'Einh.', 'NTG', 'Bezeichnung', 'Einzelpreis', 'Gesamtpreis'])
                rendered = table.xpath('.//tbody/tr[td]')
                self.assertGreaterEqual(len(rendered), len(expected))
                for element, line in zip(rendered, expected):
                    cells = element.xpath('./td')
                    self.assertIn(line.description, ' '.join(element.text_content().split()))
                    if line.line_type == 'cabinet':
                        self.assertIn('cabinet', element.classes)
                        continue
                    self.assertEqual(len(cells), 7)
                    suffix = '€' if invoice.currency_id.name == 'EUR' else invoice.currency_id.name
                    for cell in cells[-2:]:
                        self.assertTrue(cell.text_content().strip().endswith(suffix))
                    self.assertIn(line.description, cells[4].text_content())
                    self.assertAlmostEqual(float(cells[1].text_content().strip().replace(',', '.')),
                                           line.quantity, places=3)
                    if line.sab_purchase_ntg_material_line_id:
                        self.assertFalse(cells[0].text_content().strip())
                        self.assertEqual(cells[3].text_content().strip(), line.lv_position)
                if invoice.invoice_line_ids.sale_line_ids.sab_calculation_source_line_id.filtered('sab_increase_material_id'):
                    # The partial bill in this fixture has no freight. A separate 0.5 row would double count it.
                    self.assertEqual(len(rendered), 3)
        return content

    def _assert_uv66_statement(self, order, expected):
        """One row per invoice, even if several delivery notes share it."""
        from lxml import html

        invoices = self.env['account.move'].browse([bill.id for bill, _notes in expected])
        statement = order._sab_settled_delivery_statement()
        self.assertAlmostEqual(statement['remaining'], 0, places=2)
        self.assertAlmostEqual(statement['net'], sum(invoices.mapped('amount_untaxed')), places=2)
        self.assertAlmostEqual(statement['tax'], sum(invoices.mapped('amount_tax')), places=2)
        self.assertAlmostEqual(statement['gross'], sum(invoices.mapped('amount_total')), places=2)
        self.assertCountEqual([(row['move'], row['deliveries']) for row in statement['rows']], expected)
        picking = expected[-1][1][-1]
        wizard = self.env['sab.dispatch.proposal'].browse(picking.action_sab_final_proposal()['res_id'])
        self.assertTrue(wizard.settled, wizard.blocked)
        self.assertFalse(wizard.blocked)
        wizard.write({'confirmed': True, 'reason': 'SYN Abschluss ohne neue Forderung geprüft'})
        action = wizard.action_prepare()
        self.assertEqual(action['type'], 'ir.actions.report')
        report = self.env.ref('sab_project.action_sab_delivery_statement')
        self.assertEqual(action['report_name'], report.report_name)
        content, kind = report._render_qweb_html(report.id, order.ids)
        self.assertEqual(kind, 'html')
        rendered = html.fromstring(content).text_content()
        for invoice, notes in expected:
            self.assertIn(invoice.name, rendered)
            for note in notes:
                self.assertIn(note.name, rendered)
        self.assertEqual(order.invoice_ids, invoices)

    def _render_delivery_terms(self, order):
        template = self.env['sab.offer.print.template'].effective_template(order.company_id)
        report = template._ensure_runtime_report_action()
        reports = self.env['ir.actions.report'].with_context(sab_offer_print_template_id=template.id)
        markup, kind = reports._render_qweb_html(report.id, order.ids)
        self.assertEqual(kind, 'html')
        root = etree.HTML(markup)
        return [' '.join(node.xpath('string(.)').split()) for node in root.xpath(
            '//*[contains(concat(" ", normalize-space(@class), " "), " sab-delivery-terms ")]')]

    def test_delivery_terms_single_legacy_and_fixed_amount(self):
        order = self.order(names=('UV 5',), sab_packaging_factor=1.03)
        self.assertEqual(order.sab_included_deliveries, 1)
        self.assertEqual(order.sab_packaging_factor, 1.03)
        self.assertEqual(order.sab_offer_net_total, order.sab_offer_net_after_discount)
        self.assertFalse(order.order_line.filtered('sab_generated_freight'))
        clause, = self._render_delivery_terms(order)
        self.assertIn('Eine Anlieferung einschließlich Verpackung', clause)
        self.assertIn('vorab gesondert', clause)
        self.assertNotIn('3 %', clause)
        legacy = self.order(names=('UV 66',), sab_delivery_terms_active=False, sab_transport_cost=80)
        self.assertFalse(self._render_delivery_terms(legacy))
        self.assertEqual(legacy.order_line.filtered('sab_generated_freight').price_subtotal, 80)
        revision = self.env['sale.order'].browse(legacy.action_create_sab_revision()['res_id'])
        self.assertFalse(revision.sab_delivery_terms_active)

    def test_delivery_terms_extra_price_ntg(self):
        order, cabinet, review, source = self._single_dispatch_supplement(
            names=('UV 66',), sab_included_deliveries=3, sab_extra_delivery_price=200,
            sab_transport_text='<p>Anlieferung nach Terminabsprache.</p>')
        self.assertEqual(review.sab_delivery_clause, order.sab_delivery_clause)
        self.assertEqual(review.sab_extra_delivery_price, 200)
        for doc in (order, review):
            self.assertFalse(doc.order_line.filtered('sab_generated_freight'))
            self.assertEqual(doc.sab_offer_net_total, doc.sab_offer_net_after_discount)
            clause, = self._render_delivery_terms(doc)
            self.assertIn('3 Anlieferungen', clause)
            self.assertIn('200,00', clause)
            self.assertIn('netto ohne Rabatt', clause)
            self.assertEqual(clause.count('Anlieferung nach Terminabsprache.'), 1)
            for vals in ({'sab_included_deliveries': 1}, {'sab_extra_delivery_price': 0},
                         {'sab_transport_text': False}, {'sab_delivery_terms_active': False}):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    doc.write(vals)

    def test_delivery_terms_validation(self):
        draft = self.env['sale.order'].create({'partner_id': self.partner.id, 'sab_project_id': self.project.id})
        for vals in ({'sab_included_deliveries': 0}, {'sab_included_deliveries': -1},
                     {'sab_extra_delivery_price': -1}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                draft.write(vals)
        draft.write({'sab_included_deliveries': 2, 'sab_extra_delivery_price': 150})
        self.assertIn('2 Anlieferungen', draft.sab_delivery_clause)
        self.assertIn('150,00', draft.sab_delivery_clause)

    def test_verified_delivery_opens_complete_draft(self):
        from .material_xrechnung import prepare_xrechnung

        prepare_xrechnung(self, self.partner)
        self.env.ref('stock.group_stock_manager').write({'user_ids': [Command.link(self.env.user.id)]})
        order, cabinet, revision, _source = self._single_dispatch_supplement(names=('UV 66',), work_minutes=8_888)
        # Work per unit can span several days, including on an approved supplement.
        self.assertFalse(revision.sab_offer_amount_check)
        self.assertNotIn('acht Stunden', revision.sab_purchase_ntg_commercial_html or '')
        self.assertNotIn('time_warning', revision._sab_ntg_offer_data())
        income = self._ntg_invoice_accounts(order)
        lines = (order | revision).order_line.filtered(lambda line: not line.display_type)
        lines.product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
            'property_account_income_id': income.id, 'invoice_policy': 'order'})
        external = self.env['sab.ntg.offer.external'].browse(revision.action_sab_ntg_external()['res_id'])
        external.reference = 'SYN Prüfbeleg Versand'
        external.action_record()
        revision.write({'sab_purchase_ntg_approval_reference': 'SYN bestätigtes Gesamtangebot'})
        revision.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot['lines'][0]['minutes_per_unit'], 8_888)
        job = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
        for step in job.step_ids.sorted('sequence'):
            step.action_done()
        job.action_mark_done()
        job.action_sab_release_for_dispatch()
        picking = self.env['stock.picking'].browse(job.action_sab_dispatch_document()['res_id'])
        picking.action_sab_confirm_direct_delivery()
        action = picking.action_sab_bill_delivery()
        self.assertEqual(action['res_model'], 'account.move')
        draft = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(draft.state, 'draft')
        # The revised quotation repeats the base article. Charge it exactly once,
        # via the actual main contract, plus the newly approved article.
        base = order.order_line.filtered(lambda line: not line.display_type)
        extra = revision.order_line.filtered(lambda line:
            line.sab_calculation_source_line_id.sab_purchase_ntg_material_line_id)
        self.assertEqual((len(base), len(extra), len(draft.invoice_line_ids)), (1, 1, 2))
        self.assertEqual(draft.invoice_line_ids.sale_line_ids, base | extra)
        self.assertFalse((lines - base - extra).invoice_lines)
        layout = draft._sab_offer_invoice_layout()
        self.assertAlmostEqual(layout['base_net'], order.amount_untaxed, places=2)
        self.assertAlmostEqual(layout['extra_net'], revision.sab_purchase_ntg_approved_net, places=2)
        self.assertAlmostEqual(draft.amount_untaxed, revision.sab_offer_net_total, places=2)
        self.assertEqual(picking.action_sab_bill_delivery()['res_model'], 'sab.dispatch.proposal')
        self.assertEqual(picking.sab_billing_document_id, draft)

    def test_delivery_slip_offer_preflight_and_last_row(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'sab_project_id': self.project.id, 'sab_calculation_source': 'schematic'})
        self.env['sab.offer.calculation.line'].create([
            {'order_id': order.id, 'line_type': 'cabinet', 'description': 'UV 66', 'sequence': 10},
            {'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 3, 'sequence': 20},
            {'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': 30}])
        self.assertTrue(order.sab_per_slip_delivery)
        self.assertEqual(order.sab_included_deliveries, 1)
        self.assertFalse(order.sab_extra_delivery_price)
        net = order.sab_offer_net_total
        for vals in ({'sab_delivery_terms_active': False}, {'sab_per_slip_delivery': False}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                order.write(vals)
        dialog = order.with_context(sab_prompt_delivery_terms=True).action_sab_release_offer()
        self.assertEqual(dialog['context']['sab_delivery_mode'], 'release')
        self.assertEqual((dialog['res_id'], dialog['target']), (order.id, 'new'))
        self.assertEqual(order.sab_offer_release_state, 'draft')
        order.write({'sab_extra_delivery_price': 200, 'sab_included_deliveries': 2})
        self.assertEqual(order.sab_offer_net_total, net)
        order.with_context(**dialog['context']).action_sab_finish_delivery_release()
        self.assertEqual(order.sab_offer_release_state, 'released')
        self.assertEqual(order.sab_offer_net_total, net)
        self.assertFalse(order.order_line.filtered('sab_generated_freight'))
        report = order._sab_offer_print_report()
        markup, kind = report._render_qweb_html(report.id, order.ids)
        self.assertEqual(kind, 'html')
        root = etree.HTML(markup)
        row, = root.xpath('//table[@class="sab-offer-items"]/tbody/tr[last()][@class="sab-delivery-terms"]')
        desc, unit, total = row.xpath('./td')
        self.assertIn('2 Anlieferungen', ''.join(desc.itertext()))
        self.assertIn('200,00', ''.join(unit.itertext()))
        self.assertEqual(''.join(total.itertext()).strip(), '–')

    def test_delivery_slip_missing_price_before_send(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'sab_project_id': self.project.id, 'sab_calculation_source': 'schematic'})
        self.env['sab.offer.calculation.line'].create([
            {'order_id': order.id, 'line_type': 'cabinet', 'description': 'UV 66', 'sequence': 10},
            {'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 3, 'sequence': 20},
            {'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': 30}])
        order.action_sab_finish_delivery_release()
        self.assertTrue(order.sab_per_slip_delivery)
        self.assertFalse(order.sab_extra_delivery_price)
        self.assertIn('auf Anfrage', self._render_delivery_terms(order)[0])
        dialog = order.action_quotation_send()
        self.assertEqual(dialog['context']['sab_delivery_mode'], 'send')
        self.assertEqual(dialog['res_id'], order.id)
        self.assertEqual(dialog['views'][0][0], self.env.ref('sab_project.view_sab_offer_delivery_terms').id)
        for vals in ({'sab_per_slip_delivery': False}, {'sab_extra_delivery_price': 100}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                order.write(vals)


    def test_customer_confirmation_archive_and_commercial_comparison(self):
        from base64 import b64decode, b64encode
        from odoo import fields

        order, cabinet, review, source = self._single_dispatch_supplement(
            names=('UV 66',), sab_included_deliveries=2, sab_extra_delivery_price=200)
        Model = self.env['sab.customer.confirmation']
        old = Model.browse(order.action_sab_customer_confirmation()['res_id'])
        self.assertEqual(old.source['net'], order.sab_offer_net_total)
        self.assertTrue(old.source['pending'])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_download_pdf()
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], old.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_refresh_draft()
        self.assertEqual(old.state, 'draft')
        external = self.env['sab.ntg.offer.external'].browse(review.action_sab_ntg_external()['res_id'])
        external.reference = 'SYN Versand'
        external.action_record()
        review.write({'sab_purchase_ntg_approval_reference': 'SYN Kundenfreigabe'})
        review.action_sab_purchase_ntg_approve_customer()
        old.write({'customer_reference': 'SYN-AB', 'customer_order_date': fields.Date.today(),
                   'customer_order_net': old.source['net'], 'customer_order_net_checked': True,
                   'comparison': 'match', 'comparison_note': 'Synthetische Prüfung'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_approve()
        old_evidence = b64encode(b'%PDF-1.4\n%%EOF\n')
        old.write({'customer_order_document': old_evidence,
                   'customer_order_document_filename': 'SYN Ursprungsbestellung.pdf',
                   'customer_order_net_checked': True, 'comparison': 'match',
                   'comparison_note': 'SYN alter Abgleich'})
        old_source = dict(old.source)
        doc = Model.browse(old.action_refresh_draft()['res_id'])
        self.assertEqual(old.state, 'cancel')
        self.assertEqual(old.source, old_source)
        self.assertTrue(old.customer_order_net_checked)
        self.assertEqual(doc.version, old.version + 1)
        self.assertEqual(doc.previous_confirmation_id, old)
        self.env.cr.execute("SELECT id, state FROM sab_customer_confirmation WHERE order_id = %s ORDER BY version", [order.id])
        self.assertEqual(self.env.cr.fetchall(), [(old.id, 'cancel'), (doc.id, 'draft')])
        self.assertEqual(doc.customer_reference, old.customer_reference)
        self.assertEqual(doc.customer_order_date, old.customer_order_date)
        self.assertEqual(doc.customer_order_net, old.customer_order_net)
        self.assertEqual(doc.customer_order_document, old_evidence)
        self.assertEqual(doc.customer_order_document_filename, 'SYN Ursprungsbestellung.pdf')
        self.assertFalse(doc.customer_order_net_checked or doc.comparison_note)
        self.assertEqual(doc.comparison, 'open')
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], doc.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_refresh_draft()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_refresh_draft()
        expected = order.currency_id.round(order.sab_offer_net_total + review.sab_purchase_ntg_approved_net)
        self.assertEqual(doc.source['net'], expected)
        self.assertFalse(doc.source['pending'])
        self.assertEqual(sum(r['net'] for r in doc.source['rows'] if r['reference'] == (review.sab_offer_reference or review.name)),
                         review.sab_purchase_ntg_approved_net)
        self.assertIn('2 Anlieferungen', doc.source['delivery_terms'])
        doc.write({'customer_reference': 'SYN-AB', 'customer_order_date': fields.Date.today(),
                   'customer_order_net': expected + 1, 'customer_order_net_checked': True,
                   'comparison': 'match', 'comparison_note': 'Synthetische Prüfung'})
        self.assertAlmostEqual(doc.customer_order_delta, 1, places=2)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_approve()
        self.assertEqual(doc.source['main_net'], order.sab_offer_net_total)
        self.assertEqual(doc.source['approved_ntg_net'], review.sab_purchase_ntg_approved_net)
        self.assertEqual(doc.source['approved_ntg_count'], 1)
        doc.customer_order_scope = 'main'
        self.assertFalse(doc.customer_order_net_checked)
        self.assertEqual(doc.comparison, 'open')
        self.assertTrue(doc.customer_order_scope_valid)
        self.assertEqual(doc.customer_order_net_expected, order.sab_offer_net_total)
        doc.write({'customer_order_net': order.sab_offer_net_total + 1,
                   'customer_order_net_checked': True, 'comparison': 'match'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_approve()
        doc.customer_order_net = order.sab_offer_net_total
        self.assertFalse(doc.customer_order_net_checked)
        self.assertEqual(doc.comparison, 'open')
        self.assertAlmostEqual(doc.customer_order_delta, 0, places=2)
        self.assertEqual(doc.source['net'], expected)
        evidence = b64encode(b'%PDF-1.4\n%%EOF\n')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.write({'customer_order_document': b64encode(b'invalid')})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.write({'customer_order_document_filename': '../wrong.pdf'})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            doc.write({'send_document': evidence})
        doc.write({'customer_order_document': evidence, 'customer_order_document_filename': 'SYN Bestellung.pdf'})
        fresh_review = {'customer_order_net_checked': True, 'comparison': 'match',
                        'comparison_note': 'Synthetische erneute Prüfung'}
        doc.write(fresh_review)
        # Re-saving identical inputs must not invalidate an actual review.
        doc.write({'customer_order_net': order.sab_offer_net_total,
                   'customer_order_document': evidence})
        self.assertTrue(doc.customer_order_net_checked)
        for key, changed, original in (
                ('customer_reference', 'SYN-AB-CHANGED', doc.customer_reference),
                ('customer_order_date', fields.Date.subtract(fields.Date.today(), days=1), doc.customer_order_date),
                ('customer_order_net', order.sab_offer_net_total + 1, order.sab_offer_net_total),
                ('customer_order_document', b64encode(b'%PDF-1.5\n%%EOF\n'), evidence),
                ('customer_order_document_filename', 'SYN Andere Bestellung.pdf', 'SYN Bestellung.pdf')):
            doc.write({key: changed})
            self.assertFalse(doc.customer_order_net_checked)
            self.assertEqual(doc.comparison, 'open')
            self.assertFalse(doc.comparison_note)
            doc.write({key: original})
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                doc.action_approve()
            doc.write(fresh_review)
        report = self.env.ref('sab_project.action_sab_customer_confirmation_pdf')
        markup, kind = report._render_qweb_html(report.id, doc.ids)
        self.assertEqual(kind, 'html')
        self.assertIn('UV 66', etree.HTML(markup).xpath('string(.)'))
        self.assertIn('ENTWURF', etree.HTML(markup).xpath('string(.)'))
        self.assertIn('Hauptauftrag netto:', etree.HTML(markup).xpath('string(.)'))
        self.assertIn('Genehmigte Nachträge netto:', etree.HTML(markup).xpath('string(.)'))
        with patch.object(type(report), '_render_qweb_pdf', return_value=(b'%PDF-test', 'pdf')):
            doc.action_approve()
        self.assertEqual(doc.state, 'approved')
        self.assertEqual(b64decode(doc.pdf), b'%PDF-test')
        self.assertEqual(doc.action_approve()['res_id'], doc.id)
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], doc.id)
        self.assertEqual(Model.search_count([('order_id', '=', order.id)]), 2)
        download = doc.action_download_pdf()
        self.assertEqual(download['target'], 'download')
        self.assertEqual(download['url'], '/web/content/sab.customer.confirmation/%s/pdf?filename_field=pdf_filename&download=true' % doc.id)
        self.assertEqual(doc.action_download_pdf(), download)
        self.assertEqual(b64decode(doc.pdf), b'%PDF-test')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_download_pdf()
        for vals in ({'source': {}}, {'pdf': False}, {'customer_order_net': 0}, {'customer_order_scope': 'total'}, {'sent_at': fields.Datetime.now()}):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                doc.write(vals)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_record_ack()
        self.assertEqual(doc.customer_order_document, evidence)
        self.assertEqual(doc.customer_order_document_filename, 'SYN Bestellung.pdf')
        for vals in ({'customer_order_document': False}, {'customer_order_document_filename': 'other.pdf'},
                     {'ack_document': evidence}):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                doc.write(vals)
        doc.write({'send_note': 'SYN externer Versand des archivierten PDF',
                   'send_document': evidence, 'send_document_filename': 'SYN Versand.pdf'})
        doc.action_record_send()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            doc.write({'send_document': False})
        doc.write({'ack_note': 'SYN Kundenbestätigung',
                   'ack_document': evidence, 'ack_document_filename': 'SYN Antwort.pdf'})
        doc.action_record_ack()
        self.assertEqual(doc.send_document, evidence)
        self.assertEqual(doc.ack_document, evidence)
        self.assertEqual(doc.ack_document_filename, 'SYN Antwort.pdf')
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            doc.write({'ack_document_filename': 'other.pdf'})
        self.assertTrue(doc.sent_at and doc.ack_at)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            doc.write({'ack_note': 'Überschreiben'})
        self.assertEqual(old.state, 'cancel')
        self.assertAlmostEqual(order.sab_offer_net_total + review.sab_purchase_ntg_approved_net, expected, places=2)
        # Reopening an approved contract does not generate another draft or email.
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], doc.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_create_correction()
        correction = Model.browse(doc.action_create_correction()['res_id'])
        self.assertEqual(correction.state, 'draft')
        self.assertEqual(correction.version, doc.version + 1)
        self.assertEqual(correction.source, doc.source)
        self.assertEqual(correction.previous_confirmation_id, doc)
        self.assertEqual(correction.customer_reference, doc.customer_reference)
        self.assertEqual(correction.customer_order_date, doc.customer_order_date)
        self.assertEqual(correction.customer_order_scope, doc.customer_order_scope)
        self.assertEqual(correction.customer_order_net, doc.customer_order_net)
        self.assertEqual(correction.customer_order_document, evidence)
        self.assertEqual(correction.customer_order_document_filename, 'SYN Bestellung.pdf')
        self.assertEqual(correction.comparison, 'open')
        self.assertFalse(correction.customer_order_net_checked or correction.comparison_note)
        self.assertFalse(correction.pdf or correction.sent_at or correction.ack_at)
        self.assertEqual(doc.action_create_correction()['res_id'], correction.id)
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], correction.id)
        self.assertEqual(Model.search_count([('order_id', '=', order.id)]), 3)
        correction.action_discard()
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], doc.id)
        replacement = Model.browse(doc.action_create_correction()['res_id'])
        self.assertEqual(replacement.version, correction.version + 1)
        replacement.write(fresh_review)
        with patch.object(type(report), '_render_qweb_pdf', return_value=(b'%PDF-correction', 'pdf')):
            replacement.action_approve()
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], replacement.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_create_correction()
        self.assertEqual(b64decode(doc.pdf), b'%PDF-test')
        self.assertTrue(doc.sent_at and doc.ack_at)

    def test_customer_confirmation_native_mail_queue(self):
        from base64 import b64decode, b64encode
        from odoo.addons.sab_project.models.sab_customer_confirmation import _customer_order_evidence
        from odoo import fields

        order, cabinet, review, source = self._single_dispatch_supplement(
            names=('UV 5',), sab_included_deliveries=2, sab_extra_delivery_price=200)
        doc = self.env['sab.customer.confirmation'].browse(order.action_sab_customer_confirmation()['res_id'])
        doc.write({'customer_reference': 'SYN-AB', 'customer_order_date': fields.Date.today(),
                   'customer_order_net': doc.source['net'], 'customer_order_net_checked': True,
                   'comparison': 'match', 'comparison_note': 'Synthetische Prüfung'})
        report = self.env.ref('sab_project.action_sab_customer_confirmation_pdf')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_queue_mail()
        doc.write({'customer_order_scope': 'main', 'customer_order_net_checked': True, 'comparison': 'match'})
        self.assertFalse(doc.customer_order_scope_valid)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_approve()
        evidence = b64encode(b'%PDF-1.4\n%%EOF\n')
        doc.write({'customer_order_document': evidence, 'customer_order_document_filename': 'SYN Bestellung.pdf',
                   'customer_order_scope': 'total', 'customer_order_net_checked': True, 'comparison': 'match',
                   'comparison_note': 'Synthetische erneute Prüfung des Gesamtvertrags'})
        with patch.object(type(report), '_render_qweb_pdf', return_value=(b'%PDF-test', 'pdf')):
            doc.action_approve()
        self.env.user.partner_id.email = 'sender@example.invalid'
        for address in ('', 'invalid', 'a@example.invalid,b@example.invalid', 'a@example.invalid\nBcc: b@example.invalid'):
            doc.dispatch_email = address
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                doc.action_queue_mail()
        self.assertFalse(doc.sudo().dispatch_mail_id)
        doc.dispatch_email = 'customer@example.invalid'
        with patch.object(type(self.env['mail.mail']), 'send', side_effect=AssertionError('SMTP must not be called')):
            doc.action_queue_mail()
            mail = doc.sudo().dispatch_mail_id
            doc.action_queue_mail()
        self.assertEqual(doc.sudo().dispatch_mail_id, mail)
        self.assertEqual(mail.state, 'outgoing')
        self.assertEqual(mail.email_to, 'customer@example.invalid')
        self.assertFalse(mail.recipient_ids or mail.email_cc or mail.auto_delete)
        self.assertEqual(len(mail.attachment_ids), 1)
        self.assertEqual(b64decode(mail.attachment_ids.with_context(bin_size=False).datas), b'%PDF-test')
        self.assertEqual(mail.attachment_ids.res_model, doc._name)
        self.assertEqual(mail.attachment_ids.res_id, doc.id)
        self.assertFalse(mail.attachment_ids.public)
        self.assertTrue(doc.dispatch_queued_at)
        self.assertFalse(doc.sent_at)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            doc.dispatch_email = 'other@example.invalid'
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            doc.write({'dispatch_mail_id': False})
        doc.send_note = 'SYN external note'
        for state in ('outgoing', 'exception', 'cancel'):
            mail.write({'state': state})
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                doc.action_record_send()
        # Simulate the native SMTP result, never actually send test mail.
        mail.write({'state': 'sent'})
        doc.action_record_send()
        self.assertTrue(doc.sent_at)
        self.assertIn('SMTP', doc.send_note)
        self.assertFalse(doc.ack_at)
        self.assertEqual(doc.action_queue_mail()['res_id'], doc.id)
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], doc.id)
        external = self.env['sab.ntg.offer.external'].browse(review.action_sab_ntg_external()['res_id'])
        external.reference = 'SYN Versand'
        external.action_record()
        review.write({'sab_purchase_ntg_approval_reference': 'SYN Kundenfreigabe'})
        review.action_sab_purchase_ntg_approve_customer()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            doc.action_create_correction()
        updated = self.env['sab.customer.confirmation'].browse(order.action_sab_customer_confirmation()['res_id'])
        self.assertEqual(updated.version, doc.version + 1)
        self.assertEqual(updated.state, 'draft')
        self.assertEqual(updated.source['approved_ntg_net'], review.sab_purchase_ntg_approved_net)
        self.assertEqual(updated.previous_confirmation_id, doc)
        self.assertEqual(updated.customer_reference, doc.customer_reference)
        self.assertEqual(updated.customer_order_date, doc.customer_order_date)
        self.assertEqual(updated.customer_order_scope, 'total')
        self.assertEqual(updated.customer_order_net, doc.customer_order_net)
        self.assertEqual(updated.customer_order_document, evidence)
        self.assertEqual(updated.customer_order_document_filename, 'SYN Bestellung.pdf')
        self.assertEqual(updated.comparison, 'open')
        self.assertFalse(updated.customer_order_net_checked or updated.comparison_note or updated.pdf)
        self.assertFalse(updated.dispatch_email or updated.dispatch_queued_at or updated.sent_at or updated.ack_at)
        self.assertFalse(updated.sudo().dispatch_mail_id)
        self.assertAlmostEqual(updated.customer_order_delta,
                               -review.sab_purchase_ntg_approved_net, places=2)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            updated.action_approve()
        for key in ('order', 'customer', 'invoice_address', 'source_ref', 'currency'):
            self.assertFalse(_customer_order_evidence(dict(updated.source, **{key: 'SYN DIFFERENT'}), doc))
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            updated.write({'previous_confirmation_id': False})
        self.assertEqual(order.action_sab_customer_confirmation()['res_id'], updated.id)
        self.assertEqual(doc.sudo().dispatch_mail_id, mail)
        self.assertEqual(doc.customer_order_document, evidence)
        self.assertTrue(doc.sent_at)

    def test_customer_confirmation_legacy_identity_requires_fresh_evidence(self):
        from base64 import b64encode
        from odoo import fields
        from ..models.sab_customer_confirmation import _CONFIRMATION_ID_KEYS, _confirmation_sources_match

        order, cabinet, review, source = self._single_dispatch_supplement(
            names=('UV 66',), sab_included_deliveries=2, sab_extra_delivery_price=200)
        Model = self.env['sab.customer.confirmation']
        current = order._sab_confirmation_source(order._sab_confirmation_lock())
        self.assertEqual(tuple(current[key] for key in _CONFIRMATION_ID_KEYS),
                         (order.id, order.company_id.id, order.partner_id.id,
                          order.partner_invoice_id.id, order.partner_shipping_id.id, order.currency_id.id))
        legacy = {key: value for key, value in current.items() if key not in _CONFIRMATION_ID_KEYS}
        self.assertFalse(_confirmation_sources_match(current, legacy))
        old = Model._sab_create({'order_id': order.id, 'version': 1, 'name': 'SYN-AB-legacy',
                                 'source': legacy, 'customer_reference': legacy['source_ref']})
        evidence = b64encode(b'%PDF-1.4\n%%EOF\n')
        old.write({'customer_reference': legacy['source_ref'] or 'SYN-123',
                   'customer_order_date': fields.Date.today(), 'customer_order_net': legacy['net'],
                   'customer_order_document': evidence, 'customer_order_document_filename': 'SYN.pdf',
                   'customer_order_net_checked': True, 'comparison': 'match', 'comparison_note': 'SYN'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_approve()
        new = Model.browse(old.action_refresh_draft()['res_id'])
        self.assertEqual(old.state, 'cancel')
        self.assertEqual(old.source, legacy)
        self.assertEqual(old.customer_order_document, evidence)
        self.assertEqual(new.previous_confirmation_id, old)
        self.assertTrue(_confirmation_sources_match(current, new.source))
        self.assertFalse(new.customer_order_document or new.customer_order_net_checked or new.customer_order_date)
        self.assertEqual(new.comparison, 'open')
        self.assertEqual(new.customer_order_net, 0)

    def test_customer_confirmation_order_conditions(self):
        from base64 import b64encode
        from odoo import fields
        from ..models.sab_customer_confirmation import _confirmation_sources_match

        order, _cabinet, _review, _source = self._single_dispatch_supplement(
            sab_service_description='<p>SYN Leistungsumfang</p>',
            sab_delivery_time_text='SYN sechs Wochen', sab_payment_text='SYN 30 Tage netto',
            sab_reservations_text='<p>SYN Vorbehalt</p>',
            sab_additional_terms_text='<p>SYN Bedingung</p>')
        Model = self.env['sab.customer.confirmation']
        current = order._sab_confirmation_source(order._sab_confirmation_lock())
        expected = dict(scope='SYN Leistungsumfang', delivery_time='SYN sechs Wochen',
                        payment_text='SYN 30 Tage netto', reservations='SYN Vorbehalt',
                        additional_terms='SYN Bedingung')
        self.assertEqual(current['order_conditions'], expected)
        legacy = {key: value for key, value in current.items() if key != 'order_conditions'}
        self.assertFalse(_confirmation_sources_match(current, legacy))
        old = Model._sab_create({'order_id': order.id, 'version': 1, 'name': 'SYN-AB-condition-legacy',
                                 'source': legacy, 'customer_reference': legacy['source_ref']})
        evidence = b64encode(b'%PDF-1.4\n%%EOF\n')
        old.write({'customer_reference': legacy['source_ref'] or 'SYN-123',
                   'customer_order_date': fields.Date.today(), 'customer_order_net': legacy['net'],
                   'customer_order_document': evidence, 'customer_order_document_filename': 'SYN.pdf',
                   'customer_order_net_checked': True, 'comparison': 'match', 'comparison_note': 'SYN'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            old.action_approve()
        new = Model.browse(old.action_refresh_draft()['res_id'])
        self.assertEqual(old.state, 'cancel')
        self.assertEqual(old.source, legacy)
        self.assertEqual(new.previous_confirmation_id, old)
        self.assertEqual(new.source['order_conditions'], expected)
        self.assertEqual(new.customer_order_document, evidence)
        self.assertFalse(new.customer_order_net_checked or new.comparison_note)
        for value in expected.values():
            self.assertIn(value, new.preview)
        self.assertTrue(_confirmation_sources_match(current, new.source))
        self.assertEqual(order.sab_payment_text, expected['payment_text'])

    def test_delivery_trip_extra_invoice(self):
        order, review, first, last, freight, scope, dispatch = self._uv66_invoice_fixture(
            delivery_terms={'sab_extra_delivery_price': 200})
        initial = order._sab_live_delivery_progress()
        self.assertEqual((initial['included'], initial['delivered'], initial['remaining']), (1, 0, 1))
        self.assertEqual(initial['trips'], [])
        one, two = dispatch(first), dispatch(last)
        self.assertEqual((one | two).mapped('sab_trip_number'), [1, 2])
        self.assertEqual(order._sab_trip_extra_net(), 200)
        progress = order._sab_live_delivery_progress()
        self.assertEqual((progress['delivered'], progress['extra'], progress['open']), (2, 1, 2))
        self.assertEqual((progress['extra_net'], progress['unbilled_net']), (200, 200))
        self.assertEqual([(t['number'], t['name'], t['freight'], t['rate']) for t in progress['trips']],
                         [(1, one.name, 'included', 0), (2, two.name, 'open', 200)])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            one.write({'sab_trip_number': 2})
        # Invoice the second note first. It must keep its own delivery rank.
        prop, draft = self._uv66_prepare_invoice(two.action_sab_dispatch_proposal(), final=False,
                                                expected=scope(last)[1]+200)
        self.assertIn('Transportkosten', prop.sab_offer_invoice_preview)
        charge = draft.invoice_line_ids[-1]
        self.assertEqual(charge.sab_charge_slip_ids, two)
        self.assertEqual((charge.quantity, charge.price_unit, charge.price_subtotal), (1, 200, 200))
        progress = order._sab_live_delivery_progress()
        self.assertEqual(progress['draft'], 1)
        self.assertIsNone(progress['unbilled_net'])
        self.assertEqual((progress['trips'][1]['billing'], progress['trips'][1]['freight'],
                          progress['trips'][1]['invoice']), ('draft', 'review', False))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            charge.write({'price_unit': 210})
            draft.action_post()
        draft.action_post()
        self.assertEqual(two.sab_billing_status, 'posted')
        progress = order._sab_live_delivery_progress()
        self.assertEqual((progress['posted'], progress['open']), (1, 1))
        self.assertEqual((progress['extra_net'], progress['unbilled_net']), (200, 0))
        self.assertEqual((progress['trips'][1]['freight'], progress['trips'][1]['invoice']),
                         ('posted', draft.name))
        from ..models.sab_customer_confirmation import _delivery_progress_table
        table = _delivery_progress_table(progress, lambda n: str(n))
        self.assertIn(one.name, table)
        self.assertIn(two.name, table)
        self.assertIn(draft.name, table)
        for change in ({'sab_charge_slip_ids': [Command.clear()]}, {'sab_delivery_charge': False}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                charge.write(change)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            two.action_sab_invoice_selection()
        total = scope(first)[1]+scope(last)[1]+200
        proposal, final = self._uv66_prepare_invoice(one.action_sab_final_proposal(), final=True, expected=total)
        self.assertFalse(final.invoice_line_ids.filtered('sab_delivery_charge'))
        self.assertAlmostEqual(final.amount_untaxed, scope(first)[1], places=2)
        final.action_sab_book_ntg_final()
        self.assertAlmostEqual(final.amount_untaxed + draft.amount_untaxed, total, places=2)

    def test_delivery_trip_final_and_missing_price(self):
        order, review, first, last, freight, scope, dispatch = self._uv66_invoice_fixture(
            delivery_terms={'sab_extra_delivery_price': 0})
        one, two = dispatch(first), dispatch(last)
        self.assertTrue(two.sab_trip_needs_price)
        progress = order._sab_live_delivery_progress()
        self.assertEqual(progress['extra'], 1)
        self.assertIsNone(progress['extra_net'])
        self.assertIsNone(progress['unbilled_net'])
        self.assertEqual((progress['trips'][1]['freight'], progress['trips'][1]['rate']), ('review', None))
        action = two.action_sab_dispatch_proposal()
        self.assertIn('Transportpreis fehlt', self.env[action['res_model']].browse(action['res_id']).blocked)
        act = two.action_sab_agree_delivery_price()
        wiz = self.env[act['res_model']].with_context(**act['context']).create(dict(price=150,proof='SYN Freigabe 123'))
        wiz.action_confirm()
        self.assertFalse(order.sab_extra_delivery_price)
        self.assertFalse(two.sab_trip_needs_price)
        self.assertEqual(order.sab_later_delivery_price, 150)
        progress = order._sab_live_delivery_progress()
        self.assertEqual((progress['extra_net'], progress['unbilled_net']), (150, 150))
        self.assertEqual((progress['trips'][1]['freight'], progress['trips'][1]['rate']), ('open', 150))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wiz.action_confirm()
        prop, draft = self._uv66_prepare_invoice(one.action_sab_dispatch_proposal(), final=False, expected=scope(first)[1])
        self.assertFalse(draft.invoice_line_ids.filtered('sab_delivery_charge'))
        draft.action_post()
        total = scope(first)[1]+scope(last)[1]+150
        prop, final = self._uv66_prepare_invoice(two.action_sab_final_proposal(), final=True, expected=total)
        self.assertEqual(final.invoice_line_ids[-1].sab_charge_slip_ids, two)
        self.assertEqual(final._sab_offer_invoice_layout()['freight_net'], 150)
        final.action_sab_book_ntg_final()
        self.assertAlmostEqual(final.amount_untaxed+draft.amount_untaxed, total, places=2)
        wizard = self.env['account.move.reversal'].sudo().with_context(
            active_model='account.move', active_ids=final.ids).create({
                'move_ids': [Command.set(final.ids)], 'company_id': final.company_id.id,
                'journal_id': final.journal_id.id, 'reason': 'SYN Abschluss mit Anlieferung',
                'date': final.invoice_date or final.date})
        correction = self.env['account.move'].sudo().browse(wizard.refund_moves()['res_id'])
        self.assertEqual(correction.invoice_line_ids.sab_charge_slip_ids, two)
        correction.action_post()
        self.assertEqual(correction.state, 'posted')
        self.assertEqual(correction.amount_untaxed, final.amount_untaxed)
        self.assertEqual(one.sab_billing_status, 'posted')
        self.assertEqual(two.sab_billing_status, 'review')

    def test_delivery_trip_two_included(self):
        order, review, first, last, freight, scope, dispatch = self._uv66_invoice_fixture(
            delivery_terms={'sab_included_deliveries': 2, 'sab_extra_delivery_price': 150})
        one, two = dispatch(first), dispatch(last)
        self.assertEqual(two.sab_trip_number, 2)
        self.assertEqual(order._sab_trip_extra_net(), 0)
        progress = order._sab_live_delivery_progress()
        self.assertEqual((progress['included'], progress['delivered'], progress['extra'], progress['unbilled_net']), (2, 2, 0, 0))
        self.assertEqual([t['freight'] for t in progress['trips']], ['included', 'included'])
        self.assertEqual([t['rate'] for t in progress['trips']], [0, 0])
        prop, invoice = self._uv66_prepare_invoice((one|two).action_sab_invoice_selection(), final=False,
                                                  expected=scope(first)[1]+scope(last)[1])
        self.assertFalse(invoice.invoice_line_ids.filtered('sab_delivery_charge'))
        invoice.action_post()
        self.assertEqual(order._sab_settled_delivery_statement()['remaining'], 0)

    def test_uv66_delivery_ntg_then_final(self):
        """A single picking bills its own base, extra and quantity delta. Only UV 5 and freight remain."""
        from odoo import fields
        from .material_xrechnung import assert_xrechnung

        order, revision, first, last, freight, scope, dispatch = self._uv66_invoice_fixture(increase=True)
        first_rows, first_net = scope(first)
        last_rows, last_net = scope(last)
        total = order.amount_untaxed + revision.sab_purchase_ntg_approved_net
        with patch.object(fields.Datetime, 'now', return_value=fields.Datetime.subtract(fields.Datetime.now(), days=2)):
            p1 = dispatch(first)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.action_sab_prepare_ntg_final_draft()
        proposal, bill = self._uv66_prepare_invoice(p1.action_sab_dispatch_proposal(), final=False, expected=first_net)
        self.assertIn('UV 66', proposal.summary)
        self.assertIn('UV 66', proposal.sab_delivery_overview)
        self.assertNotIn('UV 5', proposal.sab_delivery_overview)
        self.assertIn('Hauptauftrag netto', proposal.sab_delivery_overview)
        self.assertTrue(proposal.review_warnings)
        self.assertIn('sab-offer-items', proposal.sab_offer_invoice_preview)
        self.assertIn('UV 66', proposal.sab_offer_invoice_preview)
        self.assertNotIn('UV 5', proposal.sab_offer_invoice_preview)
        self.assertEqual((p1.sab_billing_status, p1.sab_billing_document_id), ('draft', bill))
        self.assertEqual(bill.sab_invoice_cabinet_picking_id, p1)
        self.assertEqual(bill.delivery_date, p1._sab_booked_delivery_day())
        self.assertEqual(bill.invoice_line_ids.sale_line_ids, first_rows)
        self.assertAlmostEqual(bill.amount_untaxed, first_net, places=2)
        increased = first_rows.filtered(lambda l: l.sab_calculation_source_line_id.sab_increase_material_id)
        self.assertEqual(increased.product_uom_qty, 3.5)
        self.assertEqual(increased.invoice_lines.quantity, 0.5)
        self._assert_uv66_offer_layout(bill, revision, ('UV 66',))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            increased.invoice_lines.quantity = 3.5
            bill.action_post()
        self.assertFalse((last_rows | freight).invoice_lines)
        bill.action_post()
        self.assertEqual(bill.state, 'posted')
        by_name, data = self._checked_uv_result(order)
        self.assertAlmostEqual(by_name['UV 66']['net'], first_net, places=2)
        self.assertAlmostEqual(by_name['UV 66']['contract'], first_net, places=2)
        self.assertAlmostEqual(by_name['UV 5']['net'], 0, places=2)
        self.assertAlmostEqual(data['project']['net'], first_net, places=2)
        self.assertEqual((p1.sab_billing_status, p1.sab_billing_document_id), ('posted', bill))
        self._assert_uv66_offer_layout(bill, revision, ('UV 66',))
        self.assertEqual(increased.invoice_lines.quantity, 0.5)
        self.assertEqual(first_rows.filtered(lambda line: line.order_id == order).invoice_lines.quantity, 3)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.action_sab_print_settled_deliveries()
        assert_xrechnung(self, bill)
        self.assertEqual(p1.action_sab_open_existing_delivery_invoice()['res_id'], bill.id)
        p2 = dispatch(last)
        billing_list = order.action_sab_view_order_cabinet_documents()
        self.assertEqual(self._uv66_open_billing_notes(billing_list), p2)
        final, balance = self._uv66_prepare_invoice(p2.action_sab_final_proposal(), final=True, expected=total)
        self.assertFalse(self._uv66_open_billing_notes(billing_list))
        self.assertTrue(final.history_known)
        self.assertAlmostEqual(final.history_posted, first_net, places=2)
        self.assertAlmostEqual(final.history_delta, last_net + freight.price_subtotal, places=2)
        self.assertEqual(balance.invoice_line_ids.sale_line_ids, last_rows | freight)
        self.assertEqual(balance.delivery_date, p2._sab_booked_delivery_day())
        self.assertAlmostEqual(balance.amount_untaxed, final.history_delta, places=2)
        self.assertNotEqual(balance.delivery_date, bill.delivery_date)
        balance.action_sab_book_ntg_final()
        self.assertEqual(balance.state, 'posted')
        self.assertEqual((p1.sab_billing_status, p1.sab_billing_document_id), ('posted', bill))
        self.assertEqual((p2.sab_billing_status, p2.sab_billing_document_id), ('posted', balance))
        prior = balance._sab_prior_delivery_statement()
        self.assertAlmostEqual(prior['net'], bill.amount_untaxed, places=2)
        self.assertAlmostEqual(prior['gross'], bill.amount_total, places=2)
        content = self._assert_uv66_offer_layout(balance, revision, ('UV 5',))
        self.assertIn(p1.name.encode(), content)
        self.assertIn(bill.name.encode(), content)
        self.assertEqual([(row['move'], row['deliveries']) for row in prior['rows']], [(bill, p1)])
        self.assertEqual(first_rows.invoice_lines.move_id, bill)
        self.assertAlmostEqual(balance.amount_untaxed + bill.amount_untaxed, total, places=2)
        self.assertEqual((order | revision).invoice_ids, bill | balance)
        self.assertEqual(p1.action_sab_open_existing_delivery_invoice()['res_id'], bill.id)
        self._assert_uv66_statement(order, [(bill, p1), (balance, p2)])
        assert_xrechnung(self, balance)
        reversal = self.env['account.move.reversal'].sudo().with_context(
            active_model='account.move', active_ids=balance.ids).create({
                'move_ids': [Command.set(balance.ids)], 'company_id': balance.company_id.id,
                'journal_id': balance.journal_id.id, 'reason': 'SYN Schlussrechnung prüfen',
                'date': balance.invoice_date})
        reversal.refund_moves()
        self.assertEqual(p2.sab_billing_status, 'review')
        self.assertEqual(p1.sab_billing_status, 'posted')
        self.assertFalse(self._uv66_open_billing_notes(billing_list))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.action_sab_print_settled_deliveries()

    def test_uv66_last_delivery_stays_individual(self):
        """Even when all deliveries exist, a picking selection must not settle its siblings."""
        order, revision, first, last, freight, scope, dispatch = self._uv66_invoice_fixture()
        p1, p2 = dispatch(first), dispatch(last)
        billing_list = order.action_sab_view_order_cabinet_documents()
        self.assertEqual(self._uv66_open_billing_notes(billing_list), p1 | p2)
        first_rows, first_net = scope(first)
        last_rows, last_net = scope(last)
        _, bill2 = self._uv66_prepare_invoice(
            p2.action_sab_dispatch_proposal(), final=False, expected=last_net + freight.price_subtotal)
        self.assertEqual(self._uv66_open_billing_notes(billing_list), p1)
        self.assertEqual(bill2.invoice_line_ids.sale_line_ids, last_rows | freight)
        bill2.action_post()
        self.assertFalse(first_rows.invoice_lines)
        self.assertEqual(p1.sab_billing_status, 'open')
        self.assertEqual(self._uv66_open_billing_notes(billing_list), p1)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.action_sab_print_settled_deliveries()
        _, bill1 = self._uv66_prepare_invoice(p1.action_sab_dispatch_proposal(), final=False, expected=first_net)
        self.assertEqual(bill1.invoice_line_ids.sale_line_ids, first_rows)
        bill1.action_post()
        self.assertEqual((bill1.state, bill2.state), ('posted', 'posted'))
        self.assertFalse(self._uv66_open_billing_notes(billing_list))
        self.assertEqual(freight.invoice_lines.move_id, bill2)
        self.assertEqual((order | revision).invoice_ids, bill1 | bill2)
        self.assertAlmostEqual(bill1.amount_untaxed + bill2.amount_untaxed,
                               order.amount_untaxed + revision.sab_purchase_ntg_approved_net, places=2)
        self._assert_uv66_statement(order, [(bill1, p1), (bill2, p2)])

    def _checked_uv_result(self, order):
        from ..models.sab_cabinet_margin import project_results

        action = order.sab_project_id.action_sab_cabinet_result()
        self.assertEqual((action['res_model'], action['res_id']), ('sale.order', order.id))
        scope, _notice = order._sab_cabinet_evaluation_orders()
        rows = order._sab_cabinet_evaluation_rows(scope)
        data = project_results(order, scope, rows, order._sab_cabinet_evaluation_gaps(scope),
                               order._sab_cabinet_evaluation_project_time_gaps(rows))
        order.invalidate_recordset(['sab_cabinet_evaluation_html'])
        self.assertIn('Nachkalkulation nach gebuchtem Umsatz', order.sab_cabinet_evaluation_html)
        return {r['name']: amounts for r, amounts in zip(rows, data['rows'])}, data

    def test_uv66_collective_delivery_ntg(self):
        """Selected delivery notes share one native invoice, including each approved extra once."""
        from .material_xrechnung import assert_xrechnung

        order, revision, first, last, freight, scope, dispatch = self._uv66_invoice_fixture()
        p1, p2 = dispatch(first), dispatch(last)
        billing_list = order.sab_project_id.action_sab_view_cabinet_delivery_drafts()
        self.assertEqual(self._uv66_open_billing_notes(billing_list), p1 | p2)
        stock_user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SYN Lager ohne Rechnung', 'login': 'billing-filter-stock@example.invalid',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('stock.group_stock_user').id])],
        })
        self.assertFalse(stock_user.has_group('account.group_account_invoice'))
        with self.assertRaises(AccessError):
            self.env['stock.picking'].with_user(stock_user)._search_sab_billing_open('in', [True])
        total = order.amount_untaxed + revision.sab_purchase_ntg_approved_net
        _, bill = self._uv66_prepare_invoice(
            (p1 | p2).action_sab_invoice_selection(), final=False, expected=total)
        self.assertFalse(self._uv66_open_billing_notes(billing_list))
        self.assertEqual(bill.invoice_line_ids.sale_line_ids, scope(first)[0] | scope(last)[0] | freight)
        self.assertAlmostEqual(bill.amount_untaxed, total, places=2)
        self.assertEqual(len(freight.invoice_lines), 1)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            (p1 | p2).action_sab_invoice_selection()
        reopened = self.env['sab.dispatch.proposal'].browse(p2.action_sab_dispatch_proposal()['res_id'])
        self.assertEqual(set(reopened.selection_ids), {p1.id, p2.id})
        for picking in (p1, p2):
            self.assertEqual((picking.sab_billing_status, picking.sab_billing_document_id), ('draft', bill))
        with self.assertRaises(AccessError):
            order.sab_project_id.with_user(stock_user).action_sab_cabinet_result()
        _draft_rows, draft = self._checked_uv_result(order)
        self.assertEqual(draft['project']['net'], 0)
        bill.action_post()
        by_name, data = self._checked_uv_result(order)
        for cabinet in (first, last):
            row = by_name[cabinet.cabinet_line_id.description]
            self.assertAlmostEqual(row['net'], scope(cabinet)[1], places=2)
            self.assertAlmostEqual(row['contract'], row['net'], places=2)
            self.assertIsNone(row['result'])  # No material issues or payroll evidence here.
        self.assertAlmostEqual(data['remainder'], freight.price_subtotal, places=2)
        self.assertAlmostEqual(data['project']['net'], total, places=2)
        self.assertIsNone(data['project']['margin'])
        self.assertEqual(bill.state, 'posted')
        # UV 5 precedes UV 66 on the revised offer, despite being the second delivery.
        self._assert_uv66_offer_layout(bill, revision, ('UV 5', 'UV 66'))
        for picking in (p1, p2):
            self.assertEqual((picking.sab_billing_status, picking.sab_billing_document_id), ('posted', bill))
            self.assertEqual(picking.action_sab_open_existing_delivery_invoice()['res_id'], bill.id)
        self.assertEqual((order | revision).invoice_ids, bill)
        self.assertFalse(self._uv66_open_billing_notes(billing_list))
        self._assert_uv66_statement(order, [(bill, p1 | p2)])
        assert_xrechnung(self, bill)

    def test_direct_delivery_unaffected_cabinet_before_ntg_final(self):
        self._check_direct_delivery_unaffected_cabinet_before_ntg_final(pending=False)

    def test_direct_delivery_unaffected_cabinet_with_open_ntg(self):
        self._check_direct_delivery_unaffected_cabinet_before_ntg_final(pending=True)

    def test_direct_delivery_last_unaffected_with_mixed_ntg(self):
        self._check_direct_delivery_last_unaffected_with_mixed_ntg()

    def test_direct_delivery_last_unaffected_with_mixed_ntg_and_freight(self):
        self._check_direct_delivery_last_unaffected_with_mixed_ntg(freight=40)

    def _check_direct_delivery_last_unaffected_with_mixed_ntg(self, *, freight=0):
        order, approved_cabinet, approved, approved_source = self._single_dispatch_supplement(
            names=('UV1', 'UV2', 'UV3'), sab_transport_cost=freight, sab_included_deliveries=3)
        approved.write({'sab_purchase_ntg_approval_reference': 'SYN Kunde bestätigt UV3'})
        approved.action_sab_purchase_ntg_approve_customer()
        cabinets = self.cabinets(order)
        pending_cabinet = cabinets.filtered(lambda bom: bom.cabinet_line_id.description == 'UV2').ensure_one()
        unaffected = cabinets.filtered(lambda bom: bom.cabinet_line_id.description == 'UV1').ensure_one()
        package = self.package(order, pending_cabinet)
        package.action_release_for_purchase()
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': pending_cabinet.id,
                     'article_id': self.supplier_product(self.replacement).id, 'quantity': 1,
                     'price_unit': 19, 'reason': 'SYN offener Nachtrag UV2'})
        extra.action_add()
        pending_source = extra.result_requirement_id.bom_line_id
        pending = order.sab_purchase_ntg_open_review_id
        self.assertNotEqual(pending, approved)
        manual = self.env['sab.purchase.ntg.manual'].browse(pending_source.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN Nachtrag UV2', 'work_minutes': 15})
        manual.action_apply()
        self.assertEqual(approved.sab_purchase_ntg_overview_status, 'documented')
        self.assertEqual(pending.sab_purchase_ntg_overview_status, 'open')
        income = self._ntg_invoice_accounts(order)
        (order | approved | pending).order_line.filtered(lambda row: not row.display_type).product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
            'property_account_income_id': income.id, 'invoice_policy': 'order'})
        if unaffected.state != 'released':
            unaffected.action_release()

        def dispatch(bom):
            job = self.env['sab.production.order'].browse(bom.action_create_production_order()['res_id'])
            for step in job.step_ids.sorted('sequence'):
                step.action_done()
            job.action_mark_done()
            job.action_sab_release_for_dispatch()
            picking = self.env['stock.picking'].browse(job.action_sab_dispatch_document()['res_id'])
            picking.action_sab_confirm_direct_delivery()
            return picking

        def proposal(picking):
            return self.env['sab.dispatch.proposal'].browse(picking.action_sab_dispatch_proposal()['res_id'])

        affected = dispatch(approved_cabinet)
        pending_delivery = dispatch(pending_cabinet)
        last = dispatch(unaffected)
        individual = proposal(affected)
        self.assertFalse(individual.blocked, individual.blocked)
        self.assertFalse(individual.final)
        self.assertTrue(proposal(pending_delivery).blocked)
        checked = proposal(last)
        self.assertFalse(checked.final)
        self.assertFalse(checked.blocked, checked.blocked)
        self.assertIn('Offener Nachtrag ausschließlich anderer Verteiler', checked.summary)
        checked.write({'confirmed': True, 'reason': 'SYN ausschließlich UV1 abrechnen'})
        invoice = self.env['account.move'].browse(checked.action_prepare()['res_id'])
        contract = order.order_line.filtered(lambda row: not row.display_type)
        selected = contract.filtered(lambda row: row.sab_calculation_source_line_id.parent_cabinet_id == unaffected.cabinet_line_id)
        freight_line = contract.filtered('sab_generated_freight')
        if freight:
            self.assertEqual(len(freight_line), 1)
            self.assertAlmostEqual(freight_line.price_subtotal, freight, places=2)
            self.assertEqual(freight_line.invoice_lines.move_id, invoice)
            selected |= freight_line
            self.assertAlmostEqual(checked.contract_net, sum(selected.mapped('price_subtotal')), places=2)
        self.assertEqual(invoice.invoice_line_ids.sale_line_ids, selected)
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')
        self.assertFalse((approved | pending).invoice_ids)
        individual = proposal(affected)
        self.assertFalse(individual.blocked, individual.blocked)
        self.assertFalse(individual.final)
        pending.write({'sab_purchase_ntg_approval_reference': 'SYN Kunde bestätigt UV2'})
        pending.action_sab_purchase_ntg_approve_customer()
        final = self.env['sab.dispatch.proposal'].browse(affected.action_sab_final_proposal()['res_id'])
        self.assertTrue(final.final)
        self.assertFalse(final.blocked, final.blocked)
        final.write({'confirmed': True, 'reason': 'SYN alle Nachträge genehmigt'})
        final_invoice = self.env['account.move'].browse(final.action_prepare()['res_id'])
        supplements = (approved | pending).order_line.filtered(lambda row: row.sab_calculation_source_line_id in (approved_source | pending_source).sab_purchase_ntg_selected_line_id)
        self.assertEqual(len(supplements), 2)
        self.assertEqual(final_invoice.invoice_line_ids.sale_line_ids, (contract - selected) | supplements)
        if freight:
            self.assertEqual(len(freight_line.invoice_lines), 1)
            self.assertEqual(freight_line.invoice_lines.move_id, invoice)
            self.assertAlmostEqual(freight_line.invoice_lines.price_subtotal, freight, places=2)
        final_invoice.action_sab_book_ntg_final()
        self.assertEqual(final_invoice.state, 'posted')
        self.assertAlmostEqual(invoice.amount_untaxed + final_invoice.amount_untaxed,
                               order.amount_untaxed + approved.sab_purchase_ntg_approved_net + pending.sab_purchase_ntg_approved_net, places=2)

    def test_direct_delivery_last_unaffected_with_only_open_ntg_and_freight(self):
        self._check_direct_delivery_unaffected_cabinet_before_ntg_final(
            pending=True, freight=40, last_unaffected=True)

    def test_mixed_delivery_stock_final_uses_checked_proposal(self):
        self._check_direct_delivery_unaffected_cabinet_before_ntg_final(
            pending=False, freight=40, stock_affected=True)

    def test_mixed_delivery_stock_partial_requires_checked_proposal(self):
        self._check_direct_delivery_unaffected_cabinet_before_ntg_final(
            pending=True, freight=40, last_unaffected=True, stock_unaffected=True)

    def _check_direct_delivery_unaffected_cabinet_before_ntg_final(self, *, pending, freight=0,
                                                                  last_unaffected=False, stock_affected=False,
                                                                  stock_unaffected=False):
        review_audit_case = stock_affected or stock_unaffected
        if review_audit_case:
            from .material_xrechnung import assert_xrechnung, prepare_xrechnung
            prepare_xrechnung(self, self.partner)
            self.partner.vat = 'DE100007911'
        order, cabinet, review, source = self._single_dispatch_supplement(
            names=('UV1', 'UV2'), sab_transport_cost=freight, sab_included_deliveries=2)
        if not pending:
            review.write({'sab_purchase_ntg_approval_reference': 'SYN Kunde bestätigt Nachtrag UV2'})
            review.action_sab_purchase_ntg_approve_customer()
        contract = order.order_line.filtered(lambda row: not row.display_type)
        supplement = review.order_line.filtered(
            lambda row: row.sab_calculation_source_line_id == source.sab_purchase_ntg_selected_line_id)
        income = self._ntg_invoice_accounts(order)
        (contract | supplement).product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
            'property_account_income_id': income.id, 'invoice_policy': 'order'})
        unaffected = self.cabinets(order).filtered(lambda bom: bom != cabinet).ensure_one()
        if unaffected.state != 'released':
            unaffected.action_release()

        def dispatch(bom):
            job = self.env['sab.production.order'].browse(bom.action_create_production_order()['res_id'])
            for step in job.step_ids.sorted('sequence'):
                step.action_done()
            job.action_mark_done()
            job.action_sab_release_for_dispatch()
            if (stock_affected and bom == cabinet) or (stock_unaffected and bom == unaffected):
                warehouse = order.warehouse_id
                finished = self.env['product.product'].create({
                    'name': 'SYN fertige Verteilung Mischlieferung', 'type': 'consu', 'is_storable': True,
                    'company_id': order.company_id.id, 'uom_id': self.env.ref('uom.product_uom_unit').id,
                    'sab_is_finished_switchboard': True})
                self.env['stock.quant']._update_available_quantity(finished, warehouse.lot_stock_id, 1)
                action = order.action_sab_create_order_cabinet_delivery()
                wizard = self.env[action['res_model']].browse(action['res_id'])
                wizard.picking_type_id = warehouse.out_type_id
                row = wizard.line_ids.filtered(lambda line: line.production_id == job).ensure_one()
                row.write({'quantity': 1, 'product_id': finished.id})
                picking = self.env['stock.picking'].browse(wizard.action_create_delivery_draft()['res_id'])
                self.assertFalse(picking.sab_direct_dispatch)
                picking.action_sab_reserve_cabinets()
                picking.action_sab_book_cabinets()
                self.assertEqual(picking.state, 'done')
                self.assertEqual(self.env['stock.quant']._get_available_quantity(
                    finished, warehouse.lot_stock_id), 0)
                return picking
            picking = self.env['stock.picking'].browse(job.action_sab_dispatch_document()['res_id'])
            picking.action_sab_confirm_direct_delivery()
            return picking

        def proposal(picking):
            return self.env['sab.dispatch.proposal'].browse(picking.action_sab_dispatch_proposal()['res_id'])

        affected_delivery = dispatch(cabinet) if last_unaffected else False
        first = dispatch(unaffected)
        draft = proposal(first)
        self.assertFalse(draft.final)
        self.assertFalse(draft.blocked, draft.blocked)
        selected = contract.filtered(
            lambda row: row.sab_calculation_source_line_id.parent_cabinet_id == unaffected.cabinet_line_id)
        freight_line = contract.filtered('sab_generated_freight')
        if freight and last_unaffected:
            self.assertEqual(len(freight_line), 1)
            self.assertAlmostEqual(freight_line.price_subtotal, freight, places=2)
            selected |= freight_line
        self.assertAlmostEqual(draft.contract_net, sum(selected.mapped('price_subtotal')), places=2)
        if stock_unaffected:
            self.assertFalse(first.sab_direct_dispatch)
            self.assertTrue(affected_delivery.sab_direct_dispatch)
            self.assertTrue(first.sab_dispatch_proposal_required)
            unchecked_partial = self.env['account.move'].browse(first.action_sab_invoice_picking()['res_id'])
            self.assertFalse(unchecked_partial.sab_dispatch_proposal_proof)
            with self.assertRaisesRegex(ValidationError, 'Rechnungsvorschlag'), self.env.cr.savepoint():
                unchecked_partial.action_post()
            self.assertEqual(unchecked_partial.state, 'draft')
        draft.write({'confirmed': True, 'reason': 'SYN Versandstand UV1 geprüft'})
        first_invoice = self.env['account.move'].browse(draft.action_prepare()['res_id'])
        if stock_unaffected:
            self.assertEqual(first_invoice, unchecked_partial)
            self.assertEqual(first_invoice.sab_dispatch_proposal_proof['picking_id'], first.id)
        if review_audit_case:
            proof = first_invoice.sab_dispatch_proposal_proof
            self.assertEqual(proof['review_summary'], draft.summary)
            self.assertEqual(proof['reviewer_name'], self.env.user.name)
            self.assertEqual(proof['currency'], first_invoice.currency_id.name)
            self.assertIn(draft.summary, first_invoice.sab_dispatch_proposal_audit)
            self.assertIn('SYN Versandstand UV1 geprüft', first_invoice.sab_dispatch_proposal_audit)
            self.assertEqual(first_invoice.sab_dispatch_proposal_audit_source_id, first)
            self.assertEqual(first_invoice.action_sab_open_proposal_source()['res_id'], first.id)
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                first_invoice.write({'sab_dispatch_proposal_proof': {}})
        self.assertEqual(first_invoice.invoice_line_ids.sale_line_ids, selected)
        self.assertEqual(draft.action_prepare()['res_id'], first_invoice.id)

        if pending:
            self.assertIn('Offener Nachtrag ausschließlich anderer Verteiler', draft.summary)
            first_invoice.action_post()
            self.assertEqual(first_invoice.state, 'posted')
            self.assertFalse(review.invoice_ids)
        last = affected_delivery or dispatch(cabinet)
        if pending:
            affected = proposal(last)
            self.assertTrue(affected.blocked)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                affected.action_prepare()
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                last.action_sab_invoice_picking()
            self.assertEqual(order.invoice_ids, first_invoice)
            self.assertFalse(review.invoice_ids)
            review.write({'sab_purchase_ntg_approval_reference': 'SYN Kunde bestätigt Nachtrag UV2'})
            review.action_sab_purchase_ntg_approve_customer()
            supplement = review.order_line.filtered(
                lambda row: row.sab_calculation_source_line_id == source.sab_purchase_ntg_selected_line_id)
        else:
            # Completion of the other cabinet must not reinterpret the existing partial draft.
            again = proposal(first)
            self.assertFalse(again.final)
            self.assertFalse(again.blocked, again.blocked)
            again.write({'confirmed': True, 'reason': 'SYN Teillieferung erneut geprüft'})
            self.assertEqual(again.action_prepare()['res_id'], first_invoice.id)
            first_invoice.action_post()
            self.assertEqual(first_invoice.state, 'posted')

        if review_audit_case:
            posted_proof = dict(first_invoice.sab_dispatch_proposal_proof)

        if stock_affected:
            self.assertTrue(first.sab_direct_dispatch)
            self.assertFalse(last.sab_direct_dispatch)
            self.assertTrue(last.sab_dispatch_proposal_required)
            unchecked = self.env['account.move'].browse(last.action_sab_invoice_delivered_order()['res_id'])
            with self.assertRaisesRegex(ValidationError, 'Rechnungsvorschlag'), self.env.cr.savepoint():
                unchecked.action_sab_book_ntg_final()
            self.assertEqual(unchecked.state, 'draft')
        final = self.env['sab.dispatch.proposal'].browse(last.action_sab_final_proposal()['res_id'])
        self.assertTrue(final.final)
        self.assertFalse(final.blocked, final.blocked)
        final.write({'confirmed': True, 'reason': 'SYN Beauftragung UV2 geprüft'})
        final_invoice = self.env['account.move'].browse(final.action_prepare()['res_id'])
        self.assertEqual(final_invoice.invoice_line_ids.sale_line_ids, (contract - selected) | supplement)
        if stock_affected:
            self.assertEqual(final_invoice, unchecked)
            self.assertEqual(final_invoice.sab_dispatch_proposal_proof['picking_id'], last.id)
        final_invoice.action_sab_book_ntg_final()
        self.assertEqual(final_invoice.state, 'posted')
        if freight and last_unaffected:
            self.assertEqual(len(freight_line.invoice_lines), 1)
            self.assertEqual(freight_line.invoice_lines.move_id, first_invoice)
            self.assertAlmostEqual(freight_line.invoice_lines.price_subtotal, freight, places=2)
        self.assertAlmostEqual(first_invoice.amount_untaxed + final_invoice.amount_untaxed,
                               order.amount_untaxed + review.sab_purchase_ntg_approved_net, places=2)
        if review_audit_case:
            self.assertEqual(first_invoice.sab_dispatch_proposal_proof, posted_proof)
            self.assertIn(posted_proof['review_summary'], first_invoice.sab_dispatch_proposal_audit)
            self.assertEqual(final_invoice.sab_dispatch_proposal_proof['review_summary'], final.summary)
            self.assertIn('SYN Beauftragung UV2 geprüft', final_invoice.sab_dispatch_proposal_audit)
            self.assertEqual(final_invoice.sab_dispatch_proposal_audit_source_id, last)
            self.assertEqual(final_invoice.action_sab_open_proposal_source()['res_id'], last.id)
            with self.assertRaisesRegex(ValidationError, 'gebuchter Prüfnachweis'), self.env.cr.savepoint():
                first_invoice._sab_record_proposal({}, 'SYN unzulässige Änderung')
            self.assertEqual(first_invoice.sab_dispatch_proposal_proof, posted_proof)
            view = self.env['account.move'].get_view(view_id=self.env.ref('account.view_move_form').id,
                                                     view_type='form')
            self.assertIn('sab_dispatch_proposal_audit', view['arch'])
            assert_xrechnung(self, first_invoice)
            assert_xrechnung(self, final_invoice)

    def test_native_purchase_ntg_final_from_booked_delivery(self):
        order, cabinet, review, source = self._single_dispatch_supplement()
        review.write({'sab_purchase_ntg_approval_reference': 'SYN beauftragter Nachtrag zur Lieferung'})
        review.action_sab_purchase_ntg_approve_customer()
        contract = order.order_line.filtered(lambda row: not row.display_type)
        supplement = review.order_line.filtered(
            lambda row: row.sab_calculation_source_line_id == source.sab_purchase_ntg_selected_line_id)
        self.assertEqual(len(supplement), 1)
        income = self._ntg_invoice_accounts(order)
        (contract | supplement).product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
            'property_account_income_id': income.id, 'invoice_policy': 'order'})
        production = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
        production.step_ids.sorted('sequence')[0].action_done()
        for step in production.step_ids.filtered(lambda row: row.state != 'done'):
            step.action_skip()
        production.action_mark_done()
        production.action_sab_release_for_dispatch()
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', order.company_id.id), ('delivery_steps', '=', 'ship_only')], limit=1)
        self.assertTrue(warehouse)
        finished = self.env['product.product'].create({
            'name': 'SYN fertige Verteilung mit NTG', 'type': 'consu', 'is_storable': True,
            'company_id': order.company_id.id, 'uom_id': self.env.ref('uom.product_uom_unit').id,
            'sab_is_finished_switchboard': True,
        })
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': finished.id, 'location_id': warehouse.lot_stock_id.id,
        })
        quant.inventory_quantity = 1
        self.assertFalse(quant.action_apply_inventory())

        # The revised offer must lead back to the original, not a second order.
        self.assertTrue(review.sab_can_create_order_cabinet_delivery)
        self.assertIn(('sab_dispatch_order_id', '=', order.id),
                      review.action_sab_view_order_cabinet_documents()['domain'])
        action = review.action_sab_create_order_cabinet_delivery()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertTrue(wizard.order_fixed)
        self.assertEqual((wizard.order_id, wizard.line_ids.production_id), (order, production))
        wizard.picking_type_id = warehouse.out_type_id
        wizard.line_ids.write({'quantity': 1, 'product_id': finished.id})
        picking = self.env['stock.picking'].browse(wizard.action_create_delivery_draft()['res_id'])
        self.assertEqual(picking.sab_dispatch_order_id, order)
        picking.action_sab_reserve_cabinets()
        self.assertEqual(picking.state, 'assigned')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            picking.action_sab_invoice_delivered_order()
        picking.action_sab_book_cabinets()
        self.assertEqual((picking.state, quant.quantity), ('done', 0))
        self.assertFalse(order.invoice_ids or review.invoice_ids)
        self.assertTrue(picking.sab_ntg_can_invoice)
        self.assertFalse(picking.sab_ntg_delivery_notice)
        action = picking.action_sab_invoice_delivered_order()
        self.assertEqual(action['res_model'], 'account.move')
        final = self.env['account.move'].browse(action['res_id'])
        self.assertEqual((final.sab_purchase_ntg_final_origin_id, final.state), (order, 'draft'))
        self.assertEqual(final.invoice_line_ids.sale_line_ids, contract | supplement)
        self.assertAlmostEqual(final.amount_untaxed, order.amount_untaxed + review.sab_purchase_ntg_approved_net, places=2)
        self.assertEqual(picking.action_sab_invoice_delivered_order()['res_id'], final.id)
        self.assertEqual((order | review).invoice_ids, final)
        self.assertEqual(self.env['sale.order'].search([('sab_project_id', '=', self.project.id)]), order | review)
        self.assertFalse(review.sab_bom_ids)
        # A return after preparation invalidates the previously checked delivery.
        returned = self.env['stock.picking'].browse(picking.action_sab_prepare_cabinet_return()['res_id'])
        self.assertEqual(returned.return_id, picking)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            final.action_sab_book_ntg_final()
        self.assertEqual(final.state, 'draft')

    def test_native_purchase_ntg_correct_offer_text_without_repricing(self):
        from ..models import sab_purchase_ntg_correction as correction

        order = self.order(names=('SYN UV',), sab_additional_order_factor=1.2)
        cabinet = self.cabinets(order)
        package = self.package(order, cabinet)
        package.action_release_for_purchase()
        article = self.supplier_product(self.replacement)
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinet.id,
                     'article_id': article.id, 'quantity': 2, 'price_unit': 19,
                     'reason': 'SYN Angebotstext prüfen'})
        extra.action_add()
        source = extra.result_requirement_id.bom_line_id
        review = order.sab_purchase_ntg_open_review_id
        manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
        previous = 'SYN alter Text'
        manual.write({'description': previous, 'work_minutes': 0, 'confirm_time': True})
        manual.action_apply()
        line = source.sab_purchase_ntg_selected_line_id
        native = review.order_line.filtered(lambda row: row.sab_calculation_source_line_id == line).ensure_one()

        def editor():
            action = source.action_sab_correct_ntg_time()
            return self.env[action['res_model']].browse(action['res_id'])

        def protected_values():
            return (
                (order | review).read(['state', 'amount_untaxed', 'amount_total']),
                (order | review).order_line.read(['product_id', 'product_uom_qty', 'price_unit', 'price_subtotal']),
                ((order | review).order_line - native).read(['name']),
                line.read(['lv_position', 'quantity', 'calculation_item_id', 'unit_material_purchase',
                           'unit_total_minutes', 'unit_mechanical_minutes', 'unit_wiring_minutes',
                           'unit_testing_minutes', 'unit_recommended_net_price', 'recommended_net_price',
                           *sorted(correction.BINDING_FIELDS)]),
                line.component_snapshot_ids.read(['quantity_per_unit', 'unit_purchase_price']),
                line.calculation_item_id.read(['name', 'quotation_text', 'additional_time_minutes']),
                (source | source.source_cabinet_line_id).read(
                    ['odoo_product_id', 'supplier_product_id', 'quantity', 'unit_purchase_price']),
            )

        reference = 'SYN Nachweis vor Änderung'
        review.sab_purchase_ntg_approval_reference = reference
        self.assertTrue(review.sab_purchase_ntg_approval_proposal)
        original = protected_values()
        fingerprint = review._sab_ntg_offer_fingerprint()
        wizard, outdated = editor(), editor()
        self.assertEqual((wizard.description, wizard.old_description), (previous, previous))
        self.assertEqual(wizard.technical_product_id, source.odoo_product_id or source.product_id.odoo_product_id)
        self.assertFalse(wizard.preview_ready or wizard.confirm_time)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            wizard.write({'old_description': 'SYN manipuliert'})
        wizard.description = '  '
        self.assertFalse(wizard.preview_ready)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_apply()
        corrected = 'SYN neuer Kundentext\ninklusive Zubehör'
        outdated.description = 'SYN anderer Stand'
        with patch.object(correction, '_price_for_time', side_effect=AssertionError('unexpected repricing')):
            wizard.description = corrected
            self.assertTrue(wizard.preview_ready)
            self.assertEqual((wizard.preview_unit_vk, wizard.preview_total_vk),
                             (wizard.old_unit_vk, wizard.old_total_vk))
            self.assertEqual(wizard.action_apply()['res_id'], review.id)
        self.assertEqual((line.description, native.name), (corrected, corrected))
        self.assertEqual(protected_values(), original)
        self.assertNotEqual(review._sab_ntg_offer_fingerprint(), fingerprint)
        self.assertEqual(review.sab_purchase_ntg_approval_reference, reference)
        self.assertFalse(review.sab_purchase_ntg_approval_proposal)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            outdated.action_apply()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_purchase_ntg_approve_customer()
        # Even going back to identical wording cannot revive the old evidence.
        revert = editor()
        revert.description = previous
        revert.action_apply()
        self.assertEqual(protected_values(), original)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_purchase_ntg_approve_customer()

        position = line.lv_position
        combined = editor()
        combined.write({'description': corrected, 'work_minutes': 15})
        combined.action_apply()
        self.assertNotEqual(line.lv_position, position)
        self.assertEqual((line.description, native.name, line.unit_total_minutes), (corrected, corrected, 15))
        self.assertAlmostEqual(native.price_unit, line.unit_recommended_net_price)
        pending = editor()
        pending.description = 'SYN verspätete Änderung'
        review.sab_purchase_ntg_approval_reference = 'SYN erneuter Nachweis'
        review.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(review.sab_purchase_ntg_approved_snapshot['lines'][0]['description'], corrected)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            pending.action_apply()
        self.assertEqual((line.description, native.name), (corrected, corrected))
        self.assertFalse(order.invoice_ids or review.invoice_ids or package.purchase_requirement_ids.odoo_purchase_line_id)
        self.assertFalse(self.env['mail.mail'].sudo().search_count([('sab_ntg_offer_id', '=', review.id)]))

    def test_native_purchase_ntg_correct_manual_time_before_customer_approval(self):
        order = self.order(names=('UV1',), sab_additional_order_factor=1.2)
        cabinet = self.cabinets(order)
        package = self.package(order, cabinet)
        package.action_release_for_purchase()
        article = self.supplier_product(self.replacement)
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinet.id,
                     'article_id': article.id, 'quantity': 2, 'price_unit': 19,
                     'reason': 'SYN Arbeitszeit im offenen Nachtrag korrigieren'})
        extra.action_add()
        source = extra.result_requirement_id.bom_line_id
        review = order.sab_purchase_ntg_open_review_id
        manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN Nachtrag UV1', 'work_minutes': 18.5})
        manual.action_apply()
        line = source.sab_purchase_ntg_selected_line_id
        item = line.calculation_item_id
        components = line.component_snapshot_ids
        original_prices = order.order_line.read(['product_uom_qty', 'price_unit'])
        original_calc = order.sab_calculation_line_ids.read(['quantity', 'unit_total_minutes', 'recommended_net_price'])
        before = line.unit_recommended_net_price

        def correction():
            action = source.action_sab_correct_ntg_time()
            self.assertEqual(action['res_model'], 'sab.purchase.ntg.time.correction')
            self.assertEqual(action['target'], 'new')
            return self.env[action['res_model']].browse(action['res_id'])

        wizard, outdated = correction(), correction()
        self.assertEqual(wizard.work_minutes, 18.5)
        outdated.work_minutes = 26
        wizard.work_minutes = 0
        self.assertFalse(wizard.preview_ready)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_apply()
        wizard.confirm_time = True
        self.assertTrue(wizard.preview_ready)
        wizard.write({'work_minutes': 35, 'confirm_time': False})
        self.assertTrue(wizard.preview_ready)
        preview = wizard.preview_unit_vk, wizard.preview_total_vk
        self.assertEqual((line.unit_total_minutes, line.unit_recommended_net_price), (18.5, before))
        self.assertEqual(wizard.action_apply()['res_id'], review.id)
        self.assertEqual(source.sab_purchase_ntg_calculation_ids, line)
        self.assertEqual((line.parent_cabinet_id.sab_purchase_ntg_origin_line_id, line.quantity),
                         (cabinet.cabinet_line_id, 2))
        self.assertEqual((line.unit_total_minutes, line.total_time_minutes), (35, 70))
        self.assertGreater(line.unit_recommended_net_price, before)
        currency = review.currency_id
        self.assertEqual(preview, tuple('%.*f %s' % (currency.decimal_places, currency.round(value), currency.name)
                                        for value in (line.unit_recommended_net_price, line.recommended_net_price)))
        self.assertEqual(line.calculation_item_id, item)
        self.assertEqual((item.additional_time_minutes, item.total_time_minutes), (18.5, 18.5))
        self.assertEqual(line.component_snapshot_ids, components)
        self.assertEqual((components.unit_purchase_price, source.unit_purchase_price, line.unit_material_purchase),
                         (19, 19, 19))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            outdated.action_apply()
        self.assertEqual(line.unit_total_minutes, 35)

        pending = correction()
        pending.work_minutes = 40
        review.write({'sab_purchase_ntg_approval_reference': 'SYN Freigabe mit korrigierter Zeit'})
        review.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(review.sab_purchase_ntg_approved_snapshot['lines'][0]['minutes_per_unit'], 35)
        self.assertEqual(review.sab_purchase_ntg_approved_net, line.recommended_net_price)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            pending.action_apply()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            source.action_sab_correct_ntg_time()
        self.assertEqual(line.unit_total_minutes, 35)
        self.assertEqual(order.order_line.read(['product_uom_qty', 'price_unit']), original_prices)
        self.assertEqual(order.sab_calculation_line_ids.read(['quantity', 'unit_total_minutes', 'recommended_net_price']),
                         original_calc)
        self.assertFalse(package.purchase_requirement_ids.odoo_purchase_line_id or order.invoice_ids or review.invoice_ids)

    @patch.dict('os.environ', {'ODOO_STAGE': 'development'})
    def test_native_purchase_ntg_mail_offer_without_billing(self):
        from base64 import b64decode
        from lxml import html

        recipient = 'syn-offer-test@example.invalid'
        self.env['ir.config_parameter'].sudo().set_param('sab_project.development_order_recipient', recipient)
        sender = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SYN Vertrieb NTG', 'login': 'syn-sales-ntg-mail', 'email': 'syn-sales@example.invalid',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sales_team.group_sale_manager').id,
                                       self.env.ref('project.group_project_manager').id])]})
        self.partner.email = 'syn-customer@example.invalid'
        order = self.order(names=('UV1',), sab_additional_order_factor=1.2)
        cabinet = self.cabinets(order)
        package = self.package(order, cabinet)
        package.action_release_for_purchase()
        article = self.supplier_product(self.replacement)
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinet.id,
                     'article_id': article.id, 'quantity': 2, 'price_unit': 19,
                     'reason': 'SYN zusätzliches Material für UV1'})
        extra.action_add()
        source = extra.result_requirement_id.bom_line_id
        review = order.sab_purchase_ntg_open_review_id
        def existing_material():
            boms = self.env['sab.project.bom'].with_context(active_test=False).search(
                [('order_id', 'in', (order | review).ids)], order='id')
            return (boms.ids, boms.line_ids.sorted('id').read(['bom_id', 'quantity', 'unit_purchase_price']),
                    boms.purchase_requirement_ids.sorted('id').ids,
                    self.env['sale.order'].search([('sab_project_id', '=', self.project.id)], order='id').ids)

        baseline = existing_material()
        self.assertIn(cabinet.id, baseline[0])
        self.assertIn(package.id, baseline[0])
        self.assertEqual(review.action_sab_open_updated_offer()['res_id'], review.id)
        self.assertEqual(review.with_user(sender).action_sab_ntg_commercial()['views'][0][0],
                         self.env.ref('sab_project.view_sab_ntg_commercial_form').id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.action_sab_send_ntg_offer()
        manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN Nachtrag UV1', 'work_minutes': 18.5})
        manual.action_apply()
        line = source.sab_purchase_ntg_selected_line_id
        form = review.get_view(view_id=self.env.ref('sale.view_order_form').id, view_type='form')
        buttons = etree.fromstring(form['arch'].encode()).xpath("//header/button[@name='action_confirm']")
        self.assertEqual(len(buttons), 2)
        for button in buttons:
            self.assertIn('sab_purchase_ntg_review', button.get('invisible', ''))

        # Render the actual customer-facing table, independent of the fake PDF converter.
        template = self.env['sab.offer.print.template'].effective_template(review.company_id)
        report = template._ensure_runtime_report_action()
        reports = self.env['ir.actions.report'].with_context(sab_offer_print_template_id=template.id)
        content, kind = reports._render_qweb_html(report.id, review.ids)
        self.assertEqual(kind, 'html')
        table, = html.fromstring(content).xpath("//table[@class='sab-offer-items']")
        original = order.sab_calculation_line_ids.filtered(lambda row: row.line_type == 'item').ensure_one()
        self.assertTrue(original.description)
        self.assertEqual(line._sab_ntg_multiplier(), 1.2)
        self.assertIn(original.description, table.text_content())
        ntg_row, = table.xpath(".//tr[@class='sab-new-ntg']")
        self.assertIn(line.lv_position, ntg_row.text_content())
        self.assertIn('SYN Nachtrag UV1', ntg_row.text_content())
        cells = ntg_row.xpath('./td')
        self.assertEqual(len(cells), 7)
        self.assertFalse(cells[0].text_content().strip())
        self.assertEqual(cells[3].text_content().strip(), line.lv_position)
        self.assertIn('SYN Nachtrag UV1', cells[4].text_content())
        self.assertEqual(table.xpath('ancestor::div[@class="article"]/@data-oe-id'), [str(review.id)])

        lines = (order | review).order_line.read(['order_id', 'product_uom_qty', 'price_unit'])
        token = review.access_token
        Mail = self.env['mail.mail'].sudo()
        domain = [('email_to', 'in', [recipient, self.partner.email])]
        before = Mail.search(domain)
        pdf = b'%PDF-1.4 SYN'
        with patch.object(type(reports), '_render_qweb_pdf', return_value=(pdf, 'pdf')):
            action = review.with_user(sender).action_sab_send_ntg_offer()
            self.assertEqual(action['res_model'], 'sab.purchase.ntg.offer.mail')
            wizard = self.env[action['res_model']].with_user(sender).browse(action['res_id'])
            self.assertEqual((wizard.review_id, wizard.recipient), (review, recipient))
            self.assertTrue(wizard.subject and wizard.body)
            self.assertEqual(b64decode(wizard.pdf_file), pdf)
            self.assertEqual(wizard.ntg_net, line.recommended_net_price)
            self.assertEqual(wizard.offer_net, review.sab_offer_net_total)
            self.assertGreater(wizard.offer_net, wizard.ntg_net)
            self.assertFalse(wizard.queued_mail_id or Mail.search(domain) - before)
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                wizard.write({'recipient': self.partner.email})
            wizard.action_send()
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                wizard.action_send()

        mail = (Mail.search(domain) - before).ensure_one()
        self.assertEqual(wizard.queued_mail_id, mail)
        self.assertEqual(mail.sab_ntg_author_id, sender)
        self.assertEqual(review.sab_ntg_offer_mail_status, 'outgoing')
        self.assertTrue(review.sab_ntg_offer_test)
        self.assertEqual(review.with_user(sender).action_sab_ntg_commercial()['res_id'], review.id)
        self.assertEqual(review.with_user(sender).action_sab_ntg_refresh()['tag'], 'soft_reload')
        self.assertEqual(source.sab_ntg_customer_text, line.description)
        for action in ('action_sab_send_ntg_offer', 'action_sab_ntg_external'):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                getattr(review.with_user(sender), action)()
        # Simulate the outgoing queue, never call a transport.
        mail.state = 'sent'
        self.assertEqual(review.sab_ntg_offer_mail_status, 'sent')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.with_user(sender).action_sab_send_ntg_offer()
        mail.state = 'outgoing'
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env['ir.config_parameter'].sudo().set_param('sab_project.development_order_recipient', 'syn-new@example.invalid')
            mail._prepare_outgoing_list()
        self.assertEqual((mail.state, mail.email_to), ('outgoing', recipient))
        self.assertFalse(mail.email_cc or mail.recipient_ids)
        self.assertEqual((mail.attachment_ids.mimetype, mail.attachment_ids.raw), ('application/pdf', pdf))
        self.assertEqual(self.partner.email, 'syn-customer@example.invalid')
        self.assertEqual(review.access_token, token)
        self.assertEqual(existing_material(), baseline)
        self.assertFalse(review.sab_bom_ids)
        self.assertEqual(len(mail.attachment_ids), 1)
        self.assertEqual((order.state, review.state, review.sab_offer_release_state), ('sale', 'draft', 'draft'))
        self.assertEqual((order | review).order_line.read(['order_id', 'product_uom_qty', 'price_unit']), lines)
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        self.assertFalse(review.sab_purchase_ntg_approved_at or review.sab_purchase_ntg_no_bill_at)
        self.assertFalse(order.invoice_ids or review.invoice_ids or package.purchase_requirement_ids.odoo_purchase_line_id)

        # Savepoint rollback restores the database. Odoo 19 keeps ir.config_parameter
        # in the separate stable cache, including the deliberately wrong test address.
        self.env.registry.clear_cache('stable')
        self.assertEqual(self.env['ir.config_parameter'].sudo().get_param(
            'sab_project.development_order_recipient'), recipient)
        # A development message is not customer evidence. Only a documented
        # approval enables the explicit, confirmed repeat of this very PDF.
        mail.state = 'sent'
        self.assertEqual(review.sab_overview_dispatch, 'test')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.with_user(sender).action_sab_resend_ntg_offer()
        review.write({'sab_purchase_ntg_approval_reference': 'SYN Kundenbestellung UV1'})
        review.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(review.sab_overview_role, 'approved')
        self.assertEqual(order.sab_overview_role, 'main')
        self.assertEqual(review.sab_overview_origin, order.sab_offer_reference or order.name)
        self.assertEqual(review.sab_overview_cabinets, 'UV1')
        self.assertFalse(order.sab_overview_current)
        self.assertTrue(review.sab_overview_current)
        self.assertAlmostEqual(review.sab_overview_amount, order.amount_untaxed + review.sab_purchase_ntg_approved_net, places=2)
        self.assertEqual(order.sab_project_id.sab_order_net_summary,
                         order.currency_id.format(review.sab_overview_amount))
        approval = ['sab_purchase_ntg_approved_at', 'sab_purchase_ntg_approved_by_id',
                    'sab_purchase_ntg_approved_snapshot', 'sab_purchase_ntg_approved_net']
        approved = review.read(approval)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            review.with_user(sender).action_sab_send_ntg_offer()

        def reopen():
            action = review.with_user(sender).action_sab_resend_ntg_offer()
            return self.env[action['res_model']].with_user(sender).browse(action['res_id'])

        repeat, stale = reopen(), reopen()
        self.assertEqual(b64decode(repeat.pdf_file), pdf)
        self.assertEqual(repeat.recipient, recipient)
        self.assertFalse(repeat.confirm_resend)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            repeat.write({'previous_dispatch': False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            repeat.action_send()
        self.assertEqual(Mail.search(domain) - before, mail)
        repeat.confirm_resend = True
        repeat.action_send()
        queued = (Mail.search(domain) - before - mail).ensure_one()
        self.assertEqual((queued.state, queued.email_to, queued.attachment_ids.raw), ('outgoing', recipient, pdf))
        self.assertTrue(queued.sab_ntg_test and queued.sab_ntg_previous_dispatch)
        self.assertEqual(queued.sab_ntg_scope, mail.sab_ntg_scope)
        self.assertEqual(mail.state, 'sent')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            reopen()
        queued.state = 'sent'
        stale.confirm_resend = True
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale.action_send()
        self.assertEqual(review.sab_overview_dispatch, 'test')
        self.assertEqual(review.read(approval), approved)
        self.assertTrue(mail.sab_ntg_scope.startswith('v2:'))
        review.partner_id.write({'customer_rank': review.partner_id.customer_rank + 1})
        self.env.invalidate_all()
        self.assertEqual(review.sab_overview_dispatch, 'test')
        self.assertEqual(existing_material(), baseline)
        self.assertEqual((order.state, review.state, review.sab_offer_release_state), ('sale', 'draft', 'draft'))
        self.assertFalse(order.invoice_ids or review.invoice_ids)

    def test_native_purchase_ntg_multiple_same_material_components(self):
        order = self.order(names=('UV1',), sab_additional_order_factor=1.2)
        cabinets = self.cabinets(order)
        article = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': article.id, 'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        baseline = (package.sab_material_calculated_ek, package.sab_material_technical_ek)
        original_order_lines = [(row.id, row.product_uom_qty, row.price_unit) for row in order.order_line]
        original.action_create_standard_purchase_orders()
        purchase = original.odoo_purchase_order_id
        wizard = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        wizard.write({'usage': 'project_ntg', 'package_id': package.id, 'cabinet_id': cabinets.id,
                      'article_id': article.id, 'quantity': 6, 'price_unit': 13,
                      'reason': 'SYN repeated same article'})
        wizard.action_add()
        revision = order.sab_purchase_ntg_open_review_id
        source = revision.sab_purchase_ntg_source_ids.ensure_one()
        item = self.env['sab.calculation.item'].create({
            'name': 'SYN NTG same component twice', 'quotation_text': 'SYN repeated article',
            'product_line_ids': [
                Command.create({'product_id': self.product.id, 'quantity': 1, 'unit': 'pcs'}),
                Command.create({'product_id': self.product.id, 'quantity': 2, 'unit': 'pcs'})]})
        candidates = item.product_line_ids.sorted('id')
        self.assertEqual(candidates.mapped('sab_purchase_ntg_candidate_material_quantity'), [3, 3])
        self.assertEqual(candidates.mapped('sab_purchase_ntg_candidate_direct'), [True, True])
        before_purchase_ids = purchase.order_line.ids
        before_requirement_ids = package.purchase_requirement_ids.ids
        before_calc_ids = revision.sab_calculation_line_ids.ids
        before_revision_sale_ids = revision.order_line.ids
        preview_candidates = candidates.with_context(sab_ntg_source_id=source.id)
        currency = revision.currency_id
        def money(amount):
            return '%.*f %s' % (currency.decimal_places, currency.round(amount), currency.name)
        self.assertEqual(preview_candidates.mapped('sab_purchase_ntg_preview_ek'), [money(39), money(39)])
        self.assertEqual(preview_candidates.mapped('sab_purchase_ntg_preview_quantity'), ['2', '2'])
        preview_unit = preview_candidates[0].sab_purchase_ntg_preview_unit_vk
        preview_total = preview_candidates[0].sab_purchase_ntg_preview_total_vk
        self.assertTrue(preview_unit and preview_total)
        self.assertEqual(preview_candidates[1].sab_purchase_ntg_preview_total_vk, preview_total)
        self.assertEqual(revision.sab_calculation_line_ids.ids, before_calc_ids)
        self.assertEqual(revision.order_line.ids, before_revision_sale_ids)
        self.assertFalse(candidates.with_context(sab_ntg_source_id=-1).mapped('sab_purchase_ntg_preview_total_vk')[0])
        # A divergent preview must not leave a partially created offer line.
        from ..models import sab_purchase_ntg_calculation as ntg_calculation
        with patch.object(ntg_calculation, '_ntg_preview_values', return_value=(39, 2, 99999, 199998)):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                candidates[0].with_context(sab_ntg_source_id=source.id).action_sab_select_purchase_ntg_candidate()
        self.assertFalse(source.sab_purchase_ntg_calculation_ids)
        self.assertEqual(revision.sab_calculation_line_ids.ids, before_calc_ids)
        self.assertEqual(revision.order_line.ids, before_revision_sale_ids)
        self.assertEqual(purchase.order_line.ids, before_purchase_ids)
        self.assertEqual(package.purchase_requirement_ids.ids, before_requirement_ids)
        candidates[0].with_context(sab_ntg_source_id=source.id).action_sab_select_purchase_ntg_candidate()
        line = source.sab_purchase_ntg_selected_line_id
        self.assertEqual(preview_unit, money(line.unit_recommended_net_price))
        self.assertEqual(preview_total, money(line.recommended_net_price))
        self.assertEqual(line.quantity, 2)
        self.assertEqual(line.unit_material_purchase, 39)
        self.assertEqual(line.material_purchase_total, 78)
        self.assertEqual(len(line.component_snapshot_ids), 2)
        self.assertEqual(sum(line.component_snapshot_ids.mapped('quantity_per_unit')), 3)
        self.assertEqual(set(line.component_snapshot_ids.mapped('unit_purchase_price')), {13})
        self.assertEqual(line.component_snapshot_ids.source_calculation_line_id, item.product_line_ids)
        self.assertEqual(line.parent_cabinet_id.sab_purchase_ntg_origin_line_id, cabinets.cabinet_line_id)
        self.assertTrue(line.is_ntg and line.sab_ntg_factor_v1)
        candidates[1].with_context(sab_ntg_source_id=source.id).action_sab_select_purchase_ntg_candidate()
        self.assertEqual(source.sab_purchase_ntg_calculation_ids, line)
        controlling = self.env['sab.project.controlling'].sudo().create({'project_id': order.sab_project_id.id})
        contractual_base = sum(row.price_subtotal for row in order.order_line
                               if not row.display_type and not row.is_downpayment)
        self.assertEqual(controlling.contract_basis_status, 'open')
        self.assertAlmostEqual(controlling.offer_amount, contractual_base, places=2)
        open_evaluation = order.sudo()._sab_cabinet_evaluation_rows(order.sudo())
        self.assertEqual(open_evaluation[0]['ntg_planned'], 0.0)
        self.assertIn('offene Nachträge', open_evaluation[0]['ntg_status'])
        revision.write({'sab_purchase_ntg_approval_reference': 'SYN documented customer order'})
        revision.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        self.assertEqual(controlling.contract_basis_status, 'confirmed')
        self.assertAlmostEqual(controlling.offer_amount, contractual_base + line.recommended_net_price, places=2)
        self.assertAlmostEqual(controlling.contribution_margin,
                               controlling.offer_amount - controlling.actual_direct_cost, places=2)
        entry = revision.sab_purchase_ntg_approved_snapshot['lines'][0]
        self.assertEqual(entry['material_quantity'], 6)
        self.assertEqual(entry['component_quantities'], [[c.id, c.quantity_per_unit]
                         for c in line.component_snapshot_ids.sorted('id')])
        self.assertEqual(entry['net'], line.recommended_net_price)
        evaluation = order.sudo()._sab_cabinet_evaluation_rows(order.sudo())
        self.assertEqual(len(evaluation), 1)
        self.assertAlmostEqual(evaluation[0]['ntg_planned'], entry['quantity'] * entry['minutes_per_unit'] / 60.0)
        self.assertAlmostEqual(evaluation[0]['planned_with_ntg'],
                               evaluation[0]['planned'] + evaluation[0]['ntg_planned'])
        self.assertIn(entry['lv_position'], evaluation[0]['ntg_reference'])
        revision.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(purchase.order_line.ids, before_purchase_ids)
        self.assertEqual(package.purchase_requirement_ids.ids, before_requirement_ids)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or revision.sab_bom_ids or revision.invoice_ids)
        self.assertTrue(order.sab_purchase_ntg_pending_billing)

        # Explicit native invoice review: the original sale lines and purchase
        # records must remain unchanged, and the draft is not yet postable.
        company = self.env.company
        income = self._ntg_invoice_accounts(order)
        sale_row = revision.order_line.filtered(lambda row: row.sab_calculation_source_line_id == line)
        sale_row.product_id.product_tmpl_id.sudo().with_company(company).property_account_income_id = income
        action = revision.sudo().action_sab_prepare_ntg_invoice_draft()
        move = self.env['account.move'].sudo().browse(action['res_id'])
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.sab_purchase_ntg_draft_review_id, revision)
        self.assertEqual(move.invoice_line_ids.sale_line_ids, sale_row)
        self.assertEqual(len(move.invoice_line_ids), 1)
        self.assertEqual(move.amount_untaxed, entry['net'])
        self.assertEqual(controlling.billing_history_status, 'available')
        self.assertEqual(controlling.billed_net, 0)  # a draft is not booked revenue
        self.assertEqual(revision.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'], move.id)
        self.assertEqual(order.sudo().action_sab_open_ntg_invoice_drafts()['domain'],
                         [('sab_purchase_ntg_draft_review_id', 'in', revision.ids)])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            move._post(soft=False)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            move.write({'sab_purchase_ntg_draft_review_id': False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            move.copy()
        self.assertEqual(move.state, 'draft')
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertFalse(order.invoice_ids or purchase.picking_ids or purchase.invoice_ids or revision.sab_bom_ids)

        # Do not silently duplicate a separate NTG review invoice.
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.sudo().action_sab_prepare_ntg_final_draft()
        move.unlink()  # only this synthetic, never-posted test draft
        contract = order.order_line.filtered(lambda row: not row.display_type and not row.is_downpayment)
        contract.product_id.product_tmpl_id.sudo().with_company(company).property_account_income_id = income
        contract.product_id.product_tmpl_id.sudo().write({'invoice_policy': 'order'})
        base_net = sum(contract.mapped('price_subtotal'))
        partial_line = contract.filtered(lambda row: row.product_uom_qty >= 2 and row.price_subtotal > 0)[:1]
        self.assertTrue(partial_line)
        partial_vals = order._prepare_invoice()
        partial_vals['invoice_line_ids'] = [Command.create(partial_line._prepare_invoice_line(quantity=1))]
        partial = self.env['account.move'].sudo().create(partial_vals)
        partial._post(soft=False)
        self.assertEqual(partial.state, 'posted')
        advance_wizard = self.env['sale.advance.payment.inv'].sudo().create({
            'sale_order_ids': [Command.set(order.ids)], 'advance_payment_method': 'percentage', 'amount': 10})
        advance = advance_wizard._create_invoices(order)
        advance._post(soft=False)
        self.assertEqual(advance.state, 'posted')
        self.assertGreater(advance.amount_untaxed, 0)
        self.assertAlmostEqual(controlling.offer_amount, base_net + entry['net'], places=2)
        history_order = order.sudo()
        history_project = order.sab_project_id.sudo()
        project_orders = history_project.action_sab_open_project_ntg_billing()
        self.assertEqual(project_orders['domain'], [('id', 'in', order.ids)])
        self.assertEqual(project_orders['views'][0][0],
                         self.env.ref('sab_project.view_sale_order_sab_project_ntg_billing_list').id)
        self.assertFalse(project_orders['context']['create'])
        self.assertEqual(set(history_project.action_sab_open_project_ntg_billing_history()['domain'][0][2]),
                         {partial.id, advance.id})
        with self.assertRaises(AccessError):
            history_project.with_user(self.env.ref('base.public_user')).action_sab_open_project_ntg_billing()
        with self.assertRaises(AccessError):
            history_project.with_user(self.env.ref('base.public_user')).action_sab_open_project_ntg_billing_history()
        self.assertEqual(set(history_order.action_sab_open_ntg_billing_history()['domain'][0][2]),
                         {partial.id, advance.id})
        self.assertTrue(history_order.sab_purchase_ntg_history_net_available)
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_posted_net,
                               partial.amount_untaxed + advance.amount_untaxed, places=2)
        self.assertTrue(history_order.sab_purchase_ntg_history_delta_available)
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_basis, base_net + entry['net'], places=2)
        self.assertEqual(controlling.billing_history_status, 'available')
        self.assertAlmostEqual(controlling.billed_net, partial.amount_untaxed + advance.amount_untaxed, places=2)
        self.assertAlmostEqual(controlling.billing_delta, base_net + entry['net'] - controlling.billed_net, places=2)
        self.assertEqual(set(controlling.action_open_billing_history()['domain'][0][2]), {partial.id, advance.id})
        def correct_separate(source, review):
            original_net = source.amount_untaxed
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                source.copy({'move_type': 'out_refund', 'reversed_entry_id': source.id,
                             'sab_purchase_ntg_correction_of_id': source.id})
            correction_wizard = self.env['account.move.reversal'].sudo().with_context(
                active_model='account.move', active_ids=source.ids).create({
                    'move_ids': [Command.set(source.ids)], 'company_id': source.company_id.id,
                    'journal_id': source.journal_id.id, 'reason': 'SYN separate NTG berichtigen',
                    'date': source.invoice_date or source.date})
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                correction_wizard.modify_moves()
            credit = self.env['account.move'].sudo().browse(correction_wizard.refund_moves()['res_id'])
            self.assertEqual(credit.state, 'draft')
            self.assertEqual(credit.reversed_entry_id, source)
            self.assertEqual(credit.sab_purchase_ntg_correction_of_id, source)
            self.assertEqual(correction_wizard.refund_moves()['res_id'], credit.id)
            credit.button_cancel()
            self.assertEqual(credit.state, 'cancel')
            self.assertEqual(review.sudo().sab_purchase_ntg_separate_document_state, 'correction_cancelled')
            self.assertEqual(review.sudo().action_sab_open_ntg_separate_correction_document()['res_id'], credit.id)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                credit.button_draft()
            self.assertEqual(correction_wizard.refund_moves()['res_id'], credit.id)
            self.assertEqual(credit.state, 'cancel')
            self.assertEqual(credit.action_sab_resume_cancelled_ntg_correction()['res_id'], credit.id)
            self.assertEqual(credit.state, 'draft')
            self.assertEqual(review.sudo().sab_purchase_ntg_separate_document_state, 'correction_draft')
            self.assertEqual(review.sudo().action_sab_open_ntg_separate_correction_document()['res_id'], credit.id)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                review.sudo().action_sab_prepare_ntg_reissued_final()
            with self.assertRaises(AccessError):
                review.with_user(self.env.ref('base.public_user')).action_sab_open_ntg_separate_correction_document()
            row = credit.invoice_line_ids.ensure_one()
            price = row.price_unit
            row.price_unit = price + 1
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                credit.action_post()
            self.assertEqual(credit.state, 'draft')
            row.price_unit = price
            credit.action_post()
            self.assertEqual(credit.state, 'posted')
            self.assertEqual(source.state, 'posted')
            self.assertAlmostEqual(credit.amount_untaxed, original_net, places=2)
            self.assertAlmostEqual(source.amount_untaxed, original_net, places=2)
            self.assertEqual(review.sudo().sab_purchase_ntg_separate_document_state, 'corrected')
            self.assertEqual(review.sudo().sab_purchase_ntg_separate_correction_document_id, credit)
            self.assertEqual(review.sudo().action_sab_open_ntg_separate_correction_document()['res_id'], credit.id)
            self.assertEqual(review.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'], source.id)
            return credit

        # The native advance wizard intentionally adds sale-order lines before
        # this scenario. Protect the original contract AND the complete order
        # including those advance lines from any subsequent mutation.
        original_ids = {row_id for row_id, _qty, _price in original_order_lines}
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line
                          if r.id in original_ids], original_order_lines)
        order_lines_with_advance = [(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line]

        def assert_mixed_reissue(previous, previous_credit, expected_qty, unchanged):
            historical = previous | previous_credit | unchanged | partial | advance
            snapshot = [(move.id, move.state, move.invoice_line_ids.ids, move.amount_untaxed,
                         move.amount_total) for move in historical]
            replacement = self.env['account.move'].sudo().browse(
                order.sudo().action_sab_reissue_ntg_final()['res_id'])
            self.assertEqual(replacement.sab_purchase_ntg_final_generation,
                             previous.sab_purchase_ntg_final_generation + 1)
            self.assertEqual(replacement.state, 'draft')
            self.assertEqual(sum(replacement.invoice_line_ids.filtered(
                lambda row: sale_row in row.sale_line_ids).mapped('quantity')), expected_qty)
            self.assertAlmostEqual(replacement.amount_untaxed, previous.amount_untaxed, places=2)
            self.assertEqual(order.sudo().action_sab_reissue_ntg_final()['res_id'], replacement.id)
            replacement.action_sab_book_ntg_final()
            self.assertEqual(replacement.state, 'posted')
            self.assertEqual(order.sudo().action_sab_reissue_ntg_final()['res_id'], replacement.id)
            wizard = self.env['account.move.reversal'].sudo().with_context(
                active_model='account.move', active_ids=replacement.ids).create({
                    'move_ids': [Command.set(replacement.ids)], 'company_id': replacement.company_id.id,
                    'journal_id': replacement.journal_id.id, 'reason': 'SYN gemischte Schlussrechnung berichtigen',
                    'date': replacement.invoice_date or replacement.date})
            replacement_credit = self.env['account.move'].sudo().browse(wizard.refund_moves()['res_id'])
            replacement_credit.action_post()
            self.assertEqual(replacement_credit.state, 'posted')
            third = self.env['account.move'].sudo().browse(
                order.sudo().action_sab_reissue_ntg_final()['res_id'])
            self.assertEqual(third.sab_purchase_ntg_final_generation,
                             replacement.sab_purchase_ntg_final_generation + 1)
            self.assertEqual(sum(third.invoice_line_ids.filtered(
                lambda row: sale_row in row.sale_line_ids).mapped('quantity')), expected_qty)
            self.assertAlmostEqual(third.amount_untaxed, previous.amount_untaxed, places=2)
            self.assertEqual([(move.id, move.state, move.invoice_line_ids.ids, move.amount_untaxed,
                               move.amount_total) for move in historical], snapshot)
            self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], order_lines_with_advance)

        # A cancelled unposted draft never consumes approved quantity. Explicit
        # continuation preserves both cancelled records and the posted first part.
        with self.assertRaisesRegex(ValidationError, 'SYN cancelled installments rollback'), self.env.cr.savepoint():
            cancelled = self.env['account.move'].sudo().browse(
                revision.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'])
            cancelled.button_cancel()
            self.assertEqual(cancelled.state, 'cancel')
            self.assertFalse(cancelled.posted_before)
            self.env.invalidate_all()
            self.assertEqual(revision.sudo().sab_purchase_ntg_separate_document_state, 'cancel')
            self.assertIn('Rest 2', revision.sudo().sab_purchase_ntg_residual_note)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                cancelled.write({'state': 'draft'})
            with self.assertRaises(AccessError):
                revision.with_user(self.env.ref('base.public_user')).action_sab_prepare_ntg_next_invoice_draft()
            first = self.env['account.move'].sudo().browse(
                revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'])
            self.assertEqual(first.sab_purchase_ntg_installment_no, 2)
            self.assertEqual(first.invoice_line_ids.ensure_one().quantity, 2)
            self.assertEqual(revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'], first.id)
            first.invoice_line_ids.ensure_one().quantity = 1
            first.action_sab_book_ntg_partial()
            self.assertEqual(first.state, 'posted')
            abandoned = self.env['account.move'].sudo().browse(
                revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'])
            abandoned.button_cancel()
            self.env.invalidate_all()
            self.assertEqual(revision.sudo().sab_purchase_ntg_separate_document_state, 'cancel')
            self.assertIn('Rest 1', revision.sudo().sab_purchase_ntg_residual_note)
            successor = self.env['account.move'].sudo().browse(
                revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'])
            self.assertEqual(successor.sab_purchase_ntg_installment_no, 4)
            self.assertEqual(successor.invoice_line_ids.ensure_one().quantity, 1)
            self.assertEqual(revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'], successor.id)
            successor.action_sab_book_ntg_separate()
            self.assertEqual(successor.state, 'posted')
            self.assertEqual(first.state, 'posted')
            self.assertEqual(cancelled.state, 'cancel')
            self.assertEqual(abandoned.state, 'cancel')
            self.assertAlmostEqual(first.amount_untaxed + successor.amount_untaxed, entry['net'], places=2)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                revision.sudo().action_sab_prepare_ntg_next_invoice_draft()
            self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], order_lines_with_advance)
            raise ValidationError('SYN cancelled installments rollback')
        self.env.invalidate_all()

        # One explicit partial NTG before the first final invoice. The native
        # final draft must charge only the remaining approved quantity and net.
        with self.assertRaisesRegex(ValidationError, 'SYN partial NTG rollback'), self.env.cr.savepoint():
            ntg_part = self.env['account.move'].sudo().browse(
                revision.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'])
            self.assertEqual(entry['quantity'], 2)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                ntg_part.action_sab_book_ntg_partial()
            ntg_part.invoice_line_ids.ensure_one().quantity = 1
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                ntg_part.action_sab_book_ntg_separate()
            self.assertEqual(ntg_part.action_sab_book_ntg_partial()['res_id'], ntg_part.id)
            self.assertEqual(ntg_part.state, 'posted')
            self.assertEqual(ntg_part.action_sab_book_ntg_partial()['res_id'], ntg_part.id)
            self.assertEqual(revision.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'], ntg_part.id)
            self.assertAlmostEqual(ntg_part.amount_untaxed, entry['unit_vk'], places=2)
            self.assertAlmostEqual(controlling.billed_net, partial.amount_untaxed + advance.amount_untaxed + ntg_part.amount_untaxed, places=2)
            # A second native installment contains only the unbilled quantity;
            # a repeated preparation must reopen it, not create another draft.
            with self.assertRaisesRegex(ValidationError, 'SYN second installment rollback'), self.env.cr.savepoint():
                next_part = self.env['account.move'].sudo().browse(
                    revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'])
                self.assertNotEqual(next_part, ntg_part)
                self.assertEqual(next_part.sab_purchase_ntg_installment_no, 2)
                self.assertEqual(next_part.invoice_line_ids.ensure_one().quantity, 1)
                self.assertEqual(revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'], next_part.id)
                with self.assertRaises(AccessError):
                    revision.with_user(self.env.ref('base.public_user')).action_sab_prepare_ntg_next_invoice_draft()
                next_part.invoice_line_ids.ensure_one().quantity = 2
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    next_part.action_sab_book_ntg_separate()
                next_part.invoice_line_ids.ensure_one().quantity = 1
                next_part.action_sab_book_ntg_separate()
                self.assertEqual(next_part.state, 'posted')
                self.assertEqual(ntg_part.state, 'posted')
                self.assertAlmostEqual(next_part.amount_untaxed + ntg_part.amount_untaxed, entry['net'], places=2)
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    revision.sudo().action_sab_prepare_ntg_next_invoice_draft()
                all_billed = self.env['account.move'].sudo().browse(
                    order.sudo().action_sab_prepare_ntg_final_draft()['res_id'])
                self.assertFalse(all_billed.invoice_line_ids.filtered(lambda row: sale_row in row.sale_line_ids))
                self.assertAlmostEqual(all_billed.amount_untaxed,
                    base_net - partial.amount_untaxed - advance.amount_untaxed, places=2)
                all_billed.unlink()
                # Reverse only the second installment; the first remains posted
                # and the subsequent final draft consumes precisely the reopened amount.
                second_credit = correct_separate(next_part, revision)
                self.assertEqual(second_credit.state, 'posted')
                self.assertFalse(ntg_part.sab_purchase_ntg_correction_ids)
                # A corrected installment releases only its own amount. A new
                # draft may be booked against this verified historical credit.
                third_part = self.env['account.move'].sudo().browse(
                    revision.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'])
                self.assertEqual(third_part.sab_purchase_ntg_installment_no, 3)
                self.assertEqual(third_part.invoice_line_ids.ensure_one().quantity, 1)
                third_part.action_sab_book_ntg_separate()
                self.assertEqual(third_part.state, 'posted')
                third_credit = correct_separate(third_part, revision)
                self.assertEqual(third_credit.state, 'posted')
                reopened = self.env['account.move'].sudo().browse(
                    order.sudo().action_sab_prepare_ntg_final_draft()['res_id'])
                self.assertEqual(reopened.invoice_line_ids.filtered(lambda row: sale_row in row.sale_line_ids).quantity, 1)
                self.assertAlmostEqual(reopened.amount_untaxed,
                    base_net + entry['net'] - partial.amount_untaxed - advance.amount_untaxed - ntg_part.amount_untaxed, places=2)
                reopened.action_sab_book_ntg_final()
                self.assertEqual(reopened.state, 'posted')
                reversal = self.env['account.move.reversal'].sudo().with_context(
                    active_model='account.move', active_ids=reopened.ids).create({
                        'move_ids': [Command.set(reopened.ids)], 'company_id': reopened.company_id.id,
                        'journal_id': reopened.journal_id.id, 'reason': 'SYN Rest nach mehreren Teilrechnungen',
                        'date': reopened.invoice_date or reopened.date})
                final_credit = self.env['account.move'].sudo().browse(reversal.refund_moves()['res_id'])
                final_credit.action_post()
                self.assertEqual(final_credit.state, 'posted')
                self.assertEqual(ntg_part.state, 'posted')
                self.assertFalse(ntg_part.sab_purchase_ntg_correction_ids)
                assert_mixed_reissue(reopened, final_credit, 1,
                    ntg_part | next_part | second_credit | third_part | third_credit)
                self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], order_lines_with_advance)
                raise ValidationError('SYN second installment rollback')
            self.env.invalidate_all()
            with self.assertRaisesRegex(ValidationError, 'SYN partial correction rollback'), self.env.cr.savepoint():
                part_credit = correct_separate(ntg_part, revision)
                reopened = self.env['account.move'].sudo().browse(
                    order.sudo().action_sab_prepare_ntg_final_draft()['res_id'])
                self.assertEqual(reopened.invoice_line_ids.filtered(
                    lambda row: sale_row in row.sale_line_ids).quantity, 2)
                self.assertEqual(part_credit.state, 'posted')
                raise ValidationError('SYN partial correction rollback')
            self.env.invalidate_all()
            self.assertIn(entry['lv_position'], revision.sudo().sab_purchase_ntg_residual_note)
            self.assertIn('Rest 1', revision.sudo().sab_purchase_ntg_residual_note)
            with self.assertRaises(AccessError):
                revision.with_user(self.env.ref('base.public_user')).action_sab_prepare_ntg_residual_final()
            residual = self.env['account.move'].sudo().browse(
                revision.sudo().action_sab_prepare_ntg_residual_final()['res_id'])
            self.assertEqual(revision.sudo().action_sab_prepare_ntg_residual_final()['res_id'], residual.id)
            residual_row = residual.invoice_line_ids.filtered(lambda row: sale_row in row.sale_line_ids)
            self.assertEqual(residual_row.quantity, 1)
            self.assertAlmostEqual(residual_row.price_subtotal, entry['net'] - ntg_part.amount_untaxed, places=2)
            self.assertAlmostEqual(residual.amount_untaxed,
                base_net + entry['net'] - partial.amount_untaxed - advance.amount_untaxed - ntg_part.amount_untaxed, places=2)
            self.assertEqual(residual.action_sab_book_ntg_final()['res_id'], residual.id)
            self.assertEqual(residual.state, 'posted')
            self.env.invalidate_all()
            self.assertEqual(controlling.billing_history_status, 'available')
            self.assertAlmostEqual(controlling.billed_net, base_net + entry['net'], places=2)
            self.assertAlmostEqual(controlling.billing_delta, 0, places=2)
            self.assertFalse(revision.sudo().sab_purchase_ntg_residual_note)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                revision.sudo().action_sab_prepare_ntg_residual_final()
            self.assertEqual(ntg_part.state, 'posted')
            self.assertEqual(ntg_part.invoice_line_ids.quantity, 1)
            self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], order_lines_with_advance)
            residual_wizard = self.env['account.move.reversal'].sudo().with_context(
                active_model='account.move', active_ids=residual.ids).create({
                    'move_ids': [Command.set(residual.ids)], 'company_id': residual.company_id.id,
                    'journal_id': residual.journal_id.id, 'reason': 'SYN Restschlussrechnung berichtigen',
                    'date': residual.invoice_date or residual.date})
            residual_credit = self.env['account.move'].sudo().browse(residual_wizard.refund_moves()['res_id'])
            residual_credit.action_post()
            self.assertEqual(residual_credit.state, 'posted')
            self.assertAlmostEqual(residual_credit.amount_untaxed, residual.amount_untaxed, places=2)
            self.assertAlmostEqual(controlling.billed_net, base_net + entry['net'] - residual_credit.amount_untaxed, places=2)
            self.assertAlmostEqual(controlling.billing_delta, residual_credit.amount_untaxed, places=2)
            self.assertIn(residual_credit.id, controlling.action_open_billing_history()['domain'][0][2])
            self.assertEqual(ntg_part.state, 'posted')
            self.assertFalse(ntg_part.sab_purchase_ntg_correction_ids)
            self.assertEqual(partial.state, 'posted')
            self.assertEqual(advance.state, 'posted')
            assert_mixed_reissue(residual, residual_credit, 1, ntg_part)
            self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], order_lines_with_advance)
            raise ValidationError('SYN partial NTG rollback')
        self.env.invalidate_all()

        # Alternate synthetic workflow: bill a whole approved NTG separately,
        # then post only the remaining original contractual quantities.
        with self.assertRaisesRegex(ValidationError, 'SYN separate rollback'), self.env.cr.savepoint():
            separate = self.env['account.move'].sudo().browse(
                revision.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'])
            self.assertEqual(revision.sudo().sab_purchase_ntg_separate_document_state, 'draft')
            self.assertEqual(revision.sudo().sab_purchase_ntg_separate_document_id, separate)
            self.assertEqual(revision.sudo().action_sab_open_ntg_separate_document()['res_id'], separate.id)
            with self.assertRaises(AccessError):
                revision.with_user(self.env.ref('base.public_user')).action_sab_open_ntg_separate_document()
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                separate.write({'state': 'posted'})
            separate_row = separate.invoice_line_ids
            unit_price = separate_row.price_unit
            separate_row.price_unit = unit_price + 1
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                separate.action_sab_book_ntg_separate()
            separate_row.price_unit = unit_price
            self.assertEqual(separate.action_sab_book_ntg_separate()['res_id'], separate.id)
            self.assertEqual(separate.state, 'posted')
            self.assertEqual(separate.action_sab_book_ntg_separate()['res_id'], separate.id)
            # Before the first final invoice an exact posted separate credit
            # restores the approved NTG scope without changing either document.
            with self.assertRaisesRegex(ValidationError, 'SYN separate credit rollback'), self.env.cr.savepoint():
                credit = correct_separate(separate, revision)
                self.assertEqual(set(sale_row.invoice_lines.move_id.ids), {separate.id, credit.id})
                original_rows = separate.invoice_line_ids.ids
                credit_rows = credit.invoice_line_ids.ids
                replacement = self.env['account.move'].sudo().browse(
                    revision.sudo().action_sab_prepare_ntg_reissued_final()['res_id'])
                self.assertEqual(replacement.state, 'draft')
                self.assertEqual(replacement.sab_purchase_ntg_final_origin_id, order)
                self.assertEqual(replacement.invoice_line_ids.filtered(
                    lambda row: sale_row in row.sale_line_ids).sale_line_ids, sale_row)
                self.assertAlmostEqual(replacement.amount_untaxed,
                    base_net - partial.amount_untaxed - advance.amount_untaxed + separate.amount_untaxed, places=2)
                self.assertEqual(order.sudo().action_sab_prepare_ntg_final_draft()['res_id'], replacement.id)
                self.assertEqual(revision.sudo().action_sab_prepare_ntg_reissued_final()['res_id'], replacement.id)
                self.assertEqual(replacement.action_sab_book_ntg_final()['res_id'], replacement.id)
                self.assertEqual(replacement.state, 'posted')
                self.assertEqual(separate.state, 'posted')
                self.assertEqual(credit.state, 'posted')
                self.assertEqual(separate.invoice_line_ids.ids, original_rows)
                self.assertEqual(credit.invoice_line_ids.ids, credit_rows)
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    revision.sudo().action_sab_prepare_ntg_reissued_final()
                replacement_wizard = self.env['account.move.reversal'].sudo().with_context(
                    active_model='account.move', active_ids=replacement.ids).create({
                        'move_ids': [Command.set(replacement.ids)], 'company_id': replacement.company_id.id,
                        'journal_id': replacement.journal_id.id, 'reason': 'SYN neue Schlussrechnung berichtigen',
                        'date': replacement.invoice_date or replacement.date})
                replacement_credit = self.env['account.move'].sudo().browse(
                    replacement_wizard.refund_moves()['res_id'])
                replacement_credit.action_post()
                self.assertEqual(replacement_credit.state, 'posted')
                self.assertAlmostEqual(replacement_credit.amount_untaxed, replacement.amount_untaxed, places=2)
                self.assertEqual(separate.invoice_line_ids.ids, original_rows)
                self.assertEqual(credit.invoice_line_ids.ids, credit_rows)
                self.assertEqual(partial.state, 'posted')
                self.assertEqual(advance.state, 'posted')
                raise ValidationError('SYN separate credit rollback')
            self.env.invalidate_all()
            self.assertEqual(revision.sudo().sab_purchase_ntg_separate_document_state, 'posted')
            rest = self.env['account.move'].sudo().browse(
                order.sudo().action_sab_prepare_ntg_final_draft()['res_id'])
            self.assertNotIn(sale_row, rest.invoice_line_ids.sale_line_ids)
            self.assertAlmostEqual(rest.amount_untaxed,
                base_net - partial.amount_untaxed - advance.amount_untaxed, places=2)
            self.assertEqual(rest.action_sab_book_ntg_final()['res_id'], rest.id)
            self.assertEqual(rest.state, 'posted')
            self.assertEqual(separate.state, 'posted')
            self.assertEqual(revision.sudo().sab_purchase_ntg_final_document_state, 'not_included_posted')
            self.assertEqual(revision.sudo().sab_purchase_ntg_separate_document_state, 'posted')
            self.assertEqual(revision.sudo().action_sab_open_ntg_separate_document()['res_id'], separate.id)
            self.assertEqual(sale_row.invoice_lines.move_id, separate)
            rest_wizard = self.env['account.move.reversal'].sudo().with_context(
                active_model='account.move', active_ids=rest.ids).create({
                    'move_ids': [Command.set(rest.ids)], 'company_id': rest.company_id.id,
                    'journal_id': rest.journal_id.id, 'reason': 'SYN voll separat abgerechneten NTG nicht erneut fakturieren',
                    'date': rest.invoice_date or rest.date})
            rest_credit = self.env['account.move'].sudo().browse(rest_wizard.refund_moves()['res_id'])
            rest_credit.action_post()
            assert_mixed_reissue(rest, rest_credit, 0, separate)
            self.assertEqual(sale_row.invoice_lines.move_id, separate)
            raise ValidationError('SYN separate rollback')
        self.env.invalidate_all()
        self.assertEqual(revision.sudo().sab_purchase_ntg_separate_document_state, 'none')
        self.assertFalse(revision.sudo().sab_purchase_ntg_separate_document_id)
        final_action = order.sudo().action_sab_prepare_ntg_final_draft()
        final = self.env['account.move'].sudo().browse(final_action['res_id'])
        self.assertEqual(final.state, 'draft')
        self.assertEqual(final.sab_purchase_ntg_final_origin_id, order)
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_state, 'draft')
        self.assertEqual(revision.sudo().sab_purchase_ntg_final_document_state, 'draft')
        self.assertEqual(revision.sudo().sab_purchase_ntg_final_document_id, final)
        self.assertEqual(revision.sudo().action_sab_open_ntg_final_document()['res_id'], final.id)
        self.assertEqual(final.invoice_line_ids.filtered('is_downpayment').mapped('quantity'),
                         [-1.0] * len(final.invoice_line_ids.filtered('is_downpayment')))
        self.assertAlmostEqual(sum(final.invoice_line_ids.filtered('is_downpayment').mapped('price_subtotal')),
                               -advance.amount_untaxed, places=2)
        self.assertAlmostEqual(final.amount_untaxed, base_net + entry['net'] - partial.amount_untaxed - advance.amount_untaxed, places=2)
        self.assertEqual(final.invoice_line_ids.filtered(lambda row: sale_row in row.sale_line_ids).sale_line_ids, sale_row)
        self.assertEqual(order.sudo().action_sab_prepare_ntg_final_draft()['res_id'], final.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            final._post(soft=False)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            final.write({'state': 'posted'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            final.write({'auto_post': 'at_date'})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            final.write({'sab_purchase_ntg_final_origin_id': False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            final.copy()
        self.assertEqual(partial.state, 'posted')
        self.assertEqual(advance.state, 'posted')
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line
                          if r.id in {entry[0] for entry in original_order_lines}], original_order_lines)
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or revision.sab_bom_ids)

        # An abandoned final draft can be reopened only after revalidating its
        # current exact contractual scope. A stale draft stays cancelled.
        with self.assertRaisesRegex(ValidationError, 'SYN cancelled final rollback'), self.env.cr.savepoint():
            final.button_cancel()
            self.assertEqual(final.state, 'cancel')
            self.assertFalse(final.posted_before)
            self.env.invalidate_all()
            self.assertEqual(order.sudo().sab_purchase_ntg_final_document_state, 'cancel')
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                final.button_draft()
            with self.assertRaises(AccessError):
                order.with_user(self.env.ref('base.public_user')).action_sab_resume_cancelled_ntg_final()
            self.assertEqual(order.sudo().action_sab_resume_cancelled_ntg_final()['res_id'], final.id)
            self.assertEqual(final.state, 'draft')
            self.assertEqual(order.sudo().action_sab_resume_cancelled_ntg_final()['res_id'], final.id)
            final.invoice_line_ids.filtered(lambda row: sale_row in row.sale_line_ids).price_unit += 1
            final.button_cancel()
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                order.sudo().action_sab_resume_cancelled_ntg_final()
            self.env.invalidate_all()
            self.assertEqual(final.state, 'cancel')
            self.assertEqual(partial.state, 'posted')
            self.assertEqual(advance.state, 'posted')
            self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], order_lines_with_advance)
            raise ValidationError('SYN cancelled final rollback')
        self.env.invalidate_all()

        # The dedicated action is the only permitted posting path. An edited
        # amount must fail before booking or altering the original history.
        ntg_invoice_line = final.invoice_line_ids.filtered(lambda row: sale_row in row.sale_line_ids)
        approved_price = ntg_invoice_line.price_unit
        ntg_invoice_line.price_unit = approved_price + 1
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            final.action_sab_book_ntg_final()
        self.assertEqual(final.state, 'draft')
        ntg_invoice_line.price_unit = approved_price
        expected_net = final.amount_untaxed
        self.assertEqual(final.action_sab_book_ntg_final()['res_id'], final.id)
        self.assertEqual(final.state, 'posted')
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_state, 'posted')
        self.assertEqual(revision.sudo().sab_purchase_ntg_final_document_state, 'posted')
        self.assertEqual(order.sudo().action_sab_open_ntg_final_document()['res_id'], final.id)
        self.assertEqual(revision.sudo().action_sab_open_ntg_final_document()['res_id'], final.id)
        self.assertAlmostEqual(final.amount_untaxed, expected_net, places=2)
        self.assertEqual(final.action_sab_book_ntg_final()['res_id'], final.id)
        self.assertEqual(order.sudo().action_sab_prepare_ntg_final_draft()['res_id'], final.id)
        self.assertEqual(set(revision.sudo().action_sab_open_ntg_billing_history()['domain'][0][2]),
                         {partial.id, advance.id, final.id})
        self.assertTrue(history_order.sab_purchase_ntg_history_net_available)
        self.assertTrue(history_order.sab_purchase_ntg_history_delta_available)
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_posted_net, base_net + entry['net'], places=2)
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_delta, 0, places=2)
        with self.assertRaises(AccessError):
            order.with_user(self.env.ref('base.public_user')).action_sab_open_ntg_billing_history()
        self.assertEqual(partial.state, 'posted')
        self.assertEqual(advance.state, 'posted')
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line
                          if r.id in {entry[0] for entry in original_order_lines}], original_order_lines)
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or revision.sab_bom_ids)

        # A distinct approved technical addition may arrive after final billing.
        # Keep the original posted final unchanged; bill only the new source.
        def assert_late_ntg_after_final(current_final, prior_documents):
            with self.assertRaisesRegex(ValidationError, 'SYN late NTG rollback'), self.env.cr.savepoint():
                late_article = self.env['sab.supplier.product'].create({
                    'supplier_id': article.supplier_id.id, 'product_id': self.replacement.id,
                    'supplier_article_number': 'SYN-LATE-NTG', 'purchase_price': 17})
                late_item = self.env['sab.calculation.item'].create({
                    'name': 'SYN later NTG', 'quotation_text': 'SYN later material',
                    'product_line_ids': [Command.create({
                        'product_id': self.replacement.id, 'quantity': 1, 'unit': 'pcs'})]})
                late_wizard = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
                late_wizard.write({'usage': 'project_ntg', 'package_id': package.id, 'cabinet_id': cabinets.id,
                    'article_id': late_article.id, 'quantity': 2, 'price_unit': 19,
                    'reason': 'SYN additional scope after final invoice'})
                late_wizard.action_add()
                later = order.sab_purchase_ntg_open_review_id
                self.assertTrue(later)
                self.assertNotEqual(later, revision)
                late_source = later.sab_purchase_ntg_source_ids.ensure_one()
                late_item.product_line_ids.with_context(
                    sab_ntg_source_id=late_source.id).action_sab_select_purchase_ntg_candidate()
                later.write({'sab_purchase_ntg_approval_reference': 'SYN later customer order'})
                later.action_sab_purchase_ntg_approve_customer()
                self.assertEqual(later.sab_purchase_ntg_overview_status, 'documented')
                late_entry = later.sab_purchase_ntg_approved_snapshot['lines'][0]
                late_sale_row = later.order_line.filtered(
                    lambda row: row.sab_calculation_source_line_id.id == late_entry['calculation_line_id'])
                late_sale_row.product_id.product_tmpl_id.sudo().with_company(company).property_account_income_id = income
                self.assertEqual(later.sudo().sab_purchase_ntg_final_document_state, 'not_included_posted')
                final_lines = current_final.invoice_line_ids.ids
                late = self.env['account.move'].sudo().browse(
                    later.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'])
                self.assertEqual(late.invoice_line_ids.sale_line_ids, late_sale_row)
                self.assertNotIn(sale_row, late.invoice_line_ids.sale_line_ids)
                late.invoice_line_ids.ensure_one().quantity = 1
                self.assertEqual(late.action_sab_book_ntg_partial()['res_id'], late.id)
                self.assertEqual(late.state, 'posted')
                self.assertIn('Rest 1', later.sudo().sab_purchase_ntg_residual_note)
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    later.sudo().action_sab_prepare_ntg_residual_final()
                followup = self.env['account.move'].sudo().browse(
                    later.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'])
                self.assertEqual(followup.invoice_line_ids.sale_line_ids, late_sale_row)
                self.assertEqual(followup.invoice_line_ids.quantity, 1)
                self.assertEqual(followup.sab_purchase_ntg_installment_no, 2)
                self.assertEqual(later.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'], followup.id)
                followup.invoice_line_ids.quantity = 2
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    followup.action_sab_book_ntg_separate()
                followup.invoice_line_ids.quantity = 1
                self.assertEqual(followup.action_sab_book_ntg_separate()['res_id'], followup.id)
                self.assertEqual(followup.state, 'posted')
                self.assertAlmostEqual(late.amount_untaxed + followup.amount_untaxed, late_entry['net'], places=2)
                self.assertEqual(set(history_order.action_sab_open_ntg_billing_history()['domain'][0][2]),
                                 {partial.id, advance.id, current_final.id, late.id, followup.id} | prior_documents)
                self.assertTrue(history_order.sab_purchase_ntg_history_net_available)
                self.assertAlmostEqual(history_order.sab_purchase_ntg_history_posted_net,
                                       base_net + entry['net'] + late_entry['net'], places=2)
                self.assertFalse(later.sudo().sab_purchase_ntg_residual_note)
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    later.sudo().action_sab_prepare_ntg_next_invoice_draft()
                self.assertEqual(later.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'], followup.id)
                credit = correct_separate(followup, later)
                self.assertEqual(set(late_sale_row.invoice_lines.move_id.ids), {late.id, followup.id, credit.id})
                self.assertIn('Rest 1', later.sudo().sab_purchase_ntg_residual_note)
                retry = self.env['account.move'].sudo().browse(
                    later.sudo().action_sab_prepare_ntg_next_invoice_draft()['res_id'])
                self.assertEqual(retry.sab_purchase_ntg_installment_no, 3)
                self.assertEqual(retry.invoice_line_ids.quantity, 1)
                self.assertEqual(retry.invoice_line_ids.sale_line_ids, late_sale_row)
                # Accounting navigation must retain the complete separate history,
                # including corrected installments, without leaking the original final.
                separate_history = later.sudo().action_sab_open_ntg_separate_history()
                self.assertEqual(set(separate_history['domain'][0][2]),
                                 {late.id, followup.id, credit.id, retry.id})
                self.assertFalse(separate_history['context']['create'])
                all_separate = set(history_order.action_sab_open_ntg_separate_history()['domain'][0][2])
                self.assertTrue({late.id, followup.id, credit.id, retry.id}.issubset(all_separate))
                self.assertFalse({partial.id, advance.id, current_final.id}.intersection(all_separate))
                for document in (late, followup, credit, retry):
                    self.assertEqual(document.action_sab_open_ntg_contract_source()['res_id'], later.id)
                self.assertEqual(current_final.action_sab_open_ntg_contract_source()['res_id'], order.id)
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    partial.action_sab_open_ntg_contract_source()
                self.assertEqual(order.sudo().action_sab_prepare_ntg_final_draft()['res_id'], current_final.id)
                self.assertEqual(current_final.state, 'posted')
                self.assertEqual(current_final.invoice_line_ids.ids, final_lines)
                self.assertAlmostEqual(current_final.amount_untaxed, expected_net, places=2)
                self.assertEqual(partial.state, 'posted')
                self.assertEqual(advance.state, 'posted')
                raise ValidationError('SYN late NTG rollback')
            self.env.invalidate_all()

        assert_late_ntg_after_final(final, set())

        # Native credit-note wizard: full exact reversal, no replacement or
        # automatic posting, original and previous advances stay posted.
        wizard = self.env['account.move.reversal'].sudo().with_context(
            active_model='account.move', active_ids=final.ids).create({
                'move_ids': [Command.set(final.ids)], 'company_id': final.company_id.id,
                'journal_id': final.journal_id.id, 'reason': 'SYN Schlussrechnung berichtigen',
                'date': final.invoice_date or final.date})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.modify_moves()
        correction = self.env['account.move'].sudo().browse(wizard.refund_moves()['res_id'])
        self.assertEqual(correction.state, 'draft')
        self.assertEqual(correction.reversed_entry_id, final)
        self.assertEqual(correction.sab_purchase_ntg_correction_of_id, final)
        self.assertEqual(wizard.refund_moves()['res_id'], correction.id)
        correction.button_cancel()
        self.assertEqual(correction.state, 'cancel')
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_state, 'correction_cancelled')
        self.assertEqual(revision.sudo().action_sab_open_ntg_correction_document()['res_id'], correction.id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            correction.button_draft()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            correction.with_user(self.env.ref('base.public_user')).action_sab_resume_cancelled_ntg_correction()
        self.assertEqual(wizard.refund_moves()['res_id'], correction.id)
        self.assertEqual(correction.state, 'cancel')
        self.assertEqual(correction.action_sab_resume_cancelled_ntg_correction()['res_id'], correction.id)
        self.assertEqual(correction.action_sab_resume_cancelled_ntg_correction()['res_id'], correction.id)
        self.assertEqual(correction.state, 'draft')
        self.assertEqual(final.state, 'posted')
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_state, 'correction_draft')
        self.assertEqual(revision.sudo().sab_purchase_ntg_final_document_state, 'correction_draft')
        self.assertEqual(order.sudo().sab_purchase_ntg_correction_document_id, correction)
        self.assertEqual(revision.sudo().action_sab_open_ntg_correction_document()['res_id'], correction.id)
        row = correction.invoice_line_ids.filtered(lambda line: sale_row in line.sale_line_ids)
        price = row.price_unit
        row.price_unit = price + 1
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            correction.action_post()
        self.assertEqual(correction.state, 'draft')
        row.price_unit = price
        correction.action_post()
        self.assertEqual(correction.state, 'posted')
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_state, 'corrected')
        self.assertEqual(revision.sudo().sab_purchase_ntg_final_document_state, 'corrected')
        self.assertEqual(order.sudo().action_sab_open_ntg_correction_document()['res_id'], correction.id)
        self.assertEqual(revision.sudo().sab_purchase_ntg_correction_document_id, correction)
        with self.assertRaises(AccessError):
            order.with_user(self.env.ref('base.public_user')).action_sab_open_ntg_correction_document()
        self.assertEqual(final.state, 'posted')
        self.assertAlmostEqual(correction.amount_untaxed, final.amount_untaxed, places=2)
        self.assertEqual(partial.state, 'posted')
        self.assertEqual(advance.state, 'posted')
        self.assertEqual(set(history_order.action_sab_open_ntg_billing_history()['domain'][0][2]),
                         {partial.id, advance.id, final.id, correction.id})
        self.assertTrue(history_order.sab_purchase_ntg_history_net_available)
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_posted_net,
                               partial.amount_untaxed + advance.amount_untaxed, places=2)
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_delta, final.amount_untaxed, places=2)
        self.assertEqual(set(history_project.action_sab_open_project_ntg_billing_history()['domain'][0][2]),
                         {partial.id, advance.id, final.id, correction.id})
        self.assertEqual(history_project.action_sab_open_project_ntg_billing()['domain'],
                         [('id', 'in', order.ids)])

        # Full reversal restores the exact remaining contract and NTG quantities.
        # The next invoice is a new native document, never a reset of the old one.
        with self.assertRaises(AccessError):
            order.with_user(self.env.ref('base.public_user')).action_sab_reissue_ntg_final()
        replacement = self.env['account.move'].sudo().browse(
            order.sudo().action_sab_reissue_ntg_final()['res_id'])
        self.assertNotEqual(replacement, final)
        self.assertEqual(replacement.state, 'draft')
        self.assertEqual(replacement.sab_purchase_ntg_final_generation, 2)
        self.assertEqual(replacement.sab_purchase_ntg_final_origin_id, order)
        self.assertEqual(set(order.sudo().sab_purchase_ntg_final_move_ids.ids), {final.id, replacement.id})
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_id, replacement)
        self.assertEqual(order.sudo().action_sab_reissue_ntg_final()['res_id'], replacement.id)
        self.assertEqual(order.sudo().action_sab_prepare_ntg_final_draft()['res_id'], replacement.id)
        self.assertAlmostEqual(replacement.amount_untaxed, expected_net, places=2)
        self.assertEqual(replacement.invoice_line_ids.filtered(lambda line: sale_row in line.sale_line_ids).sale_line_ids, sale_row)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            replacement.write({'sab_purchase_ntg_final_generation': 1})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            replacement._post(soft=False)
        self.assertEqual(replacement.action_sab_book_ntg_final()['res_id'], replacement.id)
        self.assertEqual(replacement.state, 'posted')
        self.assertEqual(order.sudo().action_sab_reissue_ntg_final()['res_id'], replacement.id)
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_id, replacement)
        self.assertEqual(final.state, 'posted')
        self.assertEqual(correction.state, 'posted')
        self.assertEqual(wizard.refund_moves()['res_id'], correction.id)
        self.assertEqual(partial.state, 'posted')
        self.assertEqual(advance.state, 'posted')
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_posted_net, base_net + entry['net'], places=2)
        self.assertAlmostEqual(history_order.sab_purchase_ntg_history_delta, 0, places=2)
        self.assertEqual(set(history_order.action_sab_open_ntg_billing_history()['domain'][0][2]),
                         {partial.id, advance.id, final.id, correction.id, replacement.id})
        assert_late_ntg_after_final(replacement, {final.id, correction.id})
        second_wizard = self.env['account.move.reversal'].sudo().with_context(
            active_model='account.move', active_ids=replacement.ids).create({
                'move_ids': [Command.set(replacement.ids)], 'company_id': replacement.company_id.id,
                'journal_id': replacement.journal_id.id, 'reason': 'SYN Folgerechnung berichtigen',
                'date': replacement.invoice_date or replacement.date})
        second_credit = self.env['account.move'].sudo().browse(second_wizard.refund_moves()['res_id'])
        second_credit.action_post()
        self.assertEqual(second_credit.state, 'posted')
        self.assertEqual(second_credit.reversed_entry_id, replacement)
        self.assertEqual(order.sudo().sab_purchase_ntg_final_document_state, 'corrected')
        third = self.env['account.move'].sudo().browse(order.sudo().action_sab_reissue_ntg_final()['res_id'])
        self.assertEqual(third.state, 'draft')
        self.assertEqual(third.sab_purchase_ntg_final_generation, 3)
        self.assertAlmostEqual(third.amount_untaxed, expected_net, places=2)
        self.assertEqual(order.sudo().action_sab_reissue_ntg_final()['res_id'], third.id)
        self.assertEqual(set(order.sudo().sab_purchase_ntg_final_move_ids.ids),
                         {final.id, replacement.id, third.id})
        self.assertTrue(all(move.state == 'posted' for move in final | correction | replacement | second_credit))
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], order_lines_with_advance)

    def test_native_purchase_ntg_manual_no_catalogue_match(self):
        order = self.order(names=('UV1',), sab_additional_order_factor=1.2)
        cabinets = self.cabinets(order)
        supplier_product = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': supplier_product.id, 'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        original_order_lines = [(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line]
        baseline_project = (self.project.sab_offer_amount, self.project.sab_calculated_hours)
        self.assertGreater(order.amount_total, 0)
        self.assertAlmostEqual(baseline_project[0], order.amount_total, places=2)
        baseline = (package.sab_material_calculated_ek, package.sab_material_technical_ek)
        original.action_create_standard_purchase_orders()
        purchase = original.odoo_purchase_order_id
        article = self.env['sab.supplier.product'].create({
            'supplier_id': supplier_product.supplier_id.id, 'product_id': self.replacement.id,
            'supplier_article_number': 'SYN-MANUAL-NTG', 'purchase_price': 17})
        extra = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        extra.write({'usage': 'project_ntg', 'package_id': package.id, 'cabinet_id': cabinets.id,
                     'article_id': article.id, 'quantity': 2, 'price_unit': 19,
                     'reason': 'SYN Zusatz ohne Kalkulationsartikel'})
        extra.action_add()
        revision = order.sab_purchase_ntg_open_review_id
        self.assertTrue(revision.sab_purchase_ntg_review)
        self.assertAlmostEqual(self.project.sab_offer_amount, baseline_project[0], places=2)
        self.assertAlmostEqual(self.project.sab_calculated_hours, baseline_project[1], places=7)
        source = revision.sab_purchase_ntg_source_ids
        source.ensure_one()
        action = source.action_sab_find_purchase_ntg_calculation_items()
        self.assertFalse(self.env['sab.calculation.item.line'].search(action['domain']))
        purchaser = self.env['res.users'].create({
            'name': 'SYN manual NTG purchaser', 'login': 'sab-ntg-manual-purchaser',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sab_project.group_sab_purchasing').id])]})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.with_user(purchaser).action_sab_manual_purchase_ntg()
        Wizard = self.env['sab.purchase.ntg.manual']
        action = source.action_sab_manual_purchase_ntg()
        self.assertEqual(action['target'], 'new')
        manual = Wizard.browse(action['res_id'])
        duplicate = Wizard.browse(source.action_sab_manual_purchase_ntg()['res_id'])
        self.assertEqual(manual.product_id, self.replacement.odoo_product_id)
        self.assertEqual(manual.quantity, 2)
        self.assertEqual(manual.unit_ek, 19)
        label = 'SYN neuer manueller NTG-Kalkulationsartikel'
        Item = self.env['sab.calculation.item']
        catalogue = source.action_sab_open_ntg_catalogue()
        self.assertEqual(catalogue['res_model'], Item._name)
        self.assertEqual(catalogue['target'], 'new')
        template = Item.create({'name': 'SYN Zeit-Vorlage', 'quotation_text': 'SYN Angebotstext',
                                'search_term_20': 'SYN-Abweichend', 'additional_time_minutes': 18.5,
                                'product_line_ids': [Command.create({'product_id': self.product.id,
                                                                      'quantity': 1, 'unit': 'pcs'})]})
        for term in ('syn-ABWEICHEND', template.calculation_number, 'SYN Angebotstext'):
            self.assertIn(template, Item.search(catalogue['domain'] + [('sab_ntg_lookup', 'ilike', term)]))
        choose = template.with_context(**catalogue['context']).action_sab_ntg_choose_item()
        auto = Wizard.browse(choose['res_id'])
        self.assertEqual(choose['res_model'], Wizard._name)
        self.assertEqual(auto.template_id, template)
        self.assertEqual(auto.work_minutes, 18.5)
        self.assertEqual(auto.description, template.quotation_text)
        self.assertEqual(auto.cabinet_id, cabinets)
        self.assertEqual(auto.product_id, self.replacement.odoo_product_id)
        self.assertEqual(auto.unit_ek, 19)
        self.assertEqual(auto.review_id, revision)
        self.assertEqual(auto.preview_total_minutes, 37)
        self.assertFalse(source.sab_purchase_ntg_calculation_ids)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            template.with_user(purchaser).with_context(**catalogue['context']).action_sab_ntg_choose_item()
        manual.write({'description': label, 'work_minutes': 0})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            manual.write({'source_snapshot': []})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            manual.action_apply()
        self.assertFalse(Item.search([('name', '=', label)]))
        before_purchase_ids = purchase.order_line.ids
        before_requirement_ids = package.purchase_requirement_ids.ids
        before_ek = package.sab_material_current_ek
        manual.confirm_time = True
        self.assertTrue(manual.preview_ready)
        from odoo.tests import Form
        with Form(manual, view='sab_project.view_sab_purchase_ntg_manual_form') as form:
            form.work_minutes = 18.5
            self.assertTrue(form.preview_ready, form.preview_status)
            self.assertEqual(form.preview_total_minutes, 37)
        self.assertFalse(manual.confirm_time)
        self.assertEqual(manual.preview_total_minutes, 37)
        self.assertEqual(manual.preview_status, 'Berechnet')
        self.assertTrue(manual.preview_ready)
        first_preview = manual.preview_unit_vk
        # A draft price-factor edit must not silently change a previously
        # opened manual calculation. Reopen to review the changed price.
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            manual.write({'pricing_snapshot': []})
        revision.write({'sab_additional_order_factor': 1.3})
        self.assertFalse(manual.preview_ready)
        self.assertFalse(manual.preview_unit_vk)
        self.assertIn('Kalkulationsfaktoren', manual.preview_status)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            manual.action_apply()
        self.assertFalse(Item.search([('name', '=', label)]))
        self.assertFalse(source.sab_purchase_ntg_calculation_ids)
        refreshed = Wizard.browse(source.action_sab_manual_purchase_ntg()['res_id'])
        refreshed.write({'description': label, 'work_minutes': 18.5, 'confirm_time': True})
        self.assertTrue(refreshed.preview_ready)
        self.assertNotEqual(refreshed.preview_unit_vk, first_preview)
        revision.write({'sab_additional_order_factor': 1.2})
        self.assertFalse(refreshed.preview_ready)
        self.assertTrue(manual.preview_ready)
        self.assertEqual(manual.preview_unit_vk, first_preview)
        manual.work_minutes = 0
        self.assertNotEqual(manual.preview_unit_vk, first_preview)
        manual.work_minutes = 18.5
        preview_unit = manual.preview_unit_vk
        preview_total = manual.preview_total_vk
        self.assertEqual(preview_unit, first_preview)
        self.assertFalse(Item.search([('name', '=', label)]))
        before_calc_ids = revision.sab_calculation_line_ids.ids
        from ..models import sab_purchase_ntg_manual as ntg_manual
        with patch.object(ntg_manual, '_manual_preview_values', return_value=(19, 2, 99999, 199998)):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                manual.action_apply()
        self.assertFalse(Item.search([('name', '=', label)]))
        self.assertFalse(source.sab_purchase_ntg_calculation_ids)
        self.assertEqual(revision.sab_calculation_line_ids.ids, before_calc_ids)
        self.assertFalse(manual.result_line_id)
        # Use the free catalogue choice for the final transfer, after checking the plain wizard.
        manual = auto
        manual.description = label
        self.assertEqual(manual.action_apply()['res_id'], revision.id)
        self.assertEqual(template.quotation_text, 'SYN Angebotstext')
        self.assertEqual(template.product_line_ids.product_id, self.product)
        line = source.sab_purchase_ntg_selected_line_id
        currency = revision.currency_id
        self.assertEqual(preview_unit, '%.*f %s' % (currency.decimal_places, currency.round(line.unit_recommended_net_price), currency.name))
        self.assertEqual(preview_total, '%.*f %s' % (currency.decimal_places, currency.round(line.recommended_net_price), currency.name))
        self.assertEqual(manual.result_line_id, line)
        self.assertEqual(line.parent_cabinet_id.sab_purchase_ntg_origin_line_id, cabinets.cabinet_line_id)
        self.assertTrue(line.is_ntg and line.sab_ntg_factor_v1)
        self.assertTrue(line.lv_position.startswith('NTG '))
        self.assertEqual(line.quantity, 2)
        self.assertEqual(line.unit_material_purchase, 19)
        self.assertEqual(line.material_purchase_total, 38)
        self.assertEqual(line.unit_total_minutes, 18.5)
        self.assertEqual(line.total_time_minutes, 37)
        controlling = self.env['sab.project.controlling'].sudo().create({'project_id': order.sab_project_id.id})
        self.assertTrue(controlling.hours_basis_available)
        self.assertAlmostEqual(controlling.calculated_hours, order.sab_calculated_hours, places=7)
        self.assertGreater(revision.sab_calculated_hours, 0)
        self.env.flush_all()
        self.project.invalidate_recordset(['sab_offer_amount', 'sab_calculated_hours'])
        self.assertAlmostEqual(self.project.sab_offer_amount, baseline_project[0], places=2)
        self.assertAlmostEqual(self.project.sab_calculated_hours, baseline_project[1], places=7)
        self.assertEqual(line.component_snapshot_ids.unit_purchase_price, 19)
        self.assertEqual(line.calculation_item_id, Item.search([('name', '=', label)]))
        self.assertEqual(len(line.calculation_item_id.product_line_ids), 1)
        self.assertEqual(line.calculation_item_id.product_line_ids.odoo_product_id, self.replacement.odoo_product_id)
        base = revision.currency_id.round((line.unit_material_purchase * revision.sab_material_factor
            + line.unit_auxiliary_purchase * revision.sab_material_factor * revision.sab_aux_material_factor
            + line.unit_total_minutes / 60 * revision.sab_hourly_rate * revision.sab_time_factor
            * revision.sab_difficulty_factor) * revision.sab_packaging_factor * revision.sab_skonto_factor
            * revision.sab_margin_factor * revision.sab_rebate_factor)
        self.assertEqual(line.unit_recommended_net_price, revision.currency_id.round(base * 1.2))
        self.assertEqual(line.recommended_net_price, revision.currency_id.round(line.unit_recommended_net_price * 2))
        self.assertEqual(manual.action_apply()['res_id'], revision.id)
        duplicate.write({'description': label, 'work_minutes': 18.5, 'confirm_time': True})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            duplicate.action_apply()
        self.assertEqual(Item.search_count([('name', '=', label)]), 1)
        self.assertEqual(source.sab_purchase_ntg_calculation_ids, line)
        self.assertEqual(purchase.order_line.ids, before_purchase_ids)
        self.assertEqual(package.purchase_requirement_ids.ids, before_requirement_ids)
        self.assertEqual(package.sab_material_current_ek, before_ek)
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or revision.sab_bom_ids or revision.invoice_ids)
        self.assertEqual(revision.state, 'draft')
        self.assertTrue(order.sab_purchase_ntg_pending_billing)

        # Explicit customer evidence, protected delta only; no billing or procurement side effects.
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.with_user(purchaser).action_sab_purchase_ntg_approve_customer()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            revision.action_sab_purchase_ntg_approve_customer()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            revision.write({'sab_purchase_ntg_approved_snapshot': {'forged': True}})
        manager = self.env['res.users'].create({
            'name': 'SYN NTG approval manager', 'login': 'sab-ntg-approval-manager',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sales_team.group_sale_manager').id,
                                       self.env.ref('project.group_project_manager').id])]})
        commercial = revision.with_user(manager)
        commercial.write({'sab_purchase_ntg_approval_reference': 'SYN Kundenbestellung 001'})
        proposal = revision.sab_purchase_ntg_approval_proposal
        self.assertEqual(proposal['reference'], 'SYN Kundenbestellung 001')
        self.assertEqual(proposal['snapshot']['lines'][0]['net'], line.recommended_net_price)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            commercial.write({'sab_purchase_ntg_approval_proposal': {'forged': True}})
        # A valid changed customer description must not inherit the previous
        # evidence. Only synthetic calculation data in this test transaction.
        self.env.flush_all()
        changed_description = line.description + ' SYN changed scope'
        self.env.cr.execute("UPDATE sab_offer_calculation_line SET description = %s WHERE id = %s",
                            [changed_description, line.id])
        self.env.invalidate_all(flush=False)
        with self.assertRaisesRegex(ValidationError, 'Nachweis speichern'), self.env.cr.savepoint():
            commercial.action_sab_purchase_ntg_approve_customer()
        self.assertFalse(revision.sab_purchase_ntg_approved_at)
        self.assertEqual(revision.sab_purchase_ntg_approval_proposal, proposal)
        commercial.write({'sab_purchase_ntg_approval_reference': 'SYN Kundenbestellung 001'})
        self.assertEqual(revision.sab_purchase_ntg_approval_proposal['snapshot']['lines'][0]['description'],
                         changed_description)
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'open')
        self.assertEqual(order.sab_purchase_ntg_open_count, 1)
        self.assertEqual(order.sab_purchase_ntg_documented_current_net, 0)
        # Synthetic corruption only: the physical source must still be a cabinet BOM.
        with self.assertRaisesRegex(ValidationError, 'Zusatzmaterial und Einzelstückliste'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute("UPDATE sab_project_bom SET bom_scope = 'procurement' WHERE id = %s",
                                [source.source_cabinet_bom_id.id])
            self.env.invalidate_all(flush=False)
            commercial.action_sab_purchase_ntg_approve_customer()
        self.assertFalse(revision.sab_purchase_ntg_approved_at)
        # A single-component snapshot must agree with the stored calculated EK.
        with self.assertRaisesRegex(ValidationError, 'kalkulierte Material-EK'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute("UPDATE sab_offer_calculation_line SET unit_material_purchase = %s WHERE id = %s",
                                [20, line.id])
            self.env.invalidate_all(flush=False)
            commercial.action_sab_purchase_ntg_approve_customer()
        self.assertFalse(revision.sab_purchase_ntg_approved_at)
        commercial.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        self.assertEqual(order.sab_purchase_ntg_documented_count, 1)
        self.assertEqual(order.sab_purchase_ntg_open_count, 0)
        self.assertEqual(order.sab_purchase_ntg_stale_count, 0)
        self.assertEqual(order.sab_purchase_ntg_documented_current_net, line.recommended_net_price)
        self.assertEqual(revision.sab_purchase_ntg_approved_by_id, manager)
        self.assertEqual(revision.sab_purchase_ntg_approved_net, line.recommended_net_price)
        self.assertTrue(controlling.hours_basis_available)
        self.assertAlmostEqual(controlling.calculated_hours, order.sab_calculated_hours + 37 / 60.0, places=7)
        snapshot = revision.sab_purchase_ntg_approved_snapshot
        self.assertEqual(snapshot['origin_id'], order.id)
        self.assertEqual(len(snapshot['lines']), 1)
        self.assertEqual(snapshot['lines'][0]['calculation_line_id'], line.id)
        self.assertEqual(snapshot['lines'][0]['material_quantity'], 2)
        self.assertEqual(snapshot['lines'][0]['description'], changed_description)
        evaluated, = order.sudo()._sab_cabinet_evaluation_rows(order.sudo())
        self.assertAlmostEqual(evaluated['ntg_planned'], 37 / 60.0)
        for work_type in ('mechanical', 'wiring', 'testing'):
            self.assertIsNone(evaluated['ntg_' + work_type])
            self.assertIsNone(evaluated[work_type + '_with_ntg'])
        self.assertFalse(revision.sab_purchase_ntg_approval_proposal)
        self.assertEqual(snapshot['lines'][0]['net'], line.recommended_net_price)
        stamp = revision.sab_purchase_ntg_approved_at
        commercial.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_approved_at, stamp)
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, snapshot)
        requirement = package.purchase_requirement_ids.filtered(lambda req: req.bom_line_id == source)
        self.assertEqual(len(requirement), 1)
        with self.assertRaisesRegex(ValidationError, 'dokumentierte Nachtragsstand weicht ab'), self.env.cr.savepoint():
            self.env.flush_all()
            self.env.cr.execute("UPDATE sab_offer_calculation_line SET unit_material_purchase = %s WHERE id = %s",
                                [20, line.id])
            self.env.invalidate_all(flush=False)
            self.assertEqual(revision.sab_purchase_ntg_overview_status, 'stale')
            self.assertEqual(order.sab_purchase_ntg_documented_current_net, 0)
            commercial.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, snapshot)
        # Inject a discrepancy only in the synthetic test transaction, then roll back.
        with self.assertRaisesRegex(ValidationError, 'dokumentierte Nachtragsstand weicht ab'), self.env.cr.savepoint():
            requirement.write({'state': 'cancel'})
            self.assertEqual(revision.sab_purchase_ntg_overview_status, 'stale')
            self.assertEqual(order.sab_purchase_ntg_stale_count, 1)
            self.assertEqual(order.sab_purchase_ntg_documented_current_net, 0)
            commercial.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, snapshot)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            commercial.write({'sab_purchase_ntg_approval_reference': 'SYN overwrite'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            line.write({'description': 'SYN overwrite'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            line.component_snapshot_ids.write({'unit_purchase_price': 1})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            commercial.action_sab_purchase_ntg_no_bill()
        self.assertTrue(order.sab_purchase_ntg_pending_billing)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            revision._create_invoices()
        self.assertEqual(purchase.order_line.ids, before_purchase_ids)
        self.assertEqual(package.purchase_requirement_ids.ids, before_requirement_ids)
        self.assertEqual([(r.id, r.product_uom_qty, r.price_unit) for r in order.order_line], original_order_lines)
        self.assertFalse(revision.invoice_ids or revision.sab_bom_ids)
        later = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        later.write({'usage': 'project_ntg', 'package_id': package.id, 'cabinet_id': cabinets.id,
                     'article_id': article.id, 'quantity': 1, 'price_unit': 19,
                     'reason': 'SYN späterer Nachtrag'})
        later.action_add()
        next_review = order.sab_purchase_ntg_open_review_id
        self.assertNotEqual(next_review, revision)
        self.assertFalse(next_review.sab_purchase_ntg_approved_at)
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, snapshot)
        self.assertEqual(len(revision.sab_purchase_ntg_source_ids), 1)
        self.assertEqual(next_review.sab_purchase_ntg_overview_status, 'open')
        self.assertEqual(order.sab_purchase_ntg_open_count, 1)
        self.assertEqual(order.sab_purchase_ntg_documented_count, 1)
        self.assertEqual(order.sab_purchase_ntg_documented_current_net, snapshot['lines'][0]['net'])
        next_review.with_user(manager).write({'sab_purchase_ntg_approval_reference': 'SYN ohne Kalkulation'})
        self.assertFalse(next_review.sab_purchase_ntg_approval_proposal)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            next_review.with_user(manager).action_sab_purchase_ntg_approve_customer()

    def test_41_removed_material_releases_stock_and_cancels_requirement(self):
        self.receive(self.product, 10)
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        self.env['sab.project.bom.line'].create({
            'bom_id': cabinets.id, 'product_id': self.replacement.id,
            'quantity': 2, 'unit': 'pcs', 'unit_purchase_price': 17,
        })
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        group = package.sab_material_group_ids.filtered(lambda record: record.odoo_product_id == self.product.odoo_product_id)
        req = package.purchase_requirement_ids.filtered(lambda record: record.odoo_product_id == self.product.odoo_product_id)
        wizard = self.edit(group)
        wizard.line_ids.remove = True
        self.assertEqual(wizard.line_ids.offer_line_delta_ek, -60)
        self.apply(wizard)
        req.invalidate_recordset()
        self.assertEqual(req.state, 'cancel')
        self.assertTrue(req.bom_line_id.sab_material_removed)
        self.assertEqual((req.project_reserved_quantity, req.quantity_to_order), (0, 0))
        self.assertEqual(package.sab_material_current_ek, 34)
        self.assertEqual(package.sab_material_calculated_ek, 60)
        self.assertFalse(group.active)

    def test_42_optional_toggle_cancels_and_reopens_same_requirement(self):
        self.receive(self.product, 10)
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        req = package.purchase_requirement_ids
        wizard = self.edit(package.sab_material_group_ids)
        wizard.line_ids.optional = True
        self.apply(wizard)
        req.invalidate_recordset()
        self.assertEqual(req.state, 'cancel')
        self.assertEqual((req.project_reserved_quantity, req.quantity_to_order), (0, 0))
        self.assertEqual((package.sab_material_current_ek, package.sab_material_optional_ek), (0, 60))
        wizard = self.edit(package.sab_material_group_ids)
        wizard.line_ids.optional = False
        self.apply(wizard)
        req.invalidate_recordset()
        self.assertEqual(package.purchase_requirement_ids, req)
        self.assertEqual(req.state, 'open')
        self.assertEqual((req.project_reserved_quantity, req.shortage_quantity, req.quantity_to_order), (6, 0, 0))

    def test_43_edit_refreshes_affected_order_quantity_without_resetting_other_selection(self):
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        first_req = package.purchase_requirement_ids.filtered(lambda req: req.source_cabinet_bom_id == cabinets[0])
        other_req = package.purchase_requirement_ids - first_req
        first_req.quantity_to_order = 2
        other_req.quantity_to_order = 4
        wizard = self.edit(package.sab_material_group_ids)
        wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0]).quantity = 9
        self.apply(wizard)
        self.assertEqual(first_req.quantity_to_order, 9)
        self.assertEqual(other_req.quantity_to_order, 4)

    def test_44_ordered_material_cannot_be_rewritten_by_edit_wizard(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        cabinets.line_ids.supplier_product_id = self.supplier_product(self.product)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        order_action = package.purchase_requirement_ids.action_create_purchase_orders()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        self.assertTrue(package.purchase_requirement_ids.odoo_purchase_line_id)
        self.assertFalse(package.purchase_requirement_ids.purchase_order_line_id)
        rows_before = package._sab_material_rows()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.edit(package.sab_material_group_ids)
        self.assertEqual(package._sab_material_rows(), rows_before)
        self.assertFalse(package.sab_material_change_ids)

    def test_45_open_dialog_keeps_before_cost_after_another_editor_saves(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        first = self.edit(package.sab_material_group_ids)
        stale = self.edit(package.sab_material_group_ids)
        first.line_ids.quantity = 9
        self.apply(first)
        stale.invalidate_recordset()
        self.assertEqual(stale.line_ids.before_line_ek, 60)
        stale.line_ids.quantity = 8
        self.assertEqual(stale.line_ids.line_delta_ek, 20)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.apply(stale)

    def test_46_returning_to_original_product_restores_original_cost_and_supplier(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        supplier_product = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': supplier_product.id, 'unit_purchase_price': 9})
        package = self.package(order, cabinets)
        wizard = self.edit(package.sab_material_group_ids)
        line = wizard.line_ids
        line.odoo_product_id = self.replacement.odoo_product_id
        line._onchange_product()
        self.assertEqual(line.unit_purchase_price, 17)
        self.assertFalse(line.supplier_product_id)
        line.odoo_product_id = self.product.odoo_product_id
        line._onchange_product()
        self.assertEqual(line.unit_purchase_price, 9)
        self.assertEqual(line.supplier_product_id, supplier_product)

    def _material_engineer(self):
        engineer = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Material engineer', 'login': 'sab-material-engineer',
            'company_id': self.env.company.id,
            'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('project.group_project_manager').id,
                self.env.ref('sales_team.group_sale_salesman_all_leads').id,
            ])],
        })
        self.assertFalse(engineer.has_group('base.group_system'))
        self.assertFalse(engineer.has_group('sab_project.group_sab_purchasing'))
        self.assertFalse(engineer.has_group('sab_project.group_sab_purchase_approver'))
        return engineer

    def test_47_nonadmin_engineer_can_edit_and_release_without_purchasing_role(self):
        engineer = self._material_engineer()
        cabinet = self.cabinets(self.order(names=('UV1',))).with_user(engineer)
        cabinet.line_ids.write({'odoo_product_id': self.replacement.odoo_product_id.id, 'quantity': 8})
        action = cabinet.action_review_material_costs()
        review = self.env['sab.bom.material.review'].with_user(engineer).browse(action['res_id'])
        review.action_confirm()
        self.assertEqual(cabinet.production_order_ids.state, 'planned')
        self.assertTrue(cabinet.production_order_ids.sab_planned_from_release)
        self.assertEqual(cabinet.state, 'released')
        self.assertEqual(cabinet.sab_material_reviewed_by_id, engineer)
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)
        self.assertEqual(cabinet.sab_material_release_ek, 136)
        self.assertTrue(cabinet.sab_material_release_rows_known)
        self.assertEqual(cabinet.sab_material_change_ids.changed_by_id, engineer)

    def test_48_missing_historical_technical_rows_are_not_reconstructed_from_current_material(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        cabinets.flush_recordset()
        # Test-only migration state: older versions retained only the release
        # total. The current material must not become a fabricated row snapshot.
        self.env.cr.execute(
            'UPDATE sab_project_bom SET sab_material_release_rows = NULL, '
            'sab_material_release_rows_known = FALSE WHERE id = %s', [cabinets.id])
        cabinets.invalidate_recordset(['sab_material_release_rows', 'sab_material_release_rows_known'])
        cabinets.modified(['sab_material_release_rows', 'sab_material_release_rows_known'])
        wizard = self.edit(package.sab_material_group_ids)
        self.assertFalse(wizard.line_ids.technical_line_known)
        wizard.line_ids.quantity = 9
        self.apply(wizard)
        cabinets.action_release()
        known, rows = package._sab_material_technical_rows()
        self.assertFalse(known)
        self.assertFalse(rows)
        self.assertEqual(cabinets.sab_material_release_ek, 60)
        self.assertFalse(cabinets.sab_material_release_rows_known)

    def test_49_price_and_note_edit_preserve_reservations_and_manual_order_quantity(self):
        self.receive(self.product, 4)
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        req = package.purchase_requirement_ids
        req.quantity_to_order = 1
        movements = req.stock_movement_ids
        wizard = self.edit(package.sab_material_group_ids)
        wizard.line_ids.write({'unit_purchase_price': 12, 'note': 'Neuer Preis, Materialbedarf unverändert'})
        self.apply(wizard)
        req.invalidate_recordset()
        self.assertEqual(req.stock_movement_ids, movements)
        self.assertEqual(req.project_reserved_quantity, 4)
        self.assertEqual(req.shortage_quantity, 2)
        self.assertEqual(req.quantity_to_order, 1)
        self.assertTrue(req.quantity_to_order_manual)
        self.assertEqual(req.unit_purchase_price, 12)
        self.assertEqual(req.note, 'Neuer Preis, Materialbedarf unverändert')

    def test_50_acknowledged_zero_material_price_is_preserved_in_native_order(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        supplier_product = self.supplier_product(self.product)
        self.assertEqual(supplier_product.net_purchase_price, 10)
        cabinets.line_ids.write({'supplier_product_id': supplier_product.id, 'unit_purchase_price': 0})
        technical_review = self.env['sab.bom.material.review'].browse(
            cabinets.action_review_material_costs()['res_id'])
        technical_review.acknowledge_unknown = True
        technical_review.action_confirm()
        package = self.package(order, cabinets)
        purchase_review = self.env['sab.bom.material.review'].browse(
            package.action_review_purchase_costs()['res_id'])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            purchase_review.action_confirm()
        purchase_review.acknowledge_unknown = True
        purchase_review.action_confirm()
        req = package.purchase_requirement_ids
        self.assertEqual(req.unit_purchase_price, 0)
        self.assertEqual(req.supplier_product_id, supplier_product)
        order_action = req.action_create_purchase_orders()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        self.assertEqual(req.odoo_purchase_order_id.state, 'draft')
        self.assertEqual(req.odoo_purchase_line_id.price_unit, 0)
        self.assertFalse(req.purchase_order_line_id)

    def test_51_initial_offer_proposal_generation_has_no_technical_change_audit(self):
        cabinets = self.cabinets(self.order())
        self.assertTrue(all(cabinets.mapped('sab_material_baseline_known')))
        self.assertFalse(cabinets.mapped('sab_material_change_ids'))
        self.assertEqual(cabinets.mapped('sab_material_revision'), [0, 0])

    def test_52_technical_quantity_edit_records_reason_actor_and_costs(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        baseline = deepcopy(cabinet.sab_material_baseline)
        cabinet.line_ids.write({'quantity': 9, 'note': 'Reserveabgänge berücksichtigt'})
        audit = cabinet.sab_material_change_ids
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit.changed_by_id, self.env.user)
        self.assertTrue(audit.changed_at)
        self.assertEqual(audit.cabinet_ids, cabinet)
        self.assertIn('Technik:', audit.reason)
        self.assertIn('Reserveabgänge berücksichtigt', audit.reason)
        self.assertEqual((audit.before_ek, audit.after_ek), (60, 90))
        self.assertEqual(audit.before_values[0]['quantity'], 6)
        self.assertEqual(audit.after_values[0]['quantity'], 9)
        self.assertEqual(cabinet.sab_material_revision, 1)
        self.assertEqual(cabinet.sab_material_baseline, baseline)

    def test_53_technical_product_normalization_produces_one_complete_audit(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        cabinet.line_ids.odoo_product_id = self.replacement.odoo_product_id
        audit = cabinet.sab_material_change_ids
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit.before_values[0]['odoo_product_id'], self.product.odoo_product_id.id)
        self.assertEqual(audit.after_values[0]['odoo_product_id'], self.replacement.odoo_product_id.id)
        self.assertFalse(audit.after_values[0]['product_id'])
        self.assertEqual(audit.after_values[0]['unit_purchase_price'], 17)
        self.assertEqual((audit.before_ek, audit.after_ek), (60, 102))
        self.assertEqual(cabinet.sab_material_revision, 1)

    def test_54_technical_create_and_unlink_preserve_both_snapshots(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        original_line = cabinet.line_ids
        added = self.env['sab.project.bom.line'].create({
            'bom_id': cabinet.id, 'product_id': self.replacement.id,
            'quantity': 2, 'unit': 'pcs', 'unit_purchase_price': 17,
            'note': 'Zusätzlicher Abgang',
        })
        added_id = added.id
        creation = cabinet.sab_material_change_ids
        self.assertEqual(len(creation), 1)
        self.assertEqual((creation.before_ek, creation.after_ek), (60, 94))
        self.assertEqual({row['id'] for row in creation.after_values}, {original_line.id, added_id})
        added.unlink()
        removal = cabinet.sab_material_change_ids - creation
        self.assertEqual(len(removal), 1)
        self.assertEqual((removal.before_ek, removal.after_ek), (94, 60))
        self.assertEqual({row['id'] for row in removal.before_values}, {original_line.id, added_id})
        self.assertEqual({row['id'] for row in removal.after_values}, {original_line.id})
        self.assertIn('Zusätzlicher Abgang', removal.reason)
        self.assertEqual(cabinet.sab_material_revision, 2)
        self.assertEqual(cabinet.sab_material_calculated_ek, 60)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            creation.sudo().write({'reason': 'nachträglich ändern'})

    def test_55_technical_noop_has_no_audit_but_position_order_change_does(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        line = cabinet.line_ids
        line.write({'quantity': line.quantity, 'unit_purchase_price': line.unit_purchase_price, 'note': ''})
        line.write({'sequence': line.sequence})
        self.assertFalse(cabinet.sab_material_change_ids)
        self.assertEqual(cabinet.sab_material_revision, 0)
        line.sequence = line.sequence + 10
        audit = cabinet.sab_material_change_ids
        self.assertEqual(len(audit), 1)
        self.assertEqual((audit.before_ek, audit.after_ek), (60, 60))
        self.assertEqual(audit.after_values[0]['sequence'] - audit.before_values[0]['sequence'], 10)

    def test_56_nonengineer_cannot_edit_draft_material_using_context_flags(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Material without engineering role', 'login': 'sab-material-no-engineering',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        line = cabinet.line_ids.with_user(user).with_context(
            sab_material_control_service=True, sab_material_technical_edit=True)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            line.write({'quantity': 9})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            line.unlink()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            self.env['sab.project.bom.line'].with_user(user).with_context(
                sab_material_control_service=True, sab_material_technical_edit=True).create({
                    'bom_id': cabinet.id, 'product_id': self.replacement.id,
                    'quantity': 2, 'unit': 'pcs', 'unit_purchase_price': 17,
                })
        self.assertEqual(cabinet.line_ids.quantity, 6)
        self.assertFalse(cabinet.sab_material_change_ids)

    def test_57_failed_technical_audit_rolls_back_material_and_resets_nested_scope(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        line = cabinet.line_ids
        with patch.object(type(self.env['sab.bom.material.change']), 'create',
                          side_effect=ValidationError('Audit unavailable')):
            with self.assertRaisesRegex(ValidationError, 'Audit unavailable'):
                line.write({'quantity': 9})
        line.invalidate_recordset()
        cabinet.invalidate_recordset()
        self.assertEqual(line.quantity, 6)
        self.assertEqual(cabinet.sab_material_revision, 0)
        self.assertFalse(cabinet.sab_material_change_ids)
        line.write({'quantity': 9})
        self.assertEqual(len(cabinet.sab_material_change_ids), 1)
        self.assertEqual(cabinet.sab_material_revision, 1)

    def test_58_technical_batch_edit_records_one_revision_per_affected_cabinet(self):
        cabinets = self.cabinets(self.order())
        cabinets.mapped('line_ids').write({'quantity': 9})
        for cabinet in cabinets:
            self.assertEqual(len(cabinet.sab_material_change_ids), 1)
            self.assertEqual(cabinet.sab_material_revision, 1)
            self.assertEqual((cabinet.sab_material_change_ids.before_ek,
                              cabinet.sab_material_change_ids.after_ek), (60, 90))

    def test_59_technical_form_commands_produce_one_atomic_material_revision(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        cabinet.write({'line_ids': [
            Command.update(cabinet.line_ids.id, {'quantity': 9}),
            Command.create({'product_id': self.replacement.id, 'quantity': 2,
                            'unit': 'pcs', 'unit_purchase_price': 17}),
        ]})
        audit = cabinet.sab_material_change_ids
        self.assertEqual(len(audit), 1)
        self.assertEqual(cabinet.sab_material_revision, 1)
        self.assertEqual((audit.before_ek, audit.after_ek), (60, 124))
        self.assertEqual(len(audit.before_values), 1)
        self.assertEqual(len(audit.after_values), 2)

    def test_60_edit_line_context_defaults_cannot_forge_original_links(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        wizard = self.edit(package.sab_material_group_ids)
        Line = self.env['sab.bom.material.edit.line']
        values = {'cabinet_bom_id': cabinets.id, 'odoo_product_id': self.replacement.odoo_product_id.id,
                  'quantity': 1, 'unit': 'pcs', 'unit_purchase_price': 17}
        for default in ({'default_package_line_id': package.line_ids.id},
                        {'default_legacy_product_id': self.product.id}):
            with self.subTest(default=default):
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    Line.with_context(default_wizard_id=wizard.id, **default).create(values)
        added = Line.with_context(default_wizard_id=wizard.id).create(values)
        self.assertEqual(added.wizard_id, wizard)
        self.assertFalse(added.package_line_id)
        self.assertEqual(len(wizard.line_ids), 2)

    def test_61_virtual_technical_rows_keep_origin_and_empty_previews_are_safe(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        values = {'bom_id': cabinet.id, 'product_id': self.product.id,
                  'odoo_product_id': self.product.odoo_product_id.id,
                  'quantity': 9, 'unit': 'pcs', 'unit_purchase_price': 10}
        virtual = self.env['sab.project.bom.line'].new(values, origin=cabinet.line_ids)
        self.assertEqual(virtual._sab_material_row()['id'], cabinet.line_ids.id)
        self.assertEqual((virtual.sab_offer_line_ek, virtual.sab_offer_delta_ek), (60, 30))
        additional = self.env['sab.project.bom.line'].new(values)
        self.assertFalse(additional._sab_material_row()['id'])
        self.assertEqual((additional.sab_offer_line_ek, additional.sab_offer_delta_ek), (0, 90))
        empty_wizard = self.env['sab.bom.material.edit'].new()
        self.assertFalse(empty_wizard.preview_valid)
        empty_line = self.env['sab.bom.material.edit.line'].new()
        self.assertFalse(empty_line.offer_line_known)
        self.assertFalse(empty_line.technical_line_known)
        self.assertEqual(empty_line.stock_on_hand, 0)

    def test_62_project_preview_counts_cabinets_once_and_includes_other_packages(self):
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        other = self.cabinets(self.order(names=('UV3',)))
        other.action_release()
        wizard = self.edit(package.sab_material_group_ids)
        wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0]).quantity = 9
        document = etree.HTML(str(wizard.cost_comparison_html))
        cells = document.xpath('//tr[td/strong[contains(text(), "Projekt:")]]/td')
        self.assertEqual(len(cells), 7)
        self.assertIn('180,00', ''.join(cells[1].itertext()))
        self.assertIn('180,00', ''.join(cells[2].itertext()))
        self.assertIn('210,00', ''.join(cells[3].itertext()))
        self.assertIn('+30,00', ''.join(cells[4].itertext()))
        self.assertEqual(package.sab_material_current_ek, 120)
        self.assertEqual(other.sab_material_current_ek, 60)

    def test_63_missing_snapshot_in_one_cabinet_does_not_hide_other_line_reference(self):
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        self.env.flush_all()
        self.env.cr.execute('UPDATE sab_project_bom SET sab_material_release_rows = NULL, '
                            'sab_material_release_rows_known = FALSE WHERE id = %s', [cabinets[0].id])
        cabinets[0].invalidate_recordset(['sab_material_release_rows', 'sab_material_release_rows_known'])
        wizard = self.edit(package.sab_material_group_ids)
        missing = wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0])
        known = wizard.line_ids - missing
        self.assertFalse(missing.technical_line_known)
        self.assertTrue(known.technical_line_known)
        self.assertEqual(known.technical_line_ek, 60)

    def test_64_technical_supplier_price_changes_but_explicit_negotiated_zero_survives(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        supplier = self.supplier_product(self.product)
        supplier.purchase_price = 13
        cabinet.line_ids.write({'supplier_product_id': supplier.id})
        self.assertEqual(cabinet.line_ids.unit_purchase_price, 13)
        self.assertEqual((cabinet.sab_material_calculated_ek, cabinet.sab_material_current_ek), (60, 78))
        cabinet.line_ids.write({'supplier_product_id': supplier.id, 'unit_purchase_price': 0})
        self.assertEqual(cabinet.line_ids.unit_purchase_price, 0)
        self.assertEqual(cabinet.sab_material_zero_price_count, 1)

    def test_65_technical_supplier_for_different_component_is_rejected(self):
        cabinet = self.cabinets(self.order(names=('UV1',)))
        wrong = self.supplier_product(self.replacement)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            cabinet.line_ids.write({'supplier_product_id': wrong.id})
        self.assertFalse(cabinet.line_ids.supplier_product_id)
        self.assertEqual(cabinet.sab_material_current_ek, 60)
        self.assertFalse(cabinet.sab_material_change_ids)

    def test_66_divergent_source_product_is_not_silently_overwritten(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        self.env.flush_all()
        self.env.cr.execute('UPDATE sab_project_bom_line SET odoo_product_id = %s WHERE id = %s',
                            [self.replacement.odoo_product_id.id, cabinets.line_ids.id])
        cabinets.line_ids.invalidate_recordset(['odoo_product_id'])
        wizard = self.edit(package.sab_material_group_ids)
        wizard.line_ids.quantity = 9
        with self.assertRaisesRegex(ValidationError, 'Materialidentitäten'), self.env.cr.savepoint():
            self.apply(wizard)
        self.assertEqual(package.line_ids.quantity, 6)
        self.assertEqual(cabinets.line_ids.odoo_product_id, self.replacement.odoo_product_id)

    def test_67_article_group_previews_new_supplier_before_creating_native_order(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        requirement = package.purchase_requirement_ids
        supplier_product = self.supplier_product(self.product)
        supplier_product.purchase_price = 13

        action = package.sab_material_group_ids.action_prepare_purchase()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        self.assertTrue(action['res_id'])
        wizard = self.env['sab.supplier.choice.wizard'].browse(action['res_id'])
        self.assertEqual(wizard.line_ids.requirement_id, requirement)
        self.assertEqual(wizard.line_ids.supplier_product_id, supplier_product)
        self.assertEqual(wizard.line_ids.original_total_ek, 60)
        self.assertEqual(wizard.line_ids.selected_total_ek, 78)
        self.assertEqual(wizard.line_ids.edit_delta_ek, 18)
        self.assertFalse(requirement.supplier_product_id)
        self.assertFalse(requirement.odoo_purchase_line_id)
        self.assertFalse(requirement.purchase_order_line_id)
        self.assertEqual(package.sab_material_current_ek, 60)
        self.assertFalse(package.sab_material_change_ids)

        order_action = wizard.action_continue()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        self.assertEqual(requirement.odoo_purchase_order_id.state, 'draft')
        self.assertEqual(requirement.odoo_purchase_line_id.product_qty, 6)
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 13)
        self.assertFalse(requirement.purchase_order_line_id)
        self.assertEqual(cabinets.line_ids.unit_purchase_price, 13)
        self.assertEqual(package.line_ids.unit_purchase_price, 13)
        self.assertEqual(requirement.unit_purchase_price, 13)
        self.assertEqual(package.sab_material_current_ek, 78)
        self.assertEqual(package.sab_material_calculated_ek, 60)
        self.assertEqual(cabinets.sab_material_release_ek, 60)
        self.assertEqual(len(package.sab_material_change_ids), 1)

    def test_68_mixed_managed_and_legacy_selection_orders_every_selected_requirement(self):
        supplier_product = self.supplier_product(self.product)
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        cabinets.line_ids.supplier_product_id = supplier_product
        package = self.package(order, cabinets)
        package.action_release_for_purchase()

        legacy_order = self.order(names=('ALT',))
        legacy_bom = self.env['sab.project.bom'].create({
            'name': 'Legacy material selection', 'order_id': legacy_order.id,
            'project_id': self.project.id, 'bom_scope': 'total',
            'line_ids': [Command.create({
                'product_id': self.product.id, 'odoo_product_id': self.product.odoo_product_id.id,
                'quantity': 2, 'unit': 'pcs', 'supplier_product_id': supplier_product.id,
                'unit_purchase_price': 10,
            })],
        })
        legacy_bom.action_release()
        legacy_bom.write({'purchase_release_state': 'released'})
        legacy_requirement = self.env['sab.purchase.requirement'].create({
            'bom_line_id': legacy_bom.line_ids.id,
        })
        legacy_requirement._sab_prepare_order_quantities(force=True)
        self.assertFalse(legacy_bom.sab_cabinet_first)
        self.assertEqual(legacy_requirement.quantity_to_order, 2)

        requirements = package.purchase_requirement_ids | legacy_requirement
        action = requirements.action_create_purchase_orders()
        self.assertEqual(action['res_model'], 'purchase.order')
        from .native_material_allocation_assertions import assert_project_allocation_snapshot

        managed = package.purchase_requirement_ids
        self.assertEqual(len(requirements), 2)
        line = requirements.mapped('odoo_purchase_line_id')
        self.assertEqual(len(line), 1)
        self.assertEqual(line.order_id.state, 'draft')
        self.assertEqual(line.order_id.order_line.filtered(lambda row: not row.display_type), line)
        self.assertTrue(line.sab_material_allocation_grouped)
        self.assertEqual(line.product_qty, 8)
        self.assertEqual(line.order_id.sab_requirement_count, 2)
        expected = {managed.id: 6.0, legacy_requirement.id: 2.0}
        assert_project_allocation_snapshot(self, line, requirements, expected)
        self.assertFalse(any(requirements.mapped('sab_native_quantity_issue')))
        self.assertEqual({req.id: req.sab_native_ordered_requirement_qty for req in requirements}, expected)
        self.assertEqual(set(requirements.mapped('odoo_purchase_order_id.state')), {'draft'})
        self.assertFalse(requirements.mapped('purchase_order_line_id'))

    def test_dynamic_matrix_navigation_and_current_cabinet_quantities(self):
        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        before = order.sab_material_matrix_html
        self.assertIn('UV1', before)
        self.assertIn('UV2', before)
        self.assertIn('UV3', before)
        self.assertIn('18', before)
        self.assertIn('180.00', before)
        cabinets[0].line_ids.quantity = 9
        cabinets[2].line_ids.odoo_product_id = self.replacement.odoo_product_id
        after = order.sab_material_matrix_html
        self.assertIn('Material B', after)
        self.assertIn('102.00', after)
        self.assertEqual(sum(cabinets.mapped('sab_material_calculated_ek')), 180)
        action = order.action_open_sab_material_matrix()
        self.assertEqual(action['res_id'], order.id)
        self.assertEqual(self.project.action_open_sab_material_matrix()['res_id'], order.id)
        self.assertEqual(cabinets[0].action_sab_matrix_open_bom()['res_id'], cabinets[0].id)
        package = self.package(order, cabinets)
        self.assertIn('UV3', package.sab_material_summary)
        self.assertIn('102.00', package.sab_material_summary)
        self.assertEqual(order.sab_matrix_package_ids, package)
        self.assertEqual(sum(cabinets.mapped('sab_material_calculated_ek')), 180)

        # The matrix and ordinary order use the same sale.order record but
        # different primary forms. Navigation must select the ordinary form
        # explicitly, including after procurement handover.
        before_navigation = order.read(['state', 'amount_total', 'sab_bom_ids'])[0]
        back = order.action_sab_matrix_open_order()
        native_view = self.env.ref('sale.view_order_form')
        self.assertEqual(back['views'], [(native_view.id, 'form')])
        self.assertEqual(back['res_id'], order.id)
        self.assertEqual(back['target'], 'current')
        matrix = order.action_open_sab_material_matrix()
        self.assertNotEqual(back['views'], matrix['views'])
        self.assertEqual(matrix['res_id'], order.id)
        self.assertEqual(order.read(['state', 'amount_total', 'sab_bom_ids'])[0], before_navigation)
        with self.assertRaises(AccessError):
            order.with_user(self.env.ref('base.public_user')).action_sab_matrix_open_order()
        arch = etree.fromstring(order.get_view(view_id=matrix['views'][0][0], view_type='form')['arch'].encode())
        self.assertEqual(len(arch.xpath('//header/button[@name="action_sab_matrix_open_order"]')), 1)

        wizard = self.edit(package.sab_material_group_ids.filtered(
            lambda g: g.odoo_product_id == self.product.odoo_product_id))
        wizard.line_ids.filtered(lambda l: l.cabinet_bom_id == cabinets[1]).quantity = 8
        self.apply(wizard)
        self.assertIn('170.00', order.sab_material_matrix_html)
        self.assertIn('170.00', package.sab_material_summary)
        self.assertEqual(sum(cabinets.mapped('sab_material_calculated_ek')), 180)

    def test_matrix_cost_comparison_keeps_known_technical_reference(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        cabinets[0].line_ids.quantity = 9
        cabinets[0].action_release()
        currency = order.company_id.currency_id.name
        tree = etree.HTML(str(order.sab_material_matrix_html))
        def cost_row(name):
            cells = tree.xpath("//tr[td[1]=$name and td[2]='Verbindlich']/td", name=name)
            self.assertEqual(len(cells), 9)
            return [''.join(cell.itertext()) for cell in cells]
        self.assertEqual(cost_row('UV1')[2:], [
            '60.00 ' + currency, '90.00 ' + currency, '+30.00 ' + currency,
            '90.00 ' + currency, '+0.00 ' + currency, '+50.00 %', '+0.00 %'])
        self.assertEqual(cost_row('UV2')[5:], ['Nicht erfasst', 'Nicht erfasst', '+0.00 %', 'Nicht erfasst'])
        percent_cells = tree.xpath("//tr[td[1]='UV1' and td[2]='Verbindlich']/td[position() >= 8]")
        self.assertEqual(percent_cells[0].xpath('./span/@class'),
                         ['text-danger sab_matrix_percent_delta'])
        self.assertFalse(percent_cells[1].xpath('./span'))
        unknown_cell = tree.xpath("//tr[td[1]='UV2' and td[2]='Verbindlich']/td[9]")[0]
        self.assertFalse(unknown_cell.xpath('./span'))
        self.assertEqual(cost_row('Gesamt')[2:], [
            '120.00 ' + currency, '150.00 ' + currency, '+30.00 ' + currency,
            'Nicht erfasst', 'Nicht erfasst', '+25.00 %', 'Nicht erfasst'])

    def test_matrix_scope_costs_after_purchase_changes(self):
        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        cabinets[0].line_ids.quantity = 9
        cabinets[2].line_ids.odoo_product_id = self.replacement.odoo_product_id
        package = self.package(order, cabinets)
        wizard = self.edit(package.sab_material_group_ids.filtered(
            lambda g: g.odoo_product_id == self.product.odoo_product_id))
        wizard.line_ids.filtered(lambda l: l.cabinet_bom_id == cabinets[1]).quantity = 8
        self.apply(wizard)
        currency = order.company_id.currency_id.name
        for markup in (order.sab_material_matrix_html, package.sab_material_summary):
            tree = etree.HTML(str(markup))
            cells = tree.xpath("//tr[td[1]='Gesamt' and td[2]='Verbindlich']/td")
            self.assertEqual([''.join(cell.itertext()) for cell in cells[2:]], [
                '180.00 ' + currency, '272.00 ' + currency, '+92.00 ' + currency,
                '252.00 ' + currency, '+20.00 ' + currency, '+51.11 %', '+7.94 %'])
            table = tree.xpath("//table[thead/tr/th='Materialschlüssel']")[0]
            detail = {}
            percentages = {}
            for tr in table.xpath('./tbody/tr'):
                values = [''.join(cell.itertext()) for cell in tr.xpath('./td')]
                detail[(values[0], values[12])] = values[7:12]
                percentages[(values[0], values[12])] = values[13:15]
            original_key = 'odoo:%s:pcs:0' % self.product.odoo_product_id.id
            replacement_key = 'odoo:%s:pcs:0' % self.replacement.odoo_product_id.id
            expected = {
                ('UV1', original_key): ('60.00', '90.00', '+30.00', '90.00', '+0.00'),
                ('UV2', original_key): ('60.00', '80.00', '+20.00', '60.00', '+20.00'),
                ('UV3', original_key): ('60.00', '0.00', '-60.00', '0.00', '+0.00'),
                ('UV3', replacement_key): ('0.00', '102.00', '+102.00', '102.00', '+0.00'),
            }
            self.assertEqual(detail, {key: [v + ' ' + currency for v in values]
                                      for key, values in expected.items()})
            self.assertEqual(percentages, {
                ('UV1', original_key): ['+50.00 %', '+0.00 %'],
                ('UV2', original_key): ['+33.33 %', '+33.33 %'],
                ('UV3', original_key): ['-100.00 %', '–'],
                ('UV3', replacement_key): ['–', '+0.00 %'],
            })
        self.assertEqual(sum(cabinets.mapped('sab_material_calculated_ek')), 180)

    def test_matrix_bmk_is_current_explicit_and_unambiguous(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        lines = cabinets.mapped('line_ids')
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))

        def row(markup):
            table = etree.HTML(str(markup)).xpath("//table[thead/tr/th='Fehlmenge']")[0]
            return dict(zip(table.xpath('./thead/tr/th/text()'),
                            [''.join(cell.itertext()) for cell in table.xpath('./tbody/tr[1]/td')]))

        self.assertEqual(row(order.sab_material_matrix_html)['BMK'], '–')
        lines.write({'sab_bmk': '-Q1'})
        self.assertEqual(row(order.sab_material_matrix_html)['BMK'], '-Q1')
        for cabinet in cabinets:
            audit = cabinet.sab_material_change_ids
            self.assertEqual(len(audit), 1)
            self.assertFalse(audit.before_values[0].get('bmk'))
            self.assertEqual(audit.after_values[0]['bmk'], '-Q1')
            self.assertEqual((audit.before_ek, audit.after_ek), (60, 60))
        cabinets[1].line_ids.write({'sab_bmk': '-Q2'})
        self.assertEqual(row(order.sab_material_matrix_html)['BMK'], 'Nicht eindeutig')
        cabinets[1].line_ids.write({'sab_bmk': False})
        self.assertEqual(row(order.sab_material_matrix_html)['BMK'], 'Nicht eindeutig')
        cabinets[1].line_ids.write({'sab_bmk': '-Q1'})
        package = self.package(order, cabinets)
        for markup in (order.sab_material_matrix_html, package.sab_material_summary):
            current = row(markup)
            self.assertEqual(current['BMK'], '-Q1')
            self.assertEqual((current['UV1'], current['UV2']), ('6', '6'))
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            lines.write({'sab_bmk': '-Q3'})
        self.assertEqual(lines.mapped('sab_bmk'), ['-Q1', '-Q1'])
        arch = etree.fromstring(self.env['sab.project.bom'].get_view(
            view_id=self.env.ref('sab_project.view_sab_project_bom_form').id,
            view_type='form')['arch'].encode())
        fields = arch.xpath("//field[@name='line_ids']/list/field[@name='sab_bmk']")
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0].get('readonly'), "parent.state != 'draft'")
        wizard = self.edit(package.sab_material_group_ids)
        self.assertEqual(wizard.line_ids.mapped('bmk'), ['-Q1', '-Q1'])
        new = self.env['sab.bom.material.edit.line'].new({'wizard_id': wizard.id,
                                                        'cabinet_bom_id': cabinets[0].id})
        self.assertFalse(new.bmk)
        technical = deepcopy(cabinets.mapped('sab_material_release_rows'))
        wizard.line_ids.filtered(lambda line: line.cabinet_bom_id == cabinets[0]).quantity = 9
        self.apply(wizard)
        current = row(package.sab_material_summary)
        self.assertEqual((current['BMK'], current['UV1'], current['UV2']), ('-Q1', '9', '6'))
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_release_rows'), technical)

    def test_matrix_procurement_columns_keep_live_allocation_links(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        self.product.odoo_product_id.default_code = 'MATRIX-A'
        first = self.supplier_product(self.product)
        other_supplier = self.env['sab.supplier'].create({'name': 'Matrix supplier B'})
        second = self.env['sab.supplier.product'].create({
            'supplier_id': other_supplier.id, 'product_id': self.product.id,
            'supplier_article_number': 'MATRIX-B',
            'purchase_price': self.product.fixed_purchase_price,
        })
        cabinets[0].line_ids.supplier_product_id = first
        cabinets[1].line_ids.supplier_product_id = second

        def matrix_row(markup):
            tree = etree.HTML(str(markup))
            table = tree.xpath("//table[thead/tr/th='Fehlmenge']")[0]
            headers = table.xpath('./thead/tr/th/text()')
            values = [''.join(cell.itertext()) for cell in table.xpath('./tbody/tr[1]/td')]
            self.assertEqual(len(values), len(headers))
            return dict(zip(headers, values))

        before = matrix_row(order.sab_material_matrix_html)
        self.assertEqual(before['Artikelnummer'], 'MATRIX-A')
        self.assertEqual(before['Fehlmenge'], 'Nicht erfasst')
        self.assertEqual(before['Bestellung'], '–')
        self.assertEqual(before['Artikel-Ampel'], 'Grün')
        self.assertEqual(before['Lieferant'], '; '.join(sorted([first.supplier_id.name, other_supplier.name])))

        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        reqs = package.purchase_requirement_ids
        self.assertEqual(len(reqs), 2)
        for markup in (order.sab_material_matrix_html, package.sab_material_summary):
            self.assertEqual(matrix_row(markup)['Fehlmenge'], '12')
        # The current rule changes must invalidate both matrices immediately,
        # without modifying the frozen offer or first technical reference.
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        technical = deepcopy(cabinets.mapped('sab_material_release_rows'))
        template = self.product.odoo_product_id.product_tmpl_id
        for signal, maximum, expected in (
                ('yellow', 5, 'Gelb – Bestellgrenze 5 ' + template.uom_id.name),
                ('yellow', 7, 'Gelb – Bestellgrenze 7 ' + template.uom_id.name),
                ('red', 7, 'Rot'), ('green', 7, 'Grün')):
            template.write({'sab_purchase_signal': signal, 'sab_purchase_max_quantity': maximum})
            for markup in (order.sab_material_matrix_html, package.sab_material_summary):
                self.assertEqual(matrix_row(markup)['Artikel-Ampel'], expected)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_release_rows'), technical)

        # Two eligible supplier articles intentionally open the existing choice
        # wizard. Complete that real workflow before checking live order links.
        action = reqs.action_create_purchase_orders()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        self.assertFalse(reqs.mapped('odoo_purchase_line_id'))
        choice = self.env['sab.supplier.choice.wizard'].browse(action['res_id'])
        self.assertEqual(choice.line_ids.mapped('requirement_id'), reqs)
        expected = {cabinets[0].id: first, cabinets[1].id: second}
        for line in choice.line_ids:
            line.supplier_product_id = expected[line.requirement_id.source_cabinet_bom_id.id]
        order_action = choice.action_continue()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        self.assertEqual(len(reqs.mapped('odoo_purchase_order_id')), 2)
        self.assertEqual(set(reqs.mapped('odoo_purchase_order_id.state')), {'draft'})
        self.assertFalse(reqs.mapped('purchase_order_line_id'))
        for req in reqs:
            self.assertEqual(req.supplier_product_id, expected[req.source_cabinet_bom_id.id])
            self.assertEqual(req.odoo_purchase_line_id.product_qty, 6)
        names = sorted(reqs.mapped('odoo_purchase_order_id.name'))
        dates = sorted({
            '%s: %s' % (req.odoo_purchase_order_id.name, req.odoo_purchase_line_id.date_planned.date())
            for req in reqs
        })
        for markup in (order.sab_material_matrix_html, package.sab_material_summary):
            row = matrix_row(markup)
            self.assertEqual(row['Bestellung'], '; '.join(names))
            self.assertEqual(row['Voraussichtlicher Liefertermin'], '; '.join(dates))
            self.assertEqual(row['Fehlmenge'], '12')
            self.assertEqual((row['UV1'], row['UV2']), ('6', '6'))
        self.assertEqual(sum(cabinets.mapped('sab_material_calculated_ek')), 120)

        # Inject a read-time incompatibility in one actual native purchase
        # link; no historic order or stock record is rewritten.
        from odoo.addons.sab_project.models.sab_material_matrix_procurement import (
            collect_procurement_details, procurement_cells,
        )
        bad, good = reqs.sorted('id')
        check_units = type(reqs)._sab_check_stock_uoms

        def check_one(record, *units):
            if record.id == bad.id:
                raise ValidationError('Synthetic incompatible purchase UoM')
            return check_units(record, *units)

        with patch.object(type(reqs), '_sab_check_stock_uoms', new=check_one):
            for lines, cabinet_view in ((package.line_ids, False), (cabinets.line_ids, True)):
                details = collect_procurement_details(lines, package.line_ids, cabinet_view=cabinet_view)
                cells = procurement_cells(lines.ids, details)
                good_order = good.odoo_purchase_order_id.name
                self.assertEqual(cells[4], good_order + '; Nicht erfasst')
                self.assertEqual(cells[3], 'Nicht erfasst')
                self.assertNotIn(bad.odoo_purchase_order_id.name + ':', cells[2])
                self.assertIn(good_order + ':', cells[2])
        self.assertEqual(set(reqs.mapped('odoo_purchase_order_id.state')), {'draft'})



    def test_matrix_excel_export_uses_both_live_views_and_internal_access(self):
        from io import BytesIO
        from openpyxl import load_workbook

        order = self.order(names=('UV1', 'UV3'))
        cabinets = self.cabinets(order)
        self.product.odoo_product_id.default_code = '000123'
        cabinets[0].line_ids.quantity = 9
        package = self.package(order, cabinets)
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        for record, scope in ((order, 'order'), (package, 'package')):
            action = record.action_sab_export_material_matrix()
            self.assertEqual(action['url'], '/sab/material-matrix/%s/%s/xlsx' % (scope, record.id))
            self.assertEqual(action['target'], 'download')
            book = load_workbook(BytesIO(record._sab_matrix_export_content()))
            self.assertEqual(book.sheetnames, ['Material', 'Verteiler-EK', 'Artikel-Verteiler-EK'])
            sheet = book['Material']
            headers = [cell.value for cell in sheet[1]]
            row = dict(zip(headers, (cell.value for cell in sheet[2])))
            self.assertEqual(row['Artikelnummer'], '000123')
            self.assertEqual(row['Gesamtmenge'], 15)
            self.assertEqual(row['UV1'], 9)
            self.assertEqual(row['UV3'], 6)
            self.assertEqual(row['Angebots-EK'], 120)
            self.assertEqual(row['Aktueller EK'], 150)
            self.assertEqual(row['Δ Angebot'], 30)
            self.assertEqual(row['Technik-EK'], 150)
            self.assertEqual(row['Δ Technik'], 0)
            self.assertEqual(row['Δ Angebot (%)'], .25)
            self.assertEqual(row['Δ Technik (%)'], 0)
            for sheet_name, columns in (
                ('Material', ('I', 'K', 'X', 'Y')),
                ('Verteiler-EK', ('E', 'G', 'H', 'I')),
                ('Artikel-Verteiler-EK', ('J', 'L', 'N', 'O')),
            ):
                target = book[sheet_name]
                rules = [r for cf in target.conditional_formatting for r in target.conditional_formatting[cf]]
                self.assertTrue(all(r.type == 'expression' for r in rules))
                self.assertEqual({r.formula[0] for r in rules}, {
                    'AND(ISNUMBER($%s2),$%s2%s0)' % (col, col, op)
                    for col in columns for op in ('>', '<')
                })
            self.assertEqual(row['Fehlmenge'], 'Nicht erfasst')
            self.assertEqual(row['Artikel-Ampel'], 'Grün')
            self.assertEqual(row['Angebotsmenge'], 12)
            self.assertEqual(row['Ø Angebots-EK/Einheit'], 10)
            self.assertEqual(row['Ø aktueller EK/Einheit'], 10)
            self.assertEqual(row['Technikmenge'], 15)
            self.assertEqual(row['Ø Technik-EK/Einheit'], 10)
            detail = book['Artikel-Verteiler-EK']
            amounts = {values[0]: tuple(values[4:12])
                       for values in detail.iter_rows(min_row=2, values_only=True)}
            self.assertEqual(amounts, {'UV1': (6, 9, 9, 60, 90, 30, 90, 0),
                                       'UV3': (6, 6, 6, 60, 60, 0, 60, 0)})
            percentages = {v[0]: tuple(v[13:15]) for v in detail.iter_rows(min_row=2, values_only=True)}
            self.assertEqual(percentages, {'UV1': (.5, 0), 'UV3': (0, 0)})
            with self.assertRaises(AccessError):
                record.with_user(self.env.ref('base.public_user'))._sab_matrix_export_content()
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertFalse(package.purchase_requirement_ids)

    def test_order_matrix_selects_multiple_purchase_packages_without_guessing(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        package_a = self.package(order, cabinets[0])
        package_b = self.package(order, cabinets[1])
        groups = (package_a | package_b).mapped('sab_material_group_ids').filtered('active')
        self.assertEqual(len(groups), 2)
        key = groups[0].material_key
        self.assertEqual(groups.mapped('material_key'), [key, key])
        self.assertIn('#sab-matrix/purchase/0/' + key, str(order.sab_material_matrix_html))
        action = order.action_sab_matrix_cell('purchase', 0, key)
        self.assertEqual(action['res_model'], 'sab.bom.material.group')
        self.assertEqual(action['domain'], [('id', 'in', sorted(groups.ids))])
        assignment = order.action_sab_matrix_cell('supplier', 0, key)
        wizard = self.env[assignment['res_model']].browse(assignment['res_id'])
        self.assertEqual(wizard.state, 'assign')
        self.assertEqual(set(wizard.group_ids.ids), set(groups.ids))
        for cabinet, package in zip(cabinets, (package_a, package_b)):
            action = order.action_sab_matrix_cell('purchase-cabinet', cabinet.id, key)
            self.assertEqual(action['views'], [(self.env.ref('sab_project.sab_material_edit_form').id, 'form')])
            scoped = self.env[action['res_model']].browse(action['res_id'])
            self.assertEqual(scoped.bom_id, package)
            self.assertEqual(scoped.scope_cabinet_id, cabinet)
            self.assertEqual(scoped.available_cabinet_ids, cabinet)
            self.assertEqual(scoped.line_ids.cabinet_bom_id, cabinet)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)

    def test_matrix_direct_technical_review_preserves_scope(self):
        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        foreign = self.cabinets(self.order(names=('Other',)))
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        cabinets[2].line_ids.quantity = 9

        def links():
            return etree.HTML(str(order.sab_material_matrix_html)).xpath(
                '//a[starts-with(@href, "#sab-matrix/review/")]/@href')

        self.assertEqual(links(), ['#sab-matrix/review/%s' % b.id for b in cabinets])
        for invalid in (foreign.id, True, 0, str(cabinets[2].id)):
            with self.assertRaises(ValidationError):
                order.action_sab_matrix_review(invalid)
        with self.assertRaises(AccessError):
            order.with_user(self.env.ref('base.public_user')).action_sab_matrix_review(cabinets[2].id)
        action = order.action_sab_matrix_review(cabinets[2].id)
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['views'], [(self.env.ref('sab_project.sab_material_cost_review_form').id, 'form')])
        review = self.env['sab.bom.material.review'].browse(action['res_id'])
        self.assertEqual(review.bom_id, cabinets[2])
        review.action_confirm()
        self.assertEqual(cabinets.mapped('state'), ['draft', 'draft', 'released'])
        self.assertEqual(cabinets[2].sab_material_release_ek, 90)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(links(), ['#sab-matrix/review/%s' % b.id for b in cabinets[:2]])
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_review(cabinets[2].id)

        def handover_links():
            return etree.HTML(str(order.sab_material_matrix_html)).xpath(
                '//a[starts-with(@href, "#sab-matrix/handover/")]/@href')

        self.assertEqual(handover_links(), ['#sab-matrix/handover/%s' % cabinets[2].id])
        for invalid in (foreign.id, cabinets[0].id, True, 0, str(cabinets[2].id)):
            with self.assertRaises(ValidationError):
                order.action_sab_matrix_handover(invalid)
        with self.assertRaises(AccessError):
            order.with_user(self.env.ref('base.public_user')).action_sab_matrix_handover(cabinets[2].id)
        action = order.action_sab_matrix_handover(cabinets[2].id)
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['views'], [(self.env.ref(
            'sab_project.view_sab_procurement_package_wizard_form').id, 'form')])
        self.assertEqual(action['context']['default_cabinet_bom_ids'], [Command.set(cabinets[2].ids)])
        self.assertFalse(cabinets.mapped('sab_handover_package_id'))
        wizard = self.env['sab.procurement.package.wizard'].with_context(
            **action['context']).create({'order_id': order.id, 'sab_cabinet_first': True,
                                         'cabinet_bom_ids': action['context']['default_cabinet_bom_ids']})
        package = self.env['sab.project.bom'].browse(wizard.action_create_procurement_package()['res_id'])
        self.assertEqual(package.source_cabinet_bom_ids, cabinets[2])
        self.assertEqual(package.line_ids.source_cabinet_line_id, cabinets[2].line_ids)
        self.assertEqual(package.line_ids.quantity, 9)
        self.assertEqual(cabinets[2].sab_material_release_ek, 90)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertFalse(handover_links())
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_handover(cabinets[2].id)

    def _matrix_buyer(self):
        buyer = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SYN Einkauf Matrix', 'login': 'buyer-matrix@example.invalid',
            'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('sab_project.group_sab_purchasing').id])],
        })
        self.assertFalse(buyer.has_group('project.group_project_manager'))
        self.assertFalse(buyer.has_group('sab_project.group_sab_purchase_approver'))
        return buyer

    def test_technical_correction_after_handover_until_buyer_edit(self):
        engineer = self._material_engineer()
        buyer = self._matrix_buyer()
        self.receive(self.product, 20)
        order = self.order()
        cabinets = self.cabinets(order)
        first, second = cabinets
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        requirements = package.purchase_requirement_ids
        req = requirements.filtered(lambda r: r.source_cabinet_bom_id == first)
        other = requirements - req
        self.assertEqual((req.project_reserved_quantity, other.project_reserved_quantity), (6, 6))
        other_rows = second._sab_material_rows()
        other_movements = other.stock_movement_ids
        initial_ek = package.sab_material_handover_ek

        # A buyer viewing the package has not committed any changes.
        matrix = package.with_user(buyer)
        matrix.action_sab_open_buyer_matrix()
        self.assertTrue(package.procurement_acknowledged)
        tech = cabinets.with_user(engineer)
        grid = tech.action_sab_technical_grid()
        self.assertTrue(all(c['correctable'] for c in grid['columns']))
        row, = grid['rows']
        changes = [{'key': row['key'], 'bom_id': first.id, 'line_id': first.line_ids.id, 'qty': 4}]
        review = tech.action_sab_technical_correct(grid['version'], first.id, changes, True)
        self.assertEqual((req.quantity, req.project_reserved_quantity), (6, 6))
        updated = tech.action_sab_technical_correct(grid['version'], first.id, changes, True, review['token'])
        requirements.invalidate_recordset()
        self.assertEqual(package.purchase_release_state, 'released')
        self.assertEqual(package.purchase_requirement_ids, requirements)
        self.assertEqual((first.line_ids.quantity, req.bom_line_id.quantity, req.quantity), (4, 4, 4))
        self.assertEqual((req.project_reserved_quantity, req.quantity_to_order), (4, 0))
        self.assertEqual((other.quantity, other.project_reserved_quantity), (6, 6))
        self.assertEqual(other.stock_movement_ids, other_movements)
        self.assertEqual(second._sab_material_rows(), other_rows)
        self.assertEqual(package.sab_material_handover_ek, initial_ek)
        self.assertEqual(package.sab_material_current_ek, 100)

        # A price-only edit on UV1 closes the entire package, even a pending
        # correction of UV2 whose own materials have not changed.
        pending = [dict(changes[0], bom_id=second.id, line_id=second.line_ids.id)]
        preview = tech.action_sab_technical_correct(updated['version'], second.id, pending, True)
        purchase = matrix.action_sab_buyer_grid()
        edit = [dict(changes[0], line_id=req.bom_line_id.id, price=11)]
        cost = matrix.action_sab_buyer_review(purchase['version'], first.id, edit)
        matrix.action_sab_buyer_apply(purchase['version'], first.id, edit, cost['token'], 'SYN EK UV1', True)
        self.assertEqual(req.unit_purchase_price, 11)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            tech.action_sab_technical_correct(updated['version'], second.id, pending, True, preview['token'])
        locked = tech.action_sab_technical_grid()
        self.assertFalse(any(c['correctable'] for c in locked['columns']))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            tech.action_sab_technical_correct(locked['version'], second.id, pending, True)
        self.assertEqual(second._sab_material_rows(), other_rows)
        self.assertEqual(other.stock_movement_ids, other_movements)
        self.assertFalse(requirements.odoo_purchase_line_id)

    def test_buyer_matrix_corrects_only_reviewed_cabinet(self):
        buyer = self._matrix_buyer()
        order = self.order()
        cabinets = self.cabinets(order)
        first, second = cabinets
        first.line_ids.quantity = 8  # Quoted 6, technically released 8, corrected to 9 below.
        package = self.package(order, cabinets)
        order.action_sab_plan_missing_production()
        self.assertTrue(all(cabinets.production_order_ids.mapped('sab_planned_from_release')))
        package.action_release_for_purchase()
        restrict_sales_access(self, buyer, order)
        matrix = package.with_user(buyer)
        source = package.line_ids.filtered(lambda line: line.source_cabinet_bom_id == first)
        req = package.purchase_requirement_ids.filtered(lambda r: r.bom_line_id == source)
        other = package.purchase_requirement_ids - req
        other.quantity_to_order = 4
        quote = order.sab_calculation_line_ids.read(['quantity', 'recommended_net_price', 'lv_position'])
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        technical = deepcopy(cabinets.mapped('sab_material_release_rows'))
        unchanged = second._sab_material_rows()

        action = matrix.action_sab_open_buyer_matrix()
        self.assertEqual(action['tag'], 'sab_project.buyer_matrix')
        self.assertEqual(action['params']['bom_ids'], [package.id])
        grid = matrix.action_sab_buyer_grid()
        self.assertEqual({col['id'] for col in grid['columns'] if col['correctable']}, set(cabinets.ids))
        row, = grid['rows']
        self.assertEqual((row['offer'], row['current']), (120, 140))
        cell, = row['cells'][str(first.id)]
        self.assertEqual((cell['id'], cell['qty'], cell['price'], cell['editable']), (source.id, 8, 10, True))
        changes = [{'key': row['key'], 'bom_id': first.id, 'line_id': source.id, 'qty': 9, 'price': 11}]
        review = matrix.action_sab_buyer_review(grid['version'], first.id, changes)
        self.assertTrue(review['token'])
        difference, = review['cabinet']['changes']
        self.assertEqual((difference['decision_kind'], difference['decision_key'], difference['extra_qty']),
                         ('quantity', str(source.id), 1))
        decision = dict(bom_id=first.id, key=str(source.id), usage='project_internal')
        reason = 'SYN Preis und Menge UV1 korrigiert'
        for invalid in (None, [], [decision, decision], [dict(decision, usage='project_ntg')],
                        [dict(decision, bom_id=second.id)], [dict(decision, key=str(other.bom_line_id.id))],
                        [dict(decision, extra_qty=9)]):
            with self.assertRaises(ValidationError):
                matrix.action_sab_buyer_apply(grid['version'], first.id, changes, review['token'], reason, True, invalid)
        for confirm, note in ((False, reason), (True, '  ')):
            with self.assertRaises(ValidationError):
                matrix.action_sab_buyer_apply(grid['version'], first.id, changes, review['token'], note, confirm, [decision])
        with self.assertRaises(ValidationError):
            matrix.action_sab_buyer_apply(grid['version'], first.id, [dict(changes[0], price=15)],
                                         review['token'], reason, True, [decision])
        # A failed transfer must roll back both BOMs, the demand, and the audit log.
        with patch.object(type(matrix), '_sab_add_offer_quantity', autospec=True,
                          side_effect=ValidationError('SYN Übernahme fehlgeschlagen')) as transfer:
            with self.assertRaisesRegex(ValidationError, 'SYN Übernahme'):
                matrix.action_sab_buyer_apply(grid['version'], first.id, changes, review['token'], reason, True,
                                              [dict(decision, usage='project_quantity')])
            transfer.assert_called_once_with(matrix, source, 1)
        self.assertFalse(package.sab_material_change_ids)
        self.assertEqual((req.quantity, req.unit_purchase_price), (8, 10))
        updated = matrix.action_sab_buyer_apply(grid['version'], first.id, changes, review['token'], reason, True,
                                              [decision])
        self.assertIn('Intern', package.sab_material_change_ids.reason)
        self.assertNotEqual(updated['version'], grid['version'])
        changed, = updated['rows']
        self.assertEqual((changed['offer'], changed['current']), (120, 159))
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek,
                          package.sab_material_current_ek), (120, 140, 159))
        for line in (first.line_ids, source, req):
            self.assertEqual((line.quantity, line.unit_purchase_price), (9, 11))
        self.assertEqual(req.quantity_to_order, 9)
        self.assertEqual((other.quantity, other.unit_purchase_price, other.quantity_to_order), (6, 10, 4))
        self.assertEqual(second._sab_material_rows(), unchanged)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_release_rows'), technical)
        self.assertEqual(order.sab_calculation_line_ids.read(['quantity', 'recommended_net_price', 'lv_position']), quote)
        self.assertEqual(package.sab_material_change_ids.changed_by_id, buyer)
        self.assertFalse(package.purchase_requirement_ids.odoo_purchase_line_id)

        # Two more units of this material make one offer unit. The earlier
        # internal increase and new purchase price must not reach the customer.
        increase = [dict(changes[0], qty=11)]
        review = matrix.action_sab_buyer_review(updated['version'], first.id, increase)
        grid = matrix.action_sab_buyer_apply(updated['version'], first.id, increase, review['token'],
                                            'SYN Massenmehrung', True, [dict(decision, usage='project_quantity')])
        revision = order.sab_purchase_ntg_open_review_id
        base = first.line_ids.sab_source_calculation_line_id
        changed = revision.sab_calculation_line_ids.filtered('sab_increase_material_id')
        self.assertEqual((changed.sab_increase_material_id, changed.sab_increase_material_qty), (source, 2))
        self.assertEqual((changed.quantity, changed.unit_recommended_net_price, changed.is_ntg),
                         (4, base.unit_recommended_net_price, False))
        self.assertEqual((base.quantity, req.quantity), (3, 11))
        reduce = [dict(changes[0], qty=6)]
        review = matrix.action_sab_buyer_review(grid['version'], first.id, reduce)
        self.assertNotIn('decision_key', review['cabinet']['changes'][0])
        matrix.action_sab_buyer_apply(grid['version'], first.id, reduce, review['token'],
                                      'SYN Rücknahme Massenmehrung', True)
        self.assertEqual((changed.quantity, req.quantity), (3, 6))
        self.assertFalse(changed.sab_increase_material_id)

    def test_buyer_matrix_adds_reviewed_material_and_fills_empty_cell(self):
        order = self.order()
        cabinets = self.cabinets(order)
        first, second = cabinets
        article = self.supplier_product(self.replacement)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        grid = package.action_sab_buyer_grid()
        row, = grid['rows']
        self.assertEqual(row['offer_unit'], 10)
        hit, = [a for a in package.action_sab_buyer_search(article.supplier_article_number)
                if a['article_id'] == article.id]
        self.assertEqual((hit['number'], hit['unit'], hit['price']), (article.supplier_article_number, 'pcs', 17))
        self.assertIn(hit, package.action_sab_buyer_search(self.replacement.name))
        edit = dict(bom_id=first.id, key=row['key'], line_id=row['cells'][str(first.id)][0]['id'],
                    qty=7, price=10)
        extra = dict(bom_id=first.id, key=hit['key'], line_id=0, article_id=article.id,
                     qty=2, price=16, usage='project_internal')
        for invalid in ([extra, extra], [dict(extra, key=row['key'])], [dict(extra, qty=1.5)],
                        [dict(extra, price=-1)], [dict(extra, usage='stock')], [dict(extra, bom_id=second.id)]):
            with self.assertRaises(ValidationError):
                package.action_sab_buyer_review(grid['version'], first.id, invalid)
        changes = [edit, extra]
        review = package.action_sab_buyer_review(grid['version'], first.id, changes)
        self.assertEqual((review['offer'], review['previous'], review['current']), (120, 120, 162))
        self.assertEqual((review['cabinet']['current'], review['cabinet']['delta']), (102, 42))
        decisions = [dict(bom_id=first.id, key=str(edit['line_id']), usage='project_internal')]
        self.assertNotIn('decision_key', review['cabinet']['changes'][-1])
        self.assertEqual(package.purchase_requirement_ids, original)
        with self.assertRaises(ValidationError):
            package.action_sab_buyer_apply(grid['version'], first.id, [edit, dict(extra, usage='project_ntg')],
                                           review['token'], 'SYN ungeprüfter Nachtrag', True, decisions)
        updated = package.action_sab_buyer_apply(grid['version'], first.id, changes, review['token'],
                                                'SYN zusätzlicher Bedarf UV1', True, decisions)
        added = package.purchase_requirement_ids - original
        self.assertEqual((added.source_cabinet_bom_id, added.quantity, added.unit_purchase_price),
                         (first, 2, 16))
        self.assertEqual(added.bom_line_id.sab_extra_material_usage, 'internal')
        self.assertFalse(order.sab_purchase_ntg_open_review_id)
        self.assertEqual(updated['current'], 162)
        material, = [r for r in updated['rows'] if r['key'] == hit['key']]
        self.assertEqual((material['article_id'], material['article_price']), (article.id, 17))
        self.assertIsNone(material['offer_unit'])
        self.assertNotIn(str(second.id), material['cells'])
        with self.assertRaises(ValidationError):
            package.action_sab_buyer_review(updated['version'], first.id, [extra])
        fill = dict(extra, bom_id=second.id, usage='project_ntg', qty=1, price=17.1234)
        review = package.action_sab_buyer_review(updated['version'], second.id, [fill])
        final = package.action_sab_buyer_apply(updated['version'], second.id, [fill], review['token'],
                                              'SYN Nachtrag UV2', True)
        ntg = package.purchase_requirement_ids - original - added
        self.assertEqual(ntg.source_cabinet_bom_id, second)
        self.assertEqual(ntg.bom_line_id.sab_extra_material_usage, 'ntg')
        self.assertTrue(order.sab_purchase_ntg_open_review_id.sab_purchase_ntg_review)
        self.assertEqual(ntg.bom_line_id.sab_purchase_ntg_revision_id, order.sab_purchase_ntg_open_review_id)
        self.assertEqual((final['offer'], package.sab_material_technical_ek, final['current']), (120, 120, 179.1234))
        for req, cabinet in ((added, first), (ntg, second)):
            source = req.bom_line_id.source_cabinet_line_id
            self.assertIn(source, cabinet.line_ids)
            self.assertEqual(source.odoo_product_id, article.odoo_product_id)
            self.assertEqual((source.quantity, source.unit_purchase_price),
                             (req.quantity, req.unit_purchase_price))
        self.assertEqual(ntg.unit_purchase_price, 17.1234)
        self.assertFalse(package.purchase_requirement_ids.odoo_purchase_line_id)
        self.assertFalse(order.invoice_ids)

    def test_buyer_matrix_rejects_stale_or_locked_allocations(self):
        from odoo import fields

        order = self.order()
        cabinets = self.cabinets(order)
        first, second = cabinets
        first.line_ids.supplier_product_id = self.supplier_product(self.product)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        grid = package.action_sab_buyer_grid()
        row, = grid['rows']
        line = package.line_ids.filtered(lambda l: l.source_cabinet_bom_id == first)
        other = package.line_ids - line
        change = {'key': row['key'], 'bom_id': first.id, 'line_id': line.id, 'qty': 7, 'price': 10}
        # A shared article key does not entitle UV1 to edit UV2's allocation.
        for foreign in (dict(change, line_id=other.id), dict(change, bom_id=second.id)):
            with self.assertRaises(ValidationError):
                package.action_sab_buyer_review(grid['version'], first.id, [foreign])
        review = package.action_sab_buyer_review(grid['version'], first.id, [change])
        concurrent = self.edit(package.sab_material_group_ids)
        concurrent.line_ids.filtered(lambda l: l.package_line_id == line).quantity = 9
        self.apply(concurrent)
        with self.assertRaises(ValidationError):
            package.action_sab_buyer_apply(grid['version'], first.id, [change], review['token'], 'SYN alt', True)
        self.assertEqual((line.quantity, other.quantity), (9, 6))
        req = package.purchase_requirement_ids.filtered(lambda r: r.bom_line_id == line)
        req.action_create_purchase_orders()
        self.assertTrue(req.odoo_purchase_line_id)
        draft = package.action_sab_buyer_grid()
        self.assertTrue(draft['rows'][0]['cells'][str(first.id)][0]['editable'])
        pending = package.action_sab_buyer_review(draft['version'], first.id, [change])
        # Isolate the dispatch guard from the native order state. No message is sent.
        req.odoo_purchase_order_id._sab_dispatch_write({
            'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            package.action_sab_buyer_apply(draft['version'], first.id, [change], pending['token'],
                                           'SYN nach Versand', True)
        locked = package.action_sab_buyer_grid()
        self.assertFalse(locked['rows'][0]['cells'][str(first.id)][0]['editable'])
        with self.assertRaises(ValidationError):
            package.action_sab_buyer_review(locked['version'], first.id, [change])
        self.assertEqual((req.odoo_purchase_line_id.product_qty, line.quantity, other.quantity), (9, 9, 6))
        self.assertEqual(len(package.sab_material_change_ids), 1)

    def test_buyer_matrix_updates_grouped_draft_until_manual_order(self):
        buyer = self._matrix_buyer()
        order = self.order()
        cabinets = self.cabinets(order)
        first, second = cabinets
        article = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': article.id, 'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        reqs = package.purchase_requirement_ids
        unchanged = reqs.filtered(lambda r: r.source_cabinet_bom_id == first)
        target = reqs - unchanged
        reqs.action_create_standard_purchase_orders()
        purchase = reqs.odoo_purchase_order_id.ensure_one()
        reference = purchase.name
        self.assertEqual(purchase.order_line.product_qty, 12)
        self.assertTrue(purchase.order_line.sab_material_allocation_grouped)
        restrict_sales_access(self, buyer, order)
        matrix = package.with_user(buyer)
        grid = matrix.action_sab_buyer_grid()
        row, = grid['rows']
        self.assertTrue(row['cells'][str(second.id)][0]['editable'])
        change = dict(key=row['key'], bom_id=second.id, line_id=target.bom_line_id.id, qty=9, price=10)
        review = matrix.action_sab_buyer_review(grid['version'], second.id, [change])
        self.assertEqual((review['previous'], review['current']), (120, 150))
        self.assertEqual(purchase.order_line.product_qty, 12)
        updated = matrix.action_sab_buyer_apply(grid['version'], second.id, [change], review['token'],
                                              'SYN UV2 mehr Material', True,
                                              [dict(bom_id=second.id, key=str(target.bom_line_id.id),
                                                    usage='project_internal')])
        self.assertEqual(reqs.odoo_purchase_order_id, purchase)
        self.assertEqual(reqs.odoo_purchase_line_id, purchase.order_line)
        self.assertEqual((purchase.order_line.product_qty, purchase.order_line.price_unit), (15, 10))
        self.assertTrue(purchase.order_line._sab_check_persisted_material_allocations())
        self.assertEqual({a.requirement_id.id: a.quantity for a in purchase.order_line._sab_allocation_rows()},
                         {unchanged.id: 6, target.id: 9})
        self.assertEqual((first.line_ids.quantity, second.line_ids.quantity), (6, 9))
        self.assertEqual((unchanged.quantity_to_order, target.quantity_to_order), (6, 9))

        # Different project prices can no longer share one supplier line.
        price = dict(change, price=11)
        review = matrix.action_sab_buyer_review(updated['version'], second.id, [price])
        self.assertNotIn('decision_key', review['cabinet']['changes'][0])
        priced = matrix.action_sab_buyer_apply(updated['version'], second.id, [price], review['token'],
                                             'SYN anderer EK für UV2', True)
        self.assertEqual(review['draft_orders'], [reference])
        self.assertEqual((purchase.name, purchase.state), (reference, 'draft'))
        self.assertEqual(reqs.odoo_purchase_order_id, purchase)
        self.assertEqual(len(purchase.order_line), 2)
        self.assertTrue(purchase.order_line._sab_check_persisted_material_allocations())
        for req, qty, ek in ((unchanged, 6, 10), (target, 9, 11)):
            line = req.odoo_purchase_line_id
            self.assertEqual((line.product_qty, line.price_unit), (qty, ek))
            self.assertEqual(line._sab_material_requirements(), req)
            self.assertEqual((req.quantity, req.unit_purchase_price), (qty, ek))
        self.assertEqual((first.line_ids.unit_purchase_price, second.line_ids.unit_purchase_price), (10, 11))
        self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek,
                          package.sab_material_current_ek), (120, 120, 159))
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or purchase.sab_order_mail_id)

        pending = matrix.action_sab_buyer_review(priced['version'], second.id, [change])
        choice = purchase.action_sab_choose_order()
        self.env[choice['res_model']].browse(choice['res_id']).action_manual()
        self.assertEqual(purchase.state, 'purchase')
        self.assertFalse(purchase.sab_order_mail_id or purchase.sab_order_sent_at)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            matrix.action_sab_buyer_apply(priced['version'], second.id, [change], pending['token'],
                                          'SYN nach Freigabe', True)
        locked = matrix.action_sab_buyer_grid()
        self.assertFalse(any(c['editable'] for cells in locked['rows'][0]['cells'].values() for c in cells))
        self.assertEqual(target.odoo_purchase_line_id.price_unit, 11)

    def _buyer_matrix_extra_fixture(self):
        order = self.order()
        cabinets = self.cabinets(order)
        article = self.supplier_product(self.product)
        addition = self.env['sab.supplier.product'].create({
            'supplier_id': article.supplier_id.id, 'product_id': self.replacement.id,
            'supplier_article_number': 'SYN-MATRIX-EXTRA', 'purchase_price': 17,
        })
        cabinets.line_ids.write({'supplier_product_id': article.id, 'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        original.action_create_standard_purchase_orders()
        return package, cabinets, original, original.odoo_purchase_order_id.ensure_one(), addition

    def test_cabinet_evaluation_approved_ntg_work_types(self):
        self.product.write({'mechanical_time_minutes': 10, 'wiring_time_minutes': 20,
                            'testing_time_minutes': 30})
        order = self.order(names=('UV1', 'UV2'), sab_additional_order_factor=1.2)
        cabinets = self.cabinets(order)
        article = self.supplier_product(self.product)
        cabinets.line_ids.write({'supplier_product_id': article.id, 'unit_purchase_price': 10})
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        original.action_create_standard_purchase_orders()
        purchase = original.odoo_purchase_order_id.ensure_one()
        wizard = self.env['sab.native.stock.extra'].browse(purchase.action_sab_add_material()['res_id'])
        wizard.write({'usage': 'project_ntg', 'package_id': package.id, 'cabinet_id': cabinets[0].id,
                      'article_id': article.id, 'quantity': 6, 'price_unit': 13,
                      'reason': 'SYN NTG Arbeitsartzeiten'})
        wizard.action_add()
        revision = order.sab_purchase_ntg_open_review_id
        source = revision.sab_purchase_ntg_source_ids.ensure_one()
        item = self.env['sab.calculation.item'].create({
            'name': 'SYN NTG Arbeitsartzeiten', 'quotation_text': 'SYN Arbeitsartzeiten',
            'mechanical_factor': 100, 'wiring_factor': 100, 'testing_factor': 100,
            'product_line_ids': [Command.create({'product_id': self.product.id,
                                                  'quantity': 3, 'unit': 'pcs'})]})
        item.product_line_ids.with_context(sab_ntg_source_id=source.id).action_sab_select_purchase_ntg_candidate()
        line = source.sab_purchase_ntg_selected_line_id
        self.assertEqual(line.quantity, 2)
        self.assertEqual((line.unit_mechanical_minutes, line.unit_wiring_minutes,
                          line.unit_testing_minutes), (30, 60, 90))
        original_rows = {row['name']: row for row in order.sudo()._sab_cabinet_evaluation_rows(order.sudo())}
        keys = ('mechanical', 'wiring', 'testing')
        self.assertEqual(tuple(original_rows['UV1']['ntg_' + key] for key in keys), (0, 0, 0))
        self.assertEqual(original_rows['UV1']['ntg_material'], 0)
        revision.write({'sab_purchase_ntg_approval_reference': 'SYN Arbeitsartzeiten beauftragt'})
        revision.action_sab_purchase_ntg_approve_customer()
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        snapshot = deepcopy(revision.sab_purchase_ntg_approved_snapshot)
        rows = {row['name']: row for row in order.sudo()._sab_cabinet_evaluation_rows(order.sudo())}
        self.assertEqual(tuple(rows['UV1']['ntg_' + key] for key in keys), (1, 2, 3))
        self.assertEqual(rows['UV1']['ntg_planned'], 6)
        delta, = snapshot['lines']
        self.assertEqual(delta['material_quantity'], 6)
        expected_ek = order.currency_id.round(delta['material_quantity'] * delta['unit_ek'])
        self.assertGreater(expected_ek, 0)
        self.assertEqual(rows['UV1']['ntg_material'], expected_ek)
        self.assertEqual(rows['UV2']['ntg_material'], 0)
        self.assertEqual(rows['UV1']['material'], original_rows['UV1']['material'])
        self.assertEqual(rows['UV2']['material'], original_rows['UV2']['material'])
        for key in keys:
            self.assertEqual(rows['UV1'][key], original_rows['UV1'][key])
            self.assertEqual(rows['UV1'][key + '_with_ntg'], rows['UV1'][key] + rows['UV1']['ntg_' + key])
            self.assertEqual(rows['UV2']['ntg_' + key], 0)
            self.assertEqual(rows['UV2'][key + '_with_ntg'], rows['UV2'][key])
        order.sudo()._compute_sab_cabinet_evaluation()
        root = etree.HTML(str(order.sudo().sab_cabinet_evaluation_html))
        uv1, = root.xpath('//table[thead/tr/th[6][normalize-space(.)="Ist gebucht"]]/tbody/tr[contains(td[1], "UV1")]')
        for column, hours in ((8, '1.00 h'), (9, '2.00 h'), (10, '3.00 h')):
            self.assertIn('NTG: ' + hours, uv1.xpath('string(td[%s])' % column))
        from odoo.addons.sab_project.models.sab_cabinet_evaluation import _money, _documented_cabinet_material_costs
        material_table, = root.xpath('//table[thead/tr/th[3][normalize-space(.)="Genehmigter NTG-Material-EK"]]')
        uv1_material, = material_table.xpath('./tbody/tr[contains(td[1], "UV1")]')
        self.assertEqual(uv1_material.xpath('string(td[3])'), _money(expected_ek, order.currency_id))
        self.assertEqual(uv1_material.xpath('string(td[4])'),
                         _money(rows['UV1']['material'] + expected_ek, order.currency_id))
        self.assertIn(delta['lv_position'], uv1_material.xpath('string(td[5])'))
        self.assertIn('Noch nicht vergleichbar', uv1_material.xpath('string(td[8])'))
        # A missing price is unknown for the affected cabinet, never a zero material cost.
        broken = deepcopy(snapshot['lines'])
        broken[0]['unit_ek'] = None
        cabinet_ids = order.sab_calculation_line_ids.filtered(lambda row: row.line_type == 'cabinet').ids
        guarded = _documented_cabinet_material_costs(broken, cabinet_ids, order.currency_id)
        self.assertIsNone(guarded[delta['cabinet_origin_id']])
        self.assertEqual(sum(value for value in guarded.values() if value is not None), 0)
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, snapshot)

    def test_cabinet_evaluation_readable_zero_time_and_unassigned_cabinet(self):
        order = self.order().sudo()
        cabinet = self.cabinets(order)[0]
        cabinet.action_release()
        job = self.env['sab.production.order'].sudo().browse(
            cabinet.action_create_production_order()['res_id'])
        step = job.step_ids.sorted('sequence')[0]

        def evaluation():
            rows = order._sab_cabinet_evaluation_rows(order)
            self.assertEqual(len(rows), 2)
            booked = next(row for row in rows if row['production_id'] == job.id)
            unassigned = next(row for row in rows if not row['production_id'])
            self.assertIsNone(unassigned['actual'])
            self.assertIsNone(unassigned['labor'])
            return booked

        row = evaluation()
        self.assertEqual((row['actual'], row['draft'], row['actual_mechanical'],
                          row['actual_wiring'], row['actual_testing'], row['actual_other']),
                         (0, 0, 0, 0, 0, 0))
        self.assertIsNone(row['labor'])
        entry = self.env['sab.time.entry'].sudo().create({
            'name': 'SYN Verteilerauswertung Verdrahtung',
            'project_id': order.sab_project_id.id, 'production_step_id': step.id,
            'activity_type': 'wiring', 'hours': 3, 'hourly_cost': 80,
        })
        row = evaluation()
        self.assertEqual((row['actual'], row['draft']), (0, 3))
        self.assertIsNone(row['labor'])
        entry.action_confirm()
        row = evaluation()
        self.assertEqual((row['actual'], row['draft'], row['actual_wiring'],
                          row['actual_mechanical'], row['actual_testing'], row['actual_other']),
                         (3, 0, 3, 0, 0, 0))

    def test_cabinet_evaluation_project_material_includes_unassigned_lv(self):
        order = self.order().sudo()
        lv = self.env['sale.order'].sudo().create({'partner_id': self.partner.id,
            'sab_project_id': self.project.id, 'sab_calculation_source': 'lv',
            'sab_calculation_line_ids': [Command.create({'calculation_item_id': self.item.id,
                'quantity': 2, 'lv_position': '1.1.1'})]})
        lv.action_sab_release_offer()
        lv.write({'state': 'sale'})
        scope, _notice = order._sab_cabinet_evaluation_orders()
        self.assertEqual(set(scope.ids), {order.id, lv.id})
        rows = order._sab_cabinet_evaluation_rows(scope)
        gaps = order._sab_cabinet_evaluation_gaps(scope)
        planned = order._sab_cabinet_evaluation_project_material(scope, rows, gaps)
        self.assertEqual(planned['material'], 160)
        self.assertEqual(planned['unassigned_material'], 40)
        self.assertEqual(planned['auxiliary'], sum((order | lv).sab_calculation_line_ids.mapped('auxiliary_purchase_total')))
        self.assertEqual(planned['unassigned_auxiliary'], sum(lv.sab_calculation_line_ids.mapped('auxiliary_purchase_total')))
        self.assertEqual(sum(row['material'] for row in rows), 120)
        self.assertIn('nicht vollständig zugeordnet', planned['variance'])
        root = etree.HTML(str(order.sab_cabinet_evaluation_html))
        paragraph, = root.xpath('//p[contains(normalize-space(.), "Projektmaterial gesamt – ursprüngliches Soll / Bestellnachweis")]')
        self.assertIn('Projektweiter Bestell-EK-Vergleich: Nicht vergleichbar', paragraph.xpath('string(.)'))
        # Never turn the selected order into a complete project when scope is partial.
        self.assertIsNone(order._sab_cabinet_evaluation_project_material(order, rows, gaps)['material'])
        with patch('odoo.addons.sab_project.models.sab_cabinet_evaluation._contract_basis',
                   return_value=(0.0, 'review')):
            self.assertIsNone(order._sab_cabinet_evaluation_project_material(scope, rows, gaps)['material'])

    def test_cabinet_evaluation_complete_project_time_comparison(self):
        self.item.additional_time_minutes = 60.0
        order = self.order().sudo()
        planned = order.sab_calculated_hours
        self.assertGreater(planned, 0)
        plan, status = order._sab_cabinet_evaluation_project_time_plan()
        self.assertEqual(plan, planned)
        self.assertIn('dokumentierter NTG', status)
        cabinet = self.cabinets(order)[0]
        cabinet.action_release()
        job = self.env['sab.production.order'].sudo().browse(
            cabinet.action_create_production_order()['res_id'])
        step = job.step_ids.sorted('sequence')[0]
        entries = self.env['sab.time.entry'].sudo()
        entries.create({'name': 'SYN Verteilerzeit', 'project_id': order.sab_project_id.id,
                        'production_step_id': step.id, 'activity_type': 'wiring',
                        'hours': 3, 'hourly_cost': 80}).action_confirm()
        entries.create({'name': 'SYN Projektzeit ohne Verteiler', 'project_id': order.sab_project_id.id,
                        'activity_type': 'engineering', 'hours': 2, 'hourly_cost': 80}).action_confirm()
        entries.create({'name': 'SYN Offene Projektzeit', 'project_id': order.sab_project_id.id,
                        'activity_type': 'engineering', 'hours': 1, 'hourly_cost': 80})
        rows = order._sab_cabinet_evaluation_rows(order)
        self.assertEqual(sum(row['actual'] or 0 for row in rows), 3)
        gaps = order._sab_cabinet_evaluation_project_time_gaps(rows)
        self.assertEqual(gaps['unassigned'], (2, 1))
        self.assertEqual(gaps['total'], (5, 1))
        order.invalidate_recordset(['sab_cabinet_evaluation_html'])
        root = etree.HTML(str(order.sab_cabinet_evaluation_html))
        comparison, = root.xpath('//p[contains(normalize-space(.), "Projektzeit gesamt – Soll / Ist")]')
        content = comparison.xpath('string(.)')
        for value in ('%.2f h' % planned, '5.00 h', '1.00 h', '%+.2f h' % (5 - planned),
                      '%+.1f %%' % (100 * (5 - planned) / planned)):
            self.assertIn(value, content)
        # An unclear contractual basis never produces a misleading project comparison.
        with patch('odoo.addons.sab_project.models.sab_cabinet_evaluation._contract_basis',
                   return_value=(0.0, 'review')):
            self.assertIsNone(order._sab_cabinet_evaluation_project_time_plan()[0])
            order.invalidate_recordset(['sab_cabinet_evaluation_html'])
            root = etree.HTML(str(order.sab_cabinet_evaluation_html))
            comparison, = root.xpath('//p[contains(normalize-space(.), "Projektzeit gesamt – Soll / Ist")]')
            content = comparison.xpath('string(.)')
            self.assertIn('Soll inkl. NTG: Nicht erfasst', content)
            self.assertIn('Ist gebucht: 5.00 h', content)
            self.assertIn('Abweichung: Nicht erfasst', content)

    def test_cabinet_evaluation_shows_technical_material_before_procurement(self):
        order = self.order().sudo()
        cabinets = self.cabinets(order)
        self.assertEqual(len(cabinets), 2)
        rows = order._sab_cabinet_evaluation_rows(order)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row['incomplete'] and row['ordered'] is None
                            and not row['receipt_rows'] for row in rows))
        details = [detail for row in rows for detail in row['pending_rows']]
        self.assertEqual(len(details), 2)
        self.assertTrue(all(detail['required'] == 6 and detail['article'] and detail['unit']
                            and detail['physical'] is None and detail['undisposed'] is None
                            and detail['ordered_value'] is None
                            and 'Technikentwurf' in detail['status'] for detail in details))
        action = order.action_sab_cabinet_evaluation_boms()
        self.assertEqual(action['res_model'], 'sab.project.bom')
        self.assertCountEqual(action['domain'][0][2], cabinets.ids)
        self.assertFalse(action['context']['create'])
        self.assertFalse(action['context']['edit'])
        self.assertFalse(cabinets.mapped('purchase_requirement_ids'))
        self.assertIn('Technikentwurf', order.sab_cabinet_evaluation_html)
        # Releasing only one cabinet must neither hide nor double count the other.
        package = self.package(order, cabinets[:1])
        package.action_release_for_purchase()
        rows = order._sab_cabinet_evaluation_rows(order)
        details = [detail for row in rows for detail in row['pending_rows']]
        self.assertEqual(len(details), 2)
        self.assertEqual(sum('Technikentwurf' in detail['status'] for detail in details), 1)
        self.assertEqual(sum('Noch nicht verbindlich bestellt' in detail['status']
                             for detail in details), 1)
        self.assertEqual(len(package.purchase_requirement_ids), 1)

    def test_cabinet_evaluation_unverified_source_does_not_hide_material(self):
        order = self.order().sudo()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        reqs = package.purchase_requirement_ids
        self.assertEqual(len(reqs), 2)
        self.assertFalse(order._sab_cabinet_evaluation_gaps(order))
        self.assertTrue(all(order._sab_cabinet_requirement_matches_source(
            req.source_cabinet_bom_id, req) for req in reqs))
        # Simulate the existing source check rejecting provenance. Do not write
        # or repair any material, purchase or stock history, even in this test.
        with patch.object(type(reqs), '_sab_check_bom_source',
                          side_effect=ValidationError('SYN Herkunft nicht nachweisbar')):
            rows = order._sab_cabinet_evaluation_rows(order)
            self.assertTrue(all(row['uncertain'] and row['incomplete']
                                and row['ordered'] is None for row in rows))
            details = [detail for row in rows for detail in row['pending_rows']]
            self.assertEqual(len(details), 2)
            self.assertTrue(all(detail['required'] == 6 and detail['physical'] is None
                                and detail['undisposed'] is None for detail in details))
            gaps = order._sab_cabinet_evaluation_gaps(order)
            self.assertCountEqual([gap['reference'] for gap in gaps], reqs.mapped('name'))
            self.assertIn('nicht zugeordnete Projektpositionen',
                          order._sab_cabinet_project_variance(rows, order.company_id.currency_id, gaps))
            order.invalidate_recordset(['sab_cabinet_evaluation_html'])
            html = order.sab_cabinet_evaluation_html
            self.assertIn('nicht zugeordnete Projektpositionen', html)
            self.assertIn('Verteiler gesamt (zugeordnet)', html)
            root = etree.HTML(str(html))
            totals = root.xpath('//table/tbody/tr[td[1][normalize-space(.)="Verteiler gesamt (zugeordnet)"]]')
            expected_headers = ['Bestell-EK Ist', 'Lagerstückzahl', 'Soll inkl. NTG',
                                'Genehmigter NTG-Material-EK']
            self.assertEqual(len(totals), len(expected_headers))
            self.assertTrue(all('Verteiler gesamt (zugeordnet)' == row.xpath('string(td[1])')
                                for row in totals))
            for header in expected_headers:
                tables = root.xpath('//table[thead/tr/th[normalize-space(.)=$header]]',
                                    header=header)
                self.assertEqual(len(tables), 1, header)
                self.assertEqual(len(tables[0].xpath(
                    './tbody/tr[td[1][normalize-space(.)="Verteiler gesamt (zugeordnet)"]]')),
                    1, header)
        self.assertEqual(len(package.purchase_requirement_ids), 2)
        self.assertFalse(reqs.odoo_purchase_line_id)

    def test_cabinet_evaluation_unordered_and_stock_covered_demand(self):
        self.receive(self.product, 6)
        order = self.order().sudo()
        package = self.package(order, self.cabinets(order))
        package.action_release_for_purchase()
        reqs = package.purchase_requirement_ids
        self.assertEqual(len(reqs), 2)
        self.assertEqual(sum(reqs.mapped('project_reserved_quantity')), 6)
        self.assertFalse(reqs.odoo_purchase_line_id)
        rows = order._sab_cabinet_evaluation_rows(order)
        self.assertTrue(all(not row['receipt_rows'] for row in rows))
        details = [detail for row in rows for detail in row['pending_rows']]
        self.assertCountEqual(
            [(detail['required'], detail['physical'], detail['undisposed']) for detail in details],
            [(6, 6, 0), (6, 0, 6)])
        self.assertTrue(all(detail['unit'] and detail['article'] and detail['ordered_value'] is None
                            and detail['received_value'] is None and detail['open_value'] is None
                            for detail in details))
        self.assertTrue(any('Lagergedeckt' in detail['status'] for detail in details))
        self.assertTrue(any('Noch nicht verbindlich bestellt' in detail['status'] for detail in details))
        self.assertIn('Materialdeckung und Bestellnachweise', order.sab_cabinet_evaluation_html)

    def test_cabinet_evaluation_rejects_unproven_stock_cost_summary(self):
        self.receive(self.product, 6)
        order = self.order().sudo()
        package = self.package(order, self.cabinets(order))
        package.action_release_for_purchase()
        reqs = package.purchase_requirement_ids
        self.assertEqual(len(reqs), 2)
        self.assertEqual(sum(reqs.mapped('project_reserved_quantity')), 6)
        self.assertFalse(reqs.odoo_purchase_line_id)
        before = order._sab_cabinet_evaluation_rows(order)
        covered = next(row for row in before if row['pending_rows'][0]['physical'] == 6)
        self.assertEqual(covered['ordered'], 0.0)
        self.assertFalse(covered['uncertain'])
        self.assertFalse(covered['incomplete'])
        # Simulate the real coverage verifier rejecting inconsistent evidence.
        # No stock or purchase history is changed to manufacture this condition.
        with patch('odoo.addons.sab_project.models.sab_cabinet_evaluation._purchase_coverage',
                   side_effect=ValueError('SYN Lagerdeckung nicht nachweisbar')):
            rows = order._sab_cabinet_evaluation_rows(order)
            self.assertTrue(all(row['ordered'] is None and row['uncertain'] and row['incomplete']
                                for row in rows))
            self.assertTrue(all(detail['undisposed'] is None for row in rows
                                for detail in row['pending_rows']))
            # Consumers without detail lists must use the same proof.
            for bom in reqs.source_cabinet_bom_id:
                self.assertEqual(order._sab_cabinet_ordered_ek(bom), (None, True, True))
            order.invalidate_recordset(['sab_cabinet_evaluation_html'])
            self.assertIn('Nicht erfasst (Zuordnung prüfen)', order.sab_cabinet_evaluation_html)
        self.assertFalse(reqs.odoo_purchase_line_id)
        self.assertEqual(sum(reqs.mapped('project_reserved_quantity')), 6)

    def test_cabinet_evaluation_open_order_value_tracks_native_partial_receipt(self):
        from odoo import fields
        package, cabinets, original, purchase, _article = self._buyer_matrix_extra_fixture()
        order = package.order_id.sudo()
        before = order._sab_cabinet_evaluation_rows(order)
        self.assertEqual(len(before), 2)
        self.assertTrue(all(not row['receipt_rows'] and row['ordered'] is None and row['incomplete'] for row in before))
        pending = [detail for row in before for detail in row['pending_rows']]
        self.assertEqual(len(pending), 2)
        self.assertTrue(all(detail['purchase'] == purchase.name and detail['required'] == 6
                            and detail['physical'] == 0 and detail['undisposed'] == 6
                            and detail['ordered_value'] is None and detail['open'] is None
                            and 'nicht verbindlich' in detail['status'] for detail in pending))
        from odoo.addons.sab_project.models.sab_cabinet_evaluation import _purchase_variance_text
        self.assertIn('Noch nicht vergleichbar', _purchase_variance_text(before, order.company_id.currency_id))
        action = order.action_sab_cabinet_evaluation_requirements()
        self.assertEqual(action['res_model'], 'sab.purchase.requirement')
        self.assertEqual(action['view_mode'], 'list')
        self.assertEqual(action['domain'][0][:2], ('id', 'in'))
        self.assertCountEqual(action['domain'][0][2], original.ids)
        self.assertFalse(action['context']['edit'])
        self.assertEqual(action['views'][0][0], self.env.ref('sab_project.view_sab_cabinet_evaluation_requirement_list').id)
        purchase.button_confirm()
        if purchase.state == 'to approve':
            purchase.button_approve()
        self.assertEqual(purchase.state, 'purchase')
        purchase._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})

        def check(received, remaining):
            rows = order._sab_cabinet_evaluation_rows(order)
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(not row['pending_rows'] for row in rows))
            details = [detail for row in rows for detail in row['receipt_rows']]
            self.assertEqual(len(details), 2)
            self.assertTrue(all(detail['purchase'] == purchase.name for detail in details))
            self.assertTrue(all(detail['ordered'] == 6 for detail in details))
            self.assertTrue(all(detail['unit_net'] == 10 for detail in details))
            self.assertTrue(all(detail['ordered_value'] == 60 for detail in details))
            self.assertTrue(all(detail['unit'] for detail in details))
            self.assertAlmostEqual(sum(detail['received_value'] for detail in details), received * 10)
            self.assertAlmostEqual(sum(detail['ordered_value'] for detail in details), 120)
            self.assertTrue(all(detail['open'] == detail['ordered'] - detail['received'] for detail in details))
            self.assertAlmostEqual(sum(detail['received'] for detail in details), received)
            self.assertAlmostEqual(sum(detail['open'] for detail in details), remaining)
            self.assertAlmostEqual(sum(detail['open_value'] for detail in details), remaining * 10)
            self.assertAlmostEqual(sum(row['ordered'] for row in rows), 120)
            self.assertAlmostEqual(sum(row['material'] for row in rows), 120)
            from odoo.addons.sab_project.models.sab_cabinet_evaluation import _open_purchase_value_text
            from odoo.addons.sab_project.models.sab_bom_material_comparison import _money
            currency = order.company_id.currency_id
            self.assertEqual(_purchase_variance_text(rows, currency), _money(0, currency))
            self.assertEqual(_purchase_variance_text(rows, currency, include_ntg=True), _money(0, currency))
            self.assertEqual(_open_purchase_value_text(details, currency, value_key='received_value'),
                             _money(received * 10, currency))
            action = order.action_sab_cabinet_evaluation_requirements()
            self.assertCountEqual(action['domain'][0][2], original.ids)

        check(0, 12)
        # A missing receipt history must not erase the verified purchase price
        # and allocated order value, nor pretend that receipt value is zero.
        from unittest.mock import patch
        with patch('odoo.addons.sab_project.models.sab_cabinet_evaluation._reconciled_native_requirement_quantities',
                   side_effect=ValidationError('SYN Wareneingang nicht eindeutig')):
            rows = order._sab_cabinet_evaluation_rows(order)
            details = [detail for row in rows for detail in row['receipt_rows']]
            self.assertEqual(len(details), 2)
            self.assertTrue(all(detail['unit_net'] == 10 and detail['ordered_value'] == 60
                                and detail['ordered'] == 6 for detail in details))
            self.assertTrue(all(detail['received_value'] is None and detail['received'] is None
                                and detail['open_value'] is None and detail['undisposed'] is None
                                for detail in details))
            self.assertTrue(all(row['incomplete'] for row in rows))
        for qty, received, remaining in ((4, 4, 8), (8, 12, 0)):
            entry = self.env['sab.receipt.entry'].browse(purchase.action_sab_receipt_entry()['res_id'])
            entry.delivery_note = 'SYN-EVALUATION-%s' % qty
            self.assertEqual(len(entry.line_ids), 1)
            entry.line_ids.delivery_qty = qty
            entry.action_book()
            self.env.invalidate_all()
            check(received, remaining)
        # Missing commercial price evidence must not hide a verified receipt
        # quantity or turn a missing purchase price into a zero cost.
        with patch('odoo.addons.sab_project.models.sab_cabinet_evaluation.project_purchase_net_cost',
                   side_effect=ValidationError('SYN EK nicht eindeutig')):
            rows = order._sab_cabinet_evaluation_rows(order)
            details = [detail for row in rows for detail in row['receipt_rows']]
            self.assertEqual(len(details), 2)
            self.assertTrue(all(detail['ordered'] == 6 and detail['received'] == 6
                                and detail['open'] == 0 and detail['undisposed'] == 0
                                and detail['unit'] and 'EK-Nachweis fehlt' in detail['status']
                                for detail in details))
            self.assertTrue(all(detail[key] is None for detail in details
                                for key in ('unit_net', 'ordered_value', 'received_value', 'open_value')))
            self.assertTrue(all(row['ordered'] is None and row['uncertain'] for row in rows))
            order.invalidate_recordset(['sab_cabinet_evaluation_html'])
            self.assertIn('EK-Nachweis fehlt', order.sab_cabinet_evaluation_html)
        self.assertFalse(purchase.invoice_ids)

    def test_buyer_matrix_new_demand_after_issued_order(self):
        package, cabinets, original, purchase, article = self._buyer_matrix_extra_fixture()
        purchase.button_confirm()
        if purchase.state == 'to approve':
            purchase.button_approve()
        self.assertEqual(purchase.state, 'purchase')
        issued = purchase.order_line.ensure_one()
        matrix = package.with_user(self._matrix_buyer())
        grid = matrix.action_sab_buyer_grid()
        row, = grid['rows']
        self.assertTrue(all(c['correctable'] and c['can_add'] for c in grid['columns']))
        # All existing cells stay read-only, including against a forged edit.
        cabinet = cabinets[0]
        cell, = row['cells'][str(cabinet.id)]
        self.assertFalse(cell['editable'])
        self.assertTrue(cell['lockedReason'])
        with self.assertRaises(ValidationError):
            matrix.action_sab_buyer_review(grid['version'], cabinet.id, [
                dict(bom_id=cabinet.id, key=row['key'], line_id=cell['id'], qty=9, price=10)])
        hit, = matrix.action_sab_buyer_search(article.supplier_article_number)
        addition = [dict(bom_id=cabinet.id, key=hit['key'], line_id=0, article_id=article.id,
                         qty=2, price=17, usage='project_internal')]
        review = matrix.action_sab_buyer_review(grid['version'], cabinet.id, addition)
        self.assertFalse(review['draft_orders'])
        grid = matrix.action_sab_buyer_apply(grid['version'], cabinet.id, addition, review['token'],
                                            'SYN Bedarf nach Bestellung', True)
        self.assertEqual(grid['pending_extras'], 1)
        extra = (package.purchase_requirement_ids - original).ensure_one()
        self.assertEqual((extra.quantity_to_order, extra.source_cabinet_bom_id), (2, cabinet))
        self.assertFalse(extra.odoo_purchase_order_id)
        action = package.action_sab_review_order_costs()
        self.env[action['res_model']].browse(action['res_id']).action_order()
        self.assertNotEqual(extra.odoo_purchase_order_id, purchase)
        self.assertEqual(extra.odoo_purchase_order_id.state, 'draft')
        self.assertEqual((purchase.order_line, issued.product_qty), (issued, 12))

    def test_buyer_matrix_revise_grouped_extras(self):
        package, cabinets, original, purchase, article = self._buyer_matrix_extra_fixture()
        buyer = self._matrix_buyer()
        restrict_sales_access(self, buyer, package.order_id)
        matrix = package.with_user(buyer)
        hit, = matrix.action_sab_buyer_search(article.supplier_article_number)
        grid = matrix.action_sab_buyer_grid()
        for cabinet, usage in zip(cabinets, ('project_internal', 'project_ntg'), strict=True):
            change = [dict(bom_id=cabinet.id, key=hit['key'], line_id=0, article_id=article.id,
                           qty=2, price=17, usage=usage)]
            review = matrix.action_sab_buyer_review(grid['version'], cabinet.id, change)
            grid = matrix.action_sab_buyer_apply(grid['version'], cabinet.id, change, review['token'],
                                                'SYN Zusatzmaterial', True)
        extra = package.purchase_requirement_ids - original
        revision = package.order_id.sab_purchase_ntg_open_review_id
        self.assertEqual(extra.odoo_purchase_line_id.ensure_one().product_qty, 4)
        for cabinet, usage, qty, total in zip(cabinets, ('internal', 'ntg'), (3, 5), (5, 8), strict=True):
            row, = [r for r in grid['rows'] if r['key'] == hit['key']]
            cell, = row['cells'][str(cabinet.id)]
            self.assertTrue(cell['editable'])
            self.assertFalse(cell['lockedReason'])
            change = [dict(bom_id=cabinet.id, key=hit['key'], line_id=cell['id'], qty=qty, price=17)]
            review = matrix.action_sab_buyer_review(grid['version'], cabinet.id, change)
            self.assertEqual(review['draft_orders'], [purchase.name])
            self.assertNotIn('decision_key', review['cabinet']['changes'][0])
            grid = matrix.action_sab_buyer_apply(grid['version'], cabinet.id, change, review['token'],
                                                'SYN Mehrmenge mit gleicher Verwendung', True)
            req = extra.filtered(lambda r: r.source_cabinet_bom_id == cabinet)
            self.assertEqual(req.bom_line_id.sab_extra_material_usage, usage)
            self.assertEqual((req.quantity, req.bom_line_id.source_cabinet_line_id.quantity), (qty, qty))
            self.assertEqual(extra.odoo_purchase_line_id.ensure_one().product_qty, total)
            self.assertEqual(extra.odoo_purchase_order_id, purchase)
            self.assertEqual(original.odoo_purchase_line_id.product_qty, 12)
        self.assertEqual(package.order_id.sab_purchase_ntg_open_review_id, revision)
        self.assertEqual(revision.sab_purchase_ntg_source_ids, extra.bom_line_id.filtered(
            lambda l: l.sab_extra_material_usage == 'ntg'))
        self.assertEqual(purchase.state, 'draft')
        self.assertFalse(purchase.sab_order_sent_at or purchase.picking_ids or purchase.invoice_ids)

    def test_buyer_matrix_cabinet_lock_reasons(self):
        self.receive(self.product, 12)
        order = self.order()
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        matrix = package.with_user(self._matrix_buyer())
        self.assertTrue(all(c['correctable'] for c in matrix.action_sab_buyer_grid()['columns']))
        package.action_sab_start_prepick()
        grid = matrix.action_sab_buyer_grid()
        for col in grid['columns']:
            self.assertFalse(col['correctable'] or col['can_add'])
            self.assertIn('Vorkommissionierung', col['correctionBlockedReason'])
            cell, = grid['rows'][0]['cells'][str(col['id'])]
            self.assertFalse(cell['editable'])
            self.assertEqual(cell['lockedReason'], col['correctionBlockedReason'])
        with self.assertRaises(ValidationError):
            matrix.action_sab_buyer_search('SYN')

    def test_buyer_matrix_extra_stock_and_draft_coverage(self):
        from odoo import fields

        package, cabinets, original, purchase, article = self._buyer_matrix_extra_fixture()
        # Two cabinets need two of the same extra each. One is already in stock.
        product = article.odoo_product_id
        location = purchase.picking_type_id.warehouse_id.lot_stock_id
        self.receive(self.replacement, 1)
        self.env['stock.quant']._update_available_quantity(product, location, 1)
        matrix = package.with_user(self._matrix_buyer())
        hit, = matrix.action_sab_buyer_search(article.supplier_article_number)
        for cabinet, usage in zip(cabinets, ('project_internal', 'project_ntg'), strict=True):
            grid = matrix.action_sab_buyer_grid()
            changes = [dict(bom_id=cabinet.id, key=hit['key'], line_id=0, article_id=article.id,
                            qty=2, price=17, usage=usage)]
            review = matrix.action_sab_buyer_review(grid['version'], cabinet.id, changes)
            self.assertEqual(review['draft_orders'], [purchase.name])
            matrix.action_sab_buyer_apply(grid['version'], cabinet.id, changes, review['token'],
                                          'SYN Zusatzbedarf', True)
            with self.assertRaises(ValidationError):
                matrix.action_sab_buyer_apply(grid['version'], cabinet.id, changes, review['token'],
                                              'SYN wiederholter Klick', True)
        extra = package.purchase_requirement_ids - original
        self.assertEqual(len(extra), 2)
        self.assertEqual(extra.odoo_purchase_order_id, purchase)
        self.assertEqual(extra.source_cabinet_bom_id, cabinets)
        self.assertEqual(sum(extra.mapped('project_reserved_quantity')), 1)
        self.assertEqual(sum(extra.mapped('commissioned_quantity')), 0)
        added_line = extra.odoo_purchase_line_id.ensure_one()
        self.assertEqual(added_line.product_qty, 3)
        self.assertEqual(sorted(added_line._sab_allocation_rows().mapped('quantity')), [1, 2])
        self.assertIn('NTG', added_line.sab_grouped_allocation_summary)
        self.assertIn('Intern', added_line.sab_grouped_allocation_summary)
        self.assertEqual(matrix.action_sab_buyer_grid()['pending_extras'], 0)
        self.assertEqual(purchase.state, 'draft')
        self.assertFalse(purchase.sab_order_sent_at or purchase.picking_ids or purchase.invoice_ids)
        self.assertFalse(package.sab_buy_done)
        with self.assertRaises(ValidationError):
            matrix.action_sab_review_order_costs()
        # Synthetic dispatch marker only. A complete receipt must cover all
        # four demands, and only the subsequent issue consumes the four units.
        purchase.button_confirm()
        if purchase.state == 'to approve':
            purchase.button_approve()
        purchase._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        # The reserved stock unit and one outstanding purchase unit cover
        # the same two-unit demand without counting the later receipt twice.
        evaluated = package.order_id.sudo()._sab_cabinet_evaluation_rows(package.order_id)
        details = [detail for row in evaluated for detail in row['receipt_rows']
                   if detail['article'] == product.display_name]
        self.assertEqual(len(details), 2)
        self.assertCountEqual(
            [(detail['required'], detail['physical'], detail['open'], detail['undisposed'])
             for detail in details], [(2, 1, 1, 0), (2, 0, 2, 0)])
        self.assertTrue(all(not row['incomplete'] for row in evaluated))
        receipt = purchase.picking_ids.filtered(lambda p: p.picking_type_id.code == 'incoming').ensure_one()
        entry_action = receipt.action_sab_open_grouped_receipt()
        entry = self.env[entry_action['res_model']].browse(entry_action['res_id'])
        self.assertEqual(entry.line_ids.filtered(lambda row: row.product_id == product).open_qty, 3)
        receipt.write({'sab_supplier_delivery_note_number': 'SYN-MATRIX', 'sab_supplier_delivery_note_date': fields.Date.today()})
        for move in receipt.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        demands = package.purchase_requirement_ids
        demands.invalidate_recordset()
        self.assertEqual(sum(demands.mapped('shortage_quantity')), 0)
        self.assertEqual(sum(extra.mapped('project_reserved_quantity')), 4)
        evaluated = package.order_id.sudo()._sab_cabinet_evaluation_rows(package.order_id)
        details = [detail for row in evaluated for detail in row['receipt_rows']
                   if detail['article'] == product.display_name]
        self.assertCountEqual(
            [(detail['required'], detail['physical'], detail['open'], detail['undisposed'])
             for detail in details], [(2, 2, 0, 0), (2, 2, 0, 0)])
        self.assertTrue(all(not row['incomplete'] for row in evaluated))
        self.assertEqual(package.sab_material_available_percent, 100)
        self.assertTrue(package.sab_buy_done)
        batch = self.env['sab.commission.batch'].browse(demands.action_sab_prepare_commission_batch()['res_id'])
        batch.action_print()
        batch.action_book()
        self.assertEqual(sum(extra.mapped('project_reserved_quantity')), 0)
        self.assertEqual(sum(extra.mapped('commissioned_quantity')), 4)
        self.assertEqual(product.with_context(location=location.id).qty_available, 0)

    def test_buyer_matrix_prepare_repairs_open_extra(self):
        package, cabinets, original, purchase, article = self._buyer_matrix_extra_fixture()
        wizard = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        wizard.write({'package_usage': 'project_ntg', 'cabinet_id': cabinets[0].id,
                      'article_id': article.id, 'quantity': 4, 'price_unit': 17,
                      'reason': 'SYN alter Zusatzbedarf ohne Bestellposition'})
        wizard.action_add()
        extra = wizard.result_requirement_id
        self.assertFalse(extra.odoo_purchase_line_id)
        extra.with_context(sab_prepare_order_quantity=True).write({'quantity_to_order': 0})
        self.receive(self.replacement, 1)
        self.assertEqual(package.action_sab_buyer_grid()['pending_extras'], 1)
        action = package.action_sab_review_order_costs()
        review = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual([(r['id'], r['base']) for r in review.review_rows], [(extra.id, 3)])
        self.assertIn(purchase.name, review.review_html)
        self.assertFalse(extra.odoo_purchase_line_id)
        with self.env.cr.savepoint() as scope:
            # A previously confirmed supplier order is never extended.
            purchase.button_confirm()
            if purchase.state == 'to approve':
                purchase.button_approve()
            with self.assertRaises(ValidationError):
                review.action_order()
            retry = package.action_sab_review_order_costs()
            self.env[retry['res_model']].browse(retry['res_id']).action_order()
            self.assertNotEqual(extra.odoo_purchase_order_id, purchase)
            self.assertEqual(extra.odoo_purchase_order_id.state, 'draft')
            self.assertEqual(extra.odoo_purchase_line_id.product_qty, 3)
            scope.rollback()
        review.action_order()
        self.assertEqual(extra.odoo_purchase_order_id, purchase)
        self.assertEqual(extra.odoo_purchase_line_id.product_qty, 3)
        self.assertEqual(extra.project_reserved_quantity, 1)
        self.assertEqual(original.odoo_purchase_line_id.product_qty, 12)
        with self.assertRaises(ValidationError):
            review.action_order()
        self.assertEqual(len(purchase.order_line), 2)

    def test_buyer_matrix_edits_draft_ntg_until_calculated(self):
        order = self.order()
        cabinets = self.cabinets(order)
        cabinet = cabinets[1]
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        original = package.purchase_requirement_ids
        article = self.supplier_product(self.replacement)
        hit, = [a for a in package.action_sab_buyer_search(article.supplier_article_number)
                if a['article_id'] == article.id]
        extra = dict(bom_id=cabinet.id, key=hit['key'], line_id=0, article_id=article.id,
                     qty=1, price=17, usage='project_ntg')
        grid = package.action_sab_buyer_grid()
        review = package.action_sab_buyer_review(grid['version'], cabinet.id, [extra])
        package.action_sab_buyer_apply(grid['version'], cabinet.id, [extra], review['token'],
                                      'SYN Nachtrag UV2', True)
        ntg = package.purchase_requirement_ids - original
        ntg.action_create_standard_purchase_orders()
        purchase = ntg.odoo_purchase_order_id
        source = ntg.bom_line_id
        revision = order.sab_purchase_ntg_open_review_id
        self.assertEqual(revision.sab_purchase_ntg_source_ids, source)
        self.assertFalse(source.sab_purchase_ntg_selected_line_id)
        buyer = self._matrix_buyer()
        restrict_sales_access(self, buyer, order)
        matrix = package.with_user(buyer)
        draft = matrix.action_sab_buyer_grid()

        def editable(current):
            row, = [r for r in current['rows'] if r['key'] == hit['key']]
            return row['cells'][str(cabinet.id)][0]['editable']

        self.assertTrue(editable(draft))
        change = dict(bom_id=cabinet.id, key=hit['key'], line_id=source.id, qty=3, price=17)
        # Dropping the last pending supplement must warn purchasing and sales,
        # without cancelling either of their documents behind the user's back.
        with self.env.cr.savepoint() as scope:
            drop = dict(change, qty=0)
            removal = matrix.action_sab_buyer_review(draft['version'], cabinet.id, [drop])
            self.assertTrue(removal['empty_ntg_review'])
            matrix.action_sab_buyer_apply(draft['version'], cabinet.id, [drop], removal['token'],
                                          'SYN Nachtrag entfällt', True)
            self.assertTrue(revision.sab_ntg_empty_draft)
            self.assertTrue(source.sab_material_removed and source.source_cabinet_line_id.sab_material_removed)
            self.assertEqual((revision.state, purchase.state), ('draft', 'draft'))
            self.assertFalse(purchase.order_line)
            scope.rollback()
        self.assertFalse(revision.sab_ntg_empty_draft)
        cost = matrix.action_sab_buyer_review(draft['version'], cabinet.id, [change])
        matrix.action_sab_buyer_apply(draft['version'], cabinet.id, [change], cost['token'],
                                      'SYN Menge für den Nachtrag korrigiert', True)
        self.assertEqual(ntg.odoo_purchase_order_id, purchase)
        self.assertEqual((ntg.quantity, source.quantity, source.source_cabinet_line_id.quantity,
                          purchase.order_line.product_qty), (3, 3, 3, 3))
        self.assertEqual(order.sab_purchase_ntg_open_review_id, revision)
        self.assertEqual(revision.sab_purchase_ntg_source_ids, source)
        candidate = self.env['sab.calculation.item'].create({
            'name': 'SYN NTG UV2', 'quotation_text': 'SYN NTG UV2',
            'product_line_ids': [Command.create({'product_id': self.replacement.id, 'quantity': 1, 'unit': 'pcs'})]})
        candidate.product_line_ids.with_context(sab_ntg_source_id=source.id).action_sab_select_purchase_ntg_candidate()
        selected = source.sab_purchase_ntg_selected_line_id
        self.assertEqual((selected.quantity, selected.unit_material_purchase), (3, 17))
        self.assertEqual(selected.parent_cabinet_id.sab_purchase_ntg_origin_line_id, cabinet.cabinet_line_id)
        locked = matrix.action_sab_buyer_grid()
        self.assertFalse(editable(locked))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            matrix.action_sab_buyer_review(locked['version'], cabinet.id, [dict(change, qty=4)])
        self.assertEqual((selected.quantity, ntg.quantity, purchase.order_line.product_qty), (3, 3, 3))
        self.assertEqual(purchase.state, 'draft')
        self.assertFalse(purchase.picking_ids or purchase.invoice_ids or purchase.sab_order_mail_id)

    def test_purchaser_package_form_excludes_unreadable_production_count(self):
        # The real buyer GUI on .159 failed in web_read before the matrix
        # was rendered: production_order_count accessed an unreadable model.
        buyer = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Material matrix buyer only', 'login': 'sab-material-matrix-buyer-only',
            'company_id': self.env.company.id,
            'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('sab_project.group_sab_purchasing').id,
            ])],
        })
        self.assertTrue(buyer.has_group('sab_project.group_sab_purchasing'))
        for group in ('base.group_system', 'project.group_project_manager',
                      'sab_project.group_sab_employee', 'sab_project.group_sab_purchase_approver'):
            self.assertFalse(buyer.has_group(group))
        order = self.order(names=('UV1',))
        cabinet = self.cabinets(order)
        package = self.package(order, cabinet)
        buyer_package = package.with_user(buyer)
        self.assertFalse(package.purchase_requirement_ids)
        self.assertFalse(buyer_package.search([('id', 'in', (package | cabinet).ids)]))
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            buyer_package.web_read({'name': {}, 'sab_material_summary': {}})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            buyer_package.with_context(sab_open_procurement_matrix=True).action_open_procurement_workspace()
        package.action_release_for_purchase()
        self.assertEqual(buyer_package.search_count([('id', 'in', (package | cabinet).ids)]), 2)
        with self.assertRaises(AccessError):
            self.env['sab.production.order'].with_user(buyer).check_access('read')
        self.assertNotIn('production_order_count', buyer_package.fields_get(['production_order_count']))
        with self.assertRaises(AccessError):
            buyer_package.read(['production_order_count'])
        for kind in ('form', 'list'):
            view = self.env.ref('sab_project.view_sab_project_bom_' + kind)
            arch = etree.fromstring(buyer_package.get_view(
                view_id=view.id, view_type=kind)['arch'].encode())
            self.assertFalse(arch.xpath("//field[@name='production_order_count' or @name='production_order_ids']"))
            self.assertFalse(arch.xpath("//button[@name='action_create_production_order']"))
            if kind == 'form':
                self.assertTrue(arch.xpath("//header/button[@name='action_sab_open_buyer_matrix']"))
                self.assertTrue(arch.xpath("//header/button[@name='action_sab_open_linked_orders']"))
                # Existence and web_read alone did not catch the live .160
                # regression: an ancestor hid the widget for cabinet-first packages.
                widgets = arch.xpath("//field[@name='sab_material_summary']")
                self.assertEqual(len(widgets), 1)
                widget = widgets[0]
                self.assertEqual(widget.get('widget'), 'sab_material_matrix')
                self.assertEqual(widget.get('readonly'), '1')
                group = widget.getparent()
                self.assertEqual(group.get('invisible'), "bom_scope != 'procurement'")
                self.assertEqual(group.get('col'), '1')
                self.assertEqual(group.getparent().tag, 'sheet')
                metadata = arch.xpath("//sheet/group[field[@name='name'] and field[@name='project_id']]")
                self.assertEqual(len(metadata), 1)
                self.assertLess(group.getparent().index(group), group.getparent().index(metadata[0]))
                self.assertEqual(buyer_package.bom_scope, 'procurement')
                self.assertTrue(buyer_package.sab_cabinet_first)
        # Read the actual matrix as this user, not as the fixture administrator.
        data = buyer_package.web_read({'name': {}, 'sab_material_summary': {}})[0]
        key = package.sab_material_group_ids.material_key
        self.assertIn('#sab-matrix/supplier/0/' + key, str(data['sab_material_summary']))
        self.assertIn('#sab-matrix/purchase-cabinet/%s/%s' % (cabinet.id, key),
                      str(data['sab_material_summary']))
        self.assertEqual(package.production_order_count, 0)
        self.assertIn('production_order_count', package.fields_get(['production_order_count']))
        requirement_ids = set(package.purchase_requirement_ids.ids)
        self.assertTrue(requirement_ids)
        direct = buyer_package.with_context(sab_open_procurement_matrix=True).action_open_procurement_workspace()
        self.assertEqual(direct['res_model'], 'sab.project.bom')
        self.assertEqual(direct['res_id'], package.id)
        self.assertEqual(direct['views'], [(self.env.ref('sab_project.view_sab_project_bom_form').id, 'form')])
        self.assertEqual(set(package.purchase_requirement_ids.ids), requirement_ids)

    def test_matrix_cells_open_exact_technical_originals_and_purchasing_dialogs(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        original = deepcopy(cabinets.mapped('sab_material_baseline'))
        line = cabinets[0].line_ids
        key = material_key(line._sab_material_row())
        tree = etree.HTML(str(order.sab_material_matrix_html))
        href = '#sab-matrix/technical/%s/%s' % (cabinets[0].id, key)
        self.assertEqual(tree.xpath('//a[@href=$href]/text()', href=href), ['6'])
        action = order.action_sab_matrix_cell('technical', cabinets[0].id, key)
        self.assertEqual(action['res_id'], line.id)
        self.assertEqual(action['target'], 'new')
        line.write({'odoo_product_id': self.replacement.odoo_product_id.id})
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical', cabinets[0].id, key)
        action = order.action_sab_matrix_cell('technical', cabinets[2].id, key)
        self.assertEqual(action['res_id'], cabinets[2].line_ids.id)
        cabinets[2].line_ids.quantity = 9
        add = order.action_sab_matrix_add_material()
        self.assertEqual(add['context']['sab_matrix_cabinet_ids'], sorted(cabinets.ids))
        self.assertFalse(add['context']['default_bom_id'])
        # A zero cell offers an explicit creation dialog, never a silent write.
        replacement_key = material_key(line._sab_material_row())
        add_href = '#sab-matrix/technical-add/%s/%s' % (cabinets[1].id, replacement_key)
        self.assertEqual(etree.HTML(str(order.sab_material_matrix_html)).xpath(
            '//a[@href=$href]/text()', href=add_href), ['0'])
        before = cabinets[1].line_ids
        add_cell = order.action_sab_matrix_cell('technical-add', cabinets[1].id, replacement_key)
        context = add_cell['context']
        self.assertEqual(context['sab_matrix_cabinet_ids'], [cabinets[1].id])
        self.assertEqual(context['default_bom_id'], cabinets[1].id)
        self.assertEqual(context['default_odoo_product_id'], self.replacement.odoo_product_id.id)
        self.assertFalse(context['default_product_id'])
        self.assertNotIn('default_unit_purchase_price', context)
        self.assertNotIn('default_sab_lv_position', context)
        self.assertEqual(cabinets[1].line_ids, before)
        new_line = self.env['sab.project.bom.line'].create({
            'bom_id': context['default_bom_id'],
            'odoo_product_id': context['default_odoo_product_id'],
            'unit': context['default_unit'], 'optional': context['default_optional'],
            'quantity': 2,
        })
        self.assertEqual(material_key(new_line._sab_material_row()), replacement_key)
        self.assertEqual(new_line.bom_id, cabinets[1])
        self.assertEqual(new_line.quantity, 2)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-add', cabinets[1].id, replacement_key)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-add', cabinets[1].id, 'odoo:999999999:pcs:0')
        new_line.action_sab_matrix_remove_technical_line()
        self.assertEqual(cabinets[1].line_ids, before)
        added = self.env['sab.project.bom.line'].create({
            'bom_id': cabinets[0].id, 'odoo_product_id': self.product.odoo_product_id.id,
            'quantity': 1, 'unit': 'pcs',
        })
        added.action_sab_matrix_remove_technical_line()
        self.assertFalse(added.exists())
        self.assertEqual(cabinets[1].line_ids.quantity, 6)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), original)
        self.assertTrue(cabinets[0].sab_material_change_ids)
        foreign = self.cabinets(self.order(names=('UV4',)))
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical', foreign.id, key)
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Matrix without roles', 'login': 'sab-matrix-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('technical', cabinets[2].id, key)
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('technical-all', 0, key)
        package = self.package(order, cabinets)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical', cabinets[2].id, key)
        self.assertNotIn('#sab-matrix/technical/', str(order.sab_material_matrix_html))
        self.assertNotIn('#sab-matrix/technical-add/', str(order.sab_material_matrix_html))
        self.assertNotIn('#sab-matrix/technical-all/', str(order.sab_material_matrix_html))
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-all', 0, key)
        group = package.sab_material_group_ids.filtered(lambda g: g.material_key == key)
        self.assertEqual(len(group), 1)
        self.assertIn('#sab-matrix/purchase/0/' + key, str(package.sab_material_summary))
        self.assertIn('#sab-matrix/supplier/0/' + key, str(package.sab_material_summary))
        self.assertIn('#sab-matrix/purchase/0/' + key, str(order.sab_material_matrix_html))
        self.assertIn('#sab-matrix/supplier/0/' + key, str(order.sab_material_matrix_html))
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('purchase', 0, key)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('supplier', 0, 'odoo:999999999:pcs:0')
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('purchase', cabinets[2].id, key)
        assignment = order.action_sab_matrix_cell('supplier', 0, key)
        self.assertEqual(assignment['res_model'], 'sab.supplier.assignment.wizard')
        self.assertEqual(assignment['views'], [(self.env.ref('sab_project.view_sab_supplier_assignment_wizard_form').id, 'form')])
        assignment_wizard = self.env[assignment['res_model']].browse(assignment['res_id'])
        self.assertEqual(assignment_wizard.state, 'assign')
        self.assertEqual(assignment_wizard.group_ids, group)
        edit = order.action_sab_matrix_cell('purchase', 0, key)
        self.assertEqual(edit['views'], [(self.env.ref('sab_project.sab_material_edit_form').id, 'form')])
        wizard = self.env['sab.bom.material.edit'].browse(edit['res_id'])
        self.assertEqual(wizard.group_id, group)
        wizard.reason = 'Matrix: UV3 korrigiert'
        wizard.line_ids.filtered(lambda l: l.cabinet_bom_id == cabinets[2]).quantity = 8
        self.apply(wizard)
        self.assertEqual(cabinets[2].line_ids.quantity, 8)
        self.assertEqual(cabinets[1].line_ids.quantity, 6)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), original)
        href = '#sab-matrix/purchase-cabinet/%s/%s' % (cabinets[1].id, key)
        for record, field in ((order, 'sab_material_matrix_html'), (package, 'sab_material_summary')):
            self.assertEqual(etree.HTML(str(record[field])).xpath('//a[@href=$href]/text()', href=href), ['6'])
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('purchase-cabinet', cabinets[1].id, key)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('purchase-cabinet', foreign.id, key)
        scoped_action = package.action_sab_matrix_cell('purchase-cabinet', cabinets[1].id, key)
        scoped = self.env[scoped_action['res_model']].browse(scoped_action['res_id'])
        self.assertEqual(scoped.available_cabinet_ids, cabinets[1])
        self.assertEqual(scoped.line_ids.cabinet_bom_id, cabinets[1])
        with self.assertRaises(ValidationError):
            scoped.write({'scope_cabinet_id': cabinets[2].id})
        technical = deepcopy(cabinets.mapped('sab_material_release_rows'))
        scoped.reason = 'Matrix: nur UV2'
        scoped.line_ids.quantity = 7
        self.assertTrue(scoped.preview_valid)
        self.assertAlmostEqual(scoped.preview_total_ek,
                               scoped.current_total_ek + scoped.line_ids.unit_purchase_price)
        self.assertAlmostEqual(scoped.offer_delta_ek, scoped.preview_total_ek - scoped.base_ek)
        self.assertAlmostEqual(scoped.technical_delta_ek, scoped.preview_total_ek - scoped.technical_ek)
        self.apply(scoped)
        self.assertEqual(cabinets[1].line_ids.quantity, 7)
        self.assertEqual(cabinets[2].line_ids.quantity, 8)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), original)
        self.assertEqual(cabinets.mapped('sab_material_release_rows'), technical)
        forged_action = order.action_sab_matrix_cell('purchase-cabinet', cabinets[1].id, key)
        forged = self.env[forged_action['res_model']].browse(forged_action['res_id'])
        forged.reason = 'Scope darf nicht erweitert werden'
        forged.line_ids.cabinet_bom_id = cabinets[2]
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.apply(forged)
        forged.line_ids.cabinet_bom_id = cabinets[1]
        forged.write({'line_ids': [Command.create({
            'cabinet_bom_id': cabinets[2].id, 'odoo_product_id': self.product.odoo_product_id.id,
            'quantity': 1, 'unit': 'pcs', 'unit_purchase_price': 10})]})
        self.assertFalse(forged.preview_valid)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.apply(forged)
        self.assertEqual(cabinets[1].line_ids.quantity, 7)
        self.assertEqual(cabinets[2].line_ids.quantity, 8)
        with self.assertRaises(AccessError):
            package.with_user(user).action_sab_matrix_cell('purchase', 0, key)
        with self.assertRaises(ValidationError):
            package.action_sab_matrix_cell('purchase', cabinets[2].id, key)


    def test_matrix_technical_bulk_quantity_and_price_keep_exact_scope(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        original = deepcopy(cabinets.mapped('sab_material_baseline'))
        cabinets.line_ids.write({'unit_purchase_price': 10})
        cabinets[1].line_ids.write({'odoo_product_id': self.replacement.odoo_product_id.id})
        selected = (cabinets[0] | cabinets[2]).line_ids
        key = material_key(cabinets[0].line_ids._sab_material_row())
        href = '#sab-matrix/technical-all/0/' + key
        self.assertTrue(etree.HTML(str(order.sab_material_matrix_html)).xpath('//a[@href=$href]', href=href))
        action = order.action_sab_matrix_cell('technical-all', 0, key)
        self.assertEqual(action['domain'], [('id', 'in', sorted(selected.ids))])
        self.assertCountEqual(self.env['sab.project.bom.line'].search(action['domain']).ids, selected.ids)
        reversed_lines = self.env['sab.project.bom.line'].browse(list(reversed(selected.ids)))
        reversed_action = order._sab_matrix_technical_action(selected.bom_id, reversed_lines)
        self.assertEqual(reversed_action['domain'], action['domain'])
        self.assertEqual(action['context']['sab_matrix_cabinet_ids'], sorted((cabinets[0] | cabinets[2]).ids))
        self.assertEqual(action['views'][0], (self.env.ref('sab_project.sab_matrix_technical_bulk_list').id, 'list'))
        self.assertIn('multi_edit="1"', self.env.ref('sab_project.sab_matrix_technical_bulk_list').arch_db)
        self.assertFalse(action['context']['create'])
        other_values = (cabinets[1].line_ids.quantity, cabinets[1].line_ids.unit_purchase_price)
        before_revision = {b.id: b.sab_material_revision for b in cabinets}
        before = {b.id: len(b.sab_material_change_ids) for b in cabinets}
        # Native multi-record write, not a second material store.
        selected.write({'quantity': 8, 'unit_purchase_price': 12})
        self.assertEqual(selected.mapped('quantity'), [8, 8])
        self.assertEqual(selected.mapped('unit_purchase_price'), [12, 12])
        self.assertEqual((cabinets[1].line_ids.quantity, cabinets[1].line_ids.unit_purchase_price), other_values)
        for cabinet in (cabinets[0] | cabinets[2]):
            self.assertEqual(cabinet.sab_material_revision, before_revision[cabinet.id] + 1)
            self.assertEqual(len(cabinet.sab_material_change_ids), before[cabinet.id] + 1)
        self.assertEqual(cabinets[1].sab_material_revision, before_revision[cabinets[1].id])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), original)
        tree = etree.HTML(str(order.sab_material_matrix_html))
        for cabinet in (cabinets[0] | cabinets[2]):
            self.assertEqual(tree.xpath('//a[@href=$href]/text()',
                href='#sab-matrix/technical/%s/%s' % (cabinet.id, key)), ['8'])
        for bad in (False, cabinets[0].id):
            with self.assertRaises(ValidationError):
                order.action_sab_matrix_cell('technical-all', bad, key)
        cabinets[2].line_ids.write({'odoo_product_id': self.replacement.odoo_product_id.id})
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-all', 0, key)

    def test_matrix_selected_technical_replacement_preserves_scope_and_basis(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        lines = (cabinets[0] | cabinets[2]).line_ids
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        supplier = self.supplier_product(self.product)
        lines.write({'supplier_product_id': supplier.id, 'unit_purchase_price': 10})
        unchanged = cabinets[1].line_ids._sab_material_row()
        key = material_key(lines[0]._sab_material_row())
        action = order.action_sab_matrix_cell('technical-all', 0, key)
        view = self.env['ir.ui.view'].browse(action['views'][0][0])
        self.assertIn('action_sab_matrix_replace_selected', view.arch_db)

        def open_wizard():
            result = lines.action_sab_matrix_replace_selected()
            self.assertEqual(result['res_model'], 'sab.matrix.technical.replace')
            wizard = self.env[result['res_model']].browse(result['res_id'])
            self.assertEqual(set(wizard.line_ids.ids), set(lines.ids))
            wizard.write({'product_id': self.replacement.odoo_product_id.id,
                          'unit_purchase_price': 17, 'reason': 'Geprüfter Ersatz'})
            return wizard

        stale = open_wizard()
        lines[0].note = 'Zwischenzeitlich geändert'
        with self.assertRaises(ValidationError):
            stale.action_apply()
        self.assertTrue(all(line.supplier_product_id == supplier for line in lines))
        wizard = open_wizard()
        with self.assertRaises(ValidationError):
            wizard.write({'line_ids': [Command.clear()]})
        self.assertTrue(wizard.selected_cost_delta_known)
        self.assertEqual(wizard.selected_cost_before, 120)
        self.assertEqual(wizard.selected_cost_after, 204)
        self.assertEqual(wizard.selected_cost_delta, 84)
        wizard.unit_purchase_price = 0
        self.assertFalse(wizard.selected_cost_after_known)
        self.assertFalse(wizard.selected_cost_delta_known)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        wizard.unit_purchase_price = 17
        self.assertEqual(wizard.selected_cost_delta, 84)
        before = {bom.id: bom.sab_material_revision for bom in cabinets}
        wizard.action_apply()
        self.assertEqual(lines.mapped('odoo_product_id'), self.replacement.odoo_product_id)
        self.assertFalse(lines.mapped('product_id'))
        self.assertFalse(lines.mapped('supplier_product_id'))
        self.assertEqual(lines.mapped('quantity'), [6, 6])
        self.assertEqual(lines.mapped('unit_purchase_price'), [17, 17])
        self.assertEqual(cabinets[1].line_ids._sab_material_row(), unchanged)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        for bom in cabinets[0] | cabinets[2]:
            self.assertEqual(bom.sab_material_revision, before[bom.id] + 1)
            self.assertEqual(bom.sab_material_current_ek, 102)
            self.assertIn('Geprüfter Ersatz', bom.sab_material_change_ids.sorted('id')[-1].reason)
        self.assertEqual(cabinets[1].sab_material_revision, before[cabinets[1].id])
        self.assertEqual(sum(cabinets.mapped('sab_material_current_ek')), 264)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Matrix replacement without roles', 'login': 'sab-matrix-replace-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            lines.with_user(user).action_sab_matrix_replace_selected()
        cabinets[0].action_release()
        with self.assertRaises(ValidationError):
            lines.action_sab_matrix_replace_selected()

    def test_matrix_direct_cabinet_replacement_preserves_other_scopes(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        lines = cabinets.line_ids
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        before = {bom.id: bom.sab_material_revision for bom in cabinets}
        unchanged = [bom.line_ids._sab_material_row() for bom in cabinets[1:]]
        key = material_key(cabinets[0].line_ids._sab_material_row())
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-replace', 0, key)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-replace', cabinets[0].id, 'odoo:999999999:pcs:0')
        foreign = self.cabinets(self.order(names=('Foreign',)))
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-replace', foreign.id, key)
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Direct matrix replacement without roles', 'login': 'sab-direct-matrix-replace-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('technical-replace', cabinets[0].id, key)
        action = order.action_sab_matrix_cell('technical-replace', cabinets[0].id, key)
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['res_model'], 'sab.matrix.technical.replace')
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(wizard.line_ids, cabinets[0].line_ids)
        wizard.write({'product_id': self.replacement.odoo_product_id.id,
                      'unit_purchase_price': 17, 'reason': 'Direkter Austausch UV1'})
        self.assertEqual((wizard.selected_cost_before, wizard.selected_cost_after,
                          wizard.selected_cost_delta), (60, 102, 42))
        wizard.action_apply()
        self.assertEqual(cabinets[0].line_ids.odoo_product_id, self.replacement.odoo_product_id)
        self.assertEqual(cabinets[0].line_ids.quantity, 6)
        self.assertEqual([bom.line_ids._sab_material_row() for bom in cabinets[1:]], unchanged)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [102, 60, 60])
        self.assertEqual([bom.sab_material_revision - before[bom.id] for bom in cabinets], [1, 0, 0])
        self.assertIn('Direkter Austausch UV1', cabinets[0].sab_material_change_ids.sorted('id')[-1].reason)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-replace', cabinets[0].id, key)
        cabinets[1].action_release()
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-replace', cabinets[1].id, key)

    def test_matrix_direct_cabinet_removal_preserves_other_scopes(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        lines = cabinets[0].line_ids
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        unchanged = [bom.line_ids._sab_material_row() for bom in cabinets[1:]]
        key = material_key(lines._sab_material_row())
        for bad in (0, False):
            with self.assertRaises(ValidationError):
                order.action_sab_matrix_cell('technical-remove', bad, key)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-remove', cabinets[0].id, 'odoo:999999999:pcs:0')
        foreign = self.cabinets(self.order(names=('Foreign',)))
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-remove', foreign.id, key)
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Direct matrix removal without roles', 'login': 'sab-direct-matrix-remove-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('technical-remove', cabinets[0].id, key)

        def open_removal():
            action = order.action_sab_matrix_cell('technical-remove', cabinets[0].id, key)
            self.assertEqual(action['target'], 'new')
            self.assertEqual(action['res_model'], 'sab.matrix.technical.replace')
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertEqual(wizard.operation, 'remove')
            self.assertEqual(wizard.line_ids, lines)
            self.assertEqual((wizard.selected_cost_before, wizard.selected_cost_after,
                              wizard.selected_cost_delta), (60, 0, -60))
            return wizard

        stale = open_removal()
        stale.write({'reason': 'Nicht benötigt', 'confirm_removal': True})
        lines.note = 'Zwischenzeitlich geändert'
        with self.assertRaises(ValidationError):
            stale.action_apply()
        wizard = open_removal()
        wizard.reason = 'Direkt aus UV1 entfernt'
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        wizard.confirm_removal = True
        before = {bom.id: bom.sab_material_revision for bom in cabinets}
        wizard.action_apply()
        self.assertFalse(lines.exists())
        self.assertFalse(cabinets[0].line_ids)
        self.assertEqual([bom.line_ids._sab_material_row() for bom in cabinets[1:]], unchanged)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [0, 60, 60])
        self.assertEqual([bom.sab_material_revision - before[bom.id] for bom in cabinets], [1, 0, 0])
        self.assertIn('Direkt aus UV1 entfernt', cabinets[0].sab_material_change_ids.sorted('id')[-1].reason)
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-remove', cabinets[0].id, key)
        cabinets[1].action_release()
        with self.assertRaises(ValidationError):
            order.action_sab_matrix_cell('technical-remove', cabinets[1].id, key)
        with self.assertRaises(ValidationError):
            cabinets[0].action_release()

    def test_matrix_direct_all_replacement_removal_and_scope_guard(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        original = cabinets[0].line_ids.odoo_product_id
        key = material_key(cabinets[0].line_ids._sab_material_row())
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        cabinets[2].action_release()
        unchanged = cabinets[2].line_ids._sab_material_row()
        revision = cabinets.mapped('sab_material_revision')
        selected = (cabinets[0] | cabinets[1]).line_ids
        for kind in ('technical-replace-all', 'technical-remove-all'):
            with self.assertRaises(ValidationError):
                order.action_sab_matrix_cell(kind, cabinets[0].id, key)
            with self.assertRaises(ValidationError):
                order.action_sab_matrix_cell(kind, 0, 'odoo:999999999:pcs:0')
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Direct matrix all without roles', 'login': 'sab-direct-matrix-all-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('technical-replace-all', 0, key)
        action = order.action_sab_matrix_cell('technical-replace-all', 0, key)
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(set(wizard.line_ids.ids), set(selected.ids))
        self.assertEqual(wizard.matrix_scope, {'order_id': order.id, 'cabinet_id': 0, 'key': key})
        self.assertEqual(wizard.selected_cost_before, 120)
        with self.assertRaises(ValidationError):
            wizard.write({'matrix_scope': False})
        with self.assertRaises(ValidationError):
            self.env[wizard._name].create({'matrix_scope': {}})
        with self.assertRaises(ValidationError):
            self.env[wizard._name].with_context(default_matrix_scope={}).create({})
        wizard.write({'product_id': self.replacement.odoo_product_id.id,
                      'unit_purchase_price': 17, 'reason': 'Ersatz in allen bearbeitbaren Verteilern'})
        self.assertEqual((wizard.selected_cost_after, wizard.selected_cost_delta), (204, 84))
        currency = order.company_id.currency_id.name

        def cost_cells(record, label='Gesamt'):
            tree = etree.HTML(str(record.projected_cost_html))
            cells = tree.xpath("//tr[td[1]=$label and td[2]='Verbindlich']/td", label=label)
            self.assertEqual(len(cells), 9, str(record.projected_cost_html))
            return [''.join(cell.itertext()).strip() for cell in cells]

        self.assertEqual(cost_cells(wizard)[2:5], ['180.00 ' + currency, '264.00 ' + currency, '+84.00 ' + currency])
        self.assertEqual(cost_cells(wizard, 'UV3')[2:7], ['60.00 ' + currency, '60.00 ' + currency,
            '+0.00 ' + currency, '60.00 ' + currency, '+0.00 ' + currency])
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 60, 60])
        wizard.action_apply()
        self.assertEqual(selected.mapped('odoo_product_id'), self.replacement.odoo_product_id)
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [102, 102, 60])
        self.assertEqual(cabinets[2].line_ids._sab_material_row(), unchanged)
        new_key = material_key(selected[0]._sab_material_row())
        removal_action = order.action_sab_matrix_cell('technical-remove-all', 0, new_key)
        removal = self.env[removal_action['res_model']].browse(removal_action['res_id'])
        self.assertEqual(set(removal.line_ids.ids), set(selected.ids))
        self.assertEqual((removal.selected_cost_before, removal.selected_cost_delta), (204, -204))
        self.assertEqual(cost_cells(removal)[2:5], ['180.00 ' + currency, '60.00 ' + currency, '-120.00 ' + currency])
        self.assertEqual(cost_cells(removal, 'UV1')[2:5], ['60.00 ' + currency, '0.00 ' + currency, '-60.00 ' + currency])
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [102, 102, 60])
        removal.reason = 'Entfall in allen bearbeitbaren Verteilern'
        with self.assertRaises(ValidationError):
            removal.action_apply()
        removal.confirm_removal = True
        removal.action_apply()
        self.assertFalse(selected.exists())
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [0, 0, 60])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets[2].line_ids._sab_material_row(), unchanged)
        self.assertEqual(cabinets[2].line_ids.odoo_product_id, original)
        self.assertEqual(cabinets[2].sab_material_release_ek, 60)
        self.assertEqual([b.sab_material_revision - rev for b, rev in zip(cabinets, revision)], [2, 2, 0])

    def test_matrix_direct_all_rejects_new_matching_scope(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        selected = (cabinets[0] | cabinets[1]).line_ids
        original = selected[0].odoo_product_id
        key = material_key(selected[0]._sab_material_row())
        third = cabinets[2].line_ids
        third.write({'odoo_product_id': self.replacement.odoo_product_id.id, 'product_id': False,
                     'supplier_product_id': False, 'unit_purchase_price': 17})
        action = order.action_sab_matrix_cell('technical-remove-all', 0, key)
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(set(wizard.line_ids.ids), set(selected.ids))
        wizard.write({'reason': 'Veraltete Gesamtauswahl', 'confirm_removal': True})
        before = [line._sab_material_row() for line in selected]
        third.write({'odoo_product_id': original.id, 'product_id': False,
                     'supplier_product_id': False, 'unit_purchase_price': 10})
        self.assertIn('Verteilerumfang wurde geändert', str(wizard.projected_cost_html))
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual([line._sab_material_row() for line in selected], before)
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 60, 60])

    def test_matrix_direct_quantity_scopes_and_basis(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        key = material_key(cabinets[0].line_ids._sab_material_row())
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        cabinets[2].action_release()
        unchanged = cabinets[2].line_ids._sab_material_row()
        revision = cabinets.mapped('sab_material_revision')
        selected = (cabinets[0] | cabinets[1]).line_ids

        for kind, cabinet_id in (('technical-quantity', 0),
                                 ('technical-quantity-all', cabinets[0].id),
                                 ('technical-quantity', cabinets[2].id)):
            with self.assertRaises(ValidationError):
                order.action_sab_matrix_cell(kind, cabinet_id, key)
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Direct matrix quantity without roles', 'login': 'sab-direct-matrix-qty-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_cell('technical-quantity', cabinets[0].id, key)

        def open_quantity(kind, cabinet_id, lines, quantity):
            action = order.action_sab_matrix_cell(kind, cabinet_id, key)
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertEqual(wizard.operation, 'quantity')
            self.assertEqual(set(wizard.line_ids.ids), set(lines.ids))
            self.assertEqual(wizard.matrix_scope, {'order_id': order.id, 'cabinet_id': cabinet_id, 'key': key})
            wizard.write({'new_quantity': quantity, 'reason': 'Direkte technische Mengenänderung'})
            return wizard

        single = open_quantity('technical-quantity', cabinets[0].id, cabinets[0].line_ids, 8)
        self.assertEqual((single.selected_cost_before, single.selected_cost_after, single.selected_cost_delta),
                         (60, 80, 20))
        with self.assertRaises(ValidationError):
            single.action_apply()
        single.confirm_quantity = True
        single.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [80, 60, 60])

        stale = open_quantity('technical-quantity-all', 0, selected, 9)
        stale.confirm_quantity = True
        cabinets[1].line_ids.note = 'Zwischenzeitlich geändert'
        with self.assertRaises(ValidationError):
            stale.action_apply()
        all_wizard = open_quantity('technical-quantity-all', 0, selected, 9)
        self.assertEqual((all_wizard.selected_cost_before, all_wizard.selected_cost_after,
                          all_wizard.selected_cost_delta), (140, 180, 40))
        # Onchange has virtual form records. The projection uses durable source
        # identities and the unsaved quantity, preserving the original offer.
        pseudo = all_wizard.new({'new_quantity': 10}, origin=all_wizard)
        currency = order.company_id.currency_id.name

        def projected_total():
            tree = etree.HTML(str(pseudo.projected_cost_html))
            cells = tree.xpath("//tr[td[1]='Gesamt' and td[2]='Verbindlich']/td")
            self.assertEqual(len(cells), 9, str(pseudo.projected_cost_html))
            return [''.join(cell.itertext()).strip() for cell in cells]

        self.assertEqual(projected_total()[2:5], ['180.00 ' + currency, '260.00 ' + currency, '+80.00 ' + currency])
        pseudo.new_quantity = 9
        self.assertEqual(projected_total()[2:5], ['180.00 ' + currency, '240.00 ' + currency, '+60.00 ' + currency])
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [80, 60, 60])
        all_wizard.confirm_quantity = True
        all_wizard.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [90, 90, 60])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets[2].line_ids._sab_material_row(), unchanged)
        self.assertEqual(cabinets[2].sab_material_release_ek, 60)
        self.assertEqual(cabinets[0].sab_material_revision, revision[0] + 2)
        self.assertEqual(cabinets[2].sab_material_revision, revision[2])
        self.assertIn('Direkte technische Mengenänderung', cabinets[1].sab_material_change_ids.sorted('id')[-1].reason)
        self.assertCountEqual(selected.mapped('quantity'), [9, 9])

    def test_matrix_multiple_material_add_explicit_scope_and_cost(self):
        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        cabinets[1].action_release()
        original = deepcopy(cabinets.mapped('sab_material_baseline'))
        revisions = cabinets.mapped('sab_material_revision')
        action = order.action_sab_matrix_add_multiple()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(action['target'], 'new')
        self.assertEqual(set(wizard.available_cabinet_ids.ids), {cabinets[0].id, cabinets[2].id})
        self.assertFalse(wizard.cabinet_ids)
        # Odoo onchange uses an in-memory copy of the wizard and NewIds
        # for x2many selections. The preview must work before saving.
        pseudo = wizard.new({
            'order_id': order.id,
            'cabinet_ids': [Command.set([cabinets[0].id, cabinets[2].id])],
            'product_id': self.replacement.odoo_product_id.id,
            'quantity': 2, 'unit_purchase_price': 13,
        }, origin=wizard)
        self.assertFalse(pseudo.id)
        self.assertTrue(all(not b.id for b in pseudo.cabinet_ids))
        self.assertTrue(pseudo.preview_known)
        currency = order.company_id.currency_id.name
        def projected_total():
            tree = etree.HTML(str(pseudo.projected_cost_html))
            cells = tree.xpath("//tr[td[1]='Gesamt' and td[2]='Verbindlich']/td")
            self.assertEqual(len(cells), 9, str(pseudo.projected_cost_html))
            return [''.join(cell.itertext()).strip() for cell in cells]
        self.assertEqual(projected_total()[2:5], ['180.00 ' + currency, '232.00 ' + currency, '+52.00 ' + currency])
        pseudo.quantity = 3
        self.assertEqual(projected_total()[2:5], ['180.00 ' + currency, '258.00 ' + currency, '+78.00 ' + currency])
        pseudo.cabinet_ids = [Command.set([cabinets[1].id])]
        self.assertIn('Verteilerauswahl nicht mehr aktuell', str(pseudo.projected_cost_html))
        self.assertFalse(wizard.cabinet_ids)
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 60, 60])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), original)
        wizard.write({'cabinet_ids': [Command.set([cabinets[0].id, cabinets[2].id])],
                      'product_id': self.replacement.odoo_product_id.id, 'quantity': 2,
                      'unit_purchase_price': 13, 'reason': 'Synthetische Sammelergänzung'})
        self.assertTrue(wizard.preview_known)
        self.assertEqual((wizard.preview_each, wizard.preview_total), (26, 52))
        tree = etree.HTML(str(wizard.projected_cost_html))
        currency = order.company_id.currency_id.name
        def cells(label):
            row = tree.xpath("//tr[td[1]=$label and td[2]='Verbindlich']/td", label=label)
            self.assertEqual(len(row), 9)
            return [''.join(cell.itertext()).strip() for cell in row]
        self.assertEqual(cells('UV1')[2:5], ['60.00 ' + currency, '86.00 ' + currency, '+26.00 ' + currency])
        self.assertEqual(cells('UV2')[2:7], ['60.00 ' + currency, '60.00 ' + currency, '+0.00 ' + currency,
                                             '60.00 ' + currency, '+0.00 ' + currency])
        self.assertEqual(cells('UV3')[2:5], ['60.00 ' + currency, '86.00 ' + currency, '+26.00 ' + currency])
        self.assertEqual(cells('Gesamt')[2:5], ['180.00 ' + currency, '232.00 ' + currency, '+52.00 ' + currency])
        self.assertEqual(cells('Gesamt')[5:7], ['Nicht erfasst', 'Nicht erfasst'])
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 60, 60])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), original)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        wizard.confirm_add = True
        wizard.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [86, 60, 86])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), original)
        self.assertEqual(cabinets.mapped('sab_material_revision'), [revisions[0] + 1, revisions[1], revisions[2] + 1])
        self.assertEqual(cabinets[1].sab_material_release_ek, 60)
        for cabinet in (cabinets[0], cabinets[2]):
            added = cabinet.line_ids.filtered(lambda line: line.odoo_product_id == self.replacement.odoo_product_id)
            self.assertEqual(len(added), 1)
            self.assertEqual((added.quantity, added.unit_purchase_price, added.unit), (2, 13, 'pcs'))
            self.assertIn('Synthetische Sammelergänzung', cabinet.sab_material_change_ids.sorted('id')[-1].reason)
        self.assertTrue(wizard.applied)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [86, 60, 86])

    def test_project_matrix_multiple_add_keeps_order_and_cabinet_identity(self):
        first = self.order(names=('UV1', 'UV2'))
        second = self.order(names=('UV1',))
        a = self.cabinets(first)
        b = self.cabinets(second)
        a[1].action_release()
        cabinets = a | b
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        revisions = cabinets.mapped('sab_material_revision')
        action = self.project.action_sab_matrix_add_multiple()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(wizard.project_id, self.project)
        self.assertFalse(wizard.order_id)
        self.assertEqual(set(wizard.available_cabinet_ids.ids), {a[0].id, b.id})
        self.assertFalse(wizard.cabinet_ids)
        selected = a[0] | b
        values = {'cabinet_ids': [Command.set(selected.ids)],
                  'product_id': self.replacement.odoo_product_id.id, 'quantity': 2,
                  'unit_purchase_price': 13, 'reason': 'Projektweite Sammelergänzung'}
        wizard.write(values)
        self.assertEqual(wizard.preview_total, 52)
        tree = etree.HTML(str(wizard.projected_cost_html))
        currency = self.env.company.currency_id.name
        cells = tree.xpath("//tr[td[1]='Gesamt' and td[2]='Verbindlich']/td")
        self.assertEqual([''.join(cell.itertext()).strip() for cell in cells][2:5],
                         ['180.00 ' + currency, '232.00 ' + currency, '+52.00 ' + currency])
        for order in (first, second):
            label = '%s / UV1' % (order.sab_offer_reference or order.name)
            self.assertTrue(tree.xpath("//tr[td[1]=$label]", label=label))
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 60, 60])
        with self.assertRaises(ValidationError):
            wizard.write({'project_id': False})
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        stale_action = self.project.action_sab_matrix_add_multiple()
        stale = self.env[stale_action['res_model']].browse(stale_action['res_id'])
        stale.write(dict(values, confirm_add=True))
        wizard.confirm_add = True
        wizard.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [86, 60, 86])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_revision'),
                         [revisions[0] + 1, revisions[1], revisions[2] + 1])
        self.assertEqual(a[1].sab_material_release_ek, 60)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        with self.assertRaises(ValidationError):
            stale.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [86, 60, 86])

    def test_project_matrix_multiple_add_refuses_foreign_and_unreleased_scope(self):
        a = self.cabinets(self.order(names=('UV1',)))
        b = self.cabinets(self.order(names=('UV1',)))
        other = self.env['project.project'].create({'name': 'Unrelated synthetic project'})
        foreign = self.cabinets(self.order(names=('UV1',), sab_project_id=other.id))
        action = self.project.action_sab_matrix_add_multiple()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.write({'cabinet_ids': [Command.set((a | foreign).ids)],
                      'product_id': self.replacement.odoo_product_id.id, 'quantity': 1,
                      'unit_purchase_price': 13, 'reason': 'Fremder Verteiler', 'confirm_add': True})
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        wizard.write({'cabinet_ids': [Command.set((a | b).ids)], 'confirm_add': True})
        b.action_release()
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual((a.sab_material_current_ek, b.sab_material_current_ek,
                          foreign.sab_material_current_ek), (60, 60, 60))
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Project multi-add without roles', 'login': 'sab-project-multi-add-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            self.project.with_user(user).action_sab_matrix_add_multiple()

    def test_matrix_multiple_material_add_projection_keeps_unknown_existing_costs(self):
        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        # Existing unpriced material is not a saving; the new article's cost is
        # known independently. Do not change any original reference.
        cabinets[1].line_ids.unit_purchase_price = 0
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        action = order.action_sab_matrix_add_multiple()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.write({'cabinet_ids': [Command.set([cabinets[0].id, cabinets[2].id])],
                      'product_id': self.replacement.odoo_product_id.id, 'quantity': 2,
                      'unit_purchase_price': 13, 'reason': 'Synthetische Kostenvorschau'})
        self.assertTrue(wizard.preview_known)
        self.assertEqual(wizard.preview_total, 52)
        tree = etree.HTML(str(wizard.projected_cost_html))
        currency = order.company_id.currency_id.name
        def cells(label):
            row = tree.xpath("//tr[td[1]=$label and td[2]='Verbindlich']/td", label=label)
            self.assertEqual(len(row), 9)
            return [''.join(cell.itertext()).strip() for cell in row]
        self.assertEqual(cells('UV1')[2:5], ['60.00 ' + currency, '86.00 ' + currency, '+26.00 ' + currency])
        self.assertEqual(cells('UV2')[2:5], ['60.00 ' + currency, 'Nicht erfasst', 'Nicht erfasst'])
        self.assertEqual(cells('Gesamt')[2:5], ['180.00 ' + currency, 'Nicht erfasst', 'Nicht erfasst'])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 0, 60])
        wizard.quantity = 3
        tree = etree.HTML(str(wizard.projected_cost_html))
        self.assertEqual(cells('UV1')[2:5], ['60.00 ' + currency, '99.00 ' + currency, '+39.00 ' + currency])

    def test_matrix_multiple_material_add_rejects_stale_or_foreign_scope(self):
        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        foreign = self.cabinets(self.order(names=('UV4',)))
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        def open_wizard(selected):
            action = order.action_sab_matrix_add_multiple()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            wizard.write({'cabinet_ids': [Command.set(selected.ids)],
                          'product_id': self.replacement.odoo_product_id.id, 'quantity': 2,
                          'unit_purchase_price': 13, 'reason': 'Synthetische Scopeprüfung', 'confirm_add': True})
            return wizard
        wizard = open_wizard(cabinets[0] | foreign)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        stale = open_wizard(cabinets[0] | cabinets[2])
        cabinets[2].line_ids.note = 'Zwischenzeitlich geändert'
        with self.assertRaises(ValidationError):
            stale.action_apply()
        duplicate = open_wizard(cabinets[0] | cabinets[2])
        duplicate.write({'product_id': self.product.odoo_product_id.id, 'confirm_add': True})
        with self.assertRaises(ValidationError):
            duplicate.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 60, 60])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(foreign.sab_material_current_ek, 60)
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Matrix multi-add without roles', 'login': 'sab-matrix-multi-add-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_add_multiple()

    def test_matrix_multiple_material_add_product_price_and_unit_scope(self):
        order = self.order(names=('UV1', 'UV2'))
        cabinets = self.cabinets(order)
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        Product = self.env['product.product'].with_company(order.company_id)
        piece = self.env.ref('uom.product_uom_unit')
        metre = self.env.ref('uom.product_uom_meter')
        first = Product.create({'name': 'Synthetic first cost', 'type': 'consu',
                                'uom_id': piece.id, 'standard_price': 17})
        second = Product.create({'name': 'Synthetic second cost', 'type': 'consu',
                                 'uom_id': metre.id, 'standard_price': 13})
        unknown = Product.create({'name': 'Synthetic unknown cost', 'type': 'consu',
                                  'uom_id': piece.id, 'standard_price': 0})
        service = Product.create({'name': 'Synthetic service', 'type': 'service',
                                  'uom_id': piece.id, 'standard_price': 9})
        action = order.action_sab_matrix_add_multiple()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.write({'cabinet_ids': [Command.set(cabinets.ids)], 'product_id': first.id,
                      'quantity': 2, 'reason': 'Synthetische Artikel- und Preisprüfung'})
        self.assertEqual(wizard.unit_purchase_price, 17)
        self.assertEqual(wizard.material_uom_id, piece)
        self.assertEqual(wizard.preview_total, 68)
        wizard.confirm_add = True
        wizard.write({'product_id': second.id, 'confirm_add': True})
        self.assertEqual(wizard.unit_purchase_price, 13)
        self.assertEqual(wizard.material_uom_id, metre)
        self.assertEqual(wizard.preview_total, 52)
        self.assertFalse(wizard.confirm_add)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        wizard.write({'product_id': unknown.id, 'confirm_add': True})
        self.assertEqual(wizard.unit_purchase_price, 0)
        self.assertFalse(wizard.preview_known)
        self.assertFalse(wizard.confirm_add)
        wizard.write({'product_id': service.id, 'unit_purchase_price': 9, 'confirm_add': True})
        self.assertFalse(wizard.material_add_allowed)
        self.assertFalse(wizard.preview_known)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [60, 60])
        wizard.write({'product_id': second.id, 'unit_purchase_price': 15, 'confirm_add': True})
        wizard.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [90, 90])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        for cabinet in cabinets:
            added = cabinet.line_ids.filtered(lambda line: line.odoo_product_id == second)
            self.assertEqual(len(added), 1)
            self.assertEqual((added.quantity, added.unit, added.unit_purchase_price), (2, 'm', 15))

    def test_matrix_selected_technical_quantity_preview_and_apply(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        lines = (cabinets[0] | cabinets[2]).line_ids
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        cabinets[0].line_ids.write({'quantity': 6, 'unit_purchase_price': 10})
        cabinets[2].line_ids.write({'quantity': 2, 'unit_purchase_price': 15})
        unchanged = cabinets[1].line_ids._sab_material_row()
        key = material_key(lines[0]._sab_material_row())
        action = order.action_sab_matrix_cell('technical-all', 0, key)
        self.assertIn('action_sab_matrix_quantity_selected',
                      self.env['ir.ui.view'].browse(action['views'][0][0]).arch_db)
        self.assertIn('action_sab_matrix_quantity_selected',
                      self.env.ref('sab_project.sab_matrix_technical_line_form').arch_db)

        def open_wizard():
            result = lines.action_sab_matrix_quantity_selected()
            wizard = self.env[result['res_model']].browse(result['res_id'])
            self.assertEqual(wizard.operation, 'quantity')
            self.assertEqual(set(wizard.line_ids.ids), set(lines.ids))
            wizard.write({'new_quantity': 8, 'reason': 'Geprüfter Mehrbedarf'})
            return wizard

        stale = open_wizard()
        stale.confirm_quantity = True
        lines[0].note = 'Zwischenzeitlich geändert'
        with self.assertRaises(ValidationError):
            stale.action_apply()
        wizard = open_wizard()
        self.assertEqual(wizard.selected_cost_before, 90)
        self.assertEqual(wizard.selected_cost_after, 200)
        self.assertEqual(wizard.selected_cost_delta, 110)
        self.assertIn('60,0000 → 80,0000', wizard.selected_cabinet_cost_preview)
        self.assertIn('30,0000 → 120,0000', wizard.selected_cabinet_cost_preview)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        wizard.confirm_quantity = True
        before = {bom.id: bom.sab_material_revision for bom in cabinets}
        wizard.action_apply()
        self.assertEqual(lines.mapped('quantity'), [8, 8])
        self.assertCountEqual(lines.mapped('unit_purchase_price'), [10, 15])
        self.assertEqual(cabinets[1].line_ids._sab_material_row(), unchanged)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        for bom, cost in ((cabinets[0], 80), (cabinets[2], 120)):
            self.assertEqual(bom.sab_material_revision, before[bom.id] + 1)
            self.assertEqual(bom.sab_material_current_ek, cost)
            self.assertIn('Geprüfter Mehrbedarf', bom.sab_material_change_ids.sorted('id')[-1].reason)
        self.assertEqual(cabinets[1].sab_material_revision, before[cabinets[1].id])
        tree = etree.HTML(str(order.sab_material_matrix_html))
        for cabinet in (cabinets[0] | cabinets[2]):
            self.assertEqual(tree.xpath('//a[@href=$href]/text()',
                href='#sab-matrix/technical/%s/%s' % (cabinet.id, key)), ['8'])
        with self.assertRaises(ValidationError):
            wizard.action_apply()

    def test_matrix_selected_technical_removal_preserves_scope_and_basis(self):
        from odoo.addons.sab_project.models.sab_material_logic import material_key

        order = self.order(names=('UV1', 'UV2', 'UV3'))
        cabinets = self.cabinets(order)
        lines = (cabinets[0] | cabinets[2]).line_ids
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        unchanged = cabinets[1].line_ids._sab_material_row()
        key = material_key(lines[0]._sab_material_row())
        action = order.action_sab_matrix_cell('technical-all', 0, key)
        view = self.env['ir.ui.view'].browse(action['views'][0][0])
        self.assertIn('action_sab_matrix_remove_selected', view.arch_db)

        def open_wizard():
            result = lines.action_sab_matrix_remove_selected()
            wizard = self.env[result['res_model']].browse(result['res_id'])
            self.assertEqual(wizard.operation, 'remove')
            self.assertEqual(set(wizard.line_ids.ids), set(lines.ids))
            return wizard

        stale = open_wizard()
        stale.write({'reason': 'Nicht benötigt', 'confirm_removal': True})
        lines[0].note = 'Zwischenzeitlich geändert'
        with self.assertRaises(ValidationError):
            stale.action_apply()
        self.assertEqual(len(lines.exists()), 2)
        wizard = open_wizard()
        self.assertEqual(wizard.selected_quantity, 12)
        self.assertTrue(wizard.selected_cost_delta_known)
        self.assertEqual(wizard.selected_cost_before, 120)
        self.assertEqual(wizard.selected_cost_after, 0)
        self.assertEqual(wizard.selected_cost_delta, -120)
        with self.assertRaises(ValidationError):
            wizard.write({'operation': 'replace'})
        wizard.reason = 'Nicht benötigt'
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        wizard.confirm_removal = True
        wizard.reason = ' '
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Matrix removal without roles', 'login': 'sab-matrix-remove-no-roles',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            lines.with_user(user).action_sab_matrix_remove_selected()
        before = {bom.id: bom.sab_material_revision for bom in cabinets}
        wizard.reason = 'Nicht benötigt'
        wizard.action_apply()
        self.assertFalse(lines.exists())
        self.assertFalse((cabinets[0] | cabinets[2]).line_ids)
        self.assertEqual(cabinets[1].line_ids._sab_material_row(), unchanged)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        for bom in cabinets[0] | cabinets[2]:
            self.assertEqual(bom.sab_material_revision, before[bom.id] + 1)
            self.assertEqual(bom.sab_material_current_ek, 0)
            self.assertIn('Nicht benötigt', bom.sab_material_change_ids.sorted('id')[-1].reason)
        self.assertEqual(cabinets[1].sab_material_revision, before[cabinets[1].id])
        self.assertEqual(sum(cabinets.mapped('sab_material_current_ek')), 60)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        with self.assertRaises(ValidationError):
            cabinets[0].action_release()

    def test_project_matrix_bulk_existing_material_quantity_replace_remove(self):
        first = self.cabinets(self.order(names=('UV1', 'UV2')))
        second = self.cabinets(self.order(names=('UV1',)))
        cabinets = first | second
        first[1].action_release()
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        selected = (first[0] | second).line_ids
        action = self.project.action_sab_matrix_project_bulk_edit()
        self.assertEqual(action['domain'], [('id', 'in', sorted(selected.ids))])
        view = self.env['ir.ui.view'].browse(action['views'][0][0])
        self.assertIn('action_sab_matrix_remove_selected', view.arch_db)
        self.assertIn('sab_matrix_order_id', view.arch_db)
        self.assertEqual(action['context']['sab_matrix_project_scope_id'], self.project.id)
        self.assertEqual(set(selected.sab_matrix_order_id.ids), set((first | second).order_id.ids))

        def wizard_for(method):
            result = getattr(selected.with_context(**action['context']), method)()
            wizard = self.env[result['res_model']].browse(result['res_id'])
            self.assertEqual(wizard.matrix_scope['project_id'], self.project.id)
            return wizard

        quantity = wizard_for('action_sab_matrix_quantity_selected')
        quantity.write({'new_quantity': 8, 'reason': 'Projektweiter Mehrbedarf',
                        'confirm_quantity': True})
        currency = self.env.company.currency_id.name
        cells = etree.HTML(str(quantity.projected_cost_html)).xpath(
            "//tr[td[1]='Gesamt' and td[2]='Verbindlich']/td")
        self.assertEqual([''.join(cell.itertext()).strip() for cell in cells][2:5],
                         ['180.00 ' + currency, '220.00 ' + currency, '+40.00 ' + currency])
        quantity.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [80, 60, 80])
        with self.assertRaises(ValidationError):
            quantity.action_apply()
        replace = wizard_for('action_sab_matrix_replace_selected')
        replace.write({'product_id': self.replacement.odoo_product_id.id,
                       'unit_purchase_price': 13, 'reason': 'Projektweiter Austausch'})
        preview = etree.HTML(str(replace.projected_cost_html))
        details = preview.xpath("//table[thead/tr/th='Geplant']/tbody/tr")
        self.assertEqual(len(details), 2)
        for row in details:
            self.assertIn(self.replacement.odoo_product_id.display_name, ''.join(row[4].itertext()))
            self.assertIn('13.0000', ''.join(row[4].itertext()))
        new_key = 'odoo:%s:pcs:0' % self.replacement.odoo_product_id.id
        old_key = 'odoo:%s:pcs:0' % self.product.odoo_product_id.id
        amounts = lambda key: [''.join(cell.itertext()).strip() for cell in
                               preview.xpath("//tr[td[13]=$key]/td[9]", key=key)]
        self.assertEqual(amounts(new_key), ['104.00 ' + self.env.company.currency_id.name] * 2)
        self.assertEqual(amounts(old_key), ['0.00 ' + self.env.company.currency_id.name] * 2)
        replace.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [104, 60, 104])
        remove = wizard_for('action_sab_matrix_remove_selected')
        remove.write({'reason': 'Projektweit entfallen', 'confirm_removal': True})
        remove.action_apply()
        self.assertEqual(cabinets.mapped('sab_material_current_ek'), [0, 60, 0])
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(first[1].sab_material_release_ek, 60)
        self.assertFalse(selected.exists())

    def test_project_matrix_bulk_rejects_foreign_and_stale_scope(self):
        a = self.cabinets(self.order(names=('UV1',)))
        b = self.cabinets(self.order(names=('UV1',)))
        other = self.env['project.project'].create({'name': 'Synthetic unrelated project'})
        foreign = self.cabinets(self.order(names=('UV1',), sab_project_id=other.id))
        with self.assertRaises(ValidationError):
            (a | foreign).line_ids.action_sab_matrix_remove_selected()
        with self.assertRaises(ValidationError):
            foreign.line_ids.with_context(
                sab_matrix_project_scope_id=self.project.id).action_sab_matrix_remove_selected()
        action = (a | b).line_ids.action_sab_matrix_remove_selected()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.write({'reason': 'Veraltete Projektauswahl', 'confirm_removal': True})
        b.action_release()
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual((a.sab_material_current_ek, b.sab_material_current_ek,
                          foreign.sab_material_current_ek), (60, 60, 60))

    def test_project_matrix_purchase_selection_preserves_order_identity(self):
        a = self.order(names=('UV1', 'UV2'))
        b = self.order(names=('UV1',))
        ca, cb = self.cabinets(a), self.cabinets(b)
        pa, pb = self.package(a, ca[0]), self.package(b, cb)
        other = self.env['project.project'].create({'name': 'Unrelated purchasing project'})
        foreign = self.order(names=('UV1',), sab_project_id=other.id)
        pf = self.package(foreign, self.cabinets(foreign))
        groups = (pa | pb).mapped('sab_material_group_ids').filtered('active')
        baseline = deepcopy((ca | cb).mapped('sab_material_baseline'))
        released = deepcopy((ca[0] | cb).mapped('sab_material_release_rows'))
        key = groups[0].material_key
        self.assertEqual(len(groups), 2)
        self.assertEqual(set(groups.mapped('sab_matrix_order_id').ids), {a.id, b.id})
        self.assertTrue(pf.sab_material_group_ids)
        package_action = self.project.action_sab_matrix_project_packages()
        self.assertEqual(package_action['domain'], [('id', 'in', sorted((pa | pb).ids))])
        self.assertEqual(package_action['res_model'], 'sab.project.bom')
        package_view = self.env['ir.ui.view'].browse(package_action['views'][0][0])
        self.assertIn('action_review_purchase_costs', package_view.arch_db)
        order_view = self.env.ref('sab_project.sab_sale_order_material_matrix_form')
        for view in (package_view, order_view):
            arch = etree.fromstring(view.arch_db.encode())
            self.assertEqual(arch.xpath('//button[@name="action_sab_open_buyer_matrix" and @type="object"]/@invisible'),
                             ["purchase_release_state != 'released'"])
        self.assertNotIn(pf.id, package_action['domain'][0][2])
        self.assertEqual(a.action_sab_matrix_order_packages()['domain'], [('id', 'in', pa.ids)])
        self.assertEqual(b.action_sab_matrix_order_packages()['domain'], [('id', 'in', pb.ids)])
        self.assertEqual(foreign.action_sab_matrix_order_packages()['domain'], [('id', 'in', pf.ids)])
        expected = [('id', 'in', sorted(groups.ids))]
        action = self.project.action_sab_matrix_project_purchase_groups()
        self.assertEqual(action['domain'], expected)
        self.assertEqual(action['views'], [(self.env.ref('sab_project.sab_project_matrix_purchase_group_list').id, 'list')])
        markup = str(self.project.sab_project_material_matrix_html)
        self.assertIn('#sab-matrix/purchase/0/' + key, markup)
        self.assertIn('#sab-matrix/supplier/0/' + key, markup)
        for kind in ('purchase', 'supplier'):
            self.assertEqual(self.project.action_sab_matrix_cell(kind, 0, key)['domain'], expected)
        # Explicit group selection opens the existing immediate supplier dialog.
        assignment = groups.action_assign_suppliers()
        wizard = self.env[assignment['res_model']].browse(assignment['res_id'])
        self.assertEqual(wizard.state, 'assign')
        self.assertEqual(set(wizard.group_ids.ids), set(groups.ids))
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_cell('purchase', ca[0].id, key)
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_cell('purchase', 0, 'odoo:999999999:pcs:0')
        self.assertEqual((ca | cb).mapped('sab_material_baseline'), baseline)
        self.assertEqual((ca[0] | cb).mapped('sab_material_release_rows'), released)
        self.assertEqual(ca[1].state, 'draft')
        self.assertFalse((pa | pb).purchase_requirement_ids)
        # Review and release one package via the existing action exposed in the new list.
        review = self.env['sab.bom.material.review'].browse(pa.action_review_purchase_costs()['res_id'])
        self.assertEqual(review.bom_id, pa)
        self.assertEqual(review.release_kind, 'purchase')
        review.acknowledge_unknown = True
        review.action_confirm()
        self.assertEqual(pa.purchase_release_state, 'released')
        self.assertNotEqual(pb.purchase_release_state, 'released')
        self.assertEqual((ca | cb).mapped('sab_material_baseline'), baseline)
        self.assertEqual((ca[0] | cb).mapped('sab_material_release_rows'), released)

    def test_project_matrix_review_supplier_without_order(self):
        order = self.order(names=('UV1',))
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        requirement = package.purchase_requirement_ids
        baseline = deepcopy(cabinets.sab_material_baseline)
        technical = deepcopy(cabinets.sab_material_release_rows)
        assignment_action = requirement.action_sab_matrix_review_supplier()
        self.assertEqual(assignment_action['res_model'], 'sab.supplier.assignment.wizard')
        assignment = self.env[assignment_action['res_model']].browse(assignment_action['res_id'])
        self.assertEqual(assignment.state, 'assign')
        self.assertEqual(assignment.requirement_ids, requirement)
        self.assertTrue(assignment.review_only)
        self.assertFalse(requirement.odoo_purchase_line_id)
        supplier = self.supplier_product(self.product)
        supplier.purchase_price = 13
        assignment.line_ids.existing_supplier_product_id = supplier
        action = assignment.action_apply()
        self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
        self.assertEqual(action['views'], [(self.env.ref('sab_project.view_sab_supplier_choice_wizard_form').id, 'form')])
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertTrue(wizard.review_only)
        self.assertTrue(wizard.can_apply_without_order)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_continue()
        self.assertFalse(requirement.odoo_purchase_line_id)
        self.assertEqual(wizard.line_ids.requirement_id, requirement)
        self.assertEqual(wizard.line_ids.selected_total_ek, 78)
        self.assertEqual(wizard.action_apply_without_order()['type'], 'ir.actions.act_window_close')
        self.assertFalse(requirement.odoo_purchase_line_id)
        self.assertFalse(requirement.purchase_order_line_id)
        self.assertEqual(requirement.supplier_product_id, supplier)
        self.assertEqual(requirement.unit_purchase_price, 13)
        self.assertEqual(cabinets.line_ids.unit_purchase_price, 13)
        self.assertEqual(package.sab_material_current_ek, 78)
        self.assertEqual(cabinets.sab_material_baseline, baseline)
        self.assertEqual(cabinets.sab_material_release_rows, technical)
        self.assertEqual(len(package.sab_material_change_ids), 1)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_apply_without_order()
        result = requirement.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(result['res_model'], 'purchase.order')
        self.assertEqual(requirement.odoo_purchase_line_id.price_unit, 13)
        with self.assertRaises(ValidationError):
            requirement.action_sab_matrix_review_supplier()

    def test_project_matrix_review_selected_suppliers_without_order(self):
        orders = self.order(names=('UV1',)) | self.order(names=('UV2',)) | self.order(names=('UV3',))
        cabinets = self.env['sab.project.bom']
        packages = self.env['sab.project.bom']
        for order in orders:
            cabinet = self.cabinets(order)
            cabinets |= cabinet
            package = self.package(order, cabinet)
            package.action_release_for_purchase()
            packages |= package
        selected = packages[:2].purchase_requirement_ids
        unselected = packages[2:].purchase_requirement_ids
        baseline = deepcopy(cabinets.mapped('sab_material_baseline'))
        technical = deepcopy(cabinets.mapped('sab_material_release_rows'))
        supplier = self.supplier_product(self.product)
        supplier.purchase_price = 12
        action = selected.action_sab_matrix_review_supplier()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertTrue(wizard.review_only)
        self.assertEqual(wizard.line_ids.requirement_id, selected)
        self.assertEqual(wizard.line_ids.order_id, selected.order_id)
        self.assertEqual(wizard.line_ids.source_cabinet_bom_id, selected.source_cabinet_bom_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.action_continue()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            wizard.write({'review_only': False})
        self.assertFalse((selected | unselected).odoo_purchase_line_id)
        self.assertEqual(wizard.action_apply_without_order()['type'], 'ir.actions.act_window_close')
        self.assertEqual(set(selected.mapped('unit_purchase_price')), {12})
        self.assertEqual(unselected.unit_purchase_price, 10)
        self.assertFalse((selected | unselected).odoo_purchase_line_id)
        self.assertEqual(cabinets.mapped('sab_material_baseline'), baseline)
        self.assertEqual(cabinets.mapped('sab_material_release_rows'), technical)
        order_action = selected.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        self.assertEqual(len(selected.odoo_purchase_line_id), 1)
        self.assertEqual(selected.odoo_purchase_line_id.product_qty, 12)
        self.assertFalse(unselected.odoo_purchase_line_id)

    def test_project_matrix_open_order_requirements(self):
        a, b = self.order(names=('UV1',)), self.order(names=('UV1',))
        c = self.order(names=('UV2',))
        ca, cb, cc = self.cabinets(a), self.cabinets(b), self.cabinets(c)
        pa, pb, pc = self.package(a, ca), self.package(b, cb), self.package(c, cc)
        other = self.env['project.project'].create({'name': 'Foreign project order selection'})
        foreign = self.order(names=('UV1',), sab_project_id=other.id)
        pf = self.package(foreign, self.cabinets(foreign))
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_project_order_requirements()
        for package in pa | pb | pf:
            package.action_release_for_purchase()
        selected = (pa | pb).purchase_requirement_ids
        base = deepcopy((ca | cb | cc).mapped('sab_material_baseline'))
        tech = deepcopy((ca | cb | cc).mapped('sab_material_release_rows'))
        action = self.project.action_sab_matrix_project_order_requirements()
        self.assertEqual(action['domain'], [('project_id', '=', self.project.id),
                                            ('id', 'in', sorted(selected.ids))])
        self.assertEqual(action['res_model'], 'sab.purchase.requirement')
        for source, package in ((a, pa), (b, pb), (foreign, pf)):
            scoped = source.action_sab_matrix_order_requirements()
            self.assertEqual(scoped['domain'], [('project_id', '=', source.sab_project_id.id),
                                                ('order_id', '=', source.id),
                                                ('id', 'in', sorted(package.purchase_requirement_ids.ids))])
        with self.assertRaises(ValidationError):
            c.action_sab_matrix_order_requirements()
        # The single-order project shortcut must expose both purchasing entry points.
        single_action = other.action_open_sab_material_matrix()
        self.assertEqual(single_action['res_model'], 'sale.order')
        self.assertEqual(single_action['res_id'], foreign.id)
        matrix_view = self.env['ir.ui.view'].browse(single_action['views'][0][0])
        self.assertIn('action_sab_matrix_order_packages', matrix_view.arch_db)
        self.assertIn('action_sab_matrix_order_requirements', matrix_view.arch_db)
        view = self.env['ir.ui.view'].browse(action['views'][0][0])
        self.assertIn('action_create_standard_purchase_orders_from_selection', view.arch_db)
        self.assertIn('quantity_to_order', view.arch_db)
        self.assertIn('source_cabinet_bom_id', view.arch_db)
        self.assertIn('action_sab_matrix_review_supplier', view.arch_db)
        self.assertFalse(selected.odoo_purchase_line_id)
        self.assertFalse(pc.purchase_requirement_ids)
        self.supplier_product(self.product)
        choice = selected.action_create_standard_purchase_orders_from_selection()
        self.assertEqual(choice['res_model'], 'sab.supplier.choice.wizard')
        wizard = self.env[choice['res_model']].browse(choice['res_id'])
        self.assertEqual(wizard.line_ids.requirement_id, selected)
        order_action = wizard.action_continue()
        self.assertEqual(order_action['res_model'], 'purchase.order')
        native = selected.odoo_purchase_order_id
        self.assertEqual(len(native), 1)
        self.assertEqual(native.state, 'draft')
        self.assertEqual(native.order_line.product_qty, 12)
        self.assertEqual(len(native.order_line), 1)
        self.assertEqual(native.order_line._sab_material_requirements(), selected)
        self.assertFalse(pf.purchase_requirement_ids.odoo_purchase_line_id)
        self.assertFalse(pc.purchase_requirement_ids)
        self.assertEqual((ca | cb | cc).mapped('sab_material_baseline'), base)
        self.assertEqual((ca | cb | cc).mapped('sab_material_release_rows'), tech)
        with self.assertRaises(ValidationError):
            self.project.action_sab_matrix_project_order_requirements()
        with self.assertRaises(ValidationError):
            a.action_sab_matrix_order_requirements()
        self.assertTrue(foreign.action_sab_matrix_order_requirements()['domain'])

    def test_project_matrix_purchase_selection_requires_purchasing_role(self):
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Project matrix engineering only', 'login': 'sab-project-matrix-engineering-only-295',
            'company_id': self.env.company.id,
            'company_ids': [Command.set(self.env.company.ids)],
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                      self.env.ref('project.group_project_manager').id])],
        })
        self.assertFalse(user.has_group('sab_project.group_sab_purchasing'))
        order = self.order(names=('UV1',))
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_order_packages()
        with self.assertRaises(AccessError):
            order.with_user(user).action_sab_matrix_order_requirements()
        with self.assertRaises(AccessError):
            self.project.with_user(user).action_sab_matrix_project_packages()
        with self.assertRaises(AccessError):
            self.project.with_user(user).action_sab_matrix_project_order_requirements()
        with self.assertRaises(AccessError):
            self.project.with_user(user).action_sab_matrix_project_purchase_groups()
        with self.assertRaises(AccessError):
            self.project.with_user(user).action_sab_matrix_cell('supplier', 0, 'odoo:1:pcs:0')

    def test_project_purchase_batch_quantity_exchange_removal(self):
        self.receive(self.product, 20)
        a, b = self.order(names=('UV1', 'UV2')), self.order(names=('UV1',))
        ca, cb = self.cabinets(a), self.cabinets(b)
        pa, pb = self.package(a, ca[0]), self.package(b, cb)
        pa.action_release_for_purchase(); pb.action_release_for_purchase()
        selected = (pa | pb).mapped('sab_material_group_ids').filtered('active')
        base = deepcopy((ca | cb).mapped('sab_material_baseline'))
        tech = deepcopy((ca[0] | cb).mapped('sab_material_release_rows'))
        def batch(groups, values):
            action = groups.action_sab_matrix_purchase_batch()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            wizard.write(dict(values, reason='Synthetische Einkaufsoptimierung', confirm_allocation=True))
            self.assertTrue(wizard.preview_valid, wizard.cost_preview)
            return wizard
        quantity = batch(selected, {'operation': 'quantity', 'new_quantity': 8})
        self.assertIn('220.00 ' + self.env.company.currency_id.name, str(quantity.cost_preview))
        self.assertEqual((ca | cb).mapped('sab_material_current_ek'), [60, 60, 60])
        quantity.action_apply()
        self.assertEqual((ca | cb).mapped('sab_material_current_ek'), [80, 60, 80])
        self.assertTrue(quantity.applied)
        requirements = (pa | pb).purchase_requirement_ids
        self.assertEqual(requirements.mapped('quantity'), [8, 8])
        self.assertEqual(requirements.mapped('project_reserved_quantity'), [8, 8])
        self.assertFalse(requirements.odoo_purchase_line_id)
        with self.assertRaises(ValidationError):
            quantity.action_apply()
        selected = (pa | pb).mapped('sab_material_group_ids').filtered('active')
        replace = batch(selected, {'operation': 'replace', 'product_id': self.replacement.odoo_product_id.id,
                                   'unit_purchase_price': 13})
        preview = etree.HTML(str(replace.cost_preview))
        details = preview.xpath("//table[thead/tr/th='Geplant']/tbody/tr")
        self.assertEqual(len(details), 2)
        for row in details:
            self.assertIn(self.replacement.odoo_product_id.display_name, ''.join(row[4].itertext()))
            self.assertIn('13.0000', ''.join(row[4].itertext()))
        new_key = 'odoo:%s:pcs:0' % self.replacement.odoo_product_id.id
        old_key = 'odoo:%s:pcs:0' % self.product.odoo_product_id.id
        amounts = lambda key: [''.join(cell.itertext()).strip() for cell in
                               preview.xpath("//tr[td[13]=$key]/td[9]", key=key)]
        self.assertEqual(amounts(new_key), ['104.00 ' + self.env.company.currency_id.name] * 2)
        self.assertEqual(amounts(old_key), ['0.00 ' + self.env.company.currency_id.name] * 2)
        replace.action_apply()
        self.assertEqual((ca | cb).mapped('sab_material_current_ek'), [104, 60, 104])
        selected = (pa | pb).mapped('sab_material_group_ids').filtered('active')
        action = selected.action_sab_matrix_purchase_batch()
        remove = self.env[action['res_model']].browse(action['res_id'])
        remove.write({'operation': 'remove', 'reason': 'Letzte Position entfernen',
                      'confirm_allocation': True})
        self.assertFalse(remove.preview_valid)
        self.assertIn('letzte Materialposition', str(remove.cost_preview))
        with self.assertRaises(ValidationError):
            remove.action_apply()
        self.assertFalse(remove.applied)
        self.assertEqual((ca | cb).mapped('sab_material_current_ek'), [104, 60, 104])
        self.assertEqual((ca | cb).mapped('sab_material_baseline'), base)
        self.assertEqual((ca[0] | cb).mapped('sab_material_release_rows'), tech)
        self.assertEqual(len(pa.sab_material_change_ids), 2)
        self.assertEqual(len(pb.sab_material_change_ids), 2)

    def test_project_purchase_batch_removal_preserves_remaining_material(self):
        self.receive(self.product, 20)
        a, b = self.order(names=('UV1',)), self.order(names=('UV1',))
        ca, cb = self.cabinets(a), self.cabinets(b)
        for cabinet in ca | cb:
            self.env['sab.project.bom.line'].create({
                'bom_id': cabinet.id, 'product_id': self.replacement.id,
                'quantity': 2, 'unit': 'pcs', 'unit_purchase_price': 17,
            })
        pa, pb = self.package(a, ca), self.package(b, cb)
        pa.action_release_for_purchase(); pb.action_release_for_purchase()
        base = deepcopy((ca | cb).mapped('sab_material_baseline'))
        tech = deepcopy((ca | cb).mapped('sab_material_release_rows'))
        groups = (pa | pb).mapped('sab_material_group_ids').filtered(
            lambda g: g.active and g.odoo_product_id == self.product.odoo_product_id)
        reqs = (pa | pb).purchase_requirement_ids.filtered(
            lambda r: r.odoo_product_id == self.product.odoo_product_id)
        self.assertEqual(len(groups), 2)
        self.assertEqual(len(reqs), 2)
        self.assertEqual(reqs.mapped('project_reserved_quantity'), [6, 6])
        action = groups.action_sab_matrix_purchase_batch()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.write({'operation': 'remove', 'reason': 'Nicht mehr benötigter Artikel',
                      'confirm_allocation': True})
        self.assertTrue(wizard.preview_valid, wizard.cost_preview)
        wizard.action_apply()
        reqs.invalidate_recordset()
        self.assertTrue(wizard.applied)
        self.assertEqual((ca | cb).mapped('sab_material_current_ek'), [34, 34])
        self.assertEqual((ca | cb).mapped('sab_material_baseline'), base)
        self.assertEqual((ca | cb).mapped('sab_material_release_rows'), tech)
        self.assertEqual(reqs.mapped('state'), ['cancel', 'cancel'])
        self.assertEqual(reqs.mapped('project_reserved_quantity'), [0, 0])
        self.assertEqual(reqs.mapped('quantity_to_order'), [0, 0])
        self.assertFalse(groups.filtered('active'))
        self.assertEqual(len(pa.sab_material_change_ids), 1)
        self.assertEqual(len(pb.sab_material_change_ids), 1)

    def test_project_purchase_batch_rejects_stale_and_forged_selection(self):
        a, b = self.order(names=('UV1',)), self.order(names=('UV1',))
        ca, cb = self.cabinets(a), self.cabinets(b)
        pa, pb = self.package(a, ca), self.package(b, cb)
        groups = (pa | pb).mapped('sab_material_group_ids').filtered('active')
        action = groups.action_sab_matrix_purchase_batch()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.write({'new_quantity': 9, 'reason': 'Veraltete Auswahl', 'confirm_allocation': True})
        with self.assertRaises(ValidationError):
            wizard.write({'group_ids': [Command.set(pa.sab_material_group_ids.ids)]})
        with self.assertRaises(AccessError):
            self.env['sab.matrix.purchase.batch'].create({'project_id': self.project.id})
        Editor = type(self.env['sab.bom.material.edit'])
        original_apply = Editor.action_apply
        def fail_second(editor):
            if editor.bom_id == pb:
                raise ValidationError('Synthetische Sperre des zweiten Pakets')
            return original_apply(editor)
        with patch.object(Editor, 'action_apply', fail_second), self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual((ca | cb).mapped('sab_material_current_ek'), [60, 60])
        self.assertFalse((pa | pb).sab_material_change_ids)
        self.assertFalse(wizard.applied)
        other = self.edit(pb.sab_material_group_ids)
        other.line_ids.quantity = 7
        self.apply(other)
        with self.assertRaises(ValidationError):
            wizard.action_apply()
        self.assertEqual((ca | cb).mapped('sab_material_current_ek'), [60, 70])
        self.assertFalse(wizard.applied)


    def test_quote_to_commissioned_output_xrechnung(self):
        from .quote_to_xrechnung import run_quote_to_commissioned_output_xrechnung
        run_quote_to_commissioned_output_xrechnung(self)

    def test_lv_to_direct_dispatch_xrechnung(self):
        from .quote_to_xrechnung import run_quote_to_commissioned_output_xrechnung
        run_quote_to_commissioned_output_xrechnung(self, direct_dispatch=True)

    def test_eur_lv_to_direct_dispatch_xrechnung(self):
        # A fresh Odoo.sh instance normally uses the US demo company. Never
        # change its currency or journal settings to run the German scenario.
        company = self.env['res.company'].create({
            'name': 'SYN Prüfbetrieb EUR', 'currency_id': self.env.ref('base.EUR').id,
        })
        self.env.user.sudo().write({'company_ids': [Command.link(company.id)]})
        self.env = self.env(context=dict(self.env.context, allowed_company_ids=company.ids))
        self.assertEqual(self.env.company.currency_id.name, 'EUR')
        self.partner = self.env['res.partner'].create({'name': 'SYN Musterkunde EUR'})
        self.project = self.env['project.project'].create({
            'name': 'SYN Schaltplan EUR', 'partner_id': self.partner.id, 'company_id': company.id,
        })
        self.product = self.product.with_env(self.env)
        self.replacement = self.replacement.with_env(self.env)
        self.item = self.item.with_env(self.env)
        self.test_lv_to_direct_dispatch_xrechnung()

    def test_ntg_partial_multi_cabinet_delivery_to_posted_final(self):
        self._check_ntg_partial_multi_cabinet_delivery_to_posted_final()

    def test_ntg_partial_stock_delivery_with_freight_to_posted_final(self):
        self._check_ntg_partial_multi_cabinet_delivery_to_posted_final(freight=40)

    def test_ntg_partial_direct_delivery_with_freight_to_posted_final(self):
        self._check_ntg_partial_multi_cabinet_delivery_to_posted_final(freight=40, direct=True)

    def _check_ntg_partial_multi_cabinet_delivery_to_posted_final(self, *, freight=0, direct=False):
        """Two cabinets first; remaining cabinet, approved NTG and single freight in the final."""

        for xmlid in ('project.group_project_manager', 'stock.group_stock_user', 'account.group_account_invoice'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        from .material_xrechnung import assert_xrechnung, prepare_xrechnung
        prepare_xrechnung(self, self.partner)
        order = self.order(names=('UV1', 'UV2', 'UV3'), sab_transport_cost=freight, sab_included_deliveries=2)
        cabinets = self.cabinets(order)
        package = self.package(order, cabinets)
        package.action_release_for_purchase()
        # The supplement belongs to the one cabinet omitted from the first picking.
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinets[1].id,
                     'article_id': self.supplier_product(self.replacement).id, 'quantity': 2,
                     'price_unit': 19, 'reason': 'SYN Restlieferung UV2'})
        extra.action_add()
        source = extra.result_requirement_id.bom_line_id
        review = order.sab_purchase_ntg_open_review_id
        manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN Zusatzmaterial UV2', 'work_minutes': 15})
        manual.action_apply()
        review.write({'sab_purchase_ntg_approval_reference': 'SYN Freigabe UV2'})
        review.action_sab_purchase_ntg_approve_customer()
        contract = order.order_line.filtered(lambda row: not row.display_type)
        freight_line = contract.filtered('sab_generated_freight')
        if freight:
            self.assertEqual(len(freight_line), 1)
            self.assertEqual(freight_line.product_uom_qty, 1)
            self.assertAlmostEqual(freight_line.price_subtotal, freight, places=2)
        else:
            self.assertFalse(freight_line)
        supplement = review.order_line.filtered(
            lambda row: row.sab_calculation_source_line_id == source.sab_purchase_ntg_selected_line_id).ensure_one()
        income = self._ntg_invoice_accounts(order)
        (contract | supplement).product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
            'property_account_income_id': income.id, 'invoice_policy': 'order'})
        expected_net = order.amount_untaxed + review.sab_purchase_ntg_approved_net
        warehouse = order.warehouse_id
        self.assertEqual(warehouse.delivery_steps, 'ship_only')
        Picking = self.env['stock.picking']
        Quant = self.env['stock.quant']
        jobs, products = {}, {}
        # Isolate dispatch from costing with one separate synthetic stock unit per UV.
        for cabinet in cabinets:
            name = cabinet.cabinet_line_id.description
            job = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
            job.step_ids.sorted('sequence')[0].action_done()
            for step in job.step_ids.filtered(lambda row: row.state != 'done'):
                step.action_skip()
            job.action_mark_done()
            jobs[name] = job
            if direct:
                job.action_sab_release_for_dispatch()
            products[name] = self.env['product.product'].create({
                'name': 'SYN Fertigprodukt %s' % name, 'type': 'consu', 'is_storable': True,
                'company_id': order.company_id.id, 'uom_id': self.env.ref('uom.product_uom_unit').id,
                'sab_is_finished_switchboard': True})
            Quant._update_available_quantity(products[name], warehouse.lot_stock_id, 1)

        def selection(selected, available):
            action = review.action_sab_create_order_cabinet_delivery()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertEqual(wizard.order_id, order)
            wizard.picking_type_id = warehouse.out_type_id
            rows = {line.cabinet_name: line for line in wizard.line_ids}
            self.assertEqual({name: row.available_quantity for name, row in rows.items()}, available)
            self.assertFalse(any(wizard.line_ids.mapped('quantity')))
            for name in selected:
                rows[name].write({'quantity': 1} if direct else
                                 {'quantity': 1, 'product_id': products[name].id})
            return wizard

        def reserve(wizard, selected):
            action = (wizard.action_sab_create_direct_delivery_draft if direct
                      else wizard.action_sab_release_and_prepare_delivery)
            picking = Picking.browse(action()['res_id'])
            self.assertEqual(action()['res_id'], picking.id)
            self.assertEqual((picking.state, picking.sab_dispatch_order_id), ('draft', order))
            self.assertEqual(len(picking.move_ids), len(selected))
            if direct:
                self.assertTrue(picking.sab_direct_dispatch)
                self.assertEqual({m.sab_dispatch_production_id.id: m.product_uom_qty for m in picking.move_ids},
                                 {jobs[n].id: 1 for n in selected})
            else:
                self.assertEqual({m.sab_dispatch_production_id.id: (m.product_id.id, m.product_uom_qty)
                                  for m in picking.move_ids}, {jobs[n].id: (products[n].id, 1) for n in selected})
                picking.action_sab_reserve_cabinets()
                self.assertEqual(picking.state, 'assigned')
            return picking

        def stock():
            return {name: Quant._get_available_quantity(product, warehouse.lot_stock_id, allow_negative=True)
                    for name, product in products.items()}

        all_ready = {'UV1': 1, 'UV2': 1, 'UV3': 1}
        first = ('UV1', 'UV3')
        stale = selection(first, all_ready)
        partial = reserve(selection(first, all_ready), first)
        self.assertEqual(jobs['UV2'].sab_dispatch_state, 'released' if direct else 'ready')
        if not direct:
            self.assertFalse(jobs['UV2'].sab_dispatch_approved_at)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            if direct:
                stale.action_sab_create_direct_delivery_draft()
            else:
                stale.action_sab_release_and_prepare_delivery()
        self.assertFalse(stale.picking_id)
        from odoo import fields
        # The first shipment was booked two days before today's final shipment.
        earlier = fields.Datetime.subtract(fields.Datetime.now(), days=2)
        with patch.object(fields.Datetime, 'now', return_value=earlier):
            if direct:
                partial.action_sab_confirm_direct_delivery()
            else:
                partial.action_sab_book_cabinets()
        self.assertEqual(partial.date_done, earlier)
        self.assertEqual(partial.state, 'done')
        self.assertEqual(stock(), all_ready if direct else {'UV1': 0, 'UV2': 1, 'UV3': 0})
        self.assertFalse(partial.sab_ntg_can_invoice)
        self.assertTrue(partial.sab_ntg_delivery_notice)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            partial.action_sab_invoice_delivered_order()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            order.action_sab_prepare_ntg_final_draft()
        self.assertFalse((order | review).invoice_ids)
        # UV2 and its supplement must not appear on the UV1/UV3 invoice.
        def prepare_direct(document, *, final, expected):
            proposal = self.env['sab.dispatch.proposal'].browse(
                (document.action_sab_final_proposal() if final else document.action_sab_dispatch_proposal())['res_id'])
            self.assertFalse(proposal.blocked, proposal.blocked)
            self.assertEqual(proposal.final, final)
            self.assertAlmostEqual(proposal.contract_net, expected, places=2)
            self.assertEqual(proposal.history_known, final)
            if final:
                self.assertAlmostEqual(proposal.history_posted, first_bill.amount_untaxed, places=2)
                self.assertAlmostEqual(proposal.history_delta, expected - first_bill.amount_untaxed, places=2)
            proposal.write({'confirmed': True, 'reason': 'SYN beauftragter Umfang und Fracht geprüft'})
            return proposal.action_prepare()

        selected = (contract - freight_line).filtered(
            lambda row: row.sab_calculation_source_line_id.parent_cabinet_id.description in first)
        action = (prepare_direct(partial, final=False, expected=sum(selected.mapped('price_subtotal')))
                  if direct else partial.action_sab_invoice_picking())
        first_bill = self.env['account.move'].browse(action['res_id'])
        self.assertFalse(freight_line.invoice_lines)
        self.assertEqual(first_bill.invoice_line_ids.sale_line_ids, selected)
        self.assertEqual(len(selected), 2)
        self.assertEqual(partial.action_sab_invoice_picking()['res_id'], first_bill.id)
        self.assertEqual(first_bill.sab_invoice_cabinet_picking_id, partial)
        self.assertEqual(partial.sab_delivery_invoice_id, first_bill)
        self.assertEqual(partial.sab_delivery_invoice_state, 'draft')
        self.assertFalse(partial.sab_delivery_final_invoice_id)
        self.assertEqual(partial.action_sab_open_existing_delivery_invoice()['res_id'], first_bill.id)
        with self.assertRaises(AccessError):
            partial.with_user(self.env.ref('base.public_user')).action_sab_open_existing_delivery_invoice()
        self.assertEqual(first_bill.delivery_date, partial._sab_booked_delivery_day())
        self.assertEqual(first_bill.delivery_date, partial.with_context(tz='Pacific/Kiritimati')._sab_booked_delivery_day())
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first_bill.write({'state': 'posted'})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first_bill.delivery_date = False
            first_bill.action_post()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            row = first_bill.invoice_line_ids.filtered(lambda line: 'UV1' in line.name).ensure_one()
            row.name = row.name.replace('UV1', 'UV10')
            first_bill.action_post()

        def reject_manual_tax_change(document, post):
            with self.assertRaisesRegex(ValidationError, 'Steuerbetrag'), self.env.cr.savepoint():
                old_amount = document.amount_tax
                taxes = document.invoice_line_ids.tax_ids
                totals = deepcopy(document.tax_totals)
                totals['subtotals'][0]['tax_groups'][0]['tax_amount_currency'] += 1
                document.write({'tax_totals': totals})
                self.assertEqual(document.invoice_line_ids.tax_ids, taxes)
                self.assertAlmostEqual(document.amount_tax, old_amount + 1, places=2)
                post()
            self.assertEqual(document.state, 'draft')

        reject_manual_tax_change(first_bill, first_bill.action_post)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first_bill.invoice_line_ids[0].quantity += 1
            first_bill.action_post()
        self.assertEqual(first_bill.state, 'draft')
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first_bill.sab_invoice_cabinet_picking_id = False
        # A pending return after draft creation must block posting, even for an administrator.
        if not direct:
            with self.assertRaisesRegex(ValidationError, 'Rücknahmen'), self.env.cr.savepoint():
                partial.action_sab_prepare_cabinet_return()
                first_bill.action_post()
        self.assertEqual(first_bill.state, 'draft')
        first_bill.action_post()
        self.assertEqual(first_bill.state, 'posted')
        self.assertEqual(partial.action_sab_invoice_picking()['res_id'], first_bill.id)
        assert_xrechnung(self, first_bill)
        last = reserve(selection(('UV2',), {'UV1': 0, 'UV2': 1, 'UV3': 0}), ('UV2',))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            partial.action_sab_invoice_delivered_order()
        book = last.action_sab_confirm_direct_delivery if direct else last.action_sab_book_cabinets
        book()
        book()
        self.assertEqual(last.state, 'done')
        self.assertEqual(Picking.search([('sab_dispatch_order_id', '=', order.id)]), partial | last)
        self.assertEqual(stock(), all_ready if direct else {'UV1': 0, 'UV2': 0, 'UV3': 0})
        self.assertEqual((order | review).invoice_ids, first_bill)
        self.assertTrue(last.sab_ntg_can_invoice)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            last.action_sab_invoice_picking()
        action = (prepare_direct(last, final=True, expected=expected_net)
                  if direct else last.action_sab_invoice_delivered_order())
        final = self.env['account.move'].browse(action['res_id'])
        if freight:
            charged = final.invoice_line_ids.filtered(lambda line: line.sale_line_ids == freight_line).ensure_one()
            self.assertEqual(charged.quantity, 1)
            self.assertAlmostEqual(charged.price_subtotal, freight, places=2)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                charged.quantity += 1
                final.action_sab_book_ntg_final()
            self.assertEqual(charged.quantity, 1)
        self.assertEqual((final.state, final.sab_purchase_ntg_final_origin_id), ('draft', order))
        self.assertEqual(final.invoice_line_ids.sale_line_ids, (contract - selected) | supplement)
        self.assertNotEqual(first_bill.delivery_date, final.delivery_date)
        self.assertEqual(final.delivery_date, last._sab_booked_delivery_day())
        with self.assertRaisesRegex(ValidationError, 'Lieferdatum'), self.env.cr.savepoint():
            final.delivery_date = first_bill.delivery_date
            final.action_sab_book_ntg_final()
        reject_manual_tax_change(final, final.action_sab_book_ntg_final)
        self.assertAlmostEqual(first_bill.amount_untaxed + final.amount_untaxed, expected_net, places=2)
        self.assertEqual(partial.action_sab_invoice_delivered_order()['res_id'], final.id)
        self.assertEqual(final.action_sab_book_ntg_final()['res_id'], final.id)
        self.assertEqual(final.state, 'posted')
        self.assertAlmostEqual(first_bill.amount_untaxed + final.amount_untaxed, expected_net, places=2)
        self.assertEqual(final.action_sab_book_ntg_final()['res_id'], final.id)
        self.assertEqual((order | review).invoice_ids, first_bill | final)
        # Completion of the full order must not replace the earlier direct
        # invoice navigation with the order-wide final invoice.
        (partial | last).invalidate_recordset()
        self.assertTrue(partial.sab_ntg_can_invoice)
        self.assertEqual(partial.sab_delivery_invoice_id, first_bill)
        self.assertEqual(partial.sab_delivery_invoice_state, 'posted')
        self.assertEqual(partial.sab_delivery_final_invoice_id, final)
        self.assertEqual(partial.action_sab_open_existing_delivery_invoice()['res_id'], first_bill.id)
        self.assertEqual(partial.action_sab_open_existing_delivery_final()['res_id'], final.id)
        self.assertFalse(last.sab_delivery_invoice_id)
        self.assertEqual(last.sab_delivery_invoice_state, 'none')
        self.assertEqual(last.sab_delivery_final_invoice_id, final)
        self.assertEqual(last.action_sab_open_existing_delivery_final()['res_id'], final.id)
        with self.assertRaises(ValidationError):
            last.action_sab_open_existing_delivery_invoice()
        from odoo.tools.safe_eval import safe_eval
        view = self.env['stock.picking'].get_view(
            view_id=self.env.ref('sab_project.view_sab_cabinet_delivery_picking_form').id,
            view_type='form')
        arch = etree.fromstring(view['arch'].encode())
        direct, = arch.xpath('//header/button[@name="action_sab_invoice_picking"]')
        closing, = arch.xpath('//header/button[@name="action_sab_invoice_delivered_order"]')
        for document in (partial, last):
            flags = {'state': document.state, 'return_id': bool(document.return_id),
                     'sab_dispatch_order_id': document.sab_dispatch_order_id.id,
                     'sab_dispatch_proposal_required': document.sab_dispatch_proposal_required,
                     'sab_ntg_can_invoice': document.sab_ntg_can_invoice,
                     'sab_delivery_invoice_state': document.sab_delivery_invoice_state,
                     'sab_delivery_invoice_id': document.sab_delivery_invoice_id.id,
                     'sab_delivery_final_invoice_id': document.sab_delivery_final_invoice_id.id}
            self.assertTrue(safe_eval(closing.get('invisible'), flags))
            self.assertTrue(safe_eval(direct.get('invisible'), dict(flags,
                sab_ntg_can_invoice=False, sab_delivery_invoice_state='review', sab_delivery_invoice_id=False)))
        self.assertEqual((order | review).invoice_ids, first_bill | final)
        if freight:
            self.assertEqual(freight_line.invoice_lines.move_id, final)
        assert_xrechnung(self, final)

    def test_sab_cabinet_delivery_without_ntg_to_standard_xrechnung(self):
        """A job with no technical supplement uses the normal Odoo sales invoice wizard."""
        self._check_cabinet_without_billable_ntg(no_bill=False)

    def test_sab_cabinet_delivery_after_ntg_no_bill_to_picking_xrechnung(self):
        """A cancelled, explicitly waived supplement must never reappear on the customer invoice."""
        self._check_cabinet_without_billable_ntg(no_bill=True)

    def test_sab_cabinet_delivery_object_discount_to_picking_xrechnung(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, object_discount=10, from_picking=True)

    def test_sab_cabinet_delivery_freight_return_blocks_invoice(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, freight=40,
                                                 expect_block=True, split=True)

    def test_sab_cabinet_split_stock_delivery_freight_once(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, freight=40,
                                                 from_picking=True, split=True)

    def test_sab_cabinet_split_direct_delivery_freight_once(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, freight=40,
                                                 from_picking=True, direct=True, split=True)

    def test_sab_cabinet_complete_stock_delivery_freight(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, object_discount=10, freight=40, from_picking=True)

    def test_sab_cabinet_complete_direct_delivery_freight(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, object_discount=10, freight=40,
                                                 from_picking=True, direct=True)

    def test_sab_cabinet_complete_order_freight(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, object_discount=10, freight=40)

    def test_direct_cabinet_proposal_to_xrechnung(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, object_discount=5,
                                                 from_picking=True, direct=True)

    def test_uv66_explicit_final_without_ntg(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, object_discount=5,
            from_picking=True, direct=True, explicit_final=True)

    def test_sab_cabinet_split_stock_delivery_to_two_invoices(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, from_picking=True, split=True)

    def test_sab_cabinet_split_direct_delivery_to_two_invoices(self):
        self._check_cabinet_without_billable_ntg(no_bill=False, from_picking=True, direct=True, split=True)

    def _check_cabinet_without_billable_ntg(self, *, no_bill, object_discount=0,
                                          freight=0, from_picking=False, expect_block=False, direct=False,
                                          split=False, explicit_final=False):
        from .material_xrechnung import assert_xrechnung, prepare_xrechnung

        for xmlid in ('project.group_project_manager', 'stock.group_stock_user', 'account.group_account_invoice'):
            self.env.ref(xmlid).write({'user_ids': [Command.link(self.env.user.id)]})
        prepare_xrechnung(self, self.partner)
        self.partner.vat = 'DE100007911'
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'sab_project_id': self.project.id,
            'sab_included_deliveries': 2 if split else 1,
            'sab_calculation_source': 'schematic', 'client_order_ref': 'SYN-REGULAER-UV1'})
        self.env['sab.offer.calculation.line'].create([
            {'order_id': order.id, 'line_type': 'cabinet', 'description': 'UV1', 'sequence': 10,
             'quantity': 2 if split else 1},
            {'order_id': order.id, 'calculation_item_id': self.item.id,
             'quantity': 4 if split else 3, 'sequence': 20},
            {'order_id': order.id, 'line_type': 'cabinet_end', 'sequence': 30}])
        if object_discount or freight:
            order.write({'sab_object_discount_percent': object_discount, 'sab_transport_cost': freight})
            self.assertEqual(order.order_line.filtered(lambda row: not row.display_type
                             and not row.sab_generated_freight).mapped('discount'), [object_discount])
        order.action_sab_release_offer()
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        contract = order.order_line.filtered(lambda row: not row.display_type)
        base_contract = contract.filtered(lambda row: not row.sab_generated_freight)
        if object_discount:
            self.assertEqual(base_contract.mapped('discount'), [object_discount])
            self.assertEqual(order.currency_id.compare_amounts(
                order.amount_untaxed, order.sab_offer_net_total), 0)
        if freight:
            freight_line = contract.filtered('sab_generated_freight').ensure_one()
            self.assertEqual((freight_line.product_uom_qty, freight_line.discount), (1, 0))
            self.assertEqual(order.currency_id.compare_amounts(freight_line.price_subtotal, freight), 0)
        income = self._ntg_invoice_accounts(order)
        contract.product_id.product_tmpl_id.sudo().with_company(order.company_id).write({
            'property_account_income_id': income.id})
        if split:
            base_contract.ensure_one()
            self.assertEqual(base_contract.product_uom_qty, 4)
            base_contract.product_id.product_tmpl_id.sudo().with_company(order.company_id).invoice_policy = 'order'
        cabinet = self.cabinets(order).ensure_one()
        if no_bill:
            package = self.package(order, cabinet)
            package.action_release_for_purchase()
            extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
            extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinet.id,
                         'article_id': self.supplier_product(self.replacement).id, 'quantity': 2,
                         'price_unit': 17, 'reason': 'SYN zusätzlicher Bedarf UV1'})
            extra.action_add()
            review = order.sab_purchase_ntg_open_review_id.ensure_one()
            review.write({'sab_purchase_ntg_no_bill_reason': 'SYN Mehrkosten werden intern getragen'})
            review.action_sab_purchase_ntg_no_bill()
            self.assertEqual((review.state, review.sab_purchase_ntg_overview_status), ('cancel', 'no_bill'))
        else:
            cabinet.action_release()
        job = self.env['sab.production.order'].browse(cabinet.action_create_production_order()['res_id'])
        for step in job.step_ids.sorted('sequence'):
            step.action_done()
        job.action_mark_done()
        if direct:
            job.action_sab_release_for_dispatch()
            action = job.action_sab_dispatch_document()
            if split:
                self.assertEqual(action['res_model'], 'sab.cabinet.delivery.wizard')
                self.assertEqual(action['views'][0][0],
                                 self.env.ref('sab_project.view_sab_direct_delivery_quantities_form').id)
                direct_wizard = self.env[action['res_model']].browse(action['res_id'])
                selected = direct_wizard.line_ids.ensure_one()
                self.assertEqual((selected.production_id, selected.quantity, selected.available_quantity), (job, 2, 2))
                self.assertFalse(direct_wizard.picking_id)
                self.assertFalse(self.env['stock.move'].search([('sab_dispatch_production_id', '=', job.id)]))
                selected.quantity = 3
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    direct_wizard.action_sab_create_direct_delivery_draft()
                self.assertFalse(direct_wizard.picking_id)
                selected.quantity = 1
                action = direct_wizard.action_sab_create_direct_delivery_draft()
                self.assertEqual(action['res_model'], 'stock.picking')
                self.assertEqual(direct_wizard.action_sab_create_direct_delivery_draft()['res_id'], action['res_id'])
            picking = self.env['stock.picking'].browse(action['res_id'])
            with self.assertRaisesRegex(ValidationError, 'Rechnungsvorschlag'), self.env.cr.savepoint():
                unlinked = order._create_invoices()
                unlinked.action_post()
            self.assertFalse(order.invoice_ids)
            draft_quantities = order._sab_cabinet_evaluation_dispatch_quantities(job)
            self.assertEqual(draft_quantities['delivery_mode'], 'direct')
            self.assertEqual(draft_quantities['delivered_qty'], 0)
            self.assertEqual(draft_quantities['reserved_delivery_qty'], 1)
            self.assertEqual(draft_quantities['open_delivery_qty'], 2 if split else 1)
            picking.action_sab_confirm_direct_delivery()
            quantities = order._sab_cabinet_evaluation_dispatch_quantities(job)
            self.assertEqual(quantities['delivered_qty'], 1)
            self.assertEqual(quantities['reserved_delivery_qty'], 0)
            self.assertEqual(quantities['open_delivery_qty'], 1 if split else 0)
            self.assertNotIn('stock_qty', quantities)
            evaluation = order._sab_cabinet_evaluation_rows(order)[0]
            self.assertEqual(evaluation['delivered_qty'], 1)
            self.assertIsNone(evaluation['stock_qty'])
        else:
            # Separate synthetic stock fixture, independent of production costing.
            product = self.env['product.product'].create({
                'name': 'SYN Fertigprodukt ohne Nachtrag', 'type': 'consu', 'is_storable': True,
                'company_id': order.company_id.id, 'uom_id': self.env.ref('uom.product_uom_unit').id,
                'sab_is_finished_switchboard': True})
            self.env['stock.quant']._update_available_quantity(product, order.warehouse_id.lot_stock_id, 2 if split else 1)
            action = order.action_sab_create_order_cabinet_delivery()
            delivery = self.env[action['res_model']].browse(action['res_id'])
            delivery.picking_type_id = order.warehouse_id.out_type_id
            delivery.line_ids.write({'quantity': 1, 'product_id': product.id})
            picking = self.env['stock.picking'].browse(delivery.action_sab_release_and_prepare_delivery()['res_id'])
            picking.action_sab_reserve_cabinets()
            picking.action_sab_book_cabinets()
        self.assertEqual(picking.state, 'done')
        self.assertFalse(picking.sab_ntg_can_invoice or order.invoice_ids)
        if expect_block:
            picking.action_sab_prepare_cabinet_return()
            with self.assertRaisesRegex(ValidationError, 'Fracht|Rücknahmen'), self.env.cr.savepoint():
                picking.action_sab_invoice_picking()
            self.assertFalse(order.invoice_ids)
            return
        if split:
            def prepare_split_invoice(document):
                if not direct:
                    return document.action_sab_invoice_picking()
                proposal = self.env['sab.dispatch.proposal'].browse(
                    document.action_sab_dispatch_proposal()['res_id'])
                self.assertFalse(proposal.blocked, proposal.blocked)
                self.assertFalse(proposal.final)
                expected = (order.amount_untaxed - freight) / 2 + (freight if document != picking else 0)
                self.assertAlmostEqual(proposal.contract_net, expected, places=2)
                proposal.write({'confirmed': True, 'reason': 'SYN Teillieferung und Versand geprüft'})
                return proposal.action_prepare()

            first = self.env['account.move'].browse(prepare_split_invoice(picking)['res_id'])
            self.assertEqual(first.invoice_line_ids.sale_line_ids, base_contract)
            self.assertEqual(first.invoice_line_ids.quantity, 2)
            self.assertAlmostEqual(first.amount_untaxed * 2, order.amount_untaxed - freight, places=2)
            self.assertEqual(prepare_split_invoice(picking)['res_id'], first.id)
            if direct:
                second_action = job.action_sab_dispatch_document()
                self.assertEqual(second_action['res_model'], 'sab.cabinet.delivery.wizard')
                second_wizard = self.env[second_action['res_model']].browse(second_action['res_id'])
                second_line = second_wizard.line_ids.ensure_one()
                self.assertEqual((second_line.delivered_quantity, second_line.available_quantity, second_line.quantity),
                                 (1, 1, 1))
                second_picking = self.env['stock.picking'].browse(
                    second_wizard.action_sab_create_direct_delivery_draft()['res_id'])
                self.assertNotEqual(second_picking, picking)
                second_picking.action_sab_confirm_direct_delivery()
                quantities = order._sab_cabinet_evaluation_dispatch_quantities(job)
                self.assertEqual((quantities['delivered_qty'], quantities['open_delivery_qty']), (2, 0))
            else:
                action = order.action_sab_create_order_cabinet_delivery()
                delivery = self.env[action['res_model']].browse(action['res_id'])
                delivery.picking_type_id = order.warehouse_id.out_type_id
                self.assertEqual(delivery.line_ids.available_quantity, 1)
                delivery.line_ids.write({'quantity': 1, 'product_id': product.id})
                second_picking = self.env['stock.picking'].browse(delivery.action_sab_release_and_prepare_delivery()['res_id'])
                second_picking.action_sab_reserve_cabinets()
                second_picking.action_sab_book_cabinets()
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                prepare_split_invoice(second_picking)
            first.action_post()
            second = self.env['account.move'].browse(prepare_split_invoice(second_picking)['res_id'])
            self.assertNotEqual(first, second)
            self.assertEqual(second.invoice_line_ids.sale_line_ids, contract)
            self.assertEqual(second.invoice_line_ids.filtered(
                lambda row: not row.sale_line_ids.sab_generated_freight).quantity, 2)
            if freight:
                charged = second.invoice_line_ids.filtered(lambda row: row.sale_line_ids == freight_line).ensure_one()
                self.assertEqual(charged.quantity, 1)
                self.assertAlmostEqual(charged.price_subtotal, freight, places=2)
                self.assertEqual(freight_line.invoice_lines.move_id, second)
            self.assertAlmostEqual(first.amount_untaxed + second.amount_untaxed, order.amount_untaxed, places=2)
            base_line = second.invoice_line_ids.filtered(
                lambda row: row.sale_line_ids == base_contract).ensure_one()
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                base_line.quantity += 1
                second.action_post()
            self.assertEqual(base_line.quantity, 2)
            if freight:
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    charged.quantity += 1
                    second.action_post()
                self.assertEqual(charged.quantity, 1)
                self.assertAlmostEqual(charged.price_subtotal, freight, places=2)
            second.action_post()
            self.assertEqual((first.state, second.state, order.invoice_status), ('posted', 'posted', 'invoiced'))
            self.assertEqual(second_picking.action_sab_open_existing_delivery_invoice()['res_id'], second.id)
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                second_picking.action_sab_invoice_selection()
            self.assertEqual(order.invoice_ids, first | second)
            if direct:
                self.assertTrue(picking.sab_direct_dispatch and second_picking.sab_direct_dispatch)
                self.assertFalse(job._sab_finished_output_move())
                assert_xrechnung(self, first)
                assert_xrechnung(self, second)
            return
        if explicit_final:
            self.assertFalse(order.sab_purchase_ntg_review_ids)
            _, invoice = self._uv66_prepare_invoice(picking.action_sab_final_proposal(),
                                                     final=True, expected=order.amount_untaxed)
            invoice.action_sab_book_ntg_final()
            self.assertEqual(invoice.state, 'posted')
            self.assertEqual(picking.sab_billing_status, 'posted')
            self._assert_uv66_statement(order, [(invoice, picking)])
            assert_xrechnung(self, invoice)
            return
        if no_bill:
            self.assertEqual(order.sab_purchase_ntg_review_ids, review)
            self.assertFalse((order | review).invoice_ids)
            result = picking.action_sab_invoice_picking()
        elif direct:
            wizard = self.env['sab.dispatch.proposal'].browse(picking.action_sab_dispatch_proposal()['res_id'])
            self.assertFalse(wizard.blocked, wizard.blocked)
            self.assertTrue(wizard.requires_confirmation)
            self.assertAlmostEqual(wizard.contract_net, order.amount_untaxed, places=2)
            with self.assertRaises(ValidationError):
                wizard.action_prepare()
            wizard.write({'confirmed': True, 'reason': 'SYN Versandbeleg des Hauptauftrags geprüft'})
            result = wizard.action_prepare()
        elif from_picking:
            self.assertFalse(order.sab_purchase_ntg_review_ids)
            result = picking.action_sab_invoice_picking()
        else:
            self.assertFalse(order.sab_purchase_ntg_review_ids)
            wizard = self.env['sale.advance.payment.inv'].with_context(
                active_model='sale.order', active_ids=order.ids).create({'advance_payment_method': 'delivered'})
            result = wizard.create_invoices()
        invoice = order.invoice_ids.ensure_one()
        self.assertEqual((result['res_id'], invoice.state, invoice.move_type), (invoice.id, 'draft', 'out_invoice'))
        self.assertFalse(invoice.sab_purchase_ntg_final_origin_id)
        self.assertEqual(invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product').sale_line_ids,
                         contract)
        self.assertAlmostEqual(invoice.amount_untaxed, order.amount_untaxed, places=2)
        if object_discount:
            self.assertEqual(order.currency_id.compare_amounts(invoice.amount_untaxed, order.sab_offer_net_total), 0)
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(order.invoice_status, 'invoiced')
        assert_xrechnung(self, invoice)
        if no_bill or from_picking:
            if no_bill:
                self.assertFalse(review.invoice_ids)
            self.assertEqual(invoice.sab_invoice_cabinet_picking_id, picking)
            self.assertEqual(picking.action_sab_invoice_picking()['res_id'], invoice.id)
        else:
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                picking.action_sab_invoice_picking()
        self.assertEqual(order.invoice_ids, invoice)

    def test_ntg_supplier_choice_preserves_offer_approval_and_invoice(self):
        """Technical NTG without a vendor, then a different vendor and a negotiated net EK."""
        order = self.order(names=('UV1',), sab_additional_order_factor=1.2)
        cabinet = self.cabinets(order)
        product = self.replacement.odoo_product_id
        product.standard_price = 17
        grid = cabinet.action_sab_technical_grid()
        saved = cabinet.action_sab_technical_save(grid['version'], [
            dict(bom_id=cabinet.id, key='odoo:%s:pcs:0' % product.id, line_id=0, qty=2, usage='project_ntg')])
        review = cabinet.action_sab_technical_review(saved['version'])
        change, = review['cabinets'][0]['changes']
        cabinet.action_sab_technical_release(saved['version'], cabinet.ids, False, review['review_ids'], [
            dict(bom_id=cabinet.id, key=change['decision_key'], usage='project_ntg')])
        package = cabinet.sab_handover_package_id
        package.action_release_for_purchase()
        revision = order.sab_purchase_ntg_open_review_id
        source = revision.sab_purchase_ntg_source_ids.ensure_one()
        req = package.purchase_requirement_ids.filtered(lambda r: r.bom_line_id == source).ensure_one()
        self.assertFalse(req.supplier_product_id)
        manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN Nachtrag UV1 mit Lieferantenwechsel', 'work_minutes': 15})
        manual.action_apply()
        line = source.sab_purchase_ntg_selected_line_id
        sale = revision.order_line.filtered(lambda r: r.sab_calculation_source_line_id == line).ensure_one()
        self.assertEqual((line.quantity, line.unit_material_purchase), (2, 17))
        vk = line.unit_recommended_net_price
        net = line.recommended_net_price
        self.assertGreater(vk, 0)
        contract = (order | revision).order_line.read(['product_uom_qty', 'price_unit', 'price_subtotal'])
        totals = order.amount_untaxed, revision.amount_untaxed
        document = revision._sab_ntg_offer_fingerprint()
        self.assertEqual(revision._sab_ntg_offer_data()['net'], net)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.write({'sab_ntg_purchase_basis': {'unit_purchase_price': 1}})
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            source.with_context(default_sab_ntg_purchase_basis={'unit_purchase_price': 1}).create({})
        wrong_article = self.supplier_product(self.product)
        baseline = package.sab_material_calculated_ek, package.sab_material_technical_ek
        original = package.sab_material_current_ek
        first = self.supplier_product(self.replacement)
        other = self.env['sab.supplier.product'].create({
            'supplier_id': self.env['sab.supplier'].create({'name': 'SYN NTG Lieferant B'}).id,
            'product_id': self.replacement.id, 'supplier_article_number': 'SYN-NTG-B', 'purchase_price': 14})
        buyer = self._matrix_buyer()
        restrict_sales_access(self, buyer, order)
        demand = req.with_user(buyer)

        def choice(action):
            self.assertEqual(action['res_model'], 'sab.supplier.choice.wizard')
            wizard = demand.env[action['res_model']].browse(action['res_id'])
            self.assertTrue(wizard.review_only and wizard.can_apply_without_order)
            self.assertEqual(wizard.line_ids.requirement_id, req)
            return wizard

        def check_values(article, cost):
            self.env.invalidate_all()
            for row in (req, source, source.source_cabinet_line_id):
                self.assertEqual((row.odoo_product_id, row.quantity, row.supplier_product_id, row.unit_purchase_price),
                                 (product, 2, article, cost))
            self.assertEqual(package.sab_material_current_ek, original + 2 * (cost - 17))
            self.assertEqual((package.sab_material_calculated_ek, package.sab_material_technical_ek), baseline)
            self.assertEqual((order.amount_untaxed, revision.amount_untaxed), totals)
            self.assertEqual(revision._sab_ntg_offer_fingerprint(), document)
            self.assertEqual(revision._sab_ntg_offer_data()['net'], net)
            self.assertEqual((order | revision).order_line.read(['product_uom_qty', 'price_unit', 'price_subtotal']),
                             contract)
            self.assertEqual((line.unit_material_purchase, line.unit_recommended_net_price,
                              line.recommended_net_price), (17, vk, net))
            self.assertFalse(package.purchase_requirement_ids.odoo_purchase_line_id)

        # The missing-supplier path shows "Übernehmen und Kosten prüfen".
        initial = choice(demand.action_sab_review_order_costs())
        self.assertEqual(initial.cost_review_scope, req.ids)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            initial.line_ids.supplier_product_id = wrong_article
            initial.action_apply_without_order()
        self.assertFalse(req.supplier_product_id or source.sab_ntg_purchase_basis)
        initial.line_ids.write({'supplier_product_id': first.id, 'selected_unit_purchase_price': 16})
        result = initial.action_apply_without_order()
        self.assertEqual(result['res_model'], 'sab.purchase.cost.review')
        stale = demand.env[result['res_model']].browse(result['res_id'])
        check_values(first, 16)
        self.assertEqual(source.sab_ntg_purchase_basis, {'unit_purchase_price': 17, 'supplier_product_id': False})
        revision.sab_purchase_ntg_approval_reference = 'SYN Preis laut Nachtragsangebot'
        revision.action_sab_purchase_ntg_approve_customer()
        approval = deepcopy(revision.sab_purchase_ntg_approved_snapshot)
        self.assertEqual(revision.sab_purchase_ntg_approved_net, net)

        # Changing the vendor must not invalidate an approved quote. A separate EK-only edit follows.
        switch = choice(demand.action_sab_matrix_review_supplier())
        switch.line_ids.supplier_product_id = other
        self.assertEqual(switch.line_ids.selected_unit_purchase_price, 14)
        switch.action_apply_without_order()
        check_values(other, 14)
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, approval)
        negotiate = choice(demand.action_sab_matrix_review_supplier())
        self.assertEqual(negotiate.line_ids.supplier_product_id, other)
        negotiate.line_ids.selected_unit_purchase_price = 12.5
        negotiate.action_apply_without_order()
        check_values(other, 12.5)
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, approval)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            stale.action_order()

        result = demand.action_sab_review_order_costs()
        self.assertEqual(result['res_model'], 'sab.purchase.cost.review')
        demand.env[result['res_model']].browse(result['res_id']).action_order()
        purchase = req.odoo_purchase_order_id
        self.assertEqual((purchase.partner_id, purchase.state), (other.supplier_id.partner_id, 'draft'))
        self.assertEqual((purchase.order_line.product_id, purchase.order_line.product_qty,
                          purchase.order_line.price_unit), (product, 2, 12.5))
        self.assertFalse((package.purchase_requirement_ids - req).odoo_purchase_line_id)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            demand.action_sab_matrix_review_supplier()
        sale.product_id.product_tmpl_id.sudo().with_company(order.company_id).property_account_income_id = self._ntg_invoice_accounts(order)
        invoice = self.env['account.move'].sudo().browse(revision.sudo().action_sab_prepare_ntg_invoice_draft()['res_id'])
        invoice.action_sab_book_ntg_separate()
        self.assertEqual((invoice.state, invoice.amount_untaxed), ('posted', net))
        self.assertEqual((invoice.invoice_line_ids.sale_line_ids, invoice.invoice_line_ids.quantity,
                          invoice.invoice_line_ids.price_unit), (sale, 2, vk))
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, approval)

        import logging
        logging.getLogger(__name__).info(
            'SAB-P NTG OK | EK 17 -> 16 -> 14 -> 12.50 | VK %.2f x 2 | invoice %.2f | %s',
            vk, invoice.amount_untaxed, invoice.state)

    def test_ntg_supplier_before_calculation_and_after_nonbilling(self):
        order = self.order(names=('UV1',))
        cabinet = self.cabinets(order)
        package = self.package(order, cabinet)
        package.action_release_for_purchase()
        article = self.supplier_product(self.replacement)
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinet.id,
                     'article_id': article.id, 'quantity': 2, 'price_unit': 17,
                     'reason': 'SYN offener technischer Zusatzbedarf'})
        extra.action_add()
        req = extra.result_requirement_id
        source = req.bom_line_id
        review = order.sab_purchase_ntg_open_review_id
        def negotiate(ek):
            action = req.action_sab_matrix_review_supplier()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            wizard.line_ids.selected_unit_purchase_price = ek
            wizard.action_apply_without_order()
            self.assertEqual((source.unit_purchase_price, source.source_cabinet_line_id.unit_purchase_price,
                              req.unit_purchase_price), (ek, ek, ek))
        negotiate(15)
        self.assertFalse(source.sab_ntg_purchase_basis or source.sab_purchase_ntg_calculation_ids)
        review.sab_purchase_ntg_no_bill_reason = 'SYN interne Mehrkosten'
        review.action_sab_purchase_ntg_no_bill()
        original = deepcopy(review.sab_purchase_ntg_no_bill_snapshot)
        negotiate(13)
        self.assertTrue(review.sab_purchase_ntg_no_bill_current)
        self.assertEqual(review.sab_purchase_ntg_no_bill_snapshot, original)
        self.assertFalse(order.sab_purchase_ntg_pending_billing or review.invoice_ids)

    def test_ntg_supplier_change_after_approved_quantity_increase(self):
        order = self.order(names=('UV1',))
        cabinet = self.cabinets(order)
        source = cabinet.line_ids
        grid = cabinet.action_sab_technical_grid()
        saved = cabinet.action_sab_technical_save(grid['version'], [
            dict(bom_id=cabinet.id, key=grid['rows'][0]['key'], line_id=source.id, qty=8)])
        review = cabinet.action_sab_technical_review(saved['version'])
        choice = dict(bom_id=cabinet.id, key=str(source.id), usage='project_quantity')
        cabinet.action_sab_technical_release(saved['version'], cabinet.ids, False, review['review_ids'], [choice])
        revision = order.sab_purchase_ntg_open_review_id
        package = cabinet.sab_handover_package_id
        package.action_release_for_purchase()
        revision.sab_purchase_ntg_approval_reference = 'SYN Mehrmenge zum Vertragspreis'
        revision.action_sab_purchase_ntg_approve_customer()
        approval = deepcopy(revision.sab_purchase_ntg_approved_snapshot)
        original = revision._sab_ntg_offer_data()['net']
        delta, = approval['lines']
        self.assertEqual(delta['kind'], 'quantity')
        self.assertEqual(delta['material_quantity'], 2)
        expected_ek = order.currency_id.round(delta['material_quantity'] * delta['unit_ek'])
        self.assertGreater(expected_ek, 0)
        row, = order.sudo()._sab_cabinet_evaluation_rows(order.sudo())
        self.assertEqual(row['ntg_material'], expected_ek)
        original_material = row['material']
        req = package.purchase_requirement_ids.ensure_one()
        article = self.supplier_product(self.product)
        action = req.action_sab_matrix_review_supplier()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        wizard.line_ids.write({'supplier_product_id': article.id, 'selected_unit_purchase_price': 7})
        wizard.action_apply_without_order()
        self.env.invalidate_all()
        self.assertEqual((req.quantity, req.unit_purchase_price, source.unit_purchase_price), (8, 7, 7))
        self.assertEqual(revision.sab_purchase_ntg_approved_snapshot, approval)
        self.assertEqual(revision._sab_ntg_offer_data()['net'], original)
        self.assertEqual(revision.sab_purchase_ntg_overview_status, 'documented')
        row, = order.sudo()._sab_cabinet_evaluation_rows(order.sudo())
        self.assertEqual((row['material'], row['ntg_material']), (original_material, expected_ek))

    def test_sab_revision_does_not_duplicate_native_sales_lines(self):
        """Base quotation, ordinary revision, then one technical addition for UV4."""
        import logging
        from .material_xrechnung import prepare_xrechnung

        prepare_xrechnung(self, self.partner)
        first = self.order(names=('UV1', 'UV4'))
        second = self.env['sale.order'].browse(first.action_create_sab_revision()['res_id'])
        second.action_sab_release_offer()
        second.write({'state': 'sale'})
        cabinets = self.cabinets(second)
        package = self.package(second, cabinets)
        package.action_release_for_purchase()
        extra = self.env['sab.native.stock.extra'].browse(package.action_open_extra_line_wizard()['res_id'])
        extra.write({'package_usage': 'project_ntg', 'cabinet_id': cabinets[-1].id,
                     'article_id': self.supplier_product(self.replacement).id, 'quantity': 2,
                     'price_unit': 17, 'reason': 'SYN Zusatzbedarf UV4'})
        extra.action_add()
        source = extra.result_requirement_id.bom_line_id
        third = second.sab_purchase_ntg_open_review_id
        manual = self.env['sab.purchase.ntg.manual'].browse(source.action_sab_manual_purchase_ntg()['res_id'])
        manual.write({'description': 'SYN NTG Kopierprüfung', 'work_minutes': 15})
        manual.action_apply()
        delta = source.sab_purchase_ntg_selected_line_id.recommended_net_price
        revisions = (first, second, third)
        for index, order in enumerate(revisions, 1):
            priced = order.order_line.filtered(lambda line: not line.display_type)
            unmarked = priced.filtered(lambda line: not line.sab_generated_from_calculation)
            logging.getLogger(__name__).info(
                'SYN Revision %d: native_net=%.2f native_gross=%.2f SAB_net=%.2f SAB_gross=%.2f '
                'priced=%d unmarked=%d unmarked_net=%.2f NTG_net=%.2f',
                index, order.amount_untaxed, order.amount_total, order.sab_offer_net_total,
                order.sab_offer_gross_total, len(priced), len(unmarked),
                sum(unmarked.mapped('price_subtotal')), delta if order == third else 0)
        self.assertGreater(delta, 0)
        self.assertAlmostEqual(third._sab_ntg_offer_data()['net'], delta, places=2)
        for order, expected in zip(revisions, (2, 2, 3)):
            priced = order.order_line.filtered(lambda line: not line.display_type)
            items = order.sab_calculation_line_ids.filtered(lambda line: line.line_type == 'item')
            self.assertEqual(len(items), expected)
            self.assertEqual(len(priced), expected)
            self.assertTrue(all(order.order_line.mapped('sab_generated_from_calculation')))
            self.assertEqual(set(priced.sab_calculation_source_line_id.ids), set(items.ids))
            self.assertAlmostEqual(order.amount_untaxed, order.sab_offer_net_total, places=2)
            self.assertAlmostEqual(order.amount_total, order.sab_offer_gross_total, delta=0.011)
        self.assertEqual(first.amount_total, second.amount_total)
        self.assertAlmostEqual(third.amount_untaxed - second.amount_untaxed, delta, places=2)

    def test_sab_revision_preserves_manual_sales_line(self):
        order = self.env['sale.order'].create({'partner_id': self.partner.id,
            'sab_project_id': self.project.id, 'sab_calculation_source': 'schematic'})
        self.env['sab.offer.calculation.line'].create({
            'order_id': order.id, 'calculation_item_id': self.item.id, 'quantity': 3})
        self.env['sale.order.line'].create({'order_id': order.id,
            'product_id': self.product.odoo_product_id.id, 'product_uom_qty': 1,
            'price_unit': 47, 'name': 'SYN manuell'})
        revision = self.env['sale.order'].browse(order.action_create_sab_revision()['res_id'])
        manual = revision.order_line.filtered(lambda line: not line.sab_generated_from_calculation)
        self.assertEqual(len(manual), 1)
        self.assertEqual((manual.name, manual.price_unit, manual.product_uom_qty), ('SYN manuell', 47, 1))
        generated = revision.order_line - manual
        self.assertEqual(len(generated), 1)
        self.assertEqual(generated.sab_calculation_source_line_id, revision.sab_calculation_line_ids)
