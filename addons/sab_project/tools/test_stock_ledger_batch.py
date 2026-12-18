"""Exercise the actual ledger create methods with synthetic ORM doubles."""
import ast
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import unittest


SOURCE = Path(__file__).resolve().parents[1] / 'models' / 'sab_stock_movement.py'


class ValidationError(Exception):
    pass


class Rows(list):
    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))

    def mapped(self, field):
        return [getattr(row, field) for row in self]


class Product(SimpleNamespace):
    def exists(self):
        return self


class Products:
    def __init__(self, items):
        self.items = items

    def browse(self, identity):
        return self.items.get(identity, EmptyProduct())

    def search(self, domain, limit):
        return next((row for row in self.items.values() if row.odoo_product_id.id == domain[0][2]), EmptyProduct())


class EmptyProduct:
    def __bool__(self):
        return False

    def exists(self):
        return self


class NativeLedger:
    def __init__(self):
        self.rows = Rows()
        self.defaults = {'unit': 'pcs'}
        p1, p2 = Product(id=101), Product(id=102)
        self.env = Environment(self)
        self.env.update({'sab.stock.movement': self,
                         'sab.product': Products({1: Product(id=1, odoo_product_id=p1),
                                                  2: Product(id=2, odoo_product_id=p2)}),
                         'product.product': Products({101: p1, 102: p2}),
                         'ir.sequence': SimpleNamespace(next_by_code=lambda _: 'SYN')})

    def default_get(self, fields):
        return {key: value for key, value in self.defaults.items() if key in fields}

    def browse(self):
        return Rows()

    def _stock_domain(self, legacy, native):
        return [('odoo_product_id', '=', native.id)] if native else [('product_id', '=', legacy.id)]

    def search(self, domain):
        field, _, value = domain[0]
        return self.rows.filtered(lambda row: getattr(row, field) == value)

    @contextmanager
    def savepoint(self):
        snapshot = self.rows[:]
        try:
            yield
        except Exception:
            self.rows[:] = snapshot
            raise

    def create(self, vals_list):
        result = Rows()
        for vals in vals_list:
            values = dict(self.defaults, **vals)
            for field in ('project_id', 'purchase_requirement_id', 'source_cabinet_bom_id'):
                values[field] = SimpleNamespace(id=values.get(field) or False)
            row = SimpleNamespace(**dict(values, total_value=vals['quantity'] * vals.get('unit_cost', 0)))
            if row.quantity <= 0:
                raise ValidationError('invalid quantity')
            self.rows.append(row)
            result.append(row)
        return result

    def write(self, vals):
        return True


class Environment(dict):
    def __init__(self, cr):
        super().__init__()
        self.cr = cr


def load_ledger():
    tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SabStockMovement')
    node.body = [n for n in node.body if isinstance(n, ast.FunctionDef)
                 and n.name in ('create', '_sab_prepare_stock_movement_values', 'write')]
    for method in node.body:
        method.decorator_list = []
    node.bases = [ast.Name(id='NativeLedger', ctx=ast.Load())]
    namespace = dict(NativeLedger=NativeLedger, ValidationError=ValidationError, _=lambda msg: msg)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(SOURCE), 'exec'), namespace)
    return namespace[node.name]()


def entry(kind, quantity, *, product=1, cost=None, native=False):
    vals = {'odoo_product_id' if native else 'product_id': product + 100 if native else product,
            'movement_type': kind, 'quantity': quantity}
    if cost is not None:
        vals['unit_cost'] = cost
    return vals


class TestStockLedgerBatch(unittest.TestCase):
    def setUp(self):
        self.ledger = load_ledger()
        self.ledger.create([entry('receipt', 10, cost=5)])

    def assert_rejected_atomically(self, rows):
        before = list(self.ledger.rows)
        with self.assertRaises(ValidationError):
            self.ledger.create(rows)
        self.assertEqual(self.ledger.rows, before)

    def test_batch_reservations_cannot_overallocate(self):
        self.assert_rejected_atomically([entry('reserve', 6), entry('reserve', 6, native=True)])

    def test_batch_issues_cannot_overdraw(self):
        self.assert_rejected_atomically([entry('issue', 6), entry('issue', 6)])

    def test_batch_releases_cannot_exceed_reserved(self):
        self.ledger.create([entry('reserve', 6)])
        self.assert_rejected_atomically([entry('release', 4), entry('release', 4)])

    def test_mixed_reserve_and_issue_share_available_stock(self):
        self.assert_rejected_atomically([entry('reserve', 6), entry('issue', 5)])

    def test_weighted_cost_uses_new_receipt_and_keeps_order(self):
        rows = self.ledger.create([entry('receipt', 10, cost=7), entry('issue', 5)])
        self.assertEqual(rows.mapped('movement_type'), ['receipt', 'issue'])
        self.assertEqual(rows[-1].unit_cost, 6)
        self.assertEqual(rows[-1].total_value, 30)

    def test_ordered_receipt_reserve_release_issue(self):
        rows = self.ledger.create([entry('receipt', 8, product=2, cost=9),
                                   entry('reserve', 8, product=2), entry('release', 3, product=2),
                                   entry('issue', 3, product=2)])
        self.assertEqual(rows.mapped('quantity'), [8, 8, 3, 3])
        self.assertEqual(rows[-1].unit_cost, 9)

    def test_late_failure_rolls_back_other_product(self):
        self.assert_rejected_atomically([entry('receipt', 5, product=2, cost=9), entry('issue', 11)])

    def test_singleton_and_empty_preserve_native_return(self):
        self.assertEqual(self.ledger.create([]), [])
        rows = self.ledger.create([entry('issue', 2)])
        self.assertEqual(rows[-1].unit_cost, 5)


class TestStockLedgerAllocationScope(unittest.TestCase):
    setUp = TestStockLedgerBatch.setUp
    assert_rejected_atomically = TestStockLedgerBatch.assert_rejected_atomically

    def _entry(self, kind, quantity, **scope):
        return dict(entry(kind, quantity), **scope)

    def _requirement(self, identity, project, cabinet, product=1, unit='pcs'):
        legacy = self.ledger.env['sab.product'].browse(product)
        return Product(id=identity, project_id=SimpleNamespace(id=project),
                       source_cabinet_bom_id=SimpleNamespace(id=cabinet), unit=unit,
                       check_access=lambda _: None,
                       _stock_identity=lambda: (legacy, legacy.odoo_product_id))

    def test_other_project_cannot_release_reserved_stock(self):
        self.ledger.create([self._entry('reserve', 6, project_id=11),
                            self._entry('reserve', 4, project_id=12)])
        self.assert_rejected_atomically([self._entry('release', 7, project_id=11)])
        self.assert_rejected_atomically([self._entry('release', 1, project_id=13)])
        self.assertEqual(self.ledger.create([self._entry('release', 6, project_id=11)])[0].quantity, 6)
        self.assert_rejected_atomically([self._entry('release', 1, project_id=11)])

    def test_unbound_release_cannot_borrow_cabinet_or_unit(self):
        self.ledger.create([self._entry('reserve', 6, project_id=11, source_cabinet_bom_id=21),
                            self._entry('reserve', 4, project_id=11, source_cabinet_bom_id=22)])
        for scope in (dict(project_id=11, source_cabinet_bom_id=23),
                      dict(project_id=11, source_cabinet_bom_id=21, unit='m'),
                      dict(project_id=11)):
            with self.subTest(scope=scope):
                self.assert_rejected_atomically([self._entry('release', 1, **scope)])
        self.ledger.create([self._entry('release', 2, project_id=11, source_cabinet_bom_id=22)])

    def test_requirement_bound_release_cannot_borrow_other_demand(self):
        self.ledger.env['sab.purchase.requirement'] = Products({
            31: self._requirement(31, 11, 21), 32: self._requirement(32, 11, 22)})
        self.ledger.create([self._entry('reserve', 6, project_id=11, purchase_requirement_id=31),
                            self._entry('reserve', 4, project_id=11, purchase_requirement_id=32)])
        self.assert_rejected_atomically([self._entry('release', 7, project_id=11, purchase_requirement_id=31)])
        self.assert_rejected_atomically([self._entry('release', 1, project_id=11)])
        # Old reserve rows need not repeat the cabinet ID; the stable demand is enough.
        self.ledger.create([self._entry('release', 6, project_id=11, purchase_requirement_id=31,
                                        source_cabinet_bom_id=21)])

    def test_reserve_requires_matching_demand_project_product_unit_and_cabinet(self):
        self.ledger.env['sab.purchase.requirement'] = Products({31: self._requirement(31, 11, 21)})
        for changes in (dict(project_id=12), dict(source_cabinet_bom_id=22),
                        dict(unit='m'), dict(product_id=2, odoo_product_id=102),
                        dict(purchase_requirement_id=999)):
            with self.subTest(changes=changes):
                self.assert_rejected_atomically([dict(self._entry('reserve', 1, project_id=11,
                    purchase_requirement_id=31), **changes)])
        self.ledger.create([self._entry('reserve', 1, project_id=11, purchase_requirement_id=31)])

    def test_context_defaults_are_validated_and_not_overridden(self):
        self.ledger.create([self._entry('reserve', 5, project_id=11)])
        self.ledger.defaults['project_id'] = 12
        self.assert_rejected_atomically([self._entry('release', 1)])
        self.ledger.defaults['project_id'] = 11
        self.assertEqual(self.ledger.create([self._entry('release', 1)])[0].project_id.id, 11)

    def test_batch_rolls_back_when_later_project_release_is_invalid(self):
        self.ledger.create([self._entry('reserve', 6, project_id=11),
                            self._entry('reserve', 4, project_id=12)])
        self.assert_rejected_atomically([self._entry('release', 3, project_id=11),
                                        self._entry('release', 5, project_id=12)])

    def test_booked_scope_and_actor_are_immutable(self):
        for field in ('project_id', 'source_cabinet_bom_id', 'user_id'):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                self.ledger.write({field: 99})
        self.assertTrue(self.ledger.write({'note': 'SYN'}))


if __name__ == '__main__':
    unittest.main()
