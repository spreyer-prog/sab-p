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
check_material = ns['_sab_assert_merge_group_material']
identity_path = path.with_name('sab_native_purchase_material_validation.py')
identity = next(node for node in ast.parse(identity_path.read_text(encoding='utf-8')).body
                if isinstance(node, ast.FunctionDef) and node.name == '_assert_reciprocal_purchase_links')
exec(compile(ast.Module(body=[identity], type_ignores=[]), str(identity_path), 'exec'), ns)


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
    return NS(state=state, id=1, order_line=[], _fields=dict.fromkeys(attrs), **attrs)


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
        for name in ('write', 'button_cancel', 'relocate_nonstock_draft_lines', 'relocate_free_stock_draft_line'):
            self.assertLess(at('_sab_assert_merge_group'), at(name))
            self.assertLess(at('_sab_assert_merge_group_material'), at(name))
        material_checks = sorted(line for line, called in calls if called == '_sab_assert_merge_group_material')
        self.assertEqual(len(material_checks), 2)
        self.assertLess(at('relocate_nonstock_draft_lines'), material_checks[1])
        self.assertLess(material_checks[1], at('button_cancel'))
        self.assertLess(at('_sab_check_purchase_action_user'), at('_sab_assert_merge_group'))
        self.assertLess(at('_sab_lock_membership_heads'), at('_sab_assert_merge_group'))
        self.assertNotIn('button_draft', [name for _, name in calls])


class MaterialLines(list):
    def _sab_check_current_material_identity(self):
        ns['_assert_reciprocal_purchase_links'](self, self.reverse, self.forward)

    def _sab_check_bound_material_line(self):
        if any(not row.bound_ok for row in self):
            raise ValidationError('Materialbedarfs')


class TestWholeMergeMaterialScope(unittest.TestCase):
    def setUp(self):
        self.target, self.source = order(), order()
        self.req1, self.req2 = NS(id=11), NS(id=12)
        common = dict(move_ids=[], invoice_lines=[], qty_received=0, qty_invoiced=0, bound_ok=True)
        self.line1 = NS(id=21, sab_purchase_requirement_id=self.req1, **common)
        self.line2 = NS(id=22, sab_purchase_requirement_id=self.req2, **common)
        self.req1.odoo_purchase_line_id = self.line1
        self.req2.odoo_purchase_line_id = self.line2
        self.lines = MaterialLines([self.line1, self.line2])
        self.lines.reverse = [self.req1, self.req2]
        self.lines.forward = [self.line1, self.line2]
        self.group = NS(order_line=self.lines)

    def test_valid_material_group(self):
        check_material(self.group)

    def test_old_preflight_misses_invalid_target(self):
        self.lines.reverse = [self.req2]
        check([self.target, self.source])
        with self.assertRaisesRegex(ValidationError, 'eindeutige Materialzuordnung'):
            check_material(self.group)

    def test_extra_reverse_or_external_active_forward(self):
        self.lines.reverse.append(NS(id=13, odoo_purchase_line_id=self.line1))
        with self.assertRaises(ValidationError):
            check_material(self.group)
        self.lines.reverse.pop()
        self.lines.forward.append(NS(id=23, sab_purchase_requirement_id=self.req1))
        with self.assertRaises(ValidationError):
            check_material(self.group)

    def test_wrong_material_source_or_target(self):
        for line in self.lines:
            line.bound_ok = False
            with self.assertRaisesRegex(ValidationError, 'Materialbedarfs'):
                check_material(self.group)
            line.bound_ok = True

    def test_history_on_either_order(self):
        for line in self.lines:
            for field in ('move_ids', 'invoice_lines', 'qty_received', 'qty_invoiced'):
                with self.subTest(line=line.id, field=field):
                    previous = getattr(line, field)
                    setattr(line, field, 1)
                    with self.assertRaisesRegex(ValidationError, 'historie'):
                        check_material(self.group)
                    setattr(line, field, previous)


if __name__ == '__main__':
    unittest.main(verbosity=2)
