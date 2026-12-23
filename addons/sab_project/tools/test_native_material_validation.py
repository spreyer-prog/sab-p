"""Execute the actual native material checks and display adapter in isolation."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_native_purchase_material_validation.py'
source = ast.parse(path.read_text(encoding='utf-8'))
functions = [node for node in source.body if isinstance(node, ast.FunctionDef)]
convert = Mock(return_value=(6, 4))
ns = {'ValidationError': ValidationError, 'AccessError': AccessError, '_': lambda text: text,
      '_reconciled_native_requirement_quantities': convert}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), ns)
status_path = path.with_name('sab_odoo_purchase_project_status.py')
access_guard, = [node for node in ast.parse(status_path.read_text(encoding='utf-8')).body
                 if isinstance(node, ast.FunctionDef) and node.name == '_readable_native_purchase_order']
exec(compile(ast.Module(body=[access_guard], type_ignores=[]), str(status_path), 'exec'), ns)
validate = ns['_assert_bound_material_line']
display = ns['_requirement_display_quantities']


# Execute the actual origin guard instead of bypassing it with a no-op mock.
origin_path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_requirement.py'
origin_tree = ast.parse(origin_path.read_text(encoding='utf-8'))
origin_class, = [node for node in origin_tree.body
                 if isinstance(node, ast.ClassDef) and node.name == 'SabPurchaseRequirement']
origin_guard, = [node for node in origin_class.body
                 if isinstance(node, ast.FunctionDef) and node.name == '_sab_check_bom_source']
origin_ns = {'ValidationError': ValidationError, '_': lambda message: message}
exec(compile(ast.Module(body=[origin_guard], type_ignores=[]), str(origin_path), 'exec'), origin_ns)


class Requirement(NS):
    def __iter__(self):
        return iter((self,))

    def check_access(self, operation):
        assert operation == 'read'

    _sab_check_bom_source = origin_ns['_sab_check_bom_source']


class TestNativeMaterialValidation(unittest.TestCase):
    def setUp(self):
        convert.reset_mock(return_value=True, side_effect=True)
        convert.return_value = (6, 4)
        self.product = NS(uom_id='pcs')
        bom = NS(id=10)
        self.requirement = Requirement(odoo_product_id=self.product, _sab_check_stock_uoms=Mock(),
                                       bom_id=bom, bom_line_id=NS(id=20, bom_id=bom))
        self.line = NS(sab_purchase_requirement_id=self.requirement, display_type=False,
                       product_id=self.product, product_uom_id='pack', order_id=NS(state='purchase', check_access=Mock()),
                       check_access=Mock(),
                       _sab_check_current_material_identity=Mock())
        self.requirement.odoo_purchase_line_id = self.line
        self.requirement.odoo_purchase_state = 'purchase'

    def test_valid_pack_checks_both_units(self):
        validate(self.line)
        self.requirement._sab_check_stock_uoms.assert_called_once_with('pack', 'pcs')

    def test_foreign_bom_rejected_and_display_flags_issue(self):
        self.requirement.bom_line_id.bom_id = NS(id=11)
        with self.assertRaisesRegex(ValidationError, 'Stücklistenposition'):
            validate(self.line)
        self.requirement._sab_check_stock_uoms.assert_not_called()
        ordered, received, issue = display(self.requirement)
        self.assertEqual((ordered, received), (0, 0))
        self.assertIn('Stücklistenposition', issue)
        convert.assert_not_called()

    def test_unbound_manual_and_text_lines_unaffected(self):
        validate(NS(sab_purchase_requirement_id=False))

    def test_foreign_product_rejected(self):
        self.line.product_id = NS(uom_id='kg')
        with self.assertRaisesRegex(ValidationError, 'Materialbedarfs'):
            validate(self.line)
        self.requirement._sab_check_stock_uoms.assert_not_called()

    def test_bound_text_line_rejected(self):
        self.line.display_type = 'line_note'
        with self.assertRaises(ValidationError):
            validate(self.line)

    def test_wrong_dimension_rejected(self):
        self.requirement._sab_check_stock_uoms.side_effect = ValidationError('Inkompatibel')
        with self.assertRaisesRegex(ValidationError, 'Inkompatibel'):
            validate(self.line)

    def test_display_reuses_exact_conversion(self):
        self.assertEqual(display(self.requirement), (6, 4, False))
        convert.assert_called_once_with(self.requirement, self.line)

    def test_duplicate_reciprocal_identity_is_not_valid_received_quantity(self):
        self.line._sab_check_current_material_identity.side_effect = ValidationError(
            'Keine eindeutige Materialzuordnung')
        self.assertEqual(display(self.requirement), (0, 0, 'Keine eindeutige Materialzuordnung'))
        convert.assert_not_called()
        self.line._sab_check_current_material_identity.side_effect = None
        self.assertEqual(display(self.requirement), (6, 4, False))

    def test_cancelled_line_not_counted(self):
        self.line.order_id.state = 'cancel'
        self.assertEqual(display(self.requirement), (0, 0, False))
        convert.assert_not_called()

    def test_restricted_order_is_not_counted(self):
        for record in (self.line, self.line.order_id):
            with self.subTest(record=record):
                record.check_access.side_effect = AccessError('restricted')
                ordered, received, issue = display(self.requirement)
                self.assertEqual((ordered, received), (0, 0))
                self.assertIn('nicht vollständig einsehbar', issue)
                convert.assert_not_called()
                record.check_access.side_effect = None
        self.assertEqual(display(self.requirement), (6, 4, False))

    def test_no_order(self):
        self.requirement.odoo_purchase_line_id = False
        self.assertEqual(display(self.requirement), (0, 0, False))
        convert.assert_not_called()

    def test_inconsistent_history_explicitly_flagged(self):
        self.line.product_id = NS(uom_id='kg')
        ordered, received, issue = display(self.requirement)
        self.assertEqual((ordered, received), (0, 0))
        self.assertIn('Materialbedarfs', issue)
        convert.assert_not_called()

    def test_inconsistent_inverse_explicitly_flagged(self):
        self.line.sab_purchase_requirement_id = False
        self.assertIn('Materialzuordnung', display(self.requirement)[2])
        convert.assert_not_called()

    def test_inconsistent_receipt_unit_explicitly_flagged(self):
        convert.side_effect = ValidationError('Fehler im Zugang')
        self.assertEqual(display(self.requirement), (0, 0, 'Fehler im Zugang'))


if __name__ == '__main__':
    unittest.main()
