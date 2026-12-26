"""Isolated checks of the actual original-contract credit posting helpers."""
import ast
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class ValidationError(Exception):
    pass


def compare(a, b, precision_rounding):
    def units(q):
        return (Decimal(str(q)) / Decimal(str(precision_rounding))).quantize(
            Decimal('1'), rounding=ROUND_HALF_UP)
    return (units(a) > units(b)) - (units(a) < units(b))


class Currency:
    def compare_amounts(self, a, b):
        return compare(a, b, .01)


class Unit:
    def __init__(self, factor=1, root='piece'):
        self.factor, self.root, self.rounding = factor, root, .01

    def _has_common_reference(self, target):
        return self.root == target.root

    def _compute_quantity(self, qty, target, round=False):
        return qty * self.factor / target.factor


def matches(order, move):
    return bool(order.partner_invoice_id.commercial_partner_id
                and order.partner_invoice_id.commercial_partner_id == move.partner_id.commercial_partner_id)


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_billing.py'
if not path.exists():
    path = Path(__file__).with_name('candidate.py')
selected = {'_check_invoice_quantity_units', '_linked_invoice_entry_amounts',
            '_linked_invoice_quantities', '_quantity_exceeds', '_check_original_purchase_ntg_refunds'}
methods = [node for node in ast.parse(path.read_text(encoding='utf-8')).body
           if isinstance(node, ast.FunctionDef) and node.name in selected]
context = dict(ValidationError=ValidationError, _=lambda x: x, isfinite=isfinite,
               float_compare=compare, invoice_customer_matches=matches)
exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), context)
check = context['_check_original_purchase_ntg_refunds']


class RefundPostingTest(unittest.TestCase):
    def setUp(self):
        self.unit, self.currency = Unit(), Currency()
        self.order = NS(company_id=1, currency_id=self.currency,
                        partner_invoice_id=NS(commercial_partner_id=5),
                        sab_purchase_ntg_review_ids=[NS(sab_purchase_ntg_review=True)])
        self.line = NS(id=10, display_type=False, is_downpayment=False, price_subtotal=1000,
                       product_id=7, product_uom_id=self.unit, order_id=self.order, invoice_lines=[])
        self.order.order_line = [self.line]
        self.invoice = self.move('out_invoice', 'posted', 1)
        self.refund = self.move('out_refund', 'draft', 2)
        self.add(self.invoice, 10, 1000)

    def move(self, kind, state, id):
        return NS(move_type=kind, state=state, id=id, payment_state='not_paid', company_id=1,
                  currency_id=self.currency, partner_id=NS(commercial_partner_id=5))

    def add(self, move, qty, net, **kw):
        row = NS(move_id=move, quantity=qty, price_subtotal=net, product_id=7,
                 product_uom_id=self.unit, sale_line_ids=NS(ids=[10]))
        row.__dict__.update(kw)
        self.line.invoice_lines.append(row)
        return row

    def test_valid(self):
        self.add(self.refund, 1, 100)
        check(self.order, [self.refund])

    def test_excess_qty(self):
        self.add(self.refund, 11, 100)
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'):
            check(self.order, [self.refund])

    def test_excess_net(self):
        self.add(self.refund, 1, 1001)
        with self.assertRaisesRegex(ValidationError, 'netto fakturierten Betrag'):
            check(self.order, [self.refund])

    def test_wrong_links(self):
        self.add(self.refund, 1, 100, sale_line_ids=NS(ids=[10, 20]))
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'):
            check(self.order, [self.refund])

    def test_wrong_unit(self):
        self.add(self.refund, 1, 100, product_uom_id=Unit(root='meter'))
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
            check(self.order, [self.refund])

    def test_wrong_product(self):
        self.add(self.refund, 1, 100, product_id=8)
        with self.assertRaisesRegex(ValidationError, 'Artikel, Firma oder Währung'):
            check(self.order, [self.refund])

    def test_prior_credit_and_batch(self):
        old = self.move('out_refund', 'posted', 3)
        second = self.move('out_refund', 'draft', 4)
        self.add(old, 5, 500)
        self.add(self.refund, 3, 300)
        self.add(second, 3, 300)
        check(self.order, [self.refund])
        check(self.order, [second])
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'):
            check(self.order, [self.refund, second])

    def test_draft_invoice_does_not_fund_credit(self):
        self.invoice.state = 'draft'
        self.add(self.refund, 1, 100)
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'):
            check(self.order, [self.refund])

    def test_price_only_credit(self):
        self.add(self.refund, 0, 20)
        check(self.order, [self.refund])

    def test_native_downpayment_unchanged(self):
        self.line.is_downpayment = True
        self.add(self.refund, 0, 10, product_uom_id=False)
        check(self.order, [self.refund])

    def test_unrelated_order_unchanged(self):
        self.order.sab_purchase_ntg_review_ids = []
        self.add(self.refund, 20, 2000)
        check(self.order, [self.refund])

    def test_compatible_pack(self):
        self.add(self.refund, 2, 1000, product_uom_id=Unit(factor=5))
        check(self.order, [self.refund])

    def test_compatible_pack_sub_rounding_excess(self):
        self.add(self.refund, 2.0008, 0, product_uom_id=Unit(factor=5))
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'):
            check(self.order, [self.refund])

    def test_batch_sub_rounding_excess(self):
        second = self.move('out_refund', 'draft', 4)
        self.add(self.refund, 5.002, 0)
        self.add(second, 5.002, 0)
        check(self.order, [self.refund])
        check(self.order, [second])
        with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'):
            check(self.order, [self.refund, second])

    def test_invalid_quantity_and_net(self):
        row = self.add(self.refund, float('nan'), 100)
        with self.assertRaisesRegex(ValidationError, 'Negative oder ungültige'):
            check(self.order, [self.refund])
        row.quantity, row.price_subtotal = 1, -100
        with self.assertRaisesRegex(ValidationError, 'Ungültiger Nettobetrag'):
            check(self.order, [self.refund])

    def test_existing_invoice_behavior(self):
        self.add(self.refund, 1, 100)
        self.assertEqual(context['_linked_invoice_quantities'](self.line, [self.refund]), (10, 0, 1000, 0))
        self.refund.state = 'posted'
        self.assertEqual(context['_linked_invoice_quantities'](self.line, []), (9, 0, 900, 0))


if __name__ == '__main__':
    unittest.main()
