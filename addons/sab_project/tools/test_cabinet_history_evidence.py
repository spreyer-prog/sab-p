"""Exercise the native history adapter with isolated recordset doubles."""
import ast
from collections import defaultdict
import math
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_defs(path, names, namespace):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), 'exec'), namespace)


class Records(list):
    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))

    def __sub__(self, other):
        return Records(row for row in self if row not in other)


class Record:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class Empty:
    id = False

    def __bool__(self):
        return False


class NativeCabinetHistoryEvidence(unittest.TestCase):
    def setUp(self):
        namespace = {'math': math, 'defaultdict': defaultdict}
        load_defs(ROOT / 'models/sab_production_dispatch.py', {'dispatch_quantity'}, namespace)
        load_defs(ROOT / 'models/sab_cabinet_delivery.py',
                  {'_cabinet_posting_evidence_is_consistent', 'cabinet_history_totals', '_cabinet_history_totals'}, namespace)
        self.check = namespace['_cabinet_history_totals']
        self.company = Record(id=1)
        self.order = Record(id=10, company_id=self.company)
        self.production = Record(id=11, order_id=self.order)
        self.source = Record(usage='internal')
        self.customer = Record(usage='customer')
        self.product = Record(id=12, uom_id=Record(id=1))
        self.empty = Empty()

    def move(self, number, state, quantity, origin=None):
        posted = state == 'done'
        source, destination = ((self.customer, self.source) if origin
                               else (self.source, self.customer))
        picking = Record(state=state, sab_dispatch_order_id=self.order, company_id=self.company,
                         sab_dispatch_booked_at='2026-12-19 08:00:00' if posted else False,
                         sab_dispatch_booked_by_id=1 if posted else False,
                         date_done='2026-12-19 08:00:00' if posted else False,
                         location_id=source, location_dest_id=destination,
                         return_id=origin.picking_id if origin else self.empty)
        move = Record(id=number, state=state, picking_id=picking,
                      origin_returned_move_id=origin or self.empty,
                      product_uom_qty=quantity, quantity=quantity if state in ('done', 'assigned') else 0,
                      company_id=self.company, product_id=self.product, product_uom=self.product.uom_id,
                      sab_dispatch_production_id=self.production, sab_dispatch_cabinet_label='UV1',
                      location_id=source, location_dest_id=destination, returned_move_ids=Records())
        if origin:
            origin.returned_move_ids.append(move)
        return move

    def totals(self, *moves):
        return self.check(self.production, Records(moves), 3)

    def assert_review(self, *moves):
        actual = self.totals(*moves)
        self.assertEqual(actual[2:], (0, True), actual)

    def test_valid_draft_reservation_posting_and_return(self):
        draft = self.move(1, 'draft', 1)
        self.assertEqual(self.totals(draft), (1, 0, 2, False))
        assigned = self.move(2, 'assigned', 2)
        self.assertEqual(self.totals(draft, assigned), (3, 0, 0, False))
        out = self.move(3, 'done', 2)
        self.assertEqual(self.totals(out), (0, 2, 1, False))
        ret = self.move(4, 'assigned', 1, out)
        self.assertEqual(self.totals(out, ret), (0, 2, 1, False))
        ret.state = ret.picking_id.state = 'done'
        ret.picking_id.sab_dispatch_booked_at = ret.picking_id.date_done = '2026-12-19 09:00:00'
        ret.picking_id.sab_dispatch_booked_by_id = 1
        self.assertEqual(self.totals(out, ret), (0, 1, 2, False))

    def test_valid_cancelled_draft_releases_capacity(self):
        self.assertEqual(self.totals(self.move(1, 'cancel', 2)), (0, 0, 3, False))

    def test_mismatching_booked_timestamp_blocks(self):
        move = self.move(1, 'done', 2)
        move.picking_id.sab_dispatch_booked_at = '2026-12-19 09:00:00'
        self.assert_review(move)

    def test_missing_native_posting_date_blocks(self):
        move = self.move(1, 'done', 2)
        move.picking_id.date_done = False
        self.assert_review(move)

    def test_partial_posting_markers_on_draft_block(self):
        for field in ('sab_dispatch_booked_at', 'sab_dispatch_booked_by_id', 'date_done'):
            with self.subTest(field=field):
                draft = self.move(1, 'draft', 1)
                setattr(draft.picking_id, field, 1)
                self.assert_review(draft)

    def test_cancelled_move_with_posting_evidence_blocks(self):
        move = self.move(1, 'done', 2)
        move.state = 'cancel'
        self.assert_review(move)

    def test_move_parent_state_mismatch_blocks(self):
        move = self.move(1, 'draft', 1)
        move.picking_id.state = 'assigned'
        self.assert_review(move)

    def test_foreign_picking_company_blocks(self):
        move = self.move(1, 'draft', 1)
        move.picking_id.company_id = Record(id=2)
        self.assert_review(move)

    def test_wrong_parent_location_blocks(self):
        move = self.move(1, 'draft', 1)
        move.picking_id.location_id = Record(usage='internal')
        self.assert_review(move)

    def test_wrong_cabinet_identity_blocks(self):
        move = self.move(1, 'draft', 1)
        move.sab_dispatch_production_id = Record(id=44)
        self.assert_review(move)

    def test_wrong_return_label_blocks(self):
        out = self.move(1, 'done', 2)
        ret = self.move(2, 'done', 1, out)
        ret.sab_dispatch_cabinet_label = 'UV2'
        self.assert_review(out, ret)


if __name__ == '__main__':
    unittest.main()
