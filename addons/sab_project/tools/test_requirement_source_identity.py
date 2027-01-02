"""Isolated execution of the actual requirement origin create/write methods."""
import ast
from pathlib import Path
from types import SimpleNamespace as N
import unittest
from unittest.mock import Mock


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


class Record(N):
    def __getitem__(self, field):
        return getattr(self, field)


class Base:
    def __init__(self, rows=()):
        self.rows = rows
        self.calls = []
        self.bom = N(id=10, name='UV1', state='released')
        self.line = N(id=20, bom_id=self.bom, sequence=1, quantity=2,
                      supplier_product_id=N(id=30), unit_purchase_price=12,
                      note='', check_access=Mock())
        self.line.exists = lambda: self.line
        self.env = {'sab.project.bom.line': N(browse=Mock(return_value=self.line))}
        self.check_access = Mock()

    def __bool__(self):
        return bool(self.rows)

    def __iter__(self):
        return iter(self.rows)

    def create(self, vals):
        self.calls.append(('create', vals))
        return vals

    def write(self, vals):
        self.calls.append(('write', vals))
        return True


source = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_requirement.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
cls, = [node for node in tree.body if isinstance(node, ast.ClassDef)
        and node.name == 'SabPurchaseRequirement']
cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef)
            and node.name in ('create', 'write', '_sab_check_bom_source')]
ns = {'api': N(model_create_multi=lambda f: f), 'models': N(Model=Base),
      'ValidationError': ValidationError, '_': lambda message: message}
exec(compile(ast.Module(body=[cls], type_ignores=[]), str(source), 'exec'), ns)
Requirement = ns[cls.name]


class RequirementSourceIdentityTests(unittest.TestCase):
    def test_create_derives_owner(self):
        model = Requirement()
        original = {'bom_line_id': 20}
        self.assertEqual(model.create([original])[0]['bom_id'], 10)
        self.assertNotIn('bom_id', original)
        model.line.check_access.assert_called_once_with('read')

    def test_create_explicit_correct_owner(self):
        model = Requirement()
        self.assertEqual(model.create([{'bom_line_id': 20, 'bom_id': 10}])[0]['bom_id'], 10)

    def test_create_rejects_wrong_owner_in_whole_batch(self):
        model = Requirement()
        for invalid in (False, 11):
            with self.assertRaises(ValidationError):
                model.create([{'bom_line_id': 20}, {'bom_line_id': 20, 'bom_id': invalid}])
            self.assertFalse(model.calls)

    def test_create_refuses_hidden_line(self):
        model = Requirement()
        model.line.check_access.side_effect = AccessError('hidden')
        with self.assertRaises(AccessError):
            model.create([{'bom_line_id': 20}])
        self.assertFalse(model.calls)

    def test_write_refuses_moving_either_or_both_links(self):
        model = Requirement([Record(bom_id=N(id=10), bom_line_id=N(id=20))])
        for values in ({'bom_id': 11}, {'bom_line_id': 21},
                       {'bom_id': 11, 'bom_line_id': 21}, {'bom_line_id': False}):
            with self.assertRaises(ValidationError):
                model.write(values)
        self.assertFalse(model.calls)

    def test_write_noop_and_ordinary_edits_allowed(self):
        model = Requirement([Record(bom_id=N(id=10), bom_line_id=N(id=20))])
        self.assertTrue(model.write({'bom_id': 10, 'bom_line_id': 20}))
        self.assertTrue(model.write({'quantity_to_order': 7}))

    def test_mixed_write_cannot_move_second_requirement(self):
        model = Requirement([Record(bom_id=N(id=10), bom_line_id=N(id=20)),
                             Record(bom_id=N(id=11), bom_line_id=N(id=21))])
        with self.assertRaises(ValidationError):
            model.write({'bom_id': 10})
        self.assertFalse(model.calls)

    def test_operational_source_check(self):
        bom = N(id=10)
        row = Record(bom_id=bom, bom_line_id=N(id=20, bom_id=bom))
        model = Requirement([row])
        self.assertTrue(model._sab_check_bom_source())
        row.bom_id = N(id=11)
        with self.assertRaises(ValidationError):
            model._sab_check_bom_source()


if __name__ == '__main__':
    unittest.main()
