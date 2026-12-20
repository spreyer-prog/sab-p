"""Exercise the actual scoped native reservation hooks without an Odoo runtime."""
import ast
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace
import unittest


SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_cabinet_delivery.py'


class Domain(list):
    def __and__(self, other):
        return Domain([*self, *other])


class QuantBase:
    def _get_gather_domain(self, *args):
        return Domain([('native', '=', True)])


class MoveBase:
    def ensure_one(self):
        return self

    def _update_reserved_quantity_vals(self, *args):
        return self.callback(*args)


def load_hooks():
    tree = ast.parse(SOURCE.read_text())
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == '_cabinet_quant_eligibility':
            nodes.append(node)
        elif isinstance(node, ast.ClassDef) and node.name in ('StockMoveCabinetDelivery', 'StockQuantCabinetReservation'):
            method = '_update_reserved_quantity_vals' if node.name == 'StockMoveCabinetDelivery' else '_get_gather_domain'
            body = [item for item in node.body if isinstance(item, ast.FunctionDef) and item.name == method]
            nodes.append(ast.ClassDef(name=node.name, bases=[ast.Name(id='MoveBase' if node.name == 'StockMoveCabinetDelivery' else 'QuantBase', ctx=ast.Load())], keywords=[], body=body, decorator_list=[]))
    scope = ContextVar('scope', default=None)
    reservation = ContextVar('reservation', default=frozenset())
    ns = {'_CABINET_QUANT_SCOPE': scope, '_RESERVATION': reservation, 'Domain': Domain, 'MoveBase': MoveBase, 'QuantBase': QuantBase}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), str(SOURCE), 'exec'), ns)
    return ns, scope, reservation


class CabinetReservationQuantScope(unittest.TestCase):
    def setUp(self):
        self.ns, self.scope, self.reservation = load_hooks()
        self.move = self.ns['StockMoveCabinetDelivery']()
        self.quant = self.ns['StockQuantCabinetReservation']()
        self.env = SimpleNamespace(cr=object(), uid=7)
        self.product = SimpleNamespace(id=11)
        self.location = SimpleNamespace(id=12)
        self.move.env = self.quant.env = self.env
        self.move.id = 23
        self.move.company_id = SimpleNamespace(id=3)
        self.move.product_id = self.product
        self.move.location_id = self.location
        self.move.sab_dispatch_production_id = True
        self.move.origin_returned_move_id = False
        self.move.callback = lambda *args: self.quant._get_gather_domain(self.product, self.location, strict=args[-1])
        self.native = [('native', '=', True)]
        self.eligible = [('company_id', '=', 3), ('location_id.company_id', '=', 3), ('location_id.usage', '=', 'internal'), ('owner_id', '=', False), ('lot_id', '=', False), ('package_id', '=', False)]

    def call(self, *, strict=False, location=None):
        return self.move._update_reserved_quantity_vals(2, location or self.location, strict=strict)

    def test_exact_native_scope_and_reset(self):
        self.reservation.set(frozenset({23}))
        self.assertEqual(self.call(), self.native + self.eligible)
        self.assertIsNone(self.scope.get())
        self.assertEqual(self.quant._get_gather_domain(self.product, self.location), self.native)

    def test_normal_unprotected_and_strict_are_native(self):
        self.assertEqual(self.call(), self.native)
        self.reservation.set(frozenset({99}))
        self.assertEqual(self.call(), self.native)
        self.reservation.set(frozenset({23}))
        self.assertEqual(self.call(strict=True), self.native)
        self.move.sab_dispatch_production_id = False
        self.assertEqual(self.call(), self.native)

    def test_return_and_other_source_are_native(self):
        self.reservation.set(frozenset({23}))
        self.move.origin_returned_move_id = True
        self.assertEqual(self.call(), self.native)
        self.move.origin_returned_move_id = False
        self.assertEqual(self.call(location=SimpleNamespace(id=40)), self.native)

    def test_scope_does_not_leak_to_other_products_locations_users_or_cursors(self):
        self.scope.set((self.env.cr, self.env.uid, 3, 11, 12))
        for product, location in [(SimpleNamespace(id=99), self.location), (self.product, SimpleNamespace(id=99))]:
            self.assertEqual(self.quant._get_gather_domain(product, location), self.native)
        self.quant.env = SimpleNamespace(cr=self.env.cr, uid=8)
        self.assertEqual(self.quant._get_gather_domain(self.product, self.location), self.native)
        self.quant.env = SimpleNamespace(cr=object(), uid=7)
        self.assertEqual(self.quant._get_gather_domain(self.product, self.location), self.native)

    def test_scope_resets_after_exception(self):
        self.reservation.set(frozenset({23}))
        def fail(*args):
            self.assertEqual(self.scope.get()[2:], (3, 11, 12))
            raise RuntimeError('synthetic native failure')
        self.move.callback = fail
        with self.assertRaises(RuntimeError):
            self.call()
        self.assertIsNone(self.scope.get())

    def test_readiness_and_native_reservation_share_eligibility(self):
        self.assertEqual(self.ns['_cabinet_quant_eligibility'](3), self.eligible)


if __name__ == '__main__':
    unittest.main()
