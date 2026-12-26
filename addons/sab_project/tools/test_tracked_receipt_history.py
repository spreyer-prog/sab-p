"""Exercise the real native quantity reader with synthetic allocation identities."""
import ast
import math
from pathlib import Path
from types import SimpleNamespace as N
import unittest
from unittest.mock import Mock


class ValidationError(Exception):
    pass


model = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_project_status.py'
if not model.exists():
    model = Path(__file__).with_name('sab_odoo_purchase_project_status.py')
names = {'_native_line_quantities_in_uom', '_check_tracked_receipt_move'}
nodes = [n for n in ast.parse(model.read_text(encoding='utf-8')).body
         if isinstance(n, ast.FunctionDef) and n.name in names]
ns = {'ValidationError': ValidationError, '_': lambda message: message, 'isfinite': math.isfinite}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(model), 'exec'), ns)
read = ns['_native_line_quantities_in_uom']


class Unit:
    def _compute_quantity(self, quantity, target, **kwargs):
        return quantity


class Line:
    def with_context(self, **kwargs):
        return self

    def _get_po_line_moves(self):
        return self.moves


class Move(N):
    def _is_purchase_return(self):
        return self.returning

    def _should_count_for_quantity_received(self):
        return True

    def _is_dropshipped(self):
        return False

    def _is_dropshipped_returned(self):
        return False


class TrackedReceiptHistory(unittest.TestCase):
    def setUp(self):
        self.unit = Unit()
        self.product = N(id=1, uom_id=self.unit)
        self.company = N(id=2)
        self.requirement = N(id=3, project_id=N(id=4), bom_id=N(id=5), source_cabinet_bom_id=N(id=6))
        self.line = Line()
        self.line.__dict__.update(sab_material_allocation_tracked=True,
            sab_purchase_requirement_id=self.requirement, order_id=N(company_id=self.company),
            product_id=self.product, product_uom_id=self.unit, product_qty=6,
            qty_received=2, qty_received_method='stock_moves', moves=[],
            _sab_check_persisted_material_allocations=Mock(return_value=True))
        self.next_move_id = 0

    def move(self, quantity=2, **kwargs):
        req = self.line.sab_purchase_requirement_id
        self.next_move_id += 1
        return Move(**dict(dict(id=self.next_move_id, quantity=quantity, state='done', product_id=self.product,
            company_id=self.company, product_uom=self.unit, purchase_line_id=self.line,
            origin_returned_move_id=False, returning=False, to_refund=True,
            sab_purchase_requirement_id=req, sab_project_id=req.project_id if req else False,
            sab_procurement_bom_id=req.bom_id if req else False,
            sab_source_cabinet_bom_id=req.source_cabinet_bom_id if req else False), **kwargs))

    def quantities(self, *moves, **kwargs):
        self.line.moves = moves
        return read(self.line, self.unit, lambda unit: None, **kwargs)

    def test_valid_project_partial_and_rest(self):
        self.assertEqual(self.quantities(self.move(), round_quantity=False), (6, 2))
        self.assertEqual(self.quantities(self.move(), self.move(4), round_quantity=False), (6, 6))

    def test_foreign_or_missing_project_fields(self):
        for field in ('sab_purchase_requirement_id', 'sab_project_id', 'sab_procurement_bom_id',
                      'sab_source_cabinet_bom_id'):
            for value in (False, N(id=99)):
                with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                    self.quantities(self.move(**{field: value}), round_quantity=False)

    def test_foreign_line_or_company(self):
        for kwargs in (dict(purchase_line_id=Line()), dict(purchase_line_id=False),
                       dict(company_id=N(id=99))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                self.quantities(self.move(**kwargs), round_quantity=False)

    def test_return_and_replacement(self):
        origin = self.move(6)
        returned = self.move(2, origin_returned_move_id=origin, returning=True, purchase_line_id=False)
        self.assertEqual(self.quantities(origin, returned, round_quantity=False), (6, 4))
        self.assertEqual(self.quantities(origin, returned, self.move(), round_quantity=False), (6, 6))

    def test_bad_return_origin_and_metadata(self):
        origin = self.move(6)
        for kwargs in (dict(origin_returned_move_id=False),
                       dict(origin_returned_move_id=self.move(6, purchase_line_id=Line())),
                       dict(origin_returned_move_id=self.move(6, sab_project_id=False)),
                       dict(sab_project_id=False), dict(purchase_line_id=Line())):
            args = dict(origin_returned_move_id=origin, returning=True)
            args.update(kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(ValidationError):
                self.quantities(origin, self.move(**args), round_quantity=False)

    def test_explicit_free_stock_and_foreign_assignment(self):
        self.line.sab_purchase_requirement_id = False
        self.assertEqual(self.quantities(self.move(), round_quantity=False), (6, 2))
        with self.assertRaises(ValidationError):
            self.quantities(self.move(sab_project_id=N(id=4)), round_quantity=False)

    def test_persisted_source_is_checked_even_before_receipt(self):
        self.line._sab_check_persisted_material_allocations.side_effect = ValidationError('invalid source')
        with self.assertRaisesRegex(ValidationError, 'invalid source'):
            self.quantities(round_quantity=False)

    def test_same_unit_display_does_not_skip_tracked_history(self):
        self.assertEqual(self.quantities(self.move(4)), (6, 4))
        with self.assertRaises(ValidationError):
            self.quantities(self.move(sab_project_id=False))

    def test_legacy_and_excluded_moves_unchanged(self):
        origin = self.move(6)
        ignored = self.move(2, returning=True, origin_returned_move_id=origin, to_refund=False,
                            sab_project_id=False)
        pending = self.move(4, state='assigned', sab_project_id=False)
        self.assertEqual(self.quantities(origin, ignored, pending, round_quantity=False), (6, 6))
        self.line.sab_material_allocation_tracked = False
        self.assertEqual(self.quantities(self.move(sab_project_id=False), round_quantity=False), (6, 2))

    def test_return_of_return_keeps_original_allocation(self):
        origin = self.move(6)
        returned = self.move(2, returning=True, origin_returned_move_id=origin, purchase_line_id=False)
        replacement = self.move(2, origin_returned_move_id=returned)
        self.assertEqual(self.quantities(origin, returned, replacement, round_quantity=False), (6, 6))
        returned_again = self.move(1, returning=True, origin_returned_move_id=replacement)
        self.assertEqual(self.quantities(origin, returned, replacement, returned_again), (6, 5))

    def test_return_of_return_rejects_bad_ancestors(self):
        for kwargs in (dict(purchase_line_id=Line()), dict(state='assigned'),
                       dict(sab_source_cabinet_bom_id=False), dict(company_id=N(id=99))):
            with self.subTest(kwargs=kwargs):
                origin = self.move(6)
                returned = self.move(2, **dict(dict(returning=True, origin_returned_move_id=origin), **kwargs))
                replacement = self.move(2, origin_returned_move_id=returned)
                with self.assertRaises(ValidationError):
                    self.quantities(replacement, round_quantity=False)

    def test_return_of_return_rejects_foreign_or_missing_root(self):
        for purchase_line in (Line(), False):
            with self.subTest(purchase_line=purchase_line):
                origin = self.move(6, purchase_line_id=purchase_line)
                returned = self.move(2, returning=True, origin_returned_move_id=origin)
                replacement = self.move(2, origin_returned_move_id=returned)
                with self.assertRaises(ValidationError):
                    self.quantities(replacement, round_quantity=False)
                with self.assertRaises(ValidationError):
                    self.quantities(self.move(1, returning=True, origin_returned_move_id=replacement))

    def test_return_chain_rejects_cycle(self):
        origin = self.move(6)
        returned = self.move(2, returning=True, origin_returned_move_id=origin)
        origin.origin_returned_move_id = returned
        with self.assertRaises(ValidationError):
            self.quantities(origin)

    def test_free_stock_return_chain_rejects_project_ancestor(self):
        self.line.sab_purchase_requirement_id = False
        origin = self.move(6)
        returned = self.move(2, returning=True, origin_returned_move_id=origin)
        replacement = self.move(2, origin_returned_move_id=returned)
        self.assertEqual(self.quantities(origin, returned, replacement), (6, 6))
        origin.sab_project_id = N(id=99)
        with self.assertRaises(ValidationError):
            self.quantities(replacement)


if __name__ == '__main__':
    unittest.main()
