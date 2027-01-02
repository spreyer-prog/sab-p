"""Opt-in acceptance test of the two editable offers, on an untouched DEV seed only."""
import os

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from . import test_bom_material_control as materials
from .quote_to_xrechnung import run_quote_to_commissioned_output_xrechnung


@tagged('-standard', 'sab_dev_seed')
class TestDevelopmentOffers(TransactionCase):
    cabinets = materials.TestMaterialControl.cabinets
    package = materials.TestMaterialControl.package
    _ntg_invoice_accounts = materials.TestMaterialControl._ntg_invoice_accounts

    def test_imported_article_to_xrechnung(self):
        batch = self.env['sab.batch.import'].sudo()
        self.assertTrue(batch._sab_is_test_database())
        key = 'sab_project.dev.synthetic_bootstrap_v1'
        marker = self.env['ir.config_parameter'].sudo().get_param(key)
        self.assertTrue(marker)
        self.assertFalse(batch._sab_load_build_data())
        project_id, offer_ids = marker.split(':')
        self.project = self.env['project.project'].browse(int(project_id)).exists().ensure_one()
        # Connect may still be using the original demo company, while the
        # automatic sample belongs to the isolated EUR company.
        self.assertTrue(self.project.company_id, 'DEV project must belong to its EUR company')
        self.env = self.env(context=dict(self.env.context, allowed_company_ids=self.project.company_id.ids))
        self.project = self.project.with_env(self.env)
        self.assertEqual(self.project.company_id, self.env.company)
        self.assertEqual(self.project.company_id.currency_id, self.env.ref('base.EUR'))
        if os.environ.get('SAB_DEV_CI_REQUIRE_DEDICATED_EUR') == 'yes':
            self.assertEqual(self.project.company_id.name, 'SAB-P Test EUR')
        self.partner = self.project.partner_id
        self.assertEqual(self.partner.ref, 'SABP-SYN-K03')
        offers = self.env['sale.order'].browse([int(i) for i in offer_ids.split(',')]).exists()
        self.assertEqual(len(offers), 2)
        self.assertEqual(offers.company_id, self.project.company_id)
        self.assertEqual(offers.currency_id, self.env.ref('base.EUR'))
        self.assertEqual(offers.sab_project_id, self.project)
        self.assertEqual(offers.partner_id, self.partner)
        self.assertEqual(set(offers.mapped('state')), {'draft'})
        self.assertEqual(set(offers.mapped('sab_offer_release_state')), {'draft'})
        self.assertFalse(offers.invoice_ids)
        lv = offers.filtered(lambda o: o.sab_calculation_source == 'lv').ensure_one()
        order = (offers - lv).ensure_one()
        self.assertEqual(order.sab_calculation_source, 'schematic')
        self.assertEqual(lv.sab_calculation_line_ids.quantity, 6)
        self.assertEqual(lv.sab_calculation_line_ids.lv_position, '01.01.03')
        self.item = offers.sab_calculation_line_ids.calculation_item_id.ensure_one()
        main = self.env['sab.supplier.product'].search([
            ('supplier_id.supplier_number', '=', 'SABP-SYN-L01'),
            ('supplier_article_number', '=', 'SABP-SYN-A01'),
        ]).ensure_one()
        material = self.item.product_line_ids.filtered(lambda line: not line.is_auto_montage_time)
        self.assertEqual(material.ensure_one().odoo_product_id, main.odoo_product_id)
        self.assertEqual(material.quantity, 2)
        for line in offers.sab_calculation_line_ids.filtered('calculation_item_id'):
            self.assertEqual(line.unit_total_minutes, 3)
            self.assertEqual(line.component_snapshot_ids.ensure_one().odoo_product_id, main.odoo_product_id)
            self.assertAlmostEqual(line.unit_material_purchase, 2 * main.net_purchase_price, places=2)
        self.assertGreater(main.purchase_price, 0)
        self.replacement = self.env['sab.product'].create({
            'name': 'SABP-SYN Zusatzteil', 'price_mode': 'fixed', 'fixed_purchase_price': 17,
        })
        run_quote_to_commissioned_output_xrechnung(self, direct_dispatch=True, seed=(lv, order, main))
