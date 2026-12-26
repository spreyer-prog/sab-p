"""Pure coverage and receipt provenance regression tests (no Odoo runtime)."""
import importlib
from fractions import Fraction
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
import sys
import unittest

package = ModuleType('_sab_coverage_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
p = importlib.import_module(package.__name__ + '.sab_minimum_stock_plan')
r = importlib.import_module(package.__name__ + '.sab_minimum_stock_native_receipts')
f = importlib.import_module(package.__name__ + '.sab_minimum_stock_native_rfqs')
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_coverage')


class TestCoverage(unittest.TestCase):
    def setUp(self):
        self.s = p.Scope(1, 2, 3, 4)
        self.b = p.Balance(self.s, 0, 5)
        self.d = p.Demand(self.s, 10, 12)
        self.receipt = r.NativeReceiptEvidence(p.Incoming(self.s, 'native', 20, 6), 30, 40)
        self.rfq = f.RFQCommitment(self.s, 31, 41, 10, 11)

    def plan(self, receipts=(), rfqs=(), balances=None, demands=None):
        return m.plan_native_purchase_coverage([self.b] if balances is None else balances,
                                               [self.d] if demands is None else demands,
                                               receipts, rfqs)

    def test_drafts_only_conditional_not_physical(self):
        row = self.plan([self.receipt], [self.rfq])[self.s]
        self.assertEqual(row.confirmed, p.Projection(12, 6, 0, 5, None))
        self.assertEqual(row[1:], (11, 6, 0, 5, 0))
        self.assertEqual(self.plan([self.receipt])[self.s].confirmed, row.confirmed)

    def test_multiple_demands_and_one_top_up_budget(self):
        row = self.plan([], [], demands=[p.Demand(self.s, 10, 6), p.Demand(self.s, 11, 6)])[self.s]
        self.assertEqual((row.uncovered_confirmed, row.confirmed.top_up), (12, 5))
        self.assertIsNone(row.confirmed.owner_id)

    def test_same_line_backorders_and_exact_fraction(self):
        second = self.receipt._replace(incoming=self.receipt.incoming._replace(source_id=21, remaining='0.125'))
        row = self.plan([self.receipt, second], [self.rfq._replace(quantity='0.25')])[self.s]
        self.assertEqual(row.confirmed.incoming, Fraction(49, 8))
        self.assertEqual(row.uncovered_if_drafts_confirmed, Fraction(45, 8))

    def test_unbound_regular_rfq_and_zero_shortage(self):
        row = self.plan([], [self.rfq._replace(requirement_id=None, quantity=3)], demands=[])[self.s]
        self.assertEqual((row.confirmed.top_up, row.top_up_if_drafts_confirmed), (5, 2))

    def test_cross_state_line_or_order_conflict(self):
        for rfq in (self.rfq._replace(line_id=30), self.rfq._replace(order_id=40)):
            with self.subTest(rfq=rfq), self.assertRaises(ValueError):
                self.plan([self.receipt], [rfq])

    def test_duplicate_native_move_and_draft_line(self):
        for receipts, rfqs in (([self.receipt, self.receipt], []), ([], [self.rfq, self.rfq])):
            with self.subTest(receipts=receipts), self.assertRaises(ValueError):
                self.plan(receipts, rfqs)

    def test_duplicate_or_unknown_requirement(self):
        for rows in ([self.rfq, self.rfq._replace(line_id=32)], [self.rfq._replace(requirement_id=99)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.plan([], rows)

    def test_other_warehouse_and_company_remain_separate(self):
        for other in (self.s._replace(warehouse_id=9), self.s._replace(company_id=8)):
            rfq = self.rfq._replace(scope=other, requirement_id=None)
            rows = self.plan([], [rfq], balances=[self.b, p.Balance(other, 0, 5)])
            self.assertEqual(rows[self.s].top_up_if_drafts_confirmed, 5)
            self.assertEqual(rows[other].top_up_if_drafts_confirmed, 0)
            with self.assertRaises(ValueError):
                self.plan([], [rfq._replace(requirement_id=10)], balances=[self.b, p.Balance(other, 0, 5)])

    def test_order_may_cover_products_but_not_multiple_warehouses(self):
        for other, allowed in ((self.s._replace(product_id=9), True), (self.s._replace(warehouse_id=9), False)):
            rfq = self.rfq._replace(scope=other, requirement_id=None, line_id=32)
            args = dict(balances=[self.b, p.Balance(other, 0, 5)])
            if allowed:
                self.assertEqual(self.plan([], [self.rfq, rfq], **args)[other].draft_quantity, 11)
            else:
                with self.assertRaises(ValueError):
                    self.plan([], [self.rfq, rfq], **args)

    def test_unproven_legacy_or_invalid_quantities_rejected(self):
        for receipt in (self.receipt.incoming, self.receipt._replace(incoming=self.receipt.incoming._replace(source='legacy'))):
            with self.assertRaises(ValueError):
                self.plan([receipt])
        for quantity in (-1, True, float('nan')):
            with self.assertRaises(ValueError):
                self.plan([], [self.rfq._replace(quantity=quantity)])

    def test_real_adapter_retains_purchase_provenance(self):
        class Record(NS):
            def ensure_one(self):
                return self

            def check_access(self, operation):
                if operation != 'read':
                    raise PermissionError(operation)

        class Env(dict):
            companies = NS(ids=[1])

        env = Env()
        company = Record(id=1)
        location = Record(id=5, company_id=company, usage='internal')
        unit = Record(id=4, factor=1)
        product = Record(id=3, env=env, company_id=False, uom_id=unit)
        warehouse = Record(id=2, env=env, company_id=company, reception_steps='one_step', lot_stock_id=location)
        picking = Record(code='incoming', warehouse_id=warehouse)
        order = Record(id=40, state='purchase', company_id=company, picking_type_id=picking)
        line = Record(id=30, order_id=order, product_id=product)
        move = Record(id=20, state='assigned', company_id=company, product_id=product,
                      purchase_line_id=line, location_id=Record(usage='supplier'), location_dest_id=location,
                      picking_type_id=picking, location_final_id=False, move_dest_ids=[],
                      product_uom=unit, product_uom_qty=6)
        env['stock.location'] = NS(search=lambda *args: NS(ids=[5]))
        env['stock.move'] = NS(search=lambda *args, **kwargs: [move])
        self.assertEqual(r.read_confirmed_native_receipt_evidence(warehouse, product), (self.receipt,))
        self.assertEqual(r.read_confirmed_native_receipts(warehouse, product), (self.receipt.incoming,))

    def test_evidence_wrapper_keeps_compatibility(self):
        original = r.read_confirmed_native_receipt_evidence
        try:
            r.read_confirmed_native_receipt_evidence = lambda warehouse, product: (self.receipt,)
            self.assertEqual(r.read_confirmed_native_receipts(None, None), (self.receipt.incoming,))
        finally:
            r.read_confirmed_native_receipt_evidence = original


if __name__ == '__main__':
    unittest.main(verbosity=2)
