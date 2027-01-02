"""Fresh, idle Odoo.sh DEV shell only. Run separately from check_sh_e2e.py.

odoo-bin shell --workers=0 --http-interface=127.0.0.1 --http-port=0 < THIS_FILE
"""
import os
import re

from odoo.tests.shell import run_tests

if (os.environ.get('ODOO_STAGE') not in ('dev', 'development')
        or not re.fullmatch(r'spreyer-prog-sab-p-agent-leitfaden-gesamtstand-[0-9]+', env.cr.dbname)):
    raise RuntimeError('Only the disposable SAB-P development branch is allowed')

tests = [
    # Materialbewertung, Fertigprodukte und Abgleich mit der Finanzbuchhaltung
    'TestSabStandardPurchaseBridge.test_free_stock_native_account_reconciliation',
    'TestSabStandardPurchaseBridge.test_standard_purchase_receipt_and_vendor_bill_flow',
    'TestSabStandardPurchaseBridge.test_three_way_mismatch_requires_current_explicit_approval',
    'TestSabStandardPurchaseBridge.test_three_way_selected_batch_cannot_overbill',
    'TestSabStandardPurchaseBridge.test_three_way_separate_bills_use_posted_history',
    'TestCabinetFirstBom.test_sab_finished_output_account_reconciliation',
    'TestCabinetFirstBom.test_production_cost_requires_exact_cabinet_sources',
    'TestSabStandardCommissioningBridge.test_fifo_partial_finished_value_correction_keeps_delivered_value',
    'TestSabStandardCommissioningBridge.test_received_material_is_commissioned_through_odoo_stock',
    'TestSabStandardPurchaseSupplierReturn.test_receipt_correction_native_booking_and_automatic_reopening',
    'TestSabStockLedgerBatch.test_batch_weighted_value_and_order',
    # Lager, Wareneingang und Inventur
    'TestSabStandardReceiptSecurity.test_native_receipt_rejects_invoice_side_effects_at_both_boundaries',
    'TestSabStandardReceiptSecurity.test_incoming_requires_successful_dispatch_and_warehouse_role',
    'TestSabWarehouseProducts.test_warehouse_opens_shared_product_and_edits_only_purchase_prices',
    'TestSabWarehouseProducts.test_inventory_sets_actual_balance_and_keeps_project_reservations',
    # Projektleitung, Technik, Einkauf und Freigabe
    'TestMaterialControl.test_47_nonadmin_engineer_can_edit_and_release_without_purchasing_role',
    'TestMaterialControl.test_project_matrix_purchase_selection_requires_purchasing_role',
    'TestMaterialControl.test_24_new_user_without_purchasing_role_cannot_open_edit',
    'TestSabStandardProcurementRoleSeparation.test_purchase_approver_does_not_inherit_sab_purchasing',
    'TestSabStandardProcurementRoleSeparation.test_project_manager_without_stock_role_cannot_post_commissioning',
    'TestSabStandardPurchaseApproverEditSecurity.test_pure_approver_cannot_change_order_but_can_approve',
    'TestSabProcurementPermissions.test_project_manager_is_read_only_without_procurement_profile_role',
    'TestSabNativePurchaseCompanyScope.test_foreign_active_company_rejected_before_supplier_dialog_or_order',
    # Fertigung, Auslieferung, Mitarbeiter und interne Kosten
    'TestCabinetFirstBom.test_production_wallboard_readonly_scope',
    'TestCabinetFirstBom.test_dispatch_release_fields_cannot_be_forged_and_employee_cannot_approve',
    'TestSabSecurityPermissions.test_employee_cannot_read_other_employee_step_directly',
    'TestSabSecurityPermissions.test_cost_evidence_has_no_direct_user_access',
    'TestSabSecurityPermissions.test_employee_can_read_only_own_profile',
    'TestSabEmployeeConfidential.test_regular_user_cannot_create_or_read_confidential_notes',
    'TestSabEmployeeConfidential.test_confidential_user_can_open_employee_personnel_record',
    # Kundenfreigabe und Portal
    'TestSabSecurityPermissions.test_release_user_can_publish_customer_content',
    'TestSabSecurityPermissions.test_normal_internal_user_cannot_publish_customer_content',
    'TestSabPortalVisibility.test_document_is_visible_only_to_same_customer',
    'TestSabEmployeeRecordRules.test_employee_sees_only_own_or_qualified_free_steps',
    'TestSabEmployeeRecordRules.test_employee_sees_only_own_times',
    'TestSabEmployeeRecordRules.test_employee_sees_only_own_feedback',
    'TestSabEmployeeRecordRules.test_employee_does_not_receive_time_cost_fields',
    'TestSabEmployeeRecordRules.test_mobile_actions_use_dedicated_employee_views',
    'TestSabEmployeeRecordRules.test_mobile_time_booking_totals_include_other_employees',
    'TestSabEmployeeRecordRules.test_completed_work_remains_available_for_own_explicit_time_booking',
    'TestSabSecurityPermissions.test_profile_created_user_is_not_a_manager',
    'TestSabSecurityPermissions.test_customer_release_role_does_not_grant_project_manager',
    'TestSabSecurityPermissions.test_non_employee_internal_user_has_no_employee_workflow_access',
    'TestSabSecurityPermissions.test_employee_sees_only_own_or_matching_free_steps',
    'TestSabSecurityPermissions.test_employee_cannot_mark_own_photo_processed_or_create_customer_release',
]
if len(tests) != len(set(tests)):
    raise RuntimeError('Duplicate SAB-P test selector')


def fixture_ids():
    journals = env['account.journal'].sudo().with_context(active_test=False)
    users = env['res.users'].sudo().with_context(active_test=False)
    return (
        sorted(journals.search([('code', 'in', ['SB529', 'SB530'])]).ids),
        sorted(users.search([('login', 'in', ['sab.no.release@test.local', 'sab.release@test.local'])]).ids),
    )


print('SAB_DEV_FINANCE_ROLES_BEGIN', env.cr.dbname,
      env['ir.module.module'].search([('name', '=', 'sab_project')]).latest_version,
      'enterprise', 'web_enterprise' in env.registry._init_modules, 'tests', len(tests), flush=True)
before = fixture_ids()
env.cr.rollback()
env.invalidate_all(flush=False)
try:
    report = run_tests(env, ','.join('/sab_project:' + t for t in tests), modules=['sab_project'])
finally:
    env.cr.rollback()
    env.invalidate_all(flush=False)
    if fixture_ids() != before:
        raise RuntimeError('Unexpected test journals or users after rollback')
print('SAB_DEV_FINANCE_ROLES', env.cr.dbname, report, 'skipped', getattr(report, 'skipped', None),
      'journal/user rollback OK', flush=True)
if not report or report.testsRun != len(tests) or report.skipped or not report.wasSuccessful():
    raise RuntimeError('Incomplete or failed SAB-P finance and permissions tests')
print('SAB_DEV_FINANCE_ROLES_PASS', len(tests), flush=True)
