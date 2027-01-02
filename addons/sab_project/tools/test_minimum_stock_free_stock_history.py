"""Isolated checks of direct free-stock history admission and exact journal reconciliation."""
import importlib.util
from fractions import Fraction as F
from pathlib import Path
from types import SimpleNamespace as N
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_free_stock_history.py'
if not path.exists():
    path = Path(__file__).with_name(path.name)
spec = importlib.util.spec_from_file_location('sab_free_history_test', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestFreeStockHistory(unittest.TestCase):
    def setUp(self):
        self.scope = (1, 2, 3, 4)
        self.unit = N(id=4)
        self.product = N(id=3, uom_id=self.unit)
        self.company = N(id=1)
        self.stock = N(id=7, usage='internal')
        self.supplier = N(id=8, usage='supplier')
        self.line = N(id=50, order_id=N(id=60, sab_is_suite_order=True,
            picking_type_id=N(warehouse_id=N(lot_stock_id=self.stock))),
            sab_material_allocation_tracked=True, sab_free_stock_article_id=N(id=70),
            sab_purchase_requirement_id=False, product_uom_id=self.unit,
            product_id=self.product, company_id=self.company)
        self.receipt = self.move(10)
        self.returned = self.move(11, origin_returned_move_id=self.receipt,
                                 location_id=self.stock, location_dest_id=self.supplier)
        self.moves = {10: self.receipt, 11: self.returned}
        self.line.env = {'stock.move': N(browse=self.moves.__getitem__)}

    def move(self, identity, **kw):
        return N(**dict(dict(id=identity, check_access=lambda mode: None, state='done',
            product_id=self.product, company_id=self.company, product_uom=self.unit,
            sab_purchase_requirement_id=False, sab_project_id=False, sab_procurement_bom_id=False,
            sab_source_cabinet_bom_id=False, purchase_line_id=self.line,
            origin_returned_move_id=False, location_id=self.supplier, location_dest_id=self.stock), **kw))

    def evidence(self, returned=0, incoming=0, uncovered=0, excess=0):
        rows = [N(scope=self.scope, line_id=50, move_id=10, kind='receipt', quantity=F(5), origin_id=None)]
        if returned:
            rows.append(N(scope=self.scope, line_id=50, move_id=11, kind='return', quantity=F(returned), origin_id=10))
        return N(scope=self.scope, line_id=50, order_id=60, moves=rows,
                 history=N(net_received=F(5-returned), open_incoming=F(incoming),
                           uncovered_order=F(uncovered), excess_order=F(excess)))

    def journal(self, **kw):
        return N(**dict(dict(odoo_stock_move_id=self.receipt, purchase_requirement_id=False,
            project_id=False, purchase_order_line_id=False, odoo_product_id=self.product,
            product_id=False, unit='pcs', odoo_bridge_event='receipt', movement_type='receipt',
            sab_receipt_allocation_known=True, sab_receipt_project_quantity=0), **kw))

    def test_completed_and_return_replacement(self):
        for returned, incoming in ((0, 0), (1, 1), (5, 5)):
            with self.subTest(returned=returned):
                expected = {}
                self.assertEqual(m.record_free_stock_history(self.scope, self.evidence(returned, incoming),
                                                             self.line, expected), incoming)
                self.assertEqual(expected[(10, 'receipt', 'receipt')], 5)
                if returned:
                    self.assertEqual(expected[(11, 'return_issue', 'issue')], returned)
                ledger = [m.free_stock_journal_row(self.journal(), self.product, 'pcs', F(5))]
                if returned:
                    ledger.append(m.free_stock_journal_row(self.journal(odoo_stock_move_id=self.returned,
                        odoo_bridge_event='return_issue', movement_type='issue', sab_receipt_allocation_known=False),
                        self.product, 'pcs', F(returned)))
                self.assertEqual(m._reconcile_reserved_receipts({}, {}, ledger, F(5-returned),
                                                                 expected_free=expected), 5-returned)

    def test_no_phantom_incoming_or_overdelivery(self):
        for evidence in (self.evidence(1, uncovered=1), self.evidence(excess=1)):
            with self.assertRaises(ValueError):
                m.record_free_stock_history(self.scope, evidence, self.line, {})

    def test_identity_and_route_fail_closed(self):
        for key, bad in (('sab_material_allocation_tracked', False), ('sab_free_stock_article_id', False),
                         ('sab_purchase_requirement_id', N(id=80)), ('product_uom_id', N(id=999))):
            original = getattr(self.line, key)
            setattr(self.line, key, bad)
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.record_free_stock_history(self.scope, self.evidence(), self.line, {})
            setattr(self.line, key, original)
        for key, bad in (('sab_project_id', N(id=1)), ('sab_source_cabinet_bom_id', N(id=2)),
                         ('product_uom', N(id=100)), ('location_dest_id', N(id=9, usage='internal'))):
            original = getattr(self.receipt, key)
            setattr(self.receipt, key, bad)
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.record_free_stock_history(self.scope, self.evidence(), self.line, {})
            setattr(self.receipt, key, original)
        self.returned.origin_returned_move_id = False
        with self.assertRaises(ValueError):
            m.record_free_stock_history(self.scope, self.evidence(1, 1), self.line, {})

    def test_duplicate_and_wrong_net_rejected(self):
        expected = {}
        m.record_free_stock_history(self.scope, self.evidence(), self.line, expected)
        with self.assertRaises(ValueError):
            m.record_free_stock_history(self.scope, self.evidence(), self.line, expected)
        evidence = self.evidence()
        evidence.history.net_received = F(4)
        with self.assertRaises(ValueError):
            m.record_free_stock_history(self.scope, evidence, self.line, {})

    def test_mirror_proof_is_required(self):
        for kwargs in (dict(project_id=N(id=5)), dict(purchase_requirement_id=N(id=4)),
                       dict(purchase_order_line_id=N(id=5)), dict(unit='m'),
                       dict(sab_receipt_allocation_known=False), dict(sab_receipt_project_quantity=1),
                       dict(odoo_bridge_event='return_issue'), dict(odoo_stock_move_id=False),
                       dict(odoo_product_id=N(id=999))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                m.free_stock_journal_row(self.journal(**kwargs), self.product, 'pcs', F(5))

    def test_mixed_project_and_free_reservations_count_once(self):
        expected = {(10, 'receipt', 'receipt'): F(5), (11, 'return_issue', 'issue'): F(1)}
        journal = [(20, 'receipt', 1, 'receipt', F(6)), (10, 'receipt', None, 'receipt', F(5)),
                   (11, 'return_issue', None, 'issue', F(1)),
                   (None, None, 1, 'reserve', F(6)), (None, None, 2, 'reserve', F(3))]
        self.assertEqual(m._reconcile_reserved_receipts({(20, 1): F(6)}, {1: F(6), 2: F(3)},
                         journal, F(10), expected_free=expected), 1)
        for bad in (journal[:1]+journal[2:], journal+journal[1:2], journal[:2]+journal[3:],
                    journal+[(99, 'receipt', None, 'receipt', F(1))]):
            with self.assertRaises(ValueError):
                m._reconcile_reserved_receipts({(20, 1): F(6)}, {1: F(6), 2: F(3)}, bad, F(10),
                                               expected_free=expected)
        with self.assertRaises(ValueError):
            m._reconcile_reserved_receipts({(20, 1): F(6)}, {1: F(6), 2: F(3)}, journal, F(11),
                                           expected_free=expected)

    def test_project_only_contract_unchanged(self):
        ledger = [(20, 'receipt', 1, 'receipt', F(6)), (None, None, 1, 'reserve', F(5))]
        self.assertEqual(m._reconcile_reserved_receipts({(20, 1): F(6)}, {1: F(5)}, ledger, F(6)), 1)
        with self.assertRaises(ValueError):
            m._reconcile_reserved_receipts({(20, 1): F(6)}, {1: F(5)},
                ledger+[(None, None, 1, 'release', F(1))], F(6))


if __name__ == '__main__':
    unittest.main()
