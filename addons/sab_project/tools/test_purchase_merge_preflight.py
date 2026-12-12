"""Run actual merge preflight helpers without Odoo; not an ORM test."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


class ValidationError(Exception):
    pass


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_bulk_and_merge.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
helpers = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
ns = {'ValidationError': ValidationError, '_': lambda value: value}
exec(compile(ast.Module(body=helpers, type_ignores=[]), str(path), 'exec'), ns)
key = ns['_sab_merge_group_key']
check = ns['_sab_assert_merge_group']


def order(state='draft', **overrides):
    ids = dict(partner_id=1, company_id=2, currency_id=3, picking_type_id=4,
               dest_address_id=False, sab_supplier_id=5, payment_term_id=6,
               fiscal_position_id=False, incoterm_id=False)
    values = dict(partner_ref=False, note=False, incoterm_location=False)
    for name in ids:
        if name in overrides:
            ids[name] = overrides.pop(name)
    values.update(overrides)
    attrs = {name: NS(id=value) for name, value in ids.items()}
    attrs.update(values)
    return NS(state=state, _fields=dict.fromkeys(attrs), **attrs)


class MergePreflight(unittest.TestCase):
    def test_drafts_can_merge(self):
        check([order(), order()])
        self.assertEqual(key(order()), key(order()))

    def test_single_sent_can_continue(self):
        check([order('sent')])

    def test_sent_target_or_source_rejected(self):
        for rows in ([order('sent'), order()], [order(), order('sent')],
                     [order('sent'), order('sent')]):
            with self.subTest(rows=rows), self.assertRaises(ValidationError):
                check(rows)

    def test_scope_separation(self):
        for field in ('partner_id', 'company_id', 'currency_id', 'picking_type_id', 'dest_address_id'):
            with self.subTest(field=field):
                self.assertNotEqual(key(order()), key(order(**{field: 99})))

    def test_commercial_terms_separation(self):
        for field in ('sab_supplier_id', 'payment_term_id', 'fiscal_position_id',
                      'incoterm_id', 'partner_ref', 'note', 'incoterm_location'):
            with self.subTest(field=field):
                self.assertNotEqual(key(order()), key(order(**{field: 99})))

    def test_equal_commercial_terms_and_empty_values(self):
        self.assertEqual(key(order(note='', partner_ref='')), key(order()))
        self.assertEqual(key(order(payment_term_id=8, note='<p>ABC</p>')),
                         key(order(payment_term_id=8, note='<p>ABC</p>')))
        self.assertNotEqual(key(order(note='<p>ABC</p>')),
                            key(order(note='<p>DEF</p>')))

    def test_optional_extension_field(self):
        left, right = order(), order()
        for row in (left, right):
            del row._fields['incoterm_location']
            del row.incoterm_location
        self.assertEqual(key(left), key(right))

    def test_actual_method_preflights_before_mutations(self):
        method = next(node for cls in tree.body if isinstance(cls, ast.ClassDef)
                      for node in cls.body if isinstance(node, ast.FunctionDef)
                      and node.name == '_sab_merge_by_supplier')
        calls = [(node.lineno, node.func.id if isinstance(node.func, ast.Name) else node.func.attr)
                 for node in ast.walk(method) if isinstance(node, ast.Call)
                 and isinstance(node.func, (ast.Name, ast.Attribute))]
        at = lambda name: min(line for line, called in calls if called == name)
        for name in ('write', 'button_cancel'):
            self.assertLess(at('_sab_assert_merge_group'), at(name))
        self.assertLess(at('_sab_check_purchase_action_user'), at('_sab_assert_merge_group'))
        self.assertLess(at('_sab_lock_membership_heads'), at('_sab_assert_merge_group'))
        self.assertNotIn('button_draft', [name for _, name in calls])


if __name__ == '__main__':
    unittest.main(verbosity=2)
