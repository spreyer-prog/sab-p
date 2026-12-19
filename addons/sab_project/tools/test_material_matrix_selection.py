"""Isolated selection/preview regressions using actual production method bodies."""
import ast
from contextlib import contextmanager
from decimal import Decimal
import math
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest


class ValidationError(Exception):
    pass


@contextmanager
def audit(env, boms, reason):
    env.audit.append(reason)
    yield


def load_methods():
    models = Path(__file__).resolve().parents[1] / 'models'
    source = models / 'sab_material_matrix_edit.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == 'MatrixTechnicalReplace')
    helpers = [node for node in tree.body if isinstance(node, ast.FunctionDef)
               and node.name in {'_matrix_selection_cost', '_matrix_selection_cabinet_preview'}]
    methods = [node for node in cls.body if isinstance(node, ast.FunctionDef)
               and node.name in {'action_apply', '_sab_apply_selected_removal', '_sab_apply_selected_quantity'}]
    namespace = {'_': lambda value: value, 'math': math, 'Decimal': Decimal,
                 'ValidationError': ValidationError, '_engineer': lambda env: env.engineer(),
                 '_technical_edit': audit,
                 'totals': runpy.run_path(str(models / 'sab_material_logic.py'))['totals']}
    exec(compile(ast.Module(body=[*helpers, *methods], type_ignores=[]), str(source), 'exec'), namespace)
    return namespace


class Lines:
    def __init__(self):
        self.rows = [dict(id=1, cabinet_id=1, cabinet='UV1', quantity=6, unit_purchase_price=10, odoo_product_id=10, optional=False),
                     dict(id=3, cabinet_id=3, cabinet='UV3', quantity=6, unit_purchase_price=10, odoo_product_id=10, optional=False)]
        self.writes = []
        self.bom_id = SimpleNamespace(order_id=SimpleNamespace(company_id=8))
        self.deleted = False
        self.access = []

    def _sab_matrix_replacement_snapshot(self):
        if self.deleted:
            raise ValidationError('missing')
        return self.rows

    def check_access(self, mode):
        self.access.append(mode)

    def unlink(self):
        self.deleted = True

    def write(self, vals):
        self.writes.append(vals)
        for row in self.rows:
            row.update(vals)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.methods = load_methods()
        self.action = self.methods['action_apply']
        self.preview = self.methods['_matrix_selection_cost']
        self.lines = Lines()
        self.env = SimpleNamespace(engineer=lambda: None, audit=[])
        self.w = SimpleNamespace(ensure_one=lambda: None, check_access=lambda mode: None,
            env=self.env, line_ids=self.lines,
            source_fingerprint=[dict(row) for row in self.lines.rows], matrix_scope=False, operation='remove',
            confirm_removal=True, reason=' Geprüft ')
        self.w._sab_apply_selected_removal = lambda lines: self.methods['_sab_apply_selected_removal'](self.w, lines)
        self.w._sab_apply_selected_quantity = lambda lines, snapshot: self.methods['_sab_apply_selected_quantity'](self.w, lines, snapshot)
        self.w.new_quantity = 8
        self.w.confirm_quantity = True

    def test_explicit_delete_only_once(self):
        self.assertEqual(self.action(self.w), {'type': 'ir.actions.act_window_close'})
        self.assertTrue(self.lines.deleted)
        self.assertEqual(self.lines.access, ['unlink'])
        self.assertEqual(self.env.audit, ['Technik: Sammelentfernung: Geprüft'])
        with self.assertRaises(ValidationError):
            self.action(self.w)

    def test_missing_confirmation(self):
        self.w.confirm_removal = False
        with self.assertRaises(ValidationError):
            self.action(self.w)
        self.assertFalse(self.lines.deleted)

    def test_blank_reason(self):
        self.w.reason = ' '
        with self.assertRaises(ValidationError):
            self.action(self.w)
        self.assertFalse(self.lines.deleted)

    def test_stale(self):
        self.lines.rows[0]['quantity'] = 7
        with self.assertRaises(ValidationError):
            self.action(self.w)
        self.assertFalse(self.lines.deleted)

    def test_role(self):
        def deny():
            raise PermissionError('role')
        self.env.engineer = deny
        with self.assertRaises(PermissionError):
            self.action(self.w)
        self.assertFalse(self.lines.deleted)

    def test_unlink_acl(self):
        def deny(mode):
            raise PermissionError('unlink')
        self.lines.check_access = deny
        with self.assertRaises(PermissionError):
            self.action(self.w)
        self.assertFalse(self.lines.deleted)
        self.assertFalse(self.env.audit)

    def test_unknown_operation(self):
        self.w.operation = 'bad'
        with self.assertRaises(ValidationError):
            self.action(self.w)
        self.assertFalse(self.lines.deleted)

    def test_replace_preview(self):
        value = self.preview(self.lines.rows, 'replace', 17)
        self.assertEqual((value['quantity'], value['before'], value['after'], value['delta']),
                         (12, 120, 204, 84))
        self.assertTrue(value['delta_known'])

    def test_remove_preview(self):
        value = self.preview(self.lines.rows, 'remove', 0)
        self.assertEqual((value['before'], value['after'], value['delta']), (120, 0, -120))
        self.assertTrue(value['delta_known'])

    def test_optional_preview(self):
        for row in self.lines.rows:
            row['optional'] = True
        value = self.preview(self.lines.rows, 'remove', 0)
        self.assertTrue(value['optional'])
        self.assertEqual(value['delta'], -120)

    def test_unknown_old_price(self):
        self.lines.rows[0]['unit_purchase_price'] = 0
        value = self.preview(self.lines.rows, 'remove', 0)
        self.assertFalse(value['before_known'])
        self.assertTrue(value['after_known'])
        self.assertFalse(value['delta_known'])

    def test_unknown_new_price(self):
        for price in (0, -1, float('nan'), float('inf')):
            with self.subTest(price=price):
                value = self.preview(self.lines.rows, 'replace', price)
                self.assertTrue(value['before_known'])
                self.assertFalse(value['after_known'])
                self.assertFalse(value['delta_known'])


    def test_quantity_preview_and_apply(self):
        self.w.operation = 'quantity'
        self.lines.rows[1].update(quantity=2, unit_purchase_price=15)
        self.w.source_fingerprint = [dict(row) for row in self.lines.rows]
        value = self.preview(self.lines.rows, 'quantity', 0, 8)
        self.assertEqual((value['quantity'], value['before'], value['after'], value['delta']),
                         (8, 90, 200, 110))
        self.assertTrue(value['delta_known'])
        self.assertEqual(self.action(self.w), {'type': 'ir.actions.act_window_close'})
        self.assertEqual(self.lines.writes, [{'quantity': 8}])
        self.assertEqual(self.env.audit, ['Technik: Mengenänderung: Geprüft'])
        self.assertEqual([row['unit_purchase_price'] for row in self.lines.rows], [10, 15])
        with self.assertRaises(ValidationError):
            self.action(self.w)

    def test_quantity_preview_per_cabinet_unknown_and_duplicate_labels(self):
        self.lines.rows[1].update(cabinet='UV1', quantity=2, unit_purchase_price=15)
        helper = self.methods['_matrix_selection_cabinet_preview']
        data = helper(self.lines.rows, 'quantity', 0, 8)
        self.assertEqual([(i, n, v['before'], v['after'], v['delta']) for i, n, v in data],
                         [(1, 'UV1', 60, 80, 20), (3, 'UV1', 30, 120, 90)])
        self.lines.rows[1]['unit_purchase_price'] = 0
        self.assertFalse(self.preview(self.lines.rows, 'quantity', 0, 8)['delta_known'])
        self.assertTrue(helper(self.lines.rows, 'quantity', 0, 8)[0][2]['delta_known'])
        self.assertFalse(helper(self.lines.rows, 'quantity', 0, 8)[1][2]['delta_known'])

    def test_quantity_invalid_confirmation_reason_and_noop(self):
        self.w.operation = 'quantity'
        for quantity in (0, -1, float('nan'), float('inf')):
            with self.subTest(quantity=quantity):
                self.w.new_quantity = quantity
                with self.assertRaises(ValidationError):
                    self.action(self.w)
                self.assertFalse(self.preview(self.lines.rows, 'quantity', 0, quantity)['after_known'])
        self.w.new_quantity = 8
        self.w.confirm_quantity = False
        with self.assertRaises(ValidationError):
            self.action(self.w)
        self.w.confirm_quantity = True
        self.w.reason = ' '
        with self.assertRaises(ValidationError):
            self.action(self.w)
        self.w.reason = 'Geprüft'
        self.w.new_quantity = 6
        with self.assertRaises(ValidationError):
            self.action(self.w)
        self.assertFalse(self.lines.writes)
        self.assertFalse(self.env.audit)


if __name__ == '__main__':
    unittest.main()
