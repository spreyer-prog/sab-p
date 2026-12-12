"""Isolated execution of actual reconciliation methods, not an Odoo runtime."""
import ast
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

MODELS = Path(__file__).resolve().parents[1] / 'models'


class ValidationError(Exception):
    pass


def rounded(value, step):
    step = Decimal(str(step))
    return (Decimal(str(value)) / step).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * step


def float_compare(left, right, *, precision_rounding):
    diff = rounded(left, precision_rounding) - rounded(right, precision_rounding)
    return (diff > 0) - (diff < 0)


class Unit:
    def __init__(self, size=1, rounding=.01, root='piece'):
        self.factor = size
        self.rounding = rounding
        self.root = root

    def _has_common_reference(self, target):
        return self.root == target.root

    def _compute_quantity(self, qty, target, rounding_method='HALF-UP', round=True):
        result = qty * self.factor / target.factor
        return float(rounded(result, target.rounding)) if round else result

    def _compute_price(self, price, target):
        return price * target.factor / self.factor


class Currency:
    rounding = .01

    def _convert(self, price, target, company, conversion_date):
        return price * 2


class PurchaseLine(NS):
    def check_access(self, mode):
        if getattr(self, 'denied', False):
            raise PermissionError()

    def sudo(self):
        return self

    def with_context(self, **kw):
        return self

    def _get_po_line_moves(self):
        return self.moves


def load_model():
    namespace = {'isfinite': isfinite, 'float_compare': float_compare,
                 'ValidationError': ValidationError, '_': lambda message: message}
    helper = ast.parse((MODELS / 'sab_odoo_purchase_project_status.py').read_text())
    function = next(n for n in helper.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_native_line_quantities_in_uom')
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<native quantities>', 'exec'), namespace)
    model = ast.parse((MODELS / 'sab_three_way_match.py').read_text())
    klass = next(n for n in model.body if isinstance(n, ast.ClassDef)
                 and n.name == 'AccountMoveSabThreeWayMatch')
    methods = [n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name in {
        '_sab_check_three_way_unit', '_sab_invoice_quantity_in_purchase_uom',
        '_sab_invoice_net_unit_price_in_purchase_currency', '_sab_three_way_details',
        '_sab_three_way_other_invoiced_qty'}]
    klass.bases = []
    klass.body = methods
    exec(compile(ast.Module(body=[klass], type_ignores=[]), '<three way>', 'exec'), namespace)
    return namespace[klass.name]


class TestThreeWayNativeUnits(unittest.TestCase):
    def setUp(self):
        self.unit = Unit()
        self.pack = Unit(6)
        self.product = NS(uom_id=self.unit)
        self.currency = Currency()
        self.order = NS(currency_id=self.currency)
        self.taxes = NS(ids=[1])
        self.bill = load_model()()
        self.bill.ensure_one = lambda: None
        self.bill.currency_id = self.currency
        self.bill.invoice_date = '2026-12-12'
        self.bill.company_id = 1
        self.bill.id = 1
        self.bill.move_type = 'in_invoice'
        self.order.company_id = 1
        self.rows = []
        self.bill._sab_three_way_purchase_lines = lambda: self.rows

    def purchase(self, *, id=1, unit=None, qty=1, received=6, returned=0, discount=0):
        unit = unit or self.pack
        moves = [NS(state='done', origin_returned_move_id=False,
                    _is_purchase_return=lambda: False, _should_count_for_quantity_received=lambda: True,
                    product_id=self.product, product_uom=self.unit, quantity=received)]
        if returned:
            moves.append(NS(state='done', origin_returned_move_id=True, to_refund=True,
                            _is_purchase_return=lambda: True, product_id=self.product,
                            product_uom=self.unit, quantity=returned))
        return PurchaseLine(id=id, product_id=self.product, product_uom_id=unit,
                            product_qty=qty, qty_received_method='stock_moves',
                            qty_received=float(rounded((received-returned)/unit.factor, unit.rounding)),
                            order_id=self.order, price_unit=25*unit.factor/(1-discount/100),
                            discount=discount, tax_ids=self.taxes, moves=moves, invoice_lines=[])

    def row(self, line, qty, price=25, *, unit=None, discount=0, product=None):
        result = NS(id=len(self.rows)+1, purchase_line_id=line,
                    product_id=product or self.product, product_uom_id=unit or self.unit,
                    quantity=qty, price_unit=price, discount=discount, tax_ids=self.taxes)
        self.rows.append(result)
        return result

    def test_equal_pack_and_piece_prices(self):
        line = self.purchase(discount=20)
        self.row(line, 6, 25)
        result = self.bill._sab_three_way_details()[0]
        self.assertAlmostEqual(result['invoice_net'], 150)
        self.assertFalse(result['price_mismatch'])
        self.assertFalse(result['quantity_mismatch'])

    def test_split_bill_uses_total_not_individual_quantities(self):
        line = self.purchase()
        self.row(line, 4)
        self.row(line, 4)
        details = self.bill._sab_three_way_details()
        self.assertTrue(all(row['quantity_mismatch'] for row in details))
        self.assertAlmostEqual(details[0]['total_invoiced_qty'], 8/6)

    def test_exact_partial_receipt_not_rounded_pack_quantity(self):
        line = self.purchase(received=2)
        self.row(line, 2)
        result = self.bill._sab_three_way_details()[0]
        self.assertAlmostEqual(result['received_qty'], 2/6)
        self.assertFalse(result['quantity_mismatch'])
        self.rows[0].quantity = 2.01
        self.assertTrue(self.bill._sab_three_way_details()[0]['quantity_mismatch'])

    def test_return_subtracts_exact_quantity(self):
        line = self.purchase(received=6, returned=2)
        self.row(line, 4)
        result = self.bill._sab_three_way_details()[0]
        self.assertAlmostEqual(result['received_qty'], 4/6)
        self.assertFalse(result['quantity_mismatch'])
        self.rows[0].quantity = 5
        self.assertTrue(self.bill._sab_three_way_details()[0]['quantity_mismatch'])

    def test_same_item_distinct_purchase_lines_not_mixed(self):
        self.row(self.purchase(id=1), 6)
        self.row(self.purchase(id=2), 6)
        self.assertTrue(all(not row['quantity_mismatch'] for row in self.bill._sab_three_way_details()))

    def test_mixed_units_and_discounts(self):
        line = self.purchase()
        self.row(line, .5, 187.5, unit=self.pack, discount=20)
        self.row(line, 3, 25)
        result = self.bill._sab_three_way_details()
        self.assertTrue(all(not row['price_mismatch'] and not row['quantity_mismatch'] for row in result))
        self.assertAlmostEqual(result[0]['total_invoiced_qty'], 1)

    def test_actual_price_difference_preserved(self):
        self.row(self.purchase(), 6, 26)
        self.assertTrue(self.bill._sab_three_way_details()[0]['price_mismatch'])

    def test_incompatible_unit_and_wrong_product_rejected(self):
        line = self.purchase()
        row = self.row(line, 6, unit=Unit(root='meter'))
        with self.assertRaises(ValidationError):
            self.bill._sab_three_way_details()
        row.product_uom_id = self.unit
        row.product_id = NS(uom_id=self.unit, other=True)
        with self.assertRaises(ValidationError):
            self.bill._sab_three_way_details()

    def test_currency_conversion_after_unit_conversion(self):
        self.bill.currency_id = Currency()
        self.row(self.purchase(), 6, 12.5)
        self.assertFalse(self.bill._sab_three_way_details()[0]['price_mismatch'])

    def test_order_quantity_limit_remains_effective(self):
        self.row(self.purchase(qty=1, received=8), 7)
        self.assertTrue(self.bill._sab_three_way_details()[0]['quantity_mismatch'])

    def history(self, line, qty, *, id=2, kind='in_invoice', state='posted',
                unit=None, company=1, product=None, display='product'):
        line.invoice_lines.append(NS(
            move_id=NS(id=id, move_type=kind, state=state, company_id=company),
            quantity=qty, product_id=product or self.product,
            product_uom_id=unit or self.unit, display_type=display))

    def test_cumulative_separate_bills(self):
        line = self.purchase()
        self.history(line, 4)
        row = self.row(line, 4)
        details = self.bill._sab_three_way_details()[0]
        self.assertAlmostEqual(details['cumulative_invoiced_qty'], 8/6)
        self.assertTrue(details['quantity_mismatch'])
        row.quantity = 2
        self.assertFalse(self.bill._sab_three_way_details()[0]['quantity_mismatch'])

    def test_credit_reduces_posted_quantity(self):
        line = self.purchase()
        self.history(line, 6)
        self.history(line, 2, id=3, kind='in_refund')
        self.row(line, 2)
        self.assertFalse(self.bill._sab_three_way_details()[0]['quantity_mismatch'])
        self.rows[0].quantity = 3
        self.assertTrue(self.bill._sab_three_way_details()[0]['quantity_mismatch'])

    def test_correcting_credit_not_blocked_by_remaining_overbilling(self):
        line = self.purchase()
        self.history(line, 8)
        self.bill.move_type = 'in_refund'
        self.row(line, 1)
        self.assertFalse(self.bill._sab_three_way_details()[0]['quantity_mismatch'])
        self.rows[0].quantity = 9
        self.assertTrue(self.bill._sab_three_way_details()[0]['quantity_mismatch'])

    def test_batch_draft_only_if_selected_and_exclude_self(self):
        line = self.purchase()
        self.history(line, 4, state='draft')
        self.history(line, 6, id=3, state='cancel')
        self.history(line, 6, id=1)
        self.row(line, 4)
        self.assertFalse(self.bill._sab_three_way_details()[0]['quantity_mismatch'])
        self.assertTrue(self.bill._sab_three_way_details(NS(ids=[2]))[0]['quantity_mismatch'])

    def test_history_unit_conversion_and_identity_guard(self):
        line = self.purchase()
        self.history(line, .5, unit=self.pack)
        self.row(line, 3)
        self.assertFalse(self.bill._sab_three_way_details()[0]['quantity_mismatch'])
        self.history(line, 1, id=3, company=2)
        with self.assertRaises(ValidationError):
            self.bill._sab_three_way_details()
        line.invoice_lines.pop()
        self.history(line, 1, id=4, product=NS(uom_id=self.unit, other=True))
        with self.assertRaises(ValidationError):
            self.bill._sab_three_way_details()

    def test_history_access_and_nonfinite_guard(self):
        line = self.purchase()
        self.row(line, 1)
        line.denied = True
        with self.assertRaises(PermissionError):
            self.bill._sab_three_way_details()
        line.denied = False
        self.history(line, float('nan'))
        with self.assertRaises(ValidationError):
            self.bill._sab_three_way_details()


if __name__ == '__main__':
    unittest.main()
