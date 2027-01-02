"""Isolated execution of actual model methods; not an Odoo runtime test."""
import ast
import os
import sys
import unittest
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(os.environ.get('SAB_NTG_TEST_MODEL_DIR', Path(__file__).resolve().parents[1] / 'models'))
sys.path.insert(0, str(ROOT))
from ntg_price_policy import ntg_multiplier


class ValidationError(Exception):
    pass


def load_class(filename, classname, names, base=object, **globals_):
    source = ast.parse((ROOT / filename).read_text(encoding='utf-8'))
    node = next(n for n in source.body if isinstance(n, ast.ClassDef) and n.name == classname)
    methods = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name in names]
    for method in methods:
        method.decorator_list = []
    node = ast.ClassDef(name=classname, bases=[ast.Name(id='Base', ctx=ast.Load())],
                        keywords=[], body=methods, decorator_list=[])
    scope = {'Base': base, 'ValidationError': ValidationError, 'ntg_multiplier': ntg_multiplier, **globals_}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), filename, 'exec'), scope)
    return scope[classname]


class Project:
    id = 42
    def __init__(self, allowed=True):
        self.allowed = allowed
    def ensure_one(self):
        pass
    def check_access(self, mode):
        if not self.allowed:
            raise PermissionError(mode)


class FakeRegistry:
    def __init__(self, rows):
        self.rows = rows
        self.domain = None
    def sudo(self):
        return self
    def search(self, domain):
        self.domain = domain
        return [r for r in self.rows if r.project_id == 42 and r.is_ntg]


Mapping = load_class('sab_project_lv_mapping.py', 'SabProjectLvMapping', {'next_ntg_number'})
Line = load_class('sab_offer_calculation_line.py', 'SabOfferCalculationLine',
                  {'_sab_can_enable_pending_ntg_factor', '_sab_ntg_factor_enabled', '_sab_ntg_multiplier'})


class FakeLine(Line):
    def __init__(self, **overrides):
        self.id = 1
        self.order_id = NS(state='draft', sab_offer_release_state='draft', sab_project_id=Project(),
                           sab_additional_order_factor=1.2, id=1)
        self.line_type = 'item'
        self.parent_section_id = NS(id=False)
        self.calculation_item_id = NS(id=5)
        self.odoo_product_id = NS(id=False)
        self.sab_project_price_bound = False
        self.sab_ntg_factor_v1 = False
        self.lv_position = False
        self.is_ntg = False
        self.sab_position_choice = 'pending'
        self.parent_section_id = False
        self._origin = False
        self.__dict__.update(overrides)
    def ensure_one(self):
        pass


class DialogBase:
    def __len__(self):
        return 0
    def browse(self):
        return False
    def _sab_parent_section_from_values(self, vals):
        return False
    def _sab_has_prior_lv_offer(self, order):
        return True
    def _sab_apply_project_position(self, vals, order):
        return vals


Dialog = load_class('sab_offer_position_dialog.py', 'SabOfferPositionDialog',
                    {'_sab_apply_project_position'}, DialogBase)


class BindingBase(FakeLine):
    def __init__(self, **overrides):
        super().__init__(**overrides)
        self.env = NS(context={}, cr=NS(savepoint=self.savepoint))
        self.locked = False
        self.fail = False
    @contextmanager
    def savepoint(self):
        before = self.sab_ntg_factor_v1
        try:
            yield
        except Exception:
            self.sab_ntg_factor_v1 = before
            raise
    def __len__(self):
        return 1
    def __getitem__(self, name):
        value = getattr(self, name)
        return value if value else NS(id=False)
    def filtered(self, predicate):
        return self if (getattr(self, predicate) if isinstance(predicate, str) else predicate(self)) else []
    def __iter__(self):
        return iter([self])
    def _sab_bind_project_prices(self, **kwargs):
        return False
    def check_access(self, mode):
        if getattr(self, 'deny', False):
            raise PermissionError(mode)
    def _sab_lock_price_projects(self):
        self.locked = True
    def write(self, vals):
        if self.fail:
            raise ValidationError('downstream rejected')
        self.applied_version = self.sab_ntg_factor_v1
        return True


class RawModel:
    @staticmethod
    def write(record, vals):
        if not record.locked:
            raise AssertionError('missing project lock')
        record.__dict__.update(vals)


Binding = load_class('sab_offer_project_price_binding.py', 'SabOfferProjectPriceBinding', {'write'},
                     BindingBase, models=NS(Model=RawModel), _IN_PRICE_CREATE=ContextVar('create', default=False),
                     BINDING_FIELDS=frozenset({'sab_project_price_bound'}), IDENTITY_FIELDS=frozenset({'is_ntg'}))


class CreationBase:
    def __init__(self):
        self.env = {'sale.order': NS(browse=lambda id: NS(sab_project_id=bool(id == 1)))}

    def create(self, vals):
        return NS(values=vals, _sab_bind_project_prices=lambda **kw: False)


Creation = load_class('sab_offer_project_price_binding.py', 'SabOfferProjectPriceBinding', {'create'},
                      CreationBase, _IN_PRICE_CREATE=ContextVar('create_test', default=False),
                      BINDING_FIELDS=frozenset({'sab_project_price_bound'}))


class TestNtgPendingVersion(unittest.TestCase):
    def mapping(self, registry, current=(), released=0):
        obj = Mapping()
        obj.search = lambda *a, **k: NS(ntg_number=released)
        obj.env = {'sab.offer.calculation.line': NS(search=lambda d: [NS(lv_position=c) for c in current]),
                   'sab.project.position.price': registry}
        return obj

    def test_reserved_number_survives_deleted_or_cancelled_draft(self):
        reg = FakeRegistry([NS(position_code='NTG 7', project_id=42, is_ntg=True),
                            NS(position_code='NTG 100', project_id=99, is_ntg=True),
                            NS(position_code='not numeric', project_id=42, is_ntg=True)])
        self.assertEqual(self.mapping(reg, ['NTG 3'], 2).next_ntg_number(Project()), 8)
        self.assertEqual(reg.domain, [('project_id', '=', 42), ('is_ntg', '=', True)])

    def test_no_access_to_project(self):
        reg = FakeRegistry([])
        with self.assertRaises(PermissionError):
            self.mapping(reg).next_ntg_number(Project(False))
        self.assertIsNone(reg.domain)

    def test_released_and_active_numbers_remain_part_of_sequence(self):
        self.assertEqual(self.mapping(FakeRegistry([]), ['NTG 4'], 6).next_ntg_number(Project()), 7)

    def test_new_ntg_cannot_use_supplied_existing_code(self):
        dialog = Dialog()
        with self.assertRaises(ValidationError):
            dialog._sab_apply_project_position({'sab_position_choice':'new_ntg', 'calculation_item_id':5,
                                               'lv_position':'NTG 1', 'is_ntg':True}, NS(sab_project_id=Project()))

    def test_new_ntg_allocates_using_existing_pipeline(self):
        dialog = Dialog()
        dialog.env = {'sab.project.lv.mapping': NS(next_ntg_number=lambda p: 8)}
        vals = dialog._sab_apply_project_position({'sab_position_choice':'new_ntg', 'calculation_item_id':5,
                                                   'lv_position':False, 'is_ntg':False}, NS(sab_project_id=Project()))
        self.assertEqual((vals['lv_position'], vals['is_ntg'], vals['sab_position_choice']), ('NTG 8', True, 'existing'))

    def test_legacy_pending_preview_uses_factor_without_persisting(self):
        origin = FakeLine()
        preview = FakeLine(id=None, _origin=origin, sab_position_choice='new_ntg', is_ntg=True)
        self.assertEqual(preview._sab_ntg_multiplier(), 1.2)
        preview.is_ntg = False
        self.assertEqual(preview._sab_ntg_multiplier(), 1.0)
        preview.is_ntg = True
        self.assertEqual(preview._sab_ntg_multiplier(), 1.2)
        self.assertFalse(origin.sab_ntg_factor_v1)

    def test_existing_or_released_rows_not_preview_promoted(self):
        for orig in (FakeLine(lv_position='1.1'), FakeLine(sab_project_price_bound=True), FakeLine(is_ntg=True)):
            preview = FakeLine(id=None, _origin=orig, sab_position_choice='new_ntg', is_ntg=True)
            self.assertEqual(preview._sab_ntg_multiplier(), 1.0)
        origin = FakeLine(); origin.order_id.sab_offer_release_state = 'released'
        preview = FakeLine(id=None, _origin=origin, sab_position_choice='new_ntg', is_ntg=True)
        self.assertEqual(preview._sab_ntg_multiplier(), 1.0)

    def test_write_promotes_before_existing_pipeline(self):
        line = Binding()
        self.assertTrue(line.write({'sab_position_choice':'new_ntg', 'lv_position':False, 'is_ntg':False}))
        self.assertTrue(line.applied_version)
        self.assertTrue(line.locked)

    def test_manual_checkbox_promotes_before_existing_pipeline(self):
        line = Binding()
        self.assertTrue(line.write({'is_ntg':True}))
        self.assertTrue(line.applied_version)

    def test_failed_or_unauthorized_write_does_not_promote(self):
        line = Binding(); line.fail = True
        with self.assertRaises(ValidationError):
            line.write({'sab_position_choice':'new_ntg'})
        self.assertFalse(line.sab_ntg_factor_v1)
        line = Binding(); line.deny = True
        with self.assertRaises(PermissionError):
            line.write({'sab_position_choice':'new_ntg'})
        self.assertFalse(line.sab_ntg_factor_v1)

    def test_non_ntg_write_does_not_promote(self):
        line = Binding()
        line.write({'quantity':4})
        self.assertFalse(line.applied_version)
        self.assertFalse(line.locked)


    def test_manual_checkbox_with_stale_lv_matches_numbering(self):
        dialog = Dialog()
        dialog.env = {'sab.project.lv.mapping': NS(next_ntg_number=lambda p: 8)}
        for mode in ('auto', 'pending', 'existing'):
            with self.subTest(mode=mode):
                vals = {'is_ntg': True, 'lv_position': ' 1.1.1 ', 'sab_position_choice': mode}
                normalized = dialog._sab_apply_project_position(
                    dict(vals, calculation_item_id=5), NS(sab_project_id=Project()))
                self.assertEqual((normalized['lv_position'], normalized['is_ntg'],
                                  normalized['sab_position_choice']), ('NTG 8', True, 'existing'))
                line = Binding()
                self.assertTrue(line.write(vals))
                self.assertTrue(line.applied_version)
                self.assertTrue(line.locked)

    def test_existing_ntg_and_explicit_new_lv_not_promoted(self):
        for vals in ({'is_ntg': True, 'lv_position': ' ntg 7 ', 'sab_position_choice': 'existing'},
                     {'is_ntg': True, 'lv_position': '1.1.1', 'sab_position_choice': 'new_lv'}):
            with self.subTest(vals=vals):
                line = Binding()
                self.assertTrue(line.write(vals))
                self.assertFalse(line.applied_version)
                self.assertFalse(line.locked)

    def test_manual_checkbox_with_stale_code_checks_access(self):
        line = Binding()
        line.deny = True
        with self.assertRaises(PermissionError):
            line.write({'is_ntg': True, 'lv_position': '1.1.1', 'sab_position_choice': 'pending'})
        self.assertFalse(line.sab_ntg_factor_v1)

    def test_create_manual_ntg_with_copied_legacy_flag(self):
        for mode in ('auto', 'pending', 'existing', 'new_ntg'):
            with self.subTest(mode=mode):
                vals = dict(order_id=1, calculation_item_id=5, sab_ntg_factor_v1=False,
                            is_ntg=True, lv_position='1.1.1', sab_position_choice=mode)
                before = vals.copy()
                result = Creation().create([vals]).values[0]
                self.assertTrue(result['sab_ntg_factor_v1'])
                self.assertEqual(vals, before)

    def test_create_preserves_historical_and_unrelated_versions(self):
        for overrides in ({'lv_position': ' NTG 1 ', 'sab_position_choice': 'existing'},
                          {'is_ntg': False}, {'sab_position_choice': 'new_lv'},
                          {'parent_section_id': 7}, {'line_type': 'section'},
                          {'order_id': 2}, {'calculation_item_id': False}):
            with self.subTest(overrides=overrides):
                vals = dict(order_id=1, calculation_item_id=5, sab_ntg_factor_v1=False,
                            is_ntg=True, lv_position='1.1.1', sab_position_choice='pending')
                vals.update(overrides)
                self.assertFalse(Creation().create([vals]).values[0]['sab_ntg_factor_v1'])


if __name__ == '__main__':
    unittest.main()
