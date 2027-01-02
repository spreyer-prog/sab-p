"""Read-only delivery stock readiness, using the operative method AST."""
import ast
import math
from decimal import Decimal
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace as N
import unittest


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


path = Path(__file__).resolve().parents[1] / 'models/sab_cabinet_delivery.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
picking = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'StockPickingCabinetDelivery')
helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'whole_free_cabinet_quantity')
eligibility = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_cabinet_quant_eligibility')
rows_helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_cabinet_stock_readiness_rows')
method = next(n for n in picking.body if isinstance(n, ast.FunctionDef) and n.name == '_sab_cabinet_stock_readiness')
namespace = {'math': math, 'Decimal': Decimal, 'defaultdict': defaultdict,
             'ValidationError': ValidationError, 'AccessError': AccessError,
             '_': lambda x: x, 'dispatch_quantity': lambda n: int(n)}
exec(compile(ast.Module(body=[eligibility, helper, rows_helper, method], type_ignores=[]), str(path), 'exec'), namespace)
whole_free_cabinet_quantity = namespace['whole_free_cabinet_quantity']
check = namespace['_sab_cabinet_stock_readiness']


class Records(list):
    @property
    def ids(self):
        return [r.id for r in self]

    def sorted(self, name):
        return Records(sorted(self, key=lambda x: getattr(x, name)))

    def check_access(self, mode):
        pass

    @property
    def product_id(self):
        return Records({r.product_id.id: r.product_id for r in self}.values())


class Quant:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def with_context(self, *args, **kw):
        self.context = kw
        return self

    def check_access(self, mode):
        pass

    def _read_group(self, *args):
        self.calls.append(args)
        return self.rows


class CabinetStockReadiness(unittest.TestCase):
    def setUp(self):
        self.a, self.b = N(id=1, display_name='UV A'), N(id=2, display_name='UV B')
        self.company = N(id=4)
        self.source = N(id=5, company_id=self.company, usage='internal', check_access=lambda mode: None)
        self.ptype = N(active=True, code='outgoing', company_id=self.company,
                       warehouse_id=N(delivery_steps='ship_only', lot_stock_id=self.source),
                       default_location_src_id=self.source)
        self.quant = Quant([(self.a, 3., 1.)])

        class Env(dict):
            pass

        env = Env({'stock.quant': self.quant})
        env.user = N(has_group=lambda group: True)
        self.draft = N(ensure_one=lambda: None, env=env, company_id=self.company, sab_direct_dispatch=False,
                       location_id=self.source, picking_type_id=self.ptype,
                       sab_cabinet_draft_review_reason=lambda: False,
                       move_ids=Records([N(product_id=self.a, product_uom_qty=1),
                                         N(product_id=self.a, product_uom_qty=2),
                                         N(product_id=self.b, product_uom_qty=1)]))

    def test_direct_delivery_never_reads_stock(self):
        self.draft.sab_direct_dispatch = True
        self.assertEqual(check(self.draft), [])
        self.assertFalse(self.quant.calls)

    def test_aggregate_and_missing(self):
        rows = check(self.draft)
        self.assertEqual([(r['demand'], r['free'], r['shortage']) for r in rows], [(3, 2, 1), (1, 0, 1)])
        self.assertEqual(len(self.quant.calls), 1)
        domain, groups, sums = self.quant.calls[0]
        self.assertIn(('company_id', '=', 4), domain)
        self.assertIn(('location_id', 'child_of', 5), domain)
        self.assertIn(('owner_id', '=', False), domain)
        self.assertIn(('location_id.company_id', '=', 4), domain)
        self.assertIn(('location_id.usage', '=', 'internal'), domain)
        self.assertIn(('lot_id', '=', False), domain)
        self.assertIn(('package_id', '=', False), domain)
        self.assertEqual(self.quant.context, {'allowed_company_ids': [4]})
        self.assertEqual(groups, ['product_id'])
        self.assertEqual(sums, ['quantity:sum', 'reserved_quantity:sum'])

    def test_no_read_on_invalid_draft(self):
        self.draft.sab_cabinet_draft_review_reason = lambda: 'stale'
        with self.assertRaisesRegex(ValidationError, 'stale'):
            check(self.draft)
        self.assertFalse(self.quant.calls)

    def test_no_read_foreign_warehouse(self):
        self.ptype.company_id = N(id=99)
        with self.assertRaises(ValidationError):
            check(self.draft)
        self.assertFalse(self.quant.calls)

    def test_no_read_unprivileged(self):
        self.draft.env.user.has_group = lambda group: False
        with self.assertRaises(AccessError):
            check(self.draft)
        self.assertFalse(self.quant.calls)

    def test_quantity(self):
        for q, r, result in [(3, 1, 2), (2.99, 0, 2), (1, 3, 0), (0.3, 0.2, 0), (3.1, 0.1, 3)]:
            self.assertEqual(whole_free_cabinet_quantity(q, r), result)
        for q, r in [(float('nan'), 0), (5, -1), (5, float('inf'))]:
            with self.assertRaises(ValueError):
                whole_free_cabinet_quantity(q, r)


if __name__ == '__main__':
    unittest.main()
