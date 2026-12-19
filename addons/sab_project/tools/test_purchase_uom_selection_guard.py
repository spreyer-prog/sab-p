"""Run actual selection/synchronization methods with synthetic records, without Odoo."""
import ast
import sqlite3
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

    def with_context(self, **context):
        return self

    def search_count(self, domain, limit=None):
        self.domains.append(domain)
        return self.count


class SupplierRows(list):
    def __init__(self, rows, stock, purchase, **usage):
        super().__init__(rows)
        self.env = {'stock.move': stock, 'purchase.order.line': purchase,
                    'stock.quant': usage.get('quant', Model(0)),
                    'sale.order.line': usage.get('sale', Model(0)),
                    'account.move.line': usage.get('invoice', Model(0))}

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

    def test_quant_sale_and_invoice_usage_prevent_base_unit_change(self):
        for usage, model in (('quant', 'stock.quant'), ('sale', 'sale.order.line'),
                             ('invoice', 'account.move.line')):
            with self.subTest(usage=usage):
                self.template.writes.clear()
                bound = Model(1)
                rows = SupplierRows([self.supplier(self.m)], Model(0), Model(0), **{usage: bound})
                sync(rows)
                self.assertEqual(self.template.writes, [])
                self.assertEqual(rows.env[model].domains, [[('product_id.product_tmpl_id', '=', 42)]])

    def test_init_sql_does_not_change_units_with_existing_usage(self):
        # Execute the existing CTE in a synthetic SQLite database. This is a
        # SQL behaviour check, not a PostgreSQL/Odoo upgrade test. AS is also
        # valid PostgreSQL syntax; the substitution supports the old query.
        path = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_uom_bridge.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        sql = next(n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
                   and isinstance(n.value, str) and 'WITH source_units AS' in n.value)
        sql = sql.replace('UPDATE product_template template', 'UPDATE product_template AS template')
        sql = sql.replace('%s', '?')
        tables = ('stock_move', 'purchase_order_line', 'stock_quant',
                  'sale_order_line', 'account_move_line')
        with sqlite3.connect(':memory:') as db:
            db.executescript("""
                CREATE TABLE product_template(id INTEGER PRIMARY KEY, uom_id INTEGER);
                CREATE TABLE product_product(id INTEGER PRIMARY KEY, product_tmpl_id INTEGER);
                CREATE TABLE sab_supplier_product(odoo_product_id INTEGER, unit TEXT, active INTEGER);
            """)
            for table in tables:
                db.execute(f'CREATE TABLE {table}(product_id INTEGER)')
            # Template 1 is unused, 2..6 are used by one of the five tables,
            # 7 has conflicting active sources, 8 is used through a sibling variant.
            for template in range(1, 9):
                db.execute('INSERT INTO product_template VALUES (?, 1)', (template,))
                db.execute('INSERT INTO product_product VALUES (?, ?)', (100 + template, template))
                db.execute('INSERT INTO sab_supplier_product VALUES (?, \'m\', 1)', (100 + template,))
            for template, table in enumerate(tables, start=2):
                db.execute(f'INSERT INTO {table} VALUES (?)', (100 + template,))
            db.execute("INSERT INTO sab_supplier_product VALUES (107, 'kg', 1)")
            db.execute('INSERT INTO product_product VALUES (208, 8)')
            db.execute('INSERT INTO stock_quant VALUES (208)')
            db.execute(sql, (2, 3, 1))
            observed = dict(db.execute('SELECT id, uom_id FROM product_template'))
        for template in range(1, 9):
            with self.subTest(template=template):
                self.assertEqual(observed[template], 2 if template == 1 else 1)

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
