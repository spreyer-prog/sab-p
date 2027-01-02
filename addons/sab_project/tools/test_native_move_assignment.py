"""Execute the actual native move merge/split and commission replay hooks."""
import ast
import math
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class ValidationError(Exception):
    pass


class Rows(list):
    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))

    def __getattr__(self, field):
        assert len(self) == 1, (field, len(self))
        return getattr(self[0], field)


class Store:
    def __init__(self):
        self.rows = Rows()

    def sudo(self):
        return self

    def search(self, domain):
        return self.rows.filtered(lambda row: all(
            getattr(row, field) == value if op == '=' else getattr(row, field) in value
            for field, op, value in domain))


class MoveBase:
    def _prepare_merge_moves_distinct_fields(self):
        return ['product_id', 'product_uom', 'purchase_line_id']

    def _prepare_move_split_vals(self, qty):
        return {'product_uom_qty': qty, 'purchase_line_id': 123}

    def __getitem__(self, key):
        return getattr(self, key, False)


class Requirement:
    id = 9
    unit = 'pcs'
    project_reserved_quantity = 5
    project_id = NS(id=10, display_name='SYN Project')
    source_cabinet_bom_id = NS(id=11, name='SYN UV')

    def invalidate_recordset(self, fields=None):
        pass


def load_actual_class(name, methods, base):
    source = Path(__file__).resolve().parents[1] / 'models/sab_odoo_stock_bridge.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    cls.bases = [ast.Name(id='Base', ctx=ast.Load())]
    cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in methods]
    if not cls.body:
        cls.body = [ast.Pass()]
    # The only decorator on the merge hook is Odoo's @api.model; the
    # ordinary Python method has identical semantics in this isolated test.
    for node in cls.body:
        node.decorator_list = []
    namespace = {'Base': base, 'ValidationError': ValidationError,
                 'math': math, '_': lambda message: message}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(source), 'exec'), namespace)
    return namespace[name]


class MoveAssignmentTests(unittest.TestCase):
    assignment_fields = ('sab_purchase_requirement_id', 'sab_project_id',
                         'sab_procurement_bom_id', 'sab_source_cabinet_bom_id')

    def setUp(self):
        self.cls = load_actual_class('StockMoveSabAssignmentBridge',
                                     {'_prepare_merge_moves_distinct_fields', '_prepare_move_split_vals'}, MoveBase)

    def test_registry_init_never_executes_legacy_allocation_backfill(self):
        from unittest.mock import Mock
        cls = load_actual_class('StockMoveSabAssignmentBridge', {'init'}, MoveBase)
        record = cls()
        record.env = NS(cr=Mock())
        record.init()
        record.env.cr.execute.assert_not_called()

    def test_native_key_retains_purchase_identity(self):
        fields = self.cls()._prepare_merge_moves_distinct_fields()
        self.assertEqual(fields[:3], ['product_id', 'product_uom', 'purchase_line_id'])
        self.assertEqual(len(fields), len(set(fields)))

    def test_identical_article_different_cabinets_never_merge(self):
        fields = self.cls()._prepare_merge_moves_distinct_fields()
        self.assertTrue(set(self.assignment_fields) <= set(fields))
        common = dict(product_id=42, product_uom=1, purchase_line_id=123,
                      sab_project_id=10, sab_procurement_bom_id=20)
        first = dict(common, sab_purchase_requirement_id=1, sab_source_cabinet_bom_id=30)
        second = dict(common, sab_purchase_requirement_id=2, sab_source_cabinet_bom_id=31)
        self.assertNotEqual(tuple(first[key] for key in fields), tuple(second[key] for key in fields))

    def test_ordinary_native_moves_keep_same_merge_key(self):
        fields = self.cls()._prepare_merge_moves_distinct_fields()
        first = dict(product_id=42, product_uom=1, purchase_line_id=123)
        second = dict(first, irrelevant_note='different internal note')
        key = lambda row: tuple(row.get(name, False) for name in fields)
        self.assertEqual(key(first), key(second))
        self.assertNotEqual(key(first), key(dict(first, sab_purchase_requirement_id=7)))

    def test_split_retains_exact_assignment(self):
        move = self.cls()
        for index, key in enumerate(self.assignment_fields, 1):
            setattr(move, key, NS(id=index))
        values = move._prepare_move_split_vals(2)
        self.assertEqual(values['purchase_line_id'], 123)
        self.assertEqual(values['product_uom_qty'], 2)
        self.assertEqual([values[key] for key in self.assignment_fields], [1, 2, 3, 4])

    def test_ordinary_split_unchanged(self):
        self.assertEqual(self.cls()._prepare_move_split_vals(2),
                         {'product_uom_qty': 2, 'purchase_line_id': 123})


class CommissionReplayTests(unittest.TestCase):
    def setUp(self):
        self.req = Requirement()
        self.product = NS(id=42)
        self.move = NS(id=7, quantity=5, product_id=self.product,
                       sab_purchase_requirement_id=self.req, reference='SYN', picking_id=NS(name='SYN'))
        self.store = Store()
        self.picking = load_actual_class('StockPickingSabCommissioningBridge',
                                        {'_sab_bridge_done_commission_move'}, object)()
        self.picking.env = {'sab.stock.movement': self.store}
        self.picking._sab_move_quantity_in_requirement_uom = lambda move, requirement: move.quantity
        self.created = []
        self.picking._sab_create_bridge_movement = lambda **vals: self.created.append(vals)

    def add_event(self, event, kind, **overrides):
        vals = dict(odoo_stock_move_id=self.move.id, odoo_bridge_event=event,
                    movement_type=kind, quantity=5, purchase_requirement_id=self.req,
                    odoo_product_id=self.product, project_id=self.req.project_id, unit=self.req.unit)
        vals.update(overrides)
        self.store.rows.append(NS(**vals))

    def pair(self):
        self.add_event('commission_release', 'release')
        self.add_event('commission_issue', 'issue')

    def book(self):
        return self.picking._sab_bridge_done_commission_move(self.move)

    def test_new_commission_uses_existing_release_issue_path(self):
        self.book()
        self.assertEqual([(v['event'], v['quantity']) for v in self.created],
                         [('commission_release', 5), ('commission_issue', 5)])

    def test_replay_after_reservation_consumed(self):
        self.pair()
        self.req.project_reserved_quantity = 0
        self.book()
        self.assertFalse(self.created)

    def test_replay_does_not_consume_new_reservation(self):
        self.pair()
        self.book()
        self.assertFalse(self.created)

    def test_incomplete_release_pair_is_not_repaired(self):
        self.add_event('commission_release', 'release')
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_incomplete_issue_pair_is_not_repaired(self):
        self.add_event('commission_issue', 'issue')
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_wrong_requirement_rejected(self):
        self.pair()
        self.store.rows[1].purchase_requirement_id = NS(id=12)
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_wrong_quantity_rejected(self):
        self.pair()
        self.store.rows[0].quantity = 4
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_wrong_unit_rejected(self):
        self.pair()
        self.store.rows[1].unit = 'm'
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_wrong_project_rejected(self):
        self.pair()
        self.store.rows[1].project_id = NS(id=99)
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_wrong_product_rejected(self):
        self.pair()
        self.store.rows[1].odoo_product_id = NS(id=99)
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_wrong_movement_type_rejected(self):
        self.pair()
        self.store.rows[0].movement_type = 'receipt'
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_nonfinite_quantity_rejected(self):
        self.pair()
        self.store.rows[0].quantity = float('nan')
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_duplicate_pair_rejected(self):
        self.pair()
        self.add_event('commission_issue', 'issue')
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)

    def test_insufficient_reservation_still_blocked(self):
        self.req.project_reserved_quantity = 4
        with self.assertRaises(ValidationError):
            self.book()
        self.assertFalse(self.created)


if __name__ == '__main__':
    unittest.main()
