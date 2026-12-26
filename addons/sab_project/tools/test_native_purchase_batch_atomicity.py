"""Exercise the actual RFQ entry with a transactional test double (not Odoo)."""
import ast
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

MODEL = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_bridge_runtime.py'
ORIGIN_MODEL = MODEL.with_name('sab_odoo_purchase_bridge.py')


def _load_project_refs():
    tree = ast.parse(ORIGIN_MODEL.read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
               and n.name == 'SabPurchaseRequirementOdooBridge')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                  and n.name == '_sab_native_project_refs')
    scope = {}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(ORIGIN_MODEL), 'exec'), scope)
    return scope[method.name]


class ValidationError(Exception):
    pass


class Records(list):
    _sab_native_project_refs = _load_project_refs()

    @property
    def ids(self):
        return [r.id for r in self]

    def __or__(self, other):
        return Records([*self, *(other if isinstance(other, list) else [other])])

    def mapped(self, path):
        def resolve(r):
            for part in path.split('.'):
                r = getattr(r, part)
            return r
        return Records([resolve(r) for r in self])

    def sorted(self, key):
        return Records(sorted(self, key=key))

    def filtered(self, predicate):
        return Records(filter(predicate, self))


class Scenario:
    def __init__(self, failure=None):
        self.failure = failure
        self.events = []
        self.orders = []
        self.links = {}
        self.env = self
        self.company = NS(id=1, currency_id=NS(id=10))
        self.user = NS(id=2)
        self.cr = self
        self.requirements = Records()
        self.suppliers = {}
        for i in (1, 2):
            partner = NS(id=i + 10, property_purchase_currency_id=False)
            partner.commercial_partner_id = NS(property_supplier_payment_term_id=NS(id=i + 20))
            partner.with_company = lambda company, partner=partner: partner
            supplier = NS(id=i, partner_id=partner)
            supplier._sab_ensure_partner = lambda i=i: self.events.append(('partner', i))
            def sync(i=i):
                self.events.append(('supplierinfo', i))
                if self.failure == ('sync', i):
                    raise ValidationError('synthetic supplier failure')
            article = NS(supplier_id=supplier, delivery_time_days=0,
                         net_purchase_price=10.0, _sab_sync_supplierinfo=sync)
            self.suppliers[i] = supplier
            req = NS(id=i, supplier_product_id=article,
                     project_id=NS(id=i, sab_project_reference=f'P{i}', display_name=f'Project {i}'),
                     bom_id=NS(id=i, sab_cabinet_first=True, bom_scope='procurement'),
                     source_cabinet_bom_id=False, sequence=i,
                     odoo_product_id=NS(id=3, uom_po_id=NS(id=1)),
                     quantity_to_order=2.0, unit_purchase_price=10.0,
                     _sab_native_supplier_line_description=lambda partner: 'Article')
            self.requirements.append(req)

    def __getitem__(self, model):
        if model == 'sab.purchase.requirement':
            return Records()
        if model == 'sab.supplier':
            return NS(browse=self.suppliers.__getitem__)
        if model == 'purchase.order':
            class Orders(Records):
                def create(inner, values):
                    return self.create_order(values)
            return Orders()
        raise KeyError(model)

    @contextmanager
    def savepoint(self):
        events, orders, links = list(self.events), list(self.orders), dict(self.links)
        quantities = [r.quantity_to_order for r in self.requirements]
        try:
            yield
        except BaseException:
            self.events[:] = events
            self.orders[:] = orders
            self.links.clear()
            self.links.update(links)
            for req, quantity in zip(self.requirements, quantities):
                req.quantity_to_order = quantity
            raise

    def _sab_check_standard_purchase_user(self):
        if self.failure == ('role', 0):
            raise ValidationError('synthetic denied role')

    def _sab_standard_purchase_requirements(self):
        self.events.append(('preflight', 0))
        return self.requirements

    def topup(self, requirements):
        self.events.append(('topup', 0))
        requirements[0].quantity_to_order += 1
        return 7

    def create_order(self, values):
        order = NS(id=100 + len(self.orders))
        self.orders.append(values)
        for line in values['order_line']:
            self.links[line['sab_purchase_requirement_id']] = order.id
        if self.failure == ('create', len(self.orders)):
            raise ValidationError('synthetic late create failure')
        records = Records([order])
        def consolidate(*, new_draft):
            if new_draft is not True:
                raise AssertionError('Expected consolidation of a new RFQ')
            if self.failure == ('group', len(self.orders)):
                raise ValidationError('synthetic allocation transfer failure')
        records._sab_consolidate_material_lines = consolidate
        return records

    def run(self):
        tree = ast.parse(MODEL.read_text(encoding='utf-8'))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                      and n.name == 'action_create_standard_purchase_orders')
        scope = dict(defaultdict=defaultdict, timedelta=timedelta,
                     ValidationError=ValidationError, _=lambda s: s,
                     apply_native_shared_topup=self.topup,
                     fields=NS(Datetime=NS(now=lambda: datetime(2026, 12, 16))),
                     Command=NS(create=lambda v: v, set=lambda ids: ids))
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(MODEL), 'exec'), scope)
        return scope[method.name](self)


class TestNativePurchaseBatchAtomicity(unittest.TestCase):
    def check_rollback(self, failure):
        scenario = Scenario(failure)
        with self.assertRaises(ValidationError):
            scenario.run()
        self.assertEqual(scenario.events, [])
        self.assertEqual(scenario.orders, [])
        self.assertEqual(scenario.links, {})
        self.assertEqual([r.quantity_to_order for r in scenario.requirements], [2, 2])
        scenario.failure = None
        result = scenario.run()
        self.assertEqual(result['domain'], [('id', 'in', [100, 101])])
        self.assertEqual(scenario.links, {1: 100, 2: 101})

    def test_second_supplier_sync_failure_is_atomic(self):
        self.check_rollback(('sync', 2))

    def test_first_order_create_failure_is_atomic(self):
        self.check_rollback(('create', 1))

    def test_second_order_create_failure_is_atomic(self):
        self.check_rollback(('create', 2))

    def test_second_supplier_consolidation_failure_is_atomic(self):
        self.check_rollback(('group', 2))

    def test_denied_role_remains_read_only(self):
        self.check_rollback(('role', 0))

    def test_success_preserves_supplier_scope_and_quantities(self):
        scenario = Scenario()
        result = scenario.run()
        self.assertEqual(result['domain'], [('id', 'in', [100, 101])])
        self.assertEqual([o['sab_supplier_id'] for o in scenario.orders], [1, 2])
        self.assertEqual([o['payment_term_id'] for o in scenario.orders], [21, 22])
        self.assertEqual([o['picking_type_id'] for o in scenario.orders], [7, 7])
        self.assertEqual([o['order_line'][0]['product_qty'] for o in scenario.orders], [3, 2])
        self.assertEqual(scenario.links, {1: 100, 2: 101})
        self.assertEqual([o['currency_id'] for o in scenario.orders], [10, 10])

    def test_mixed_project_origin_preserves_allocation_and_quantities(self):
        scenario = Scenario()
        first, second = scenario.requirements
        second.supplier_product_id = first.supplier_product_id
        second.project_id.sab_project_reference = False
        result = scenario.run()
        self.assertEqual(result['domain'], [('id', 'in', [100])])
        self.assertEqual(len(scenario.orders), 1)
        order = scenario.orders[0]
        self.assertEqual(order['origin'], 'P1, Project 2')
        self.assertEqual(order['sab_project_ids'], [[1, 2]])
        self.assertEqual(scenario.links, {1: 100, 2: 100})
        self.assertEqual({line['sab_purchase_requirement_id']: line['product_qty']
                          for line in order['order_line']}, {1: 3, 2: 2})

    def test_foreign_supplier_currency_rolls_back_whole_batch(self):
        scenario = Scenario()
        partner = scenario.suppliers[2].partner_id
        partner.property_purchase_currency_id = NS(id=20)
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
            scenario.run()
        self.assertEqual(scenario.events, [])
        self.assertEqual(scenario.orders, [])
        self.assertEqual(scenario.links, {})
        self.assertEqual([r.quantity_to_order for r in scenario.requirements], [2, 2])
        partner.property_purchase_currency_id = scenario.company.currency_id
        scenario.run()
        self.assertEqual([o['currency_id'] for o in scenario.orders], [10, 10])
        self.assertEqual([o['order_line'][0]['price_unit'] for o in scenario.orders], [10.0, 10.0])


if __name__ == '__main__':
    unittest.main()
