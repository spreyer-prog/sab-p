"""Exercise the matrix collector with synthetic native order associations."""
from datetime import datetime
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

package = types.ModuleType('matrix_native_link_integrity_package')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
from matrix_native_link_integrity_package.sab_material_matrix_procurement import (
    collect_procurement_details, procurement_cells,
)


class AccessError(Exception):
    pass


class ValidationError(Exception):
    pass


class Record(types.SimpleNamespace):
    def check_access(self, mode):
        if getattr(self, 'restricted', False):
            raise AccessError('restricted')


class Records(list):
    def check_access(self, mode):
        pass

    def mapped(self, path):
        if path != 'bom_id.purchase_requirement_ids':
            raise AssertionError(path)
        return Records([r for line in self for r in line.requirements])


class MatrixNativeLinkIntegrityTests(unittest.TestCase):
    def setUp(self):
        exceptions = types.ModuleType('odoo.exceptions')
        exceptions.AccessError = AccessError
        exceptions.ValidationError = ValidationError
        patcher = patch.dict(sys.modules, {'odoo.exceptions': exceptions})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.product = Record(id=1, default_code='A', uom_id='pcs',
                              product_tmpl_id=Record(sab_purchase_signal='green'))
        self.supplier = Record(name='L')
        self.supplier_product = Record(id=7, supplier_id=self.supplier)
        self.company = Record(id=1)
        self.selector = Record(_candidates=Mock(return_value=Record(ids=[7])))
        self.env = type('Environment', (dict,), {})(
            {'sab.supplier.assignment.wizard': self.selector})
        self.env.companies = [self.company]
        self.lines = Records()
        self.reqs = []
        for index in (1, 2):
            line = Record(id=index, sab_material_removed=False, quantity=2, optional=False,
                          odoo_product_id=self.product, supplier_product_id=self.supplier_product,
                          env=self.env, bom_id=Record(purchase_release_state='released',
                              _sab_purchase_workflow_order=lambda: Record(company_id=self.company)))
            line._sab_material_row = lambda: {'odoo_product_id': 1, 'unit': 'pcs'}
            req = Record(bom_line_id=line, bom_id=line.bom_id, state='open', quantity=2, shortage_quantity=0,
                         odoo_product_id=self.product, supplier_id=self.supplier,
                         supplier_product_id=self.supplier_product, env=self.env,
                         purchase_order_line_id=False, sab_native_quantity_issue=False)
            def check_units(*units):
                if any(unit not in ('pcs', 'pack') for unit in units):
                    raise ValidationError('wrong dimension')
            req._sab_check_stock_uoms = check_units
            req.odoo_purchase_line_id = Record(
                sab_purchase_requirement_id=req, product_id=self.product, product_uom_id='pcs',
                display_type=False, order_id=Record(name='P00%s' % index, state='purchase'),
                date_planned=datetime(2026, 12, 14),
                _sab_check_current_material_identity=Mock())
            line.requirements = [req]
            self.lines.append(line)
            self.reqs.append(req)

    def cells(self):
        details = collect_procurement_details(self.lines, self.lines)
        return procurement_cells([1, 2], details)

    def assert_first_link_unknown(self):
        self.assertEqual(self.cells()[2:], ['P002: 2026-12-14; Nicht erfasst',
                                            'Nicht erfasst', 'P002; Nicht erfasst'])

    def test_valid_orders_and_compatible_packaging(self):
        self.reqs[0].odoo_purchase_line_id.product_uom_id = 'pack'
        self.assertEqual(self.cells()[2:], ['P001: 2026-12-14; P002: 2026-12-14',
                                            '0', 'P001; P002'])

    def test_secondary_grouped_link_requires_its_own_allocation(self):
        first, second = self.reqs
        line = first.odoo_purchase_line_id
        second.odoo_purchase_line_id = line
        line.sab_material_allocation_grouped = True
        line._sab_material_requirements = Mock(return_value=[first, second])
        self.assertEqual(self.cells()[2:], ['P001: 2026-12-14', '0', 'P001'])
        line._sab_material_requirements.return_value = [first]
        self.assertEqual(self.cells()[2:], ['P001: 2026-12-14; Nicht erfasst',
                                            'Nicht erfasst', 'P001; Nicht erfasst'])

    def test_other_requirement_cannot_supply_a_reference(self):
        self.reqs[0].odoo_purchase_line_id.sab_purchase_requirement_id = self.reqs[1]
        self.assert_first_link_unknown()

    def test_nonreciprocal_order_cannot_supply_a_reference(self):
        check = self.reqs[0].odoo_purchase_line_id._sab_check_current_material_identity
        check.side_effect = ValidationError('Keine eindeutige Materialzuordnung')
        self.assert_first_link_unknown()
        check.side_effect = None
        self.assertEqual(self.cells()[2:], ['P001: 2026-12-14; P002: 2026-12-14',
                                            '0', 'P001; P002'])

    def test_wrong_product_cannot_supply_a_reference(self):
        self.reqs[0].odoo_purchase_line_id.product_id = Record(id=99, uom_id='pcs')
        self.assert_first_link_unknown()

    def test_incompatible_unit_cannot_supply_a_reference(self):
        self.reqs[0].odoo_purchase_line_id.product_uom_id = 'kg'
        self.assert_first_link_unknown()

    def test_text_line_cannot_supply_a_reference(self):
        self.reqs[0].odoo_purchase_line_id.display_type = 'line_note'
        self.assert_first_link_unknown()

    def test_restricted_order_remains_unknown(self):
        self.reqs[0].odoo_purchase_line_id.order_id.restricted = True
        self.assert_first_link_unknown()

    def test_cancelled_order_not_treated_as_an_invalid_active_link(self):
        self.reqs[0].odoo_purchase_line_id.order_id.state = 'cancel'
        self.reqs[0].odoo_purchase_line_id.sab_purchase_requirement_id = False
        self.reqs[0].shortage_quantity = 2
        self.assertEqual(self.cells()[2:], ['P002: 2026-12-14', '2', 'P002'])

    def test_unreconciled_history_keeps_verified_order_references(self):
        self.reqs[0].sab_native_quantity_issue = 'inconsistent receipt history'
        self.assertEqual(self.cells()[2:], ['P001: 2026-12-14; P002: 2026-12-14',
                                            'Mengenprüfung erforderlich', 'P001; P002'])
        self.reqs[0].sab_native_quantity_issue = False
        self.assertEqual(self.cells()[3], '0')

    def test_cancelled_history_issue_does_not_hide_open_shortage(self):
        self.reqs[0].sab_native_quantity_issue = 'old receipt issue'
        self.reqs[0].odoo_purchase_line_id.order_id.state = 'cancel'
        self.reqs[0].shortage_quantity = 2
        self.assertEqual(self.cells()[2:], ['P002: 2026-12-14', '2', 'P002'])

    def test_supplier_eligibility_shared_without_changing_verified_order_links(self):
        details = collect_procurement_details(self.lines, self.lines)
        self.assertEqual(details[1]['supplier_statuses'], ['valid', 'valid'])
        self.assertEqual(details[2]['supplier_statuses'], ['valid', 'valid'])
        self.selector._candidates.assert_called_once_with(self.product, self.company)
        self.selector._candidates.return_value = Record(ids=[])
        details = collect_procurement_details(self.lines, self.lines)
        self.assertEqual(details[1]['supplier_statuses'], ['invalid', 'invalid'])
        self.assertEqual(details[2]['supplier_statuses'], ['invalid', 'invalid'])
        self.assertEqual(procurement_cells([1, 2], details)[2:],
                         ['P001: 2026-12-14; P002: 2026-12-14', '0', 'P001; P002'])

    def test_supplier_eligibility_access_error_does_not_hide_verified_shortage(self):
        self.selector._candidates.side_effect = AccessError('restricted supplier selection')
        self.reqs[0].shortage_quantity = 2
        details = collect_procurement_details(self.lines, self.lines)
        self.assertEqual(details[1]['supplier_statuses'], ['unknown', 'unknown'])
        self.assertEqual(details[2]['supplier_statuses'], ['unknown', 'unknown'])
        self.selector._candidates.assert_called_once_with(self.product, self.company)
        self.assertEqual(procurement_cells([1, 2], details)[2:],
                         ['P001: 2026-12-14; P002: 2026-12-14', '2', 'P001; P002'])

    def test_foreign_company_supplier_eligibility_is_not_assumed(self):
        self.env.companies = [Record(id=99)]
        details = collect_procurement_details(self.lines, self.lines)
        self.assertEqual(details[1]['supplier_statuses'], ['unknown', 'unknown'])
        self.assertEqual(details[2]['supplier_statuses'], ['unknown', 'unknown'])
        self.selector._candidates.assert_not_called()
        self.assertEqual(procurement_cells([1, 2], details)[2:],
                         ['P001: 2026-12-14; P002: 2026-12-14', '0', 'P001; P002'])

    def test_foreign_requirement_bom_cannot_supply_a_reference(self):
        self.reqs[0].bom_id = Record(id=99)
        self.assert_first_link_unknown()


if __name__ == '__main__':
    unittest.main()
