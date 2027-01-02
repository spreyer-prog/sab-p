"""Check real Odoo test evidence, not just the process exit code."""
import argparse
import ast
import re
from pathlib import Path


TARGETS = {
    'test_sab_order_dashboard.py': 'TestSabOrderDashboard',
    'test_sab_purchase_cost_review.py': 'TestSabPurchaseCostReview',
    'test_operational_procurement_and_print_path.py': 'TestSabOperationalProcurementAndPrintPath',
    'test_free_offer_position.py': 'TestSabFreeOfferPosition',
    'test_ntg_pricing.py': 'TestSabNtgPricing',
    'test_offer_workspaces.py': 'TestSabOfferCalculationWorkspaces',
    'test_native_purchase_requirement_identity.py': 'TestSabNativePurchaseRequirementIdentity',
    'test_native_purchase_company_scope.py': 'TestSabNativePurchaseCompanyScope',
    'test_minimum_stock_shared_operational.py': 'TestSabSharedMinimumStock',
    'test_standard_purchase_selection_and_supplier_choice.py': 'TestSabStandardPurchaseSelectionAndSupplierChoice',
    'test_minimum_stock_bound_receipt_adapter.py': 'TestSabMinimumStockBoundReceiptAdapter',
    'test_minimum_stock_transaction_gate.py': 'TestMinimumStockTransactionGate',
    'test_purchase_dispatch_binding.py': 'TestPurchaseDispatchBinding',
    'test_production_report_upgrade.py': 'TestSabProductionReportUpgrade',
    'test_production_document_cabinet_quantity.py': 'TestSabProductionDocumentCabinetQuantity',
    'test_production_print_selection.py': 'TestSabProductionPrintSelection',
    'test_employee_record_rules.py': 'TestSabEmployeeRecordRules',
    'test_time_entry.py': 'TestSabTimeEntry',
    'test_portal_visibility.py': 'TestSabPortalVisibility',
    'test_portal_http.py': 'TestSabPortalHttp',
    'test_customer_status.py': 'TestSabCustomerStatus',
    'test_project_document.py': 'TestSabProjectDocument',
    'test_employee_feedback.py': 'TestSabEmployeeFeedback',
    'test_security_permissions.py': 'TestSabSecurityPermissions',
    'test_cabinet_offer_rows.py': 'TestSabCabinetOfferRows',
    'test_bom_cabinet_first.py': 'TestCabinetFirstBom',
    'test_schematic_switchboard.py': 'TestSabSchematicSwitchboard',
    'test_standard_purchase_bridge.py': 'TestSabStandardPurchaseBridge',
    'test_standard_receipt_security.py': 'TestSabStandardReceiptSecurity',
    'test_standard_commissioning_bridge.py': 'TestSabStandardCommissioningBridge',
    'test_standard_purchase_supplier_return.py': 'TestSabStandardPurchaseSupplierReturn',
    'test_standard_stock_uom_bridge.py': 'TestSabStandardStockUomBridge',
    'test_stock_ledger_batch.py': 'TestSabStockLedgerBatch',
    'test_purchase_signal_revision.py': 'TestPurchaseSignalRevision',
    'test_purchase_signal_line_revision.py': 'TestPurchaseSignalLineRevision',
    'test_purchase_signal_scope.py': 'TestPurchaseSignalScope',
    'test_purchase_signal_request.py': 'TestPurchaseSignalRequest',
    'test_purchase_signal_order_revision.py': 'TestPurchaseSignalOrderRevision',
    'test_purchase_signal_membership_revision.py': 'TestPurchaseSignalMembershipRevision',
    'test_purchase_signal_uom_revision.py': 'TestPurchaseSignalUomRevision',
    'test_bom_material_control.py': 'TestMaterialControl',
    'test_material_supplier_selection.py': 'TestMaterialSupplierSelection',
    'test_material_order_locking.py': 'TestMaterialOrderLocking',
    'test_standard_purchase_approver_edit_security.py': 'TestSabStandardPurchaseApproverEditSecurity',
    'test_standard_purchase_approval.py': 'TestSabStandardPurchaseApproval',
    'test_minimum_stock_and_delivery_overdue.py': 'TestSabMinimumStockAndDeliveryOverdue',
}
SUMMARY = re.compile(r'(\d+) failed,\s*(\d+) error\(s\) of (\d+) tests when loading database')
START = re.compile(r'\bStarting (\w+\.test_\w+)\s+\.\.\.')
SKIP = re.compile(r'Test suite halted|Remaining tests will be skipped|\bSKIP(?:PED)?:\s*Test', re.I)


def expected_tests(directory, targets=TARGETS):
    expected = set()
    for filename, class_name in targets.items():
        tree = ast.parse((directory / filename).read_text(encoding='utf-8'))
        classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name]
        if len(classes) != 1:
            raise ValueError(f'Expected exactly one {class_name} in {filename}')
        methods = [node.name for node in classes[0].body
                   if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_')]
        if not methods or len(methods) != len(set(methods)):
            raise ValueError(f'Missing or duplicate test methods in {class_name}')
        expected.update(f'{class_name}.{method}' for method in methods)
    if not expected:
        raise ValueError('No targeted tests')
    return expected


def verify(log, expected):
    if not expected:
        raise ValueError('No expected tests')
    summaries = list(SUMMARY.finditer(log))
    if len(summaries) != 1:
        raise ValueError(f'Expected one Odoo test result, found {len(summaries)}')
    summary = summaries[0]
    failures, errors, count = map(int, summary.groups())
    if failures or errors:
        raise ValueError(f'Odoo reported {failures} failures and {errors} errors')
    if SKIP.search(log):
        raise ValueError('Odoo reported skipped or halted tests')
    missing = expected - set(START.findall(log[:summary.start()]))
    if missing:
        raise ValueError('Missing test execution: ' + ', '.join(sorted(missing)))
    if count < len(expected):
        raise ValueError(f'Odoo counted only {count} of {len(expected)} expected tests')
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tests-dir', type=Path, default=Path(__file__).resolve().parents[1] / 'tests')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--tags', action='store_true')
    group.add_argument('--check', type=Path)
    args = parser.parse_args()
    try:
        expected = expected_tests(args.tests_dir)
        if args.tags:
            print(','.join('/sab_project:' + name for name in TARGETS.values()))
        else:
            count = verify(args.check.read_text(encoding='utf-8', errors='replace'), expected)
            print(f'Odoo Community integration: {count} reported tests, all {len(expected)} targeted methods started, zero failures/errors.')
    except (OSError, SyntaxError, ValueError) as error:
        parser.exit(1, f'Integration evidence rejected: {error}\n')


if __name__ == '__main__':
    main()
