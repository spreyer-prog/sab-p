"""Run in a fresh Odoo.sh DEV shell with odoo-bin shell --workers=0 --http-interface=127.0.0.1 --http-port=0 < THIS_FILE."""
import logging
import os
import re

from odoo.tests.shell import run_tests

if (os.environ.get('ODOO_STAGE') not in ('dev', 'development')
        or not re.fullmatch(r'spreyer-prog-sab-p-agent-leitfaden-gesamtstand-[0-9]+', env.cr.dbname)):
    raise RuntimeError('Only the disposable SAB-P development branch is allowed')
logging.getLogger('odoo.addons.sab_project.tests.quote_to_xrechnung').setLevel(logging.INFO)
tests = [
    'TestMaterialControl.test_sab_cabinet_split_stock_delivery_to_two_invoices',
    'TestMaterialControl.test_sab_cabinet_split_direct_delivery_to_two_invoices',
    'TestMaterialControl.test_direct_delivery_last_unaffected_with_mixed_ntg',
    'TestMaterialControl.test_direct_delivery_unaffected_cabinet_before_ntg_final',
    'TestMaterialControl.test_ntg_partial_multi_cabinet_delivery_to_posted_final',
    'TestMaterialControl.test_delivery_slip_offer_preflight_and_last_row',
    'TestMaterialControl.test_delivery_slip_missing_price_before_send',
    'TestMaterialControl.test_delivery_trip_extra_invoice',
    'TestMaterialControl.test_delivery_trip_final_and_missing_price',
    'TestMaterialControl.test_delivery_trip_two_included',
    'TestMaterialControl.test_cabinet_evaluation_unverified_source_does_not_hide_material',
    'TestMaterialControl.test_delivery_terms_single_legacy_and_fixed_amount',
    'TestMaterialControl.test_delivery_terms_extra_price_ntg',
    'TestMaterialControl.test_delivery_terms_validation',
    'TestMaterialControl.test_supplement_proof_tracks_contact_not_accounting_updates',
    'TestMaterialControl.test_supplement_legacy_proof_still_checked',
    'TestSabProductionWorkflow.test_default_steps_receive_work_areas',
    'TestSabProductionWorkflow.test_compact_areas_keep_every_operation_and_qualification',
    'TestSabProductionWorkflow.test_incomplete_areas_require_configuration',
    'TestSabOrderDashboard.test_free_order_missing_incoming_type_stops_before_create',
    'TestMaterialControl.test_native_purchase_extra_ntg_review_workflow',
    'TestMaterialControl.test_ntg_supplier_change_after_approved_quantity_increase',
    'TestSabOrderDashboard.test_buyer_corrects_contact_and_finds_supplier_type',
    'TestSabStandardPurchaseBridge.test_free_stock_dashboard_dispatch_to_two_receipts',
    'TestSabStandardPurchaseBridge.test_explicit_free_stock_extra_native_receipt_and_return',
    'TestMaterialControl.test_cabinet_evaluation_complete_project_time_comparison',
    'TestMaterialControl.test_cabinet_evaluation_open_order_value_tracks_native_partial_receipt',
    'TestMaterialControl.test_cabinet_evaluation_unordered_and_stock_covered_demand',
    'TestMaterialControl.test_cabinet_evaluation_project_material_includes_unassigned_lv',
    'TestMaterialControl.test_cabinet_evaluation_readable_zero_time_and_unassigned_cabinet',
    'TestMaterialControl.test_native_purchase_ntg_multiple_same_material_components',
    'TestSabSecurityPermissions.test_cost_evidence_has_no_direct_user_access',
    'TestMaterialControl.test_native_purchase_ntg_mail_offer_without_billing',
    'TestMaterialControl.test_verified_delivery_opens_complete_draft',
    'TestMaterialControl.test_uv66_delivery_ntg_then_final',
    'TestMaterialControl.test_uv66_last_delivery_stays_individual',
    'TestMaterialControl.test_uv66_collective_delivery_ntg',
    'TestMaterialControl.test_uv66_explicit_final_without_ntg',
    'TestMaterialControl.test_direct_delivery_last_unaffected_with_mixed_ntg_and_freight',
    'TestMaterialControl.test_sab_cabinet_split_direct_delivery_freight_once',
    'TestMaterialControl.test_mixed_delivery_stock_partial_requires_checked_proposal',
    'TestMaterialControl.test_lv_to_direct_dispatch_xrechnung',
    'TestMaterialControl.test_eur_lv_to_direct_dispatch_xrechnung',
    'TestMaterialControl.test_quote_to_commissioned_output_xrechnung',
    'TestMaterialControl.test_direct_cabinet_proposal_to_xrechnung',
    'TestMaterialControl.test_ntg_partial_direct_delivery_with_freight_to_posted_final',
    'TestMaterialControl.test_direct_delivery_reconciles_sent_supplement',
    'TestMaterialControl.test_ntg_supplier_choice_preserves_offer_approval_and_invoice',
    'TestSabOperationalProcurementAndPrintPath.test_03_production_document_selection_and_direct_print_are_reachable',
    'TestSabEndToEnd.test_complete_project_flow',
    'TestCabinetFirstBom.test_final_inspection_records_each_check_and_prints_per_instance',
    'TestSabStandardPurchaseBridge.test_receipt_entry_preserves_project_requirement_on_partial_and_rest',
    'TestSabOrderDashboard.test_separate_supplier_pdfs_and_no_duplicate_dispatch',
    'TestSabOrderDashboard.test_development_never_falls_back_to_real_vendor',
    'TestSabOrderDashboard.test_vendor_missing_opens_editor_before_approval_and_never_queues',
    'TestSabOrderDashboard.test_order_choice_manual_approval_is_not_a_dispatch',
    'TestSabStandardReceiptSecurity.test_receipt_entry_mixed_partial_rest_and_duplicate',
]
print('SAB_DEV_BEGIN', env.cr.dbname, env['ir.module.module'].search([('name', '=', 'sab_project')]).latest_version,
      'enterprise', 'web_enterprise' in env.registry._init_modules, flush=True)
domain = [('client_order_ref', '=', 'SYN-KUNDENAUFTRAG-UV 5-UV 7')]
before = env['sale.order'].search(domain).ids
env.cr.rollback()
report = run_tests(env, ','.join('/sab_project:' + t for t in tests), modules=['sab_project'])
env.cr.rollback()
env.invalidate_all(flush=False)
if before != env['sale.order'].search(domain).ids:
    raise RuntimeError('Test order did not roll back')
print('SAB_DEV_E2E', env.cr.dbname, report, 'skipped', getattr(report, 'skipped', None), 'order rollback OK')
if not report or report.testsRun != len(tests) or report.skipped or not report.wasSuccessful():
    raise RuntimeError('Incomplete or failed SAB-P test run')
print('SAB_DEV_E2E_PASS', len(tests))
