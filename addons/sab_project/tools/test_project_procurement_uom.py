"""Execute the operative project quantity helper without an Odoo runtime."""
import ast
import unittest
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from math import isfinite
from types import SimpleNamespace


class ValidationError(Exception):
    pass


class Unit:
    def __init__(self, factor, dimension='pcs'):
        self.factor = factor
        self.dimension = dimension

    rounding = .01

    def _has_common_reference(self, target):
        return self.dimension == target.dimension

    def _compute_quantity(self, quantity, target, rounding_method='HALF-UP', round=True):
        assert rounding_method == 'HALF-UP'
        result = Decimal(str(quantity)) * Decimal(str(self.factor)) / Decimal(str(target.factor))
        return float(result.quantize(Decimal('.01'), rounding=ROUND_HALF_UP) if round else result)

    def compare(self, a, b):
        a, b = _round(a, self.rounding), _round(b, self.rounding)
        return (a > b) - (a < b)


class Requirement:
    def __init__(self, product, unit):
        self.odoo_product_id = product
        self.unit = unit

    def _sab_check_stock_uoms(self, *units):
        if any(u.dimension != self.unit.dimension or u.factor <= 0 for u in units):
            raise ValidationError('Incompatible unit')
        return self.unit


class Move:
    def __init__(self, unit, quantity, state='done', returned=False, origin=None, refund=True, count=True, dropship=False, dropship_returned=False):
        self.product_uom = unit
        self.quantity = quantity
        self.state = state
        self.origin_returned_move_id = origin
        self.to_refund = refund
        self.returned = returned
        self.count = count
        self.dropship = dropship
        self.dropship_returned = dropship_returned

    def _is_purchase_return(self): return self.returned
    def _should_count_for_quantity_received(self): return self.count
    def _is_dropshipped(self): return self.dropship
    def _is_dropshipped_returned(self): return self.dropship_returned


class Line:
    def __init__(self, product, unit, ordered, received, moves=(), method='stock_moves'):
        self.product_id = product
        self.product_uom_id = unit
        self.product_qty = ordered
        self.qty_received = received
        self.qty_received_method = method
        self.moves = moves
        for move in moves:
            if not hasattr(move, 'product_id'):
                move.product_id = product

    def with_context(self, **kw):
        assert kw == {'accrual_entry_date': False}
        return self

    def _get_po_line_moves(self): return self.moves


def _round(quantity, precision_rounding):
    precision = Decimal(str(precision_rounding))
    return float((Decimal(str(quantity)) / precision).quantize(
        Decimal('1'), rounding=ROUND_HALF_UP) * precision)


def load_helpers(path, entry_path=None):
    names = {'_native_requirement_quantities', '_native_line_quantities_in_uom'}
    tree = ast.parse(path.read_text(encoding='utf-8'))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = {'ValidationError': ValidationError, '_': lambda x: x,
                 'isfinite': isfinite, 'float_round': _round}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
    if entry_path:
        names = {'_entry_stock_quantities', '_check_entry_unit', '_entry_rounded_quantity'}
        tree = ast.parse(entry_path.read_text(encoding='utf-8'))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(entry_path), 'exec'), namespace)
    return namespace


def load_helper(path):
    return load_helpers(path)['_native_requirement_quantities']


class ProjectReceiptUnits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.convert = staticmethod(load_helper(Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_project_status.py'))

    def setUp(self):
        self.unit = Unit(1)
        self.pack = Unit(6)
        self.product = SimpleNamespace(uom_id=self.unit)
        self.req = Requirement(self.product, self.unit)

    def check(self, moves, ordered, reported, expected, method='stock_moves', unit=None):
        line = Line(self.product, unit or self.pack, ordered, reported, moves, method)
        self.assertEqual(self.convert(self.req, line), expected)

    def test_confirmed_pack(self): self.check([], 1, 0, (6, 0))
    def test_partial_pack(self): self.check([Move(self.unit, 2)], 1, .33, (6, 2))
    def test_partial_in_pack(self): self.check([Move(self.pack, 2/6)], 1, .33, (6, 2))
    def test_split_pack(self): self.check([Move(self.unit, 2), Move(self.unit, 4)], 1, 1, (6, 6))
    def test_return(self):
        receipt = Move(self.unit, 6)
        self.check([receipt, Move(self.unit, 2, returned=True, origin=receipt)], 1, .67, (6, 4))
    def test_nonrefundable_return(self):
        receipt = Move(self.unit, 6)
        self.check([receipt, Move(self.unit, 2, returned=True, origin=receipt, refund=False)], 1, 1, (6, 6))
    def test_replacement(self):
        receipt = Move(self.unit, 6)
        returned = Move(self.unit, 2, returned=True, origin=receipt)
        self.check([receipt, returned, Move(self.unit, 2, origin=returned)], 1, 1, (6, 6))
    def test_open_cancel_and_unrelated(self): self.check([Move(self.unit, 3, state='assigned'), Move(self.unit, 6, state='cancel'), Move(self.unit, 4, count=False)], 1, 0, (6, 0))
    def test_manual_commercial_quantity(self): self.check([], 1, .5, (6, 3), method='manual')
    def test_same_unit(self): self.check([], 6, 2, (6, 2), unit=self.unit)
    def test_incompatible_order_unit(self):
        with self.assertRaises(ValidationError): self.check([], 1, 0, (0, 0), unit=Unit(1, 'kg'))
    def test_incompatible_move_unit(self):
        with self.assertRaises(ValidationError): self.check([Move(Unit(1, 'kg'), 2)], 1, .33, (0, 0))
    def test_foreign_product(self):
        line = Line(SimpleNamespace(uom_id=Unit(1)), self.pack, 1, 0)
        with self.assertRaises(ValidationError): self.convert(self.req, line)
    def test_meter_roll(self):
        meter = Unit(1, 'm'); roll = Unit(10, 'm'); product = SimpleNamespace(uom_id=meter)
        receipt = Move(meter, 12.5)
        self.assertEqual(self.convert(Requirement(product, meter), Line(product, roll, 2, 1.25, [receipt])), (20, 12.5))
    def test_drop_ship_internal_return_not_double_counted(self):
        receipt = Move(self.unit, 6, dropship=True)
        self.check([receipt, Move(self.unit, 6, origin=receipt)], 1, 1, (6, 6))


class ReceiptEntryStockUnits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = Path(__file__).resolve().parents[1]
        cls.convert = staticmethod(load_helpers(
            module / 'models' / 'sab_odoo_purchase_project_status.py',
            module / 'wizard' / 'sab_receipt_entry.py')['_entry_stock_quantities'])

    def setUp(self):
        self.unit = Unit(1)
        self.pack = Unit(6)
        self.product = SimpleNamespace(uom_id=self.unit)

    def check(self, moves, ordered, reported, expected, unit=None):
        line = Line(self.product, unit or self.pack, ordered, reported, moves)
        self.assertEqual(self.convert(line), (self.unit, *expected))

    def test_partial_pack(self):
        self.check([Move(self.unit, 2), Move(self.unit, 4, state='assigned')], 1, .33, (6, 2))

    def test_fractional_native_pack(self):
        self.check([Move(self.pack, 2/6)], 1, .33, (6, 2))

    def test_completed_pack(self):
        self.check([Move(self.unit, 2), Move(self.unit, 4)], 1, 1, (6, 6))

    def test_return_and_nonrefundable_return(self):
        receipt = Move(self.unit, 6)
        self.check([receipt, Move(self.unit, 2, returned=True, origin=receipt)], 1, .67, (6, 4))
        self.check([receipt, Move(self.unit, 2, returned=True, origin=receipt, refund=False)], 1, 1, (6, 6))

    def test_meter_roll(self):
        meter = Unit(1, 'm'); roll = Unit(10, 'm')
        product = SimpleNamespace(uom_id=meter)
        self.assertEqual(self.convert(Line(product, roll, 2, 1.25, [Move(meter, 12.5)])),
                         (meter, 20, 12.5))

    def test_same_unit(self):
        self.check([Move(self.unit, 2)], 6, 2, (6, 2), unit=self.unit)

    def test_same_unit_missing_history_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, self.unit, 6, 2))

    def test_same_unit_stale_display_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, self.unit, 6, 2, [Move(self.unit, 1)]))

    def test_same_unit_foreign_move_is_rejected(self):
        move = Move(self.unit, 2)
        move.product_id = SimpleNamespace(uom_id=Unit(1))
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, self.unit, 6, 2, [move]))

    def test_same_unit_alternate_move_unit(self):
        self.check([Move(self.pack, .5)], 6, 3, (6, 3), unit=self.unit)

    def test_same_unit_return_and_replacement(self):
        receipt = Move(self.unit, 4)
        returned = Move(self.unit, 1, returned=True, origin=receipt)
        self.check([receipt, returned], 6, 3, (6, 3), unit=self.unit)
        self.check([receipt, returned, Move(self.unit, 1, origin=returned)],
                   6, 4, (6, 4), unit=self.unit)

    def test_same_unit_unbooked_move_does_not_count(self):
        self.check([Move(self.unit, 3, state='assigned')], 6, 0, (6, 0), unit=self.unit)

    def test_same_unit_invalid_move_quantity(self):
        for quantity in (-1, float('nan'), float('inf')):
            with self.subTest(quantity=quantity), self.assertRaises(ValidationError):
                self.convert(Line(self.product, self.unit, 6, 2,
                                  [Move(self.unit, quantity)]))

    def test_incompatible_unit_and_invalid_rounding(self):
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, Unit(1, 'kg'), 1, 0))
        self.pack.rounding = 0
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, self.pack, 1, 0))

    def test_ambiguous_quantities(self):
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, self.pack, 1, .5, [Move(self.unit, 2)]))
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, self.pack, 1.0001, 0))

    def test_foreign_move(self):
        move = Move(self.unit, 2)
        move.product_id = SimpleNamespace(uom_id=Unit(1))
        with self.assertRaises(ValidationError):
            self.convert(Line(self.product, self.pack, 1, .33, [move]))

    def test_nonfinite_or_negative(self):
        for value in (float('nan'), -1):
            with self.assertRaises(ValidationError):
                self.convert(Line(self.product, self.unit, 6, value))


if __name__ == '__main__': unittest.main()
