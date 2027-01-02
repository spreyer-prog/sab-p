import ast
import math
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_cabinet_delivery.py'
tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
NAMES = {'_cabinet_finished_product_domain', '_eligible_finished_products', '_compute_eligible_product_ids', '_cabinet_delivery_route_snapshot', '_cabinet_direct_reload_values'}
methods = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name in NAMES]
for method in methods:
    method.decorator_list = []
exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), 'exec'), globals())

dispatch_tree = ast.parse((SOURCE.parent / 'sab_production_dispatch.py').read_text(encoding='utf-8'))
dispatch_method = next(node for node in dispatch_tree.body if isinstance(node, ast.FunctionDef) and node.name == 'dispatch_quantity')
exec(compile(ast.Module(body=[dispatch_method], type_ignores=[]), str(SOURCE), 'exec'), globals())

class ValidationError(Exception):
    pass

def _(value):
    return value

def dispatch_state(production):
    return production.release_state

class Records(list):
    @property
    def ids(self):
        return [r.id for r in self]
    def __or__(self, other):
        return Records([*self, *[r for r in other if r not in self]])
    def mapped(self, name):
        return Records(getattr(self, name, []))

class Record(NS):
    def check_access(self, mode):
        if getattr(self, 'deny', False):
            raise PermissionError(mode)

class Products(Records):
    def __init__(self, candidates):
        super().__init__()
        self.candidates = candidates
        self.domains = []
    def search(self, domain):
        self.domains.append(domain)
        def matches(product, term):
            field, op, expected = term
            value = getattr(product, field)
            if op == '=':
                return value == expected
            if op == 'in':
                return value in expected
            if op == 'not in':
                return value not in expected
            raise AssertionError(op)
        return Records([p for p in self.candidates if all(matches(p, term) for term in domain)])

class Moves:
    def __init__(self):
        self.fixed = Records()
        self.domains = []
    def sudo(self): return self
    def search(self, domain):
        self.domains.append(domain)
        return NS(product_id=self.fixed)

class Env(dict):
    def ref(self, name):
        assert name == 'uom.product_uom_unit'
        return NS(id=5)

class Wizard:
    production_fixed_id = False
    _eligible_finished_products = _eligible_finished_products
    def ensure_one(self): pass

class FinishedProductSelection(unittest.TestCase):
    def setUp(self):
        self.company = Record(id=1)
        self.project = Record(id=2)
        self.order = Record(id=3, company_id=self.company, sab_project_id=self.project,
                            state='sale', sab_purchase_ntg_review=False)
        self.wizard = Wizard()
        self.wizard.project_id = self.project
        self.wizard.order_id = self.order
        self.material = Records()
        self.material.odoo_product_id = Records([Record(id=8)])
        setattr(self.material, 'product_id.odoo_product_id', Records([Record(id=9)]))
        self.production = Record(id=4, order_id=self.order, project_id=self.project, release_state='released',
            bom_id=NS(line_ids=self.material, cabinet_line_id=NS(odoo_product_id=Records([Record(id=10)]))))
        self.good = self.product(6)
        self.alternate = self.product(7)
        self.products = Products(Records([self.good, self.alternate, self.product(8), self.product(9), self.product(10)]))
        self.moves = Moves()
        self.wizard.env = Env({'product.product': self.products, 'stock.move': self.moves})
        self.wizard.env.company = self.company
        self.groups = {'project.group_project_manager', 'stock.group_stock_user'}
        self.wizard.env.user = NS(has_group=lambda group: group in self.groups)
    def product(self, id, **changes):
        values = {'id': id, 'active': True, 'company_id': 1, 'type': 'consu',
                  'is_storable': True, 'tracking': 'none', 'uom_id': 5,
                  'product_tmpl_id.sab_is_finished_switchboard': True,
                  'product_tmpl_id.sab_is_cabinet_product': False}
        return NS(**(values | changes))
    def test_exact_unit_and_material_exclusions(self):
        self.products.candidates.extend([self.product(11, uom_id=55), self.product(12, company_id=2),
            self.product(13, tracking='serial'), self.product(14, active=False),
            self.product(15, is_storable=False), self.product(16, type='service'),
            self.product(17, **{'product_tmpl_id.sab_is_cabinet_product': True}),
            self.product(18, **{'product_tmpl_id.sab_is_finished_switchboard': False})])
        self.assertEqual(self.wizard._eligible_finished_products(self.production).ids, [6, 7])
        self.assertIn(('state', '!=', 'cancel'), self.moves.domains[-1])
    def test_fixed_production_accepts_own_cabinet(self):
        self.wizard.production_fixed_id = self.production
        self.assertEqual(self.wizard._eligible_finished_products(self.production).ids, [6, 7])
    def test_fixed_production_rejects_other_cabinet_before_history(self):
        self.wizard.production_fixed_id = self.production
        other = Record(**(vars(self.production) | {'id': 42}))
        self.assertFalse(self.wizard._eligible_finished_products(other))
        self.assertFalse(self.moves.domains)
        self.assertFalse(self.products.domains)
    def test_fixed_identity(self):
        self.moves.fixed = Records([self.good])
        self.assertEqual(self.wizard._eligible_finished_products(self.production).ids, [6])
    def test_conflicting_fixed_identity(self):
        self.moves.fixed = Records([self.good, self.alternate])
        self.assertFalse(self.wizard._eligible_finished_products(self.production))
    def test_invalid_fixed_identity_not_replaced(self):
        self.moves.fixed = Records([self.product(11, uom_id=55)])
        self.assertFalse(self.wizard._eligible_finished_products(self.production))
    def test_finished_can_be_selected_before_explicit_approval(self):
        self.production.release_state = 'ready'
        self.assertEqual(self.wizard._eligible_finished_products(self.production).ids, [6, 7])
        self.assertEqual(self.production.release_state, 'ready')
    def test_no_candidates_for_unfinished_or_stale(self):
        for state in ('blocked', 'review'):
            self.production.release_state = state
            self.assertFalse(self.wizard._eligible_finished_products(self.production))
        self.assertFalse(self.moves.domains)
    def test_foreign_production(self):
        self.production.order_id = Record(id=99)
        self.assertFalse(self.wizard._eligible_finished_products(self.production))
        self.assertFalse(self.moves.domains)
    def test_foreign_order_and_review(self):
        for field, value in [('company_id', Record(id=99)), ('sab_purchase_ntg_review', True), ('state', 'draft')]:
            with self.subTest(field=field):
                original = getattr(self.order, field)
                setattr(self.order, field, value)
                self.assertFalse(self.wizard._eligible_finished_products(self.production))
                setattr(self.order, field, original)
        self.assertFalse(self.moves.domains)
    def test_role_required_before_history(self):
        self.groups.remove('stock.group_stock_user')
        self.assertFalse(self.wizard._eligible_finished_products(self.production))
        self.assertFalse(self.moves.domains)
    def test_read_access_before_history(self):
        self.production.deny = True
        with self.assertRaises(PermissionError):
            self.wizard._eligible_finished_products(self.production)
        self.assertFalse(self.moves.domains)
    def compute_line(self, **changes):
        values = dict(wizard_id=self.wizard, available_quantity=2, direct_available_quantity=0, review=False,
                      production_id=self.production, product_id=False)
        line = NS(**(values | changes))
        class LineSet(list): pass
        rows = LineSet([line]); rows.env = self.wizard.env
        _compute_eligible_product_ids(rows)
        return line
    def test_closed_and_review_rows_not_selectable(self):
        for change in ({'available_quantity': 0}, {'review': True}):
            row = self.compute_line(**change)
            self.assertFalse(row.eligible_product_ids)
            self.assertFalse(row.product_selection_hint)
        self.assertFalse(self.moves.domains)
    def test_no_valid_product_hint(self):
        self.products.candidates.clear()
        line = self.compute_line()
        self.assertFalse(line.eligible_product_ids)
        self.assertIn('Kein zulässiges', line.product_selection_hint)
    def test_direct_delivery_without_finished_product_hint(self):
        self.products.candidates.clear()
        line = self.compute_line(direct_available_quantity=1)
        self.assertFalse(line.eligible_product_ids)
        self.assertIn('Direktlieferung benötigt kein Fertigprodukt', line.product_selection_hint)

    def test_direct_route_quantities_are_separate(self):
        for args, expected in (
                (('released', False, False, 3, 2, False, True), ('Direkt möglich', 2)),
                (('ready', False, False, 0, 3, False, True), ('Direkt möglich', 0)),
                (('released', True, False, 3, 2, False, True), ('Lagerlieferung', 0)),
                (('released', False, True, 3, 1, False, True), ('Direktlieferung', 1)),
                (('released', True, True, 3, 2, False, True), ('Lieferweg prüfen', 0)),
                (('released', False, False, 3, 2, True, True), ('Lieferweg prüfen', 0)),
                (('released', False, False, 3, 2, False, False), ('Lieferweg prüfen', 0)),
                (('released', False, True, 3, 1, False, False), ('Direktlieferung', 0)),
                (('unstarted', False, False, 0, 0, False, True), (False, 0)),
                (('released', False, False, 3, 0, False, True), ('Direkt möglich', 0)),
                (('released', False, False, 0, 3, False, True), ('Direkt möglich', 0))):
            with self.subTest(args=args):
                self.assertEqual(_cabinet_delivery_route_snapshot(*args), expected)

    def test_direct_reload_preserves_scope_and_valid_quantities(self):
        def row(p, c, capacity):
            return dict(production_id=p, cabinet_line_id=c, direct_available_quantity=capacity, product_id=99)
        current = [row(1, 11, 1), row(2, 22, 4), row(3, 33, 2), row(4, 44, 3)]
        rows, reset = _cabinet_direct_reload_values(current,
            [(1, 11, 2, 'UV1'), (2, 22, 3, 'UV2'), (3, 33, 0, 'UV3')])
        self.assertEqual([r['production_id'] for r in rows], [1, 2, 3])
        self.assertEqual([r['quantity'] for r in rows], [0, 3, 0])
        self.assertTrue(all(not r['product_id'] for r in rows))
        self.assertEqual(reset, ['UV1'])

    def test_direct_reload_route_review_and_missing_identity(self):
        for row in (dict(production_id=1, cabinet_line_id=11, direct_available_quantity=0),
                    dict(production_id=1, cabinet_line_id=11, direct_available_quantity=2, review=True)):
            rows, reset = _cabinet_direct_reload_values([row], [(1, 11, 1, 'UV1')])
            self.assertEqual(rows[0]['quantity'], 0)
            self.assertEqual(reset, ['UV1'])
        rows, reset = _cabinet_direct_reload_values([], [(1, 11, 1, 'UV1')])
        self.assertFalse(rows)
        self.assertEqual(reset, ['UV1'])

    def test_direct_reload_rejects_duplicate_identity(self):
        row = dict(production_id=1, cabinet_line_id=11, direct_available_quantity=2)
        with self.assertRaises(ValidationError):
            _cabinet_direct_reload_values([row], [(1, 11, 1, 'UV1'), (1, 11, 1, 'UV1')])
        with self.assertRaises(ValidationError):
            _cabinet_direct_reload_values([row, row], [(1, 11, 1, 'UV1')])

    def test_invalid_selection_hint(self):
        self.moves.fixed = Records([self.good])
        line = self.compute_line(product_id=self.alternate)
        self.assertEqual(line.eligible_product_ids.ids, [6])
        self.assertIn('neu auswählen', line.product_selection_hint)
    def test_valid_selection_remains(self):
        line = self.compute_line(product_id=self.good)
        self.assertEqual(line.eligible_product_ids.ids, [6,7])
        self.assertFalse(line.product_selection_hint)

if __name__ == '__main__': unittest.main()
