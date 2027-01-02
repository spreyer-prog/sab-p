"""Isolated checks of the actual billing guard helpers, not an Odoo runtime."""
import ast
import builtins
from contextvars import ContextVar
from math import isfinite
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
from decimal import Decimal, ROUND_HALF_UP
import unittest

path = Path(__file__).with_name('sab_purchase_ntg_billing.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_billing.py'

def compare(a, b, precision_rounding):
    def units(q):
        return (Decimal(str(q)) / Decimal(str(precision_rounding))).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    return (units(a) > units(b)) - (units(a) < units(b))

class ValidationError(Exception):
    pass

# Isolated imports only for the two newly used service boundaries. The actual
# posting token guard and the quantity/net closure guard are still executed.
_DELIVERY_POSTING = ContextVar('test_delivery_posting', default=None)


def _import_billing_dependency(name, globals=None, locals=None, fromlist=(), level=0):
    if level == 1 and name == 'sab_delivery_invoice':
        return NS(_POSTING=_DELIVERY_POSTING)
    if level == 1 and name == 'sab_purchase_ntg_overview':
        return NS(_review_overview_status=lambda review, order: review.test_overview_status)
    return builtins.__import__(name, globals, locals, fromlist, level)


class PendingMoves(list):
    def __getattr__(self, name):
        if len(self) != 1:
            raise AttributeError(name)
        return getattr(self[0], name)


context = {'float_compare': compare, 'ValidationError': ValidationError, '_': lambda text: text, 'isfinite': isfinite,
           '__builtins__': dict(vars(builtins), __import__=_import_billing_dependency)}
context.update({key: value for key, value in run_path(str(path.with_name('sab_purchase_ntg_scope.py'))).items()
                if key in ('review_has_active_material', 'nonbilling_scope_aligned', 'invoice_customer_matches')})
context['effective_no_bill_snapshot'] = run_path(
    str(path.with_name('sab_purchase_ntg_decision_history.py')))['effective_no_bill_snapshot']
funcs = [node for node in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(node, ast.FunctionDef)]
exec(compile(ast.Module(body=funcs, type_ignores=[]), str(path), 'exec'), context)

class Currency:
    def compare_amounts(self, a, b):
        return compare(a, b, .01)


class Unit:
    def __init__(self, factor=1, rounding=.01, root='piece'):
        self.factor, self.rounding, self.root = factor, rounding, root

    def _has_common_reference(self, target):
        return self.root == target.root

    def _compute_quantity(self, qty, target, round=False):
        return qty * self.factor / target.factor


class TestPurchaseNtgBilling(unittest.TestCase):
    def setUp(self):
        self.uom = Unit()
        self.currency = Currency()
        self.pending = NS(move_type='out_invoice', state='draft', payment_state='not_paid', id=1,
                          env=NS(cr=object(), uid=23), sab_invoice_cabinet_picking_id=False,
                          sab_purchase_ntg_final_origin_id=False, sab_purchase_ntg_draft_review_id=False,
                          sab_purchase_ntg_correction_of_id=False)
        self.posted = NS(move_type='out_invoice', state='posted', payment_state='not_paid', id=2)
        self.refund = NS(move_type='out_refund', state='posted', payment_state='not_paid', id=3)
        self.draft = NS(move_type='out_invoice', state='draft', payment_state='not_paid', id=4)
        for move in (self.pending, self.posted, self.refund, self.draft):
            move.company_id = 1
            move.currency_id = self.currency
            move.partner_id = NS(commercial_partner_id=5)
        self.line = NS(id=10, display_type=False, is_downpayment=False, product_uom_qty=10,
                       product_id=7, order_id=NS(company_id=1, currency_id=self.currency,
                           partner_invoice_id=NS(commercial_partner_id=5)),
                       product_uom_id=self.uom, price_subtotal=1000, invoice_lines=[])

    def add(self, move, qty, uom=None, sale_line_ids=None, product_id=7, net=None):
        if net is None:
            net = qty * 100 if isfinite(qty * 100) else 0
        self.line.invoice_lines.append(NS(move_id=move, quantity=qty, product_uom_id=uom or self.uom,
            price_subtotal=net, product_id=product_id,
            sale_line_ids=NS(ids=[self.line.id] if sale_line_ids is None else sale_line_ids)))

    def closes(self, *others, pending=None):
        return context['_closes_original_quantities']([self.line, *others], pending or [self.pending])

    def test_partial_then_final(self):
        self.add(self.pending, 4)
        self.assertFalse(self.closes())
        self.add(self.posted, 6)
        self.assertTrue(self.closes())

    def test_unrelated_draft_does_not_count(self):
        self.add(self.pending, 4)
        self.add(self.draft, 6)
        self.assertFalse(self.closes())
        self.assertTrue(self.closes(pending=[self.pending, self.draft]))

    def test_posted_credit_reopens_quantity(self):
        self.add(self.pending, 4)
        self.add(self.posted, 6)
        self.add(self.refund, 1)
        self.assertFalse(self.closes())

    def test_pending_credit_does_not_offset_new_invoice(self):
        credit = NS(move_type='out_refund', state='draft', payment_state='not_paid', id=5)
        self.add(self.pending, 10)
        self.add(credit, 1)
        self.assertTrue(self.closes(pending=[self.pending, credit]))

    def test_native_uom_conversion(self):
        pack = Unit(factor=5)
        self.add(self.pending, 2, pack)
        self.assertTrue(self.closes())

    def test_other_contract_line_still_open(self):
        self.add(self.pending, 10)
        other = NS(**vars(self.line))
        other.invoice_lines = []
        self.assertFalse(self.closes(other))

    def test_down_payment_and_sections_excluded(self):
        self.add(self.pending, 10)
        for field in ('is_downpayment', 'display_type'):
            setattr(self.line, field, True)
            self.assertFalse(self.closes())
            setattr(self.line, field, False)
        self.assertTrue(self.closes())

    def test_no_new_positive_quantity(self):
        self.add(self.posted, 10)
        self.assertFalse(self.closes())

    def test_ambiguous_current_invoice_blocks_partial_post(self):
        self.add(self.pending, 4, sale_line_ids=[10, 20])
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'):
            self.closes()

    def test_ambiguous_posted_credit_cannot_reopen_contract(self):
        self.add(self.posted, 6)
        self.add(self.pending, 4)
        self.add(self.refund, 1, sale_line_ids=[10, 20])
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'):
            self.closes()

    def test_ambiguous_unrelated_draft_does_not_block(self):
        self.add(self.pending, 4)
        self.add(self.draft, 6, sale_line_ids=[10, 20])
        self.assertFalse(self.closes())

    def test_later_ambiguous_line_not_hidden_by_early_partial(self):
        self.add(self.pending, 4)
        other = NS(**vars(self.line))
        other.id = 20
        other.invoice_lines = [NS(move_id=self.posted, quantity=5, product_uom_id=self.uom,
                                  sale_line_ids=NS(ids=[20, 30]))]
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'):
            self.closes(other)

    def test_wrong_single_link_is_not_exact(self):
        self.add(self.pending, 4, sale_line_ids=[20])
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'):
            self.closes()

    def test_open_other_line_does_not_allow_overbilling(self):
        self.add(self.pending, 11)
        other = NS(**vars(self.line))
        other.id = 20
        other.invoice_lines = []
        with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'):
            self.closes(other)

    def test_existing_partial_plus_new_overbilling(self):
        self.add(self.posted, 8)
        self.add(self.pending, 3)
        other = NS(**vars(self.line))
        other.id = 20
        other.invoice_lines = []
        with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'):
            self.closes(other)

    def test_wrong_product_company_currency(self):
        for field in ('product', 'company_id', 'currency_id'):
            with self.subTest(field=field):
                self.setUp()
                if field == 'product':
                    self.add(self.pending, 3, product_id=8)
                else:
                    setattr(self.posted, field, 99)
                    self.add(self.posted, 3)
                    self.add(self.pending, 4)
                with self.assertRaisesRegex(ValidationError, 'Artikel, Firma oder Währung'):
                    self.closes()

    def test_document_identity_for_advance_and_credit(self):
        check = context['_check_purchase_ntg_document_identity']
        order = self.line.order_id
        order.sab_purchase_ntg_review_ids = [NS(sab_purchase_ntg_review=True)]
        check(order, self.pending)
        for move, message in ((self.pending, 'Rechnungsempfänger'), (self.refund, 'Gutschriftempfänger')):
            move.partner_id = NS(commercial_partner_id=99)
            with self.assertRaisesRegex(ValidationError, message):
                check(order, move)
            move.partner_id = NS(commercial_partner_id=5)
            for field in ('company_id', 'currency_id'):
                original = getattr(move, field)
                setattr(move, field, 99)
                with self.assertRaisesRegex(ValidationError, 'Firma oder Währung'):
                    check(order, move)
                setattr(move, field, original)
        order.sab_purchase_ntg_review_ids = []
        self.pending.partner_id = NS(commercial_partner_id=99)
        check(order, self.pending)

    def test_foreign_invoice_recipient_blocks_posting(self):
        self.pending.partner_id = NS(commercial_partner_id=99)
        self.add(self.pending, 4)
        with self.assertRaisesRegex(ValidationError, 'Rechnungsempfänger'):
            self.closes()

    def test_foreign_posted_credit_cannot_reopen_contract(self):
        self.add(self.posted, 10)
        self.refund.partner_id = NS(commercial_partner_id=99)
        self.add(self.refund, 1)
        self.add(self.pending, 1)
        with self.assertRaisesRegex(ValidationError, 'Rechnungsempfänger'):
            self.check_review_billing()

    def test_foreign_posted_invoice_not_counted_as_contract_payment(self):
        self.posted.partner_id = NS(commercial_partner_id=99)
        self.add(self.posted, 6)
        self.add(self.pending, 4)
        with self.assertRaisesRegex(ValidationError, 'Rechnungsempfänger'):
            self.closes()

    def test_alternate_address_same_commercial_customer(self):
        self.pending.partner_id = NS(id=99, commercial_partner_id=5)
        self.add(self.pending, 4)
        self.assertFalse(self.closes())

    def test_foreign_unrelated_draft_stays_excluded(self):
        self.draft.partner_id = NS(commercial_partner_id=99)
        self.add(self.draft, 6)
        self.add(self.pending, 4)
        self.assertFalse(self.closes())

    def test_missing_commercial_customer_is_not_valid(self):
        self.pending.partner_id = NS(commercial_partner_id=False)
        self.add(self.pending, 4)
        with self.assertRaisesRegex(ValidationError, 'Rechnungsempfänger'):
            self.closes()

    def test_negative_current_and_credit(self):
        for name in ('pending', 'refund'):
            with self.subTest(name=name):
                self.setUp()
                self.add(getattr(self, name), -2)
                with self.assertRaisesRegex(ValidationError, 'Negative oder ungültige'):
                    self.closes()

    def test_nonfinite_converted_quantity(self):
        broken = Unit()
        broken._compute_quantity = lambda *args, **kwargs: float('nan')
        self.add(self.pending, 1, broken)
        with self.assertRaisesRegex(ValidationError, 'Ungültige umgerechnete'):
            self.closes()

    def test_wrong_unit_current(self):
        self.add(self.pending, 4, Unit(root='meter'))
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
            self.closes()

    def test_wrong_unit_credit(self):
        self.add(self.posted, 6)
        self.add(self.pending, 4)
        self.add(self.refund, 1, Unit(root='kg'))
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
            self.closes()

    def test_wrong_unit_history(self):
        self.add(self.posted, 6, Unit(root='hour'))
        self.add(self.pending, 4)
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
            self.closes()

    def test_unrelated_wrong_unit_draft_ignored(self):
        self.add(self.pending, 4)
        self.add(self.draft, 6, Unit(root='meter'))
        self.assertFalse(self.closes())

    def test_invalid_factors(self):
        for factor in (0, -1, float('nan'), float('inf')):
            with self.subTest(factor=factor):
                self.line.invoice_lines = []
                self.add(self.pending, 1, Unit(factor=factor))
                with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
                    self.closes()

    def test_missing_unit(self):
        self.add(self.pending, 4)
        self.line.invoice_lines[-1].product_uom_id = False
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
            self.closes()

    def test_invalid_rounding(self):
        self.add(self.pending, 4, Unit(rounding=0))
        with self.assertRaisesRegex(ValidationError, 'Mengeneinheit'):
            self.closes()

    def test_invalid_contract_quantity(self):
        self.line.product_uom_qty = float('nan')
        self.add(self.pending, 4)
        with self.assertRaisesRegex(ValidationError, 'Vertragsmenge'):
            self.closes()

    def test_sum_overflow(self):
        self.add(self.posted, 1e308)
        self.add(self.posted, 1e308)
        self.add(self.pending, 1)
        with self.assertRaisesRegex(ValidationError, 'kumulierte'):
            self.closes()

    def test_unrelated_invalid_draft_stays_excluded(self):
        self.add(self.pending, 4)
        self.add(self.draft, -3, product_id=8)
        self.assertFalse(self.closes())

    def test_partial_quantity_charging_full_contract_is_closing(self):
        self.add(self.pending, 4, net=1000)
        self.assertTrue(self.closes())

    def test_excess_net_at_partial_quantity(self):
        self.add(self.pending, 4, net=1000.01)
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'):
            self.closes()

    def test_net_cumulative_overbilling(self):
        self.add(self.posted, 2, net=900)
        self.add(self.pending, 1, net=101)
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'):
            self.closes()

    def test_posted_credit_reopens_net(self):
        self.add(self.posted, 6, net=900)
        self.add(self.refund, 1, net=200)
        self.add(self.pending, 1, net=200)
        self.assertFalse(self.closes())

    def test_unrelated_draft_net_ignored(self):
        self.add(self.draft, 6, net=1000)
        self.add(self.pending, 1, net=100)
        self.assertFalse(self.closes())

    def test_zero_contract_quantity_blocks_new_invoice_before_and_after_review_resolution(self):
        for state in ('draft', 'cancel'):
            for quantity, net in ((1, 100), (1, 0), (.001, 0), (0, 1)):
                with self.subTest(state=state, quantity=quantity, net=net):
                    self.setUp()
                    self.line.product_uom_qty = 0
                    self.line.price_subtotal = 0
                    self.add(self.pending, quantity, net=net)
                    with self.assertRaisesRegex(ValidationError, 'Nullmenge'):
                        self.check_review_billing(state=state)

    def test_zero_contract_row_does_not_block_real_partial_or_close_by_itself(self):
        self.line.product_uom_qty = 0
        self.line.price_subtotal = 0
        self.add(self.pending, 0, net=0)
        self.add(self.draft, 1, net=100)
        self.add(self.posted, 1, net=100)
        zero = self.line
        other = NS(**vars(zero))
        other.id = 20
        other.product_uom_qty = 10
        other.price_subtotal = 1000
        other.invoice_lines = []
        self.line = other
        self.add(self.pending, 4)
        self.assertFalse(self.closes(zero))
        self.line.invoice_lines[0].quantity = 10
        self.line.invoice_lines[0].price_subtotal = 1000
        self.assertTrue(self.closes(zero))

    def test_zero_contract_row_still_requires_exact_current_invoice_identity(self):
        self.line.product_uom_qty = 0
        self.line.price_subtotal = 0
        self.add(self.pending, 0, net=0, sale_line_ids=[10, 20])
        with self.assertRaisesRegex(ValidationError, 'nicht eindeutig'):
            self.closes()

    def test_zero_quantity_native_down_payment_remains_excluded(self):
        self.line.product_uom_qty = 0
        self.line.price_subtotal = 0
        self.line.is_downpayment = True
        self.add(self.pending, 1, net=100)
        self.assertFalse(self.closes())

    def test_sub_rounding_contract_cannot_be_ignored(self):
        for state in ('draft', 'cancel'):
            for quantity, net, message in ((1, 0, 'über die beauftragte Menge'),
                                           (.002, 101, 'über den beauftragten Nettobetrag')):
                with self.subTest(state=state, quantity=quantity, net=net):
                    self.setUp()
                    self.line.product_uom_qty = .004
                    self.line.price_subtotal = 100
                    self.add(self.pending, quantity, net=net)
                    with self.assertRaisesRegex(ValidationError, message):
                        self.check_review_billing(state=state)

    def test_sub_rounding_contract_partial_then_closes(self):
        self.line.product_uom_qty = .004
        self.line.price_subtotal = 100
        self.add(self.pending, .002, net=50)
        self.assertFalse(self.closes())
        self.add(self.posted, .002, net=0)
        self.assertTrue(self.closes())
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'):
            self.check_review_billing(state='draft')

    def test_sub_rounding_current_cannot_exceed_quantity_even_when_free(self):
        for posted, current in ((10, .004), (4, 6.004)):
            with self.subTest(posted=posted, current=current):
                self.setUp()
                self.add(self.posted, posted)
                self.add(self.pending, current, net=0)
                with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'):
                    self.check_review_billing()

    def test_sub_rounding_credit_cannot_exceed_posted_quantity(self):
        for posted, current in ((0, .004), (4, 4.004), (4, 4)):
            with self.subTest(posted=posted, current=current):
                self.setUp()
                if posted:
                    self.add(self.posted, posted)
                self.refund.state = 'draft'
                self.add(self.refund, current, net=0)
                order = NS(order_line=[self.line],
                           sab_purchase_ntg_review_ids=[NS(sab_purchase_ntg_review=True)])
                check = context['_check_original_purchase_ntg_refunds']
                if current > posted:
                    with self.assertRaisesRegex(ValidationError, 'netto fakturierte Menge'):
                        check(order, [self.refund])
                else:
                    check(order, [self.refund])

    def test_quantity_comparison_accepts_binary_noise(self):
        self.line.product_uom_qty = .3
        self.add(self.posted, .1)
        self.add(self.pending, .2)
        self.assertTrue(self.closes())

    def test_open_sub_rounding_contract_not_counted_as_quantity_closed(self):
        self.add(self.pending, 10, net=900)
        other = NS(**vars(self.line))
        other.id = 20
        other.product_uom_qty = .004
        other.price_subtotal = 1
        other.invoice_lines = []
        self.assertFalse(self.closes(other))

    def test_zero_contract_net_cannot_charge_positive(self):
        self.line.price_subtotal = 0
        self.add(self.pending, 1, net=1)
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'):
            self.closes()

    def test_invalid_net(self):
        for net in (-1, float('nan'), float('inf')):
            with self.subTest(net=net):
                self.line.invoice_lines = []
                self.add(self.pending, 1, net=net)
                with self.assertRaisesRegex(ValidationError, 'Nettobetrag der Rechnungsposition'):
                    self.closes()

    def test_quantity_closure_despite_discount(self):
        self.add(self.pending, 10, net=900)
        self.assertTrue(self.closes())

    def test_pending_credit_does_not_offset_net(self):
        credit = NS(**{**vars(self.pending), 'id': 5, 'move_type': 'out_refund'})
        self.add(self.pending, 4, net=1001)
        self.add(credit, 1, net=200)
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'):
            self.closes(pending=[self.pending, credit])

    def test_mixed_contract_quantity_and_net_closure(self):
        for case, first_net, first_qty, first_billed, history, credit, second_qty, second_net, expected in (
                ('mixed current', 1000, 10, 900, False, False, 1, 200, True),
                ('mixed history', 1000, 10, 900, True, False, 1, 200, True),
                ('real partial', 1000, 10, 900, False, False, 1, 150, False),
                ('credit reopens', 1000, 10, 900, True, True, 1, 200, False),
                ('negative closed by quantity', -100, 10, -100, False, False, 1, 200, True),
                ('negative still open', -100, 1, -10, False, False, 1, 200, False),
                ('net only', 1000, 4, 1000, False, False, 1, 200, True),
                ('quantity only', 1000, 10, 900, False, False, 2, 150, True),
                ('reversed mixed', 1000, 4, 1000, False, False, 2, 180, True)):
            with self.subTest(case=case):
                self.setUp()
                first = self.line
                first.price_subtotal = first_net
                self.add(self.posted if history else self.pending, first_qty, net=first_billed)
                if credit:
                    self.add(self.refund, 1, net=90)
                other = NS(**vars(first))
                other.id = 20
                other.product_uom_qty = 2
                other.price_subtotal = 200
                other.invoice_lines = []
                self.line = other
                self.add(self.pending, second_qty, net=second_net)
                self.line = first
                self.assertEqual(self.closes(other), expected)

    def test_pending_and_cancelled_review(self):
        source = NS(sab_material_removed=False, source_cabinet_line_id=False)
        review = NS(sab_purchase_ntg_review=True, state='draft', sab_purchase_ntg_source_ids=[source],
                    sab_purchase_ntg_no_bill_at=False)
        order = NS(sab_purchase_ntg_review_ids=[review])
        pending = context['_pending_purchase_ntg']
        self.assertTrue(pending(order))
        review.state = 'cancel'
        self.assertTrue(pending(order))
        source.sab_material_removed = True
        self.assertFalse(pending(order))
        review.state = 'draft'
        self.assertTrue(pending(order))
        review.sab_purchase_ntg_review = False
        self.assertFalse(pending(order))

    def check_review_billing(self, *, state='cancel', review=True, source=None,
                             delivery_status=None, authorized=False):
        rows = [NS(sab_purchase_ntg_review=review, state=state, test_overview_status=delivery_status or 'open',
                   sab_purchase_ntg_source_ids=[source] if source else [])] if review is not None else []
        def no_direct_delivery(domain, limit):
            self.assertIn(('sab_dispatch_order_id', '=', 15), domain)
            self.assertIn(('sab_direct_dispatch', '=', True), domain)
            self.assertIn(('state', '!=', 'cancel'), domain)
            self.assertEqual(limit, 1)
            return 0
        pickings = NS(sudo=lambda: NS(search_count=no_direct_delivery))
        order = NS(id=15, env={'stock.picking': pickings}, order_line=[self.line], sab_purchase_ntg_review_ids=rows)
        if delivery_status is not None:
            self.pending.sab_invoice_cabinet_picking_id = NS(sab_dispatch_order_id=order)
        scope = (self.pending.env.cr, self.pending.env.uid, self.pending.id) if authorized else None
        token = _DELIVERY_POSTING.set(scope)
        try:
            return context['_check_original_purchase_ntg_billing'](order, PendingMoves([self.pending]))
        finally:
            _DELIVERY_POSTING.reset(token)

    def test_checked_delivery_can_close_documented_review(self):
        self.add(self.pending, 10)
        self.check_review_billing(state='sale', delivery_status='documented', authorized=True)

    def test_checked_delivery_cannot_close_open_review(self):
        self.add(self.pending, 10)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'):
            self.check_review_billing(state='draft', delivery_status='open', authorized=True)

    def test_unchecked_delivery_cannot_close_documented_review(self):
        self.add(self.pending, 10)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'):
            self.check_review_billing(state='sale', delivery_status='documented')

    def test_delivery_authorization_is_exact_and_scoped(self):
        check = context['_is_authorized_delivery_booking']
        self.pending.sab_invoice_cabinet_picking_id = NS(id=5)
        moves = PendingMoves([self.pending])
        self.assertFalse(check(moves))
        token = _DELIVERY_POSTING.set((self.pending.env.cr, self.pending.env.uid, self.pending.id))
        try:
            self.assertTrue(check(moves))
            self.assertFalse(check(PendingMoves()))
            self.assertFalse(check(PendingMoves([self.pending, self.pending])))
            for field, value in [('move_type', 'out_refund'), ('sab_invoice_cabinet_picking_id', False),
                                 ('sab_purchase_ntg_final_origin_id', True), ('sab_purchase_ntg_draft_review_id', True),
                                 ('sab_purchase_ntg_correction_of_id', True), ('id', 2)]:
                with self.subTest(field=field):
                    original = getattr(self.pending, field)
                    setattr(self.pending, field, value)
                    try:
                        self.assertFalse(check(moves))
                    finally:
                        setattr(self.pending, field, original)
        finally:
            _DELIVERY_POSTING.reset(token)
        self.assertFalse(check(moves))

    def test_resolved_review_excess_quantity(self):
        self.add(self.posted, 4)
        self.add(self.pending, 7)
        with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'):
            self.check_review_billing()

    def test_resolved_review_excess_net(self):
        self.add(self.posted, 4)
        self.add(self.pending, 6, net=601)
        with self.assertRaisesRegex(ValidationError, 'über den beauftragten Nettobetrag'):
            self.check_review_billing()

    def test_documented_no_bill_cannot_overbill(self):
        self.add(self.posted, 10)
        self.add(self.pending, 1)
        source = NS(sab_material_removed=False, source_cabinet_line_id=False)
        # Isolate the posting policy; the native no-bill snapshot has separate tests.
        original = context['_no_bill_current']
        try:
            context['_no_bill_current'] = lambda review: True
            with self.assertRaisesRegex(ValidationError, 'über die beauftragte Menge'):
                self.check_review_billing(source=source)
        finally:
            context['_no_bill_current'] = original

    def test_resolved_review_valid_final(self):
        self.add(self.posted, 4)
        self.add(self.pending, 6)
        self.check_review_billing()

    def test_resolved_review_posted_credit_reopens_quantity(self):
        self.add(self.posted, 10)
        self.add(self.refund, 1)
        self.add(self.pending, 1)
        self.check_review_billing()

    def test_pending_review_final_still_blocks(self):
        self.add(self.pending, 10)
        with self.assertRaisesRegex(ValidationError, 'Schlussrechnung gesperrt'):
            self.check_review_billing(state='draft')

    def test_pending_review_partial_still_allowed(self):
        self.add(self.pending, 4)
        self.check_review_billing(state='draft')

    def test_without_review_unchanged(self):
        self.add(self.pending, 11)
        self.check_review_billing(review=None)

    def test_unrelated_revision_unchanged(self):
        self.add(self.pending, 11)
        self.check_review_billing(review=False)

    def test_fence_canonical_and_versioned(self):
        calls = []
        cr = NS(execute=lambda sql, params: calls.append((sql, params)))
        context['_acquire_billing_gates'](cr, [3, 1, 3, 2])
        self.assertEqual([p for sql, p in calls], [[1], [2], [3]])
        self.assertTrue(all('DO UPDATE SET flip = NOT' in sql for sql, p in calls))

if __name__ == '__main__':
    unittest.main()
