"""Run actual selection/synchronization methods with synthetic records, without Odoo."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class ValidationError(Exception):
    pass


def load(name, members, class_name=None):
    path = Path(__file__).resolve().parents[1] / 'models' / name
    tree = ast.parse(path.read_text(encoding='utf-8'))
    body = tree.body if class_name is None else next(
        n.body for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    selected = [n for n in body if isinstance(n, ast.FunctionDef) and n.name in members]
    namespace = {'ValidationError': ValidationError}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), 'exec'), namespace)
    return namespace


check = load('sab_odoo_uom_validation.py', {'_check_purchase_unit_selection'})['_check_purchase_unit_selection']
sync = load('sab_odoo_uom_bridge.py', {'_sab_sync_product_uom'}, 'SabSupplierProductOdooUomBridge')['_sab_sync_product_uom']


class Template:
    def __init__(self, identity, unit):
        self.id, self.uom_id, self.writes = identity, unit, []

    def sudo(self): return self

    def write(self, vals): self.writes.append(vals)


class Model:
    def __init__(self, count): self.count, self.domains = count, []

    def sudo(self): return self

    def search_count(self, domain):
        self.domains.append(domain)
        return self.count


class SupplierRows(list):
    def __init__(self, rows, stock, purchase):
        super().__init__(rows)
        self.env = {'stock.move': stock, 'purchase.order.line': purchase}

    def filtered(self, field): return [r for r in self if getattr(r, field)]


class PurchaseUomSelectionGuard(unittest.TestCase):
    def setUp(self):
        self.pcs = NS(id=1, display_name='Stück')
        self.m = NS(id=2, display_name='Meter')
        self.template = Template(42, self.pcs)

    def requirement(self, unit, supplier_unit=None, template=None, variant=1):
        product = NS(id=variant, product_tmpl_id=template or self.template)
        supplier = NS(_sab_odoo_uom=lambda: supplier_unit or unit)
        return NS(name='SYN', odoo_product_id=product, supplier_product_id=supplier,
                  _sab_expected_odoo_uom=lambda: unit)

    def supplier(self, unit, active=True):
        return NS(active=active, odoo_product_id=NS(id=3, product_tmpl_id=self.template),
                  _sab_odoo_uom=lambda: unit)

    def test_conflicting_units_same_product(self):
        with self.assertRaises(ValidationError):
            check([self.requirement(self.pcs), self.requirement(self.m)])

    def test_conflicting_units_same_template_different_variants(self):
        with self.assertRaises(ValidationError):
            check([self.requirement(self.pcs), self.requirement(self.m, variant=2)])

    def test_mismatch_supplier(self):
        with self.assertRaises(ValidationError):
            check([self.requirement(self.pcs, self.m)])

    def test_same_unit_and_separate_template_allowed(self):
        check([self.requirement(self.pcs), self.requirement(self.pcs, variant=2),
               self.requirement(self.m, template=Template(43, self.m))])

    def test_draft_purchase_prevents_change_even_without_stock_moves(self):
        stock, purchase = Model(0), Model(1)
        sync(SupplierRows([self.supplier(self.m)], stock, purchase))
        self.assertEqual(self.template.writes, [])
        self.assertEqual(purchase.domains, [[('product_id.product_tmpl_id', '=', 42)]])

    def test_stock_move_any_variant_prevents_change(self):
        stock, purchase = Model(1), Model(0)
        sync(SupplierRows([self.supplier(self.m)], stock, purchase))
        self.assertEqual(self.template.writes, [])
        self.assertEqual(stock.domains, [[('product_id.product_tmpl_id', '=', 42)]])

    def test_unused_template_still_synchronizes(self):
        sync(SupplierRows([self.supplier(self.m)], Model(0), Model(0)))
        self.assertEqual(self.template.writes, [{'uom_id': self.m.id}])

    def test_matching_unit_no_write(self):
        stock, purchase = Model(0), Model(0)
        sync(SupplierRows([self.supplier(self.pcs)], stock, purchase))
        self.assertEqual(self.template.writes, [])
        self.assertFalse(stock.domains or purchase.domains)

    def test_inactive_article_no_write(self):
        sync(SupplierRows([self.supplier(self.m, active=False)], Model(0), Model(0)))
        self.assertEqual(self.template.writes, [])


if __name__ == '__main__':
    unittest.main()
