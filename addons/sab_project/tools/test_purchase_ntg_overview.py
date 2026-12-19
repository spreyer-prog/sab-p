"""Isolated checks of the actual read-only commercial overview helpers."""
import ast
import copy
from math import isfinite
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_overview.py'
ctx = {'isfinite': isfinite, 'ValidationError': ValueError,
       '_purchase_ntg_source_snapshot': lambda review: review.current_source,
       '_no_bill_current': lambda review: review.no_bill_current,
       '_approved_delta_row': lambda source, line, component: source.current_entry,
       '_purchase_ntg_requirement_matches': lambda source, product: source.requirement_matches}
scope = run_path(str(path.with_name('sab_purchase_ntg_scope.py')))
ctx.update({key: scope[key] for key in ('review_has_active_material', 'nonbilling_scope_aligned', 'invoice_customer_matches')})
names = {'_documented_approval_matches', '_review_overview_status', '_overview_totals', '_linked_posted_net'}
nodes = [n for n in ast.parse(path.read_text(encoding='utf-8')).body
         if isinstance(n, ast.FunctionDef) and n.name in names]
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ctx)


class Record(NS):
    def __len__(self):
        return 1

    def __eq__(self, other):
        return self is other


class Overview(unittest.TestCase):
    def setUp(self):
        currency = Record(id=1, round=lambda n: round(n, 2))
        self.order = Record(id=7, state='sale', sab_offer_release_state='released',
                            sab_project_id=Record(id=8), company_id=Record(id=9),
                            currency_id=currency, partner_id=Record(id=10))
        self.order.partner_invoice_id = Record(id=11, commercial_partner_id=self.order.partner_id)
        self.review = Record(sab_purchase_ntg_approved_at=True, sab_purchase_ntg_approved_by_id=True,
            sab_purchase_ntg_approval_reference='SYN PO', sab_purchase_ntg_review=True,
            sab_revision_of_id=self.order, state='draft', sab_offer_release_state='draft',
            sab_project_id=self.order.sab_project_id, company_id=self.order.company_id,
            currency_id=currency, partner_id=self.order.partner_id, sab_purchase_ntg_no_bill_at=False,
            no_bill_current=False, sab_purchase_ntg_approved_net=84.30, current_source=[[11, 2, 19]])
        self.line = Record(id=12, order_id=self.review, component_snapshot_ids=Record(id=13),
                           sab_purchase_ntg_origin_line_id=False)
        cabinet = Record(id=14, order_id=self.order, bom_scope='cabinet')
        product = Record(id=1)
        physical = Record(id=15, bom_id=cabinet, sab_material_removed=False,
            sab_extra_material_usage='ntg', optional=False, odoo_product_id=product,
            quantity=2, unit='pcs', unit_purchase_price=19)
        entry = {'material_id': 11, 'calculation_line_id': 12, 'lv_position': 'NTG 1', 'net': 84.30}
        self.source = Record(id=11, sab_material_removed=False, source_cabinet_bom_id=cabinet,
            bom_id=Record(order_id=self.order, bom_scope='procurement', source_cabinet_bom_ids=[cabinet]),
            sab_purchase_ntg_calculation_ids=self.line, current_entry=entry,
            odoo_product_id=product, requirement_matches=True, source_cabinet_line_id=physical,
            sab_extra_material_usage='ntg', optional=False, quantity=2, unit='pcs', unit_purchase_price=19)
        self.review.sab_purchase_ntg_source_ids = [self.source]
        self.review.sab_calculation_line_ids = [Record(id=99, sab_purchase_ntg_origin_line_id=True), self.line]
        self.review.sab_purchase_ntg_approved_snapshot = {'origin_id': 7, 'currency_id': 1,
            'source': copy.deepcopy(self.review.current_source), 'lines': [copy.deepcopy(entry)]}

    def test_exact_delta_excludes_copied_line(self):
        self.assertTrue(ctx['_documented_approval_matches'](self.review, self.order))
        self.assertEqual(ctx['_overview_totals']([self.review], self.order)[0], 84.30)

    def test_material_scope_changed(self):
        self.review.current_source[0][1] = 3
        net, counts = ctx['_overview_totals']([self.review], self.order)
        self.assertEqual((net, counts['stale']), (0, 1))

    def test_wrong_cabinet_scope(self):
        self.source.source_cabinet_bom_id.bom_scope = 'procurement'
        self.assertEqual(ctx['_review_overview_status'](self.review, self.order), 'stale')

    def test_one_sided_removal_remains_unresolved(self):
        physical = Record(**{**vars(self.source.source_cabinet_line_id), 'id': 24})
        second = Record(**{**vars(self.source), 'id': 21, 'sab_material_removed': True,
                          'source_cabinet_line_id': physical})
        self.review.sab_purchase_ntg_source_ids.append(second)
        self.assertEqual(ctx['_review_overview_status'](self.review, self.order), 'stale')
        physical.sab_material_removed = True
        self.assertEqual(ctx['_review_overview_status'](self.review, self.order), 'documented')

    def test_two_distinct_materials_but_no_duplicate_physical(self):
        physical = Record(**{**vars(self.source.source_cabinet_line_id), 'id': 24})
        line = Record(id=22, order_id=self.review, component_snapshot_ids=Record(id=23),
                      sab_purchase_ntg_origin_line_id=False)
        entry = dict(material_id=21, calculation_line_id=22, lv_position='NTG 2', net=84.30)
        second = Record(**{**vars(self.source), 'id': 21, 'source_cabinet_line_id': physical,
                          'sab_purchase_ntg_calculation_ids': line, 'current_entry': entry})
        self.review.sab_purchase_ntg_source_ids.append(second)
        self.review.sab_calculation_line_ids.append(line)
        self.review.current_source.append([21, 2, 19])
        self.review.sab_purchase_ntg_approved_snapshot['source'] = copy.deepcopy(self.review.current_source)
        self.review.sab_purchase_ntg_approved_snapshot['lines'].append(copy.deepcopy(entry))
        self.review.sab_purchase_ntg_approved_net = 168.60
        self.assertEqual(ctx['_overview_totals']([self.review], self.order)[0], 168.60)
        second.source_cabinet_line_id = self.source.source_cabinet_line_id
        net, counts = ctx['_overview_totals']([self.review], self.order)
        self.assertEqual((net, counts['stale']), (0, 1))

    def test_requirement_changed(self):
        self.source.requirement_matches = False
        net, counts = ctx['_overview_totals']([self.review], self.order)
        self.assertEqual((net, counts['stale']), (0, 1))

    def test_calculation_changed(self):
        self.source.current_entry['net'] = 85
        self.assertFalse(ctx['_documented_approval_matches'](self.review, self.order))

    def test_unassigned_extra_calculation(self):
        self.review.sab_calculation_line_ids.append(Record(id=99, sab_purchase_ntg_origin_line_id=False))
        self.assertFalse(ctx['_documented_approval_matches'](self.review, self.order))

    def test_stale_origin(self):
        self.order.state = 'cancel'
        self.assertEqual(ctx['_review_overview_status'](self.review, self.order), 'stale')

    def test_approval_total_mismatch(self):
        self.review.sab_purchase_ntg_approved_net = 100
        self.assertFalse(ctx['_documented_approval_matches'](self.review, self.order))

    def test_open_not_counted(self):
        self.review.sab_purchase_ntg_approved_at = False
        net, counts = ctx['_overview_totals']([self.review], self.order)
        self.assertEqual((net, counts['open']), (0, 1))

    def test_nonbilling_decision(self):
        self.review.sab_purchase_ntg_approved_at = False
        self.review.no_bill_current = True
        self.assertEqual(ctx['_review_overview_status'](self.review, self.order), 'no_bill')

    def test_cancelled_procurement_with_active_cabinet_is_open(self):
        self.review.sab_purchase_ntg_approved_at = False
        self.review.state = 'cancel'
        self.source.sab_material_removed = True
        self.source.source_cabinet_line_id = Record(sab_material_removed=False)
        self.assertEqual(ctx['_review_overview_status'](self.review, self.order), 'open')
        self.source.source_cabinet_line_id.sab_material_removed = True
        self.assertEqual(ctx['_review_overview_status'](self.review, self.order), 'cancelled')

    def invoice(self, id, amount, kind='out_invoice', state='posted', currency=None, linked=None, payment_state='not_paid', customer=None):
        return Record(id=id, price_subtotal=amount, display_type='product',
            sale_line_ids=Record(order_id=self.order if linked is None else linked),
            move_id=Record(move_type=kind, state=state, company_id=self.order.company_id,
                currency_id=currency or self.order.currency_id, payment_state=payment_state,
                partner_id=Record(commercial_partner_id=self.order.partner_id if customer is None else customer)))

    def test_invoice_credit_downpayment_and_duplicate(self):
        first = self.invoice(1, 100)
        self.order.order_line = Record(invoice_lines=[first, first, self.invoice(2, 40),
            self.invoice(3, 10, 'out_refund'), self.invoice(4, -40), self.invoice(5, 800, state='draft')])
        self.assertEqual(ctx['_linked_posted_net'](self.order), (90, 0))

    def test_ambiguous_currency_order_and_legacy(self):
        self.order.order_line = Record(invoice_lines=[self.invoice(1, 100),
            self.invoice(2, 40, currency=Record(id=2)), self.invoice(3, 30, linked=Record(id=80)),
            self.invoice(4, 200, state='draft', payment_state='invoicing_legacy')])
        self.assertEqual(ctx['_linked_posted_net'](self.order), (100, 3))

    def test_foreign_customer_history_excluded(self):
        self.order.order_line = Record(invoice_lines=[self.invoice(1, 1000),
            self.invoice(2, 100, 'out_refund', customer=Record(id=99)),
            self.invoice(3, 200, customer=Record(id=98)),
            self.invoice(4, 100, 'out_refund', customer=False),
            self.invoice(5, 800, state='draft', customer=Record(id=97))])
        self.assertEqual(ctx['_linked_posted_net'](self.order), (1000, 3))

    def test_negative_credit_deduction_not_abs(self):
        self.order.order_line = Record(invoice_lines=[self.invoice(1, -30, 'out_refund')])
        self.assertEqual(ctx['_linked_posted_net'](self.order), (30, 0))

    def test_nonfinite_and_nonproduct(self):
        section = self.invoice(2, 500)
        section.display_type = 'line_section'
        self.order.order_line = Record(invoice_lines=[self.invoice(1, float('nan')), section])
        self.assertEqual(ctx['_linked_posted_net'](self.order), (0, 1))


if __name__ == '__main__':
    unittest.main()
