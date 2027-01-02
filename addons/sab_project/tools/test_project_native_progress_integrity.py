"""Execute the operative project progress helpers with isolated ORM doubles."""
import ast
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as N
import unittest
from unittest.mock import Mock


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


def convert(requirement, line, *, round_quantity=True):
    if line.product_id != requirement.odoo_product_id:
        raise ValidationError('wrong product')
    if line.error:
        raise line.error
    return line.quantities if round_quantity else getattr(line, 'exact', line.quantities)


source = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_project_status.py'
names = {'_verified_native_requirement_quantities', '_reconciled_native_requirement_quantities',
         '_project_native_purchase_progress', '_readable_native_purchase_order',
         '_native_requirement_receipt_status', '_native_requirement_display_receipt_status'}
nodes = [node for node in ast.parse(source.read_text(encoding='utf-8')).body
         if isinstance(node, ast.FunctionDef) and node.name in names]
scope = {'isfinite': isfinite, 'ValidationError': ValidationError, 'AccessError': AccessError,
         '_': lambda message: message, '_native_requirement_quantities': convert}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), scope)
progress = scope['_project_native_purchase_progress']

# Exercise the real origin guard, not a permissive replacement for it.
requirement_source = source.with_name('sab_purchase_requirement.py')
requirement_class, = [node for node in ast.parse(requirement_source.read_text(encoding='utf-8')).body
                      if isinstance(node, ast.ClassDef) and node.name == 'SabPurchaseRequirement']
origin_guard, = [node for node in requirement_class.body
                 if isinstance(node, ast.FunctionDef) and node.name == '_sab_check_bom_source']
exec(compile(ast.Module(body=[origin_guard], type_ignores=[]), str(requirement_source), 'exec'), scope)


class Requirement(N):
    _sab_check_bom_source = scope['_sab_check_bom_source']

    def __iter__(self):
        return iter((self,))


class ProjectProgress(unittest.TestCase):
    def setUp(self):
        self.product = object()
        bom = N(id=10)
        self.req = Requirement(odoo_product_id=self.product, bom_id=bom,
                               bom_line_id=N(id=20, bom_id=bom), check_access=Mock())
        self.line = N(display_type=False, product_id=self.product,
                      sab_purchase_requirement_id=self.req, order_id=N(state='purchase', check_access=Mock(), sab_is_suite_order=True,
                                                         sab_order_dispatch_state='sent', sab_order_sent_at=True),
                      check_access=Mock(),
                      qty_received_method='manual', product_qty=6, qty_received=2,
                      error=None, quantities=(6, 2),
                      _sab_check_current_material_identity=Mock())

    def check(self):
        return progress(self.req, self.line, 6)

    def test_partial(self):
        self.assertEqual(self.check(), (4, 2, False))
        self.req.check_access.assert_called_once_with('read')

    def test_invalid_origin_contributes_no_progress(self):
        self.req.bom_line_id.bom_id = N(id=11)
        ordered, received, issue = self.check()
        self.assertEqual((ordered, received), (0, 0))
        self.assertIn('Stücklistenposition', issue)

    def test_missing_origin_contributes_no_progress(self):
        bom, line = self.req.bom_id, self.req.bom_line_id
        for field in ('bom_id', 'bom_line_id'):
            with self.subTest(field=field):
                self.req.bom_id, self.req.bom_line_id = bom, line
                setattr(self.req, field, False)
                ordered, received, issue = self.check()
                self.assertEqual((ordered, received), (0, 0))
                self.assertIn('Stücklistenposition', issue)

    def test_origin_access_error_not_swallowed(self):
        self.req.check_access.side_effect = PermissionError('origin not visible')
        with self.assertRaises(PermissionError):
            self.check()

    def test_native_acl_denied_excludes_commercial_progress(self):
        for record in (self.line, self.line.order_id):
            with self.subTest(record=record):
                record.check_access.side_effect = AccessError('restricted')
                ordered, received, issue = self.check()
                self.assertEqual((ordered, received), (0, 0))
                self.assertIn('nicht vollständig einsehbar', issue)
                self.line._sab_check_current_material_identity.assert_not_called()
                record.check_access.side_effect = None
        self.assertEqual(self.check(), (4, 2, False))

    def test_approved_but_not_dispatched_does_not_count_as_ordered(self):
        order = self.line.order_id
        for state, sent_at in [('pending', False), ('failed', False), ('sent', False)]:
            with self.subTest(state=state):
                order.sab_order_dispatch_state, order.sab_order_sent_at = state, sent_at
                self.assertEqual(self.check(), (0, 2, False))
        order.sab_order_dispatch_state, order.sab_order_sent_at = 'sent', True
        self.assertEqual(self.check(), (4, 2, False))

    def test_non_suite_order_keeps_native_progress(self):
        self.line.order_id.sab_is_suite_order = False
        self.line.order_id.sab_order_sent_at = False
        self.assertEqual(self.check(), (4, 2, False))

    def test_draft(self):
        self.line.order_id.state = 'draft'
        self.line.quantities = (6, 0)
        self.assertEqual(self.check(), (0, 0, False))

    def test_overdelivery(self):
        self.line.quantities = (6, 8)
        self.assertEqual(self.check(), (0, 6, False))

    def test_reciprocal_identity_issue_excludes_commercial_progress(self):
        self.line._sab_check_current_material_identity.side_effect = ValidationError(
            'Keine eindeutige Materialzuordnung')
        self.assertEqual(self.check(), (0, 0, 'Keine eindeutige Materialzuordnung'))
        self.line._sab_check_current_material_identity.assert_called_once_with()
        self.line._sab_check_current_material_identity.side_effect = None
        self.assertEqual(self.check(), (4, 2, False))

    def test_wrong_requirement(self):
        self.line.sab_purchase_requirement_id = object()
        self.assertTrue(self.check()[2])
        self.assertEqual(self.check()[:2], (0, 0))

    def test_text(self):
        self.line.display_type = 'line_note'
        self.assertTrue(self.check()[2])

    def test_wrong_product(self):
        self.line.product_id = object()
        self.assertTrue(self.check()[2])

    def test_unit_error(self):
        self.line.error = ValidationError('wrong unit')
        self.assertEqual(self.check(), (0, 0, 'wrong unit'))

    def test_invalid_quantity(self):
        for q in [(float('nan'), 0), (-1, 0), (6, float('inf'))]:
            with self.subTest(q=q):
                self.line.quantities = q
                self.assertTrue(self.check()[2])

    def test_access_error(self):
        self.line.error = PermissionError('not allowed')
        with self.assertRaises(PermissionError):
            self.check()

    def test_negative_net_is_not_valid_purchase_progress(self):
        self.line.quantities = (6, -2)
        ordered, received, issue = self.check()
        self.assertEqual((ordered, received), (0, 0))
        self.assertTrue(issue)


    def test_exact_status_rounding_hides_one_remaining(self):
        self.line.quantities = (250, 250)
        self.line.exact = (250, 249)
        self.assertEqual(scope['_native_requirement_receipt_status'](self.req, self.line), 'partial_received')

    def test_exact_status_complete_then_return(self):
        self.line.exact = (250, 250)
        self.assertEqual(scope['_native_requirement_receipt_status'](self.req, self.line), 'received')
        self.line.exact = (250, 249)
        self.assertEqual(scope['_native_requirement_receipt_status'](self.req, self.line), 'partial_received')

    def test_exact_status_zero_and_overdelivery(self):
        for quantities, expected in [((250, 0), 'ordered'), ((0, 0), 'ordered'),
                                     ((250, 251), 'received'), ((250, -1), 'ordered')]:
            with self.subTest(quantities=quantities):
                self.line.exact = quantities
                self.assertEqual(scope['_native_requirement_receipt_status'](self.req, self.line), expected)

    def test_exact_status_invalid_scope_fails_booking_but_not_display(self):
        for pair in [(float('nan'), 0), (250, float('inf')), (-1, 0)]:
            with self.subTest(pair=pair):
                self.line.exact = pair
                with self.assertRaises(ValidationError):
                    scope['_native_requirement_receipt_status'](self.req, self.line)
                self.assertEqual(scope['_native_requirement_display_receipt_status'](self.req, self.line), 'ordered')
        self.line.exact = (250, 250)
        self.line.sab_purchase_requirement_id = object()
        with self.assertRaises(ValidationError):
            scope['_native_requirement_receipt_status'](self.req, self.line)
        self.assertEqual(scope['_native_requirement_display_receipt_status'](self.req, self.line), 'ordered')

    def test_exact_status_access_error_not_swallowed(self):
        self.line.error = PermissionError('not allowed')
        with self.assertRaises(PermissionError):
            scope['_native_requirement_display_receipt_status'](self.req, self.line)


if __name__ == '__main__':
    unittest.main()
