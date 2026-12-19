"""Exercise the actual native order description block without an Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


MODULE = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_bridge_runtime.py'
BRIDGE = MODULE.with_name('sab_odoo_purchase_bridge.py')


class ValidationError(Exception):
    pass


def description_code():
    tree = ast.parse(MODULE.read_text(encoding='utf-8'))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                  and n.name == 'action_create_standard_purchase_orders')
    loop = next(n for n in ast.walk(method) if isinstance(n, ast.For)
                and isinstance(n.iter, ast.Call) and isinstance(n.iter.func, ast.Attribute)
                and n.iter.func.attr == 'sorted' and isinstance(n.target, ast.Name)
                and n.target.id == 'requirement')
    start = next(i for i, n in enumerate(loop.body) if isinstance(n, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == 'description' for t in n.targets))
    end = next(i for i, n in enumerate(loop.body) if isinstance(n, ast.If)
               and ast.unparse(n.test).startswith('requirement.bom_id.sab_cabinet_first'))
    return compile(ast.Module(body=loop.body[start:end], type_ignores=[]), str(MODULE), 'exec')


def description_method():
    tree = ast.parse(BRIDGE.read_text(encoding='utf-8'))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                  and n.name == '_sab_native_supplier_line_description')
    validator = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                     and n.name == '_validated_supplier_article_number')
    scope = {'ValidationError': ValidationError, '_': lambda value: value}
    exec(compile(ast.Module(body=[validator, method], type_ignores=[]), str(BRIDGE), 'exec'), scope)
    return scope[method.name]


class TestSupplierOrderLineDescription(unittest.TestCase):
    def description(self, supplier_code, display_name='[ART-100] Montageplatte'):
        languages = []
        product = SimpleNamespace(with_context=lambda **ctx: (
            languages.append(ctx['lang']) or SimpleNamespace(display_name=display_name)))
        env = SimpleNamespace(user=SimpleNamespace(lang='en_US'))
        supplier_product = SimpleNamespace(supplier_article_number=supplier_code)
        requirement = SimpleNamespace(odoo_product_id=product, env=env,
                                      supplier_product_id=supplier_product, name='SYN Bedarf',
                                      ensure_one=lambda: None,
                                      project_id=SimpleNamespace(sab_project_reference='INTERN-P123'),
                                      source_cabinet_bom_id=SimpleNamespace(name='INTERN-UV3'))
        helper = description_method()
        requirement._sab_native_supplier_line_description = lambda partner: helper(requirement, partner)
        context = dict(product=product, partner=SimpleNamespace(lang='de_DE'),
                       self=SimpleNamespace(env=env), supplier_product=supplier_product,
                       requirement=requirement)
        exec(description_code(), context)
        self.assertEqual(languages, ['de_DE'])
        return context['description']

    def test_selected_vendor_number_without_internal_assignment(self):
        self.assertEqual(self.description('VENDOR-100'),
                         '[ART-100] Montageplatte\nLieferanten-Art.-Nr.: VENDOR-100')

    def test_missing_vendor_number_blocks_order_description(self):
        for number in (False, '', '  '):
            with self.subTest(number=number), self.assertRaisesRegex(ValidationError, 'Lieferantenartikelnummer'):
                self.description(number)

    def test_multiline_vendor_number_blocks_order_description(self):
        for number in ('A\n1', 'A\r1', 'A\u20281', 'A\v1'):
            with self.subTest(number=number), self.assertRaisesRegex(ValidationError, 'nicht einzeilig'):
                self.description(number)

    def test_existing_supplier_reference_blocks_duplicate(self):
        with self.assertRaisesRegex(ValidationError, 'bereits eine Lieferantenartikelnummer'):
            self.description('0001', 'Artikel\nLieferanten-Art.-Nr.: 2')

    def test_vendor_number_padding_is_normalized(self):
        self.assertEqual(self.description(' 0001 '),
                         '[ART-100] Montageplatte\nLieferanten-Art.-Nr.: 0001')

    def test_number_with_leading_zeros_stays_unchanged(self):
        self.assertEqual(self.description('0001'),
                         '[ART-100] Montageplatte\nLieferanten-Art.-Nr.: 0001')


if __name__ == '__main__':
    unittest.main()
