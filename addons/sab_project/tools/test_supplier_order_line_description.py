"""Exercise the actual native order description block without an Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


MODULE = Path(__file__).resolve().parents[1] / 'models' / 'sab_odoo_purchase_bridge_runtime.py'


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


class TestSupplierOrderLineDescription(unittest.TestCase):
    def description(self, supplier_code):
        languages = []
        product = SimpleNamespace(with_context=lambda **ctx: (
            languages.append(ctx['lang']) or SimpleNamespace(display_name='[ART-100] Montageplatte')))
        context = dict(product=product, partner=SimpleNamespace(lang='de_DE'),
                       self=SimpleNamespace(env=SimpleNamespace(user=SimpleNamespace(lang='en_US'))),
                       supplier_product=SimpleNamespace(supplier_article_number=supplier_code),
                       requirement=SimpleNamespace(project_id=SimpleNamespace(sab_project_reference='INTERN-P123'),
                                                   source_cabinet_bom_id=SimpleNamespace(name='INTERN-UV3')))
        exec(description_code(), context)
        self.assertEqual(languages, ['de_DE'])
        return context['description']

    def test_selected_vendor_number_without_internal_assignment(self):
        self.assertEqual(self.description('VENDOR-100'),
                         '[ART-100] Montageplatte\nLieferanten-Art.-Nr.: VENDOR-100')

    def test_missing_vendor_number_is_not_invented(self):
        self.assertEqual(self.description(False), '[ART-100] Montageplatte')

    def test_number_with_leading_zeros_stays_unchanged(self):
        self.assertEqual(self.description('0001'),
                         '[ART-100] Montageplatte\nLieferanten-Art.-Nr.: 0001')


if __name__ == '__main__':
    unittest.main()
