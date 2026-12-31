"""Exercise the actual draft-addition entry point without an Odoo runtime."""
import ast
from contextlib import contextmanager
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS
import os
import unittest


class ValidationError(Exception):
    pass


ROOT = Path(os.environ.get('SAB_TEST_MODEL_DIR', Path(__file__).resolve().parents[1] / 'models'))


def load_methods():
    tree = ast.parse((ROOT / 'sab_native_stock_extra.py').read_text(encoding='utf-8'))
    methods = [node for node in tree.body if isinstance(node, ast.FunctionDef)
               and node.name in ('_check_extra_order_material_identity', '_check_extra_usage',
                                 '_check_project_extra_target', '_extra_delivery_at',
                                 '_consolidate_added_free_stock_line', '_check_extra_unit_price')]
    methods += [node for cls in tree.body if isinstance(cls, ast.ClassDef)
                and cls.name == 'SabNativeStockExtra' for node in cls.body
                if isinstance(node, ast.FunctionDef) and node.name in (
                    'action_add', '_sab_attach_project_package', '_add_draft_material',
                    '_sab_add_project_purchase_extra')]
    namespace = dict(ValidationError=ValidationError, _=lambda s: s,
        isfinite=isfinite, timedelta=timedelta,
        fields=NS(Datetime=NS(now=lambda: datetime(2026, 12, 21, 8))),
        Command=NS(link=lambda record_id: (4, record_id, 0)),
        _check_stock_source=lambda *a: 'SYN-1', _exact_quantity=lambda q: q,
        acquire_company_product_gates=lambda *a: None,
        _stock_supplier_line_description=lambda *a: 'SYN article',
        consolidate_new_free_stock_line=lambda line, **kwargs: line.order_id.consolidate(line, **kwargs))
    exec(compile(ast.Module(body=methods, type_ignores=[]), '<draft addition>', 'exec'), namespace)
    namespace['SabNativeStockExtra'] = Wizard
    return (namespace['action_add'], namespace['_sab_attach_project_package'],
            namespace['_add_draft_material'], namespace['_sab_add_project_purchase_extra'])


class Lines(list):
    def _sab_check_current_material_identity(self):
        if any(not row.valid for row in self):
            raise ValidationError('persistierte Materialzuordnung')

    def _sab_check_bound_material_line(self):
        if any(not row.bound for row in self):
            raise ValidationError('Artikel des Materialbedarfs')


class AllocationRows(list):
    @property
    def stock_article_id(self):
        return self[0].stock_article_id if len(self) == 1 else False


class Order:
    def __init__(self):
        self.id = 1
        self.company_id = NS(id=2)
        self.state = 'draft'
        self.partner_id = NS(id=3)
        self.sab_supplier_id = NS(id=9)
        self.order_line = Lines()
        self.sab_project_ids = []
        self.sab_procurement_bom_ids = []
        self.creations = 0
        self.new_tracked = True
        self.corrupt_after_add = False
        self.absorb_invalid = False
        self.locked = False
        self.native_group_attempts = []

    def check_access(self, mode):
        pass

    def _sab_check_purchase_action_user(self):
        pass

    def _sab_lock_membership_heads(self):
        self.locked = True

    def invalidate_recordset(self, fields=None):
        pass

    def write(self, vals):
        assert self.locked
        assert vals == {
            'sab_project_ids': [(4, self.package.project_id.id, 0)],
            'sab_procurement_bom_ids': [(4, self.package.id, 0)],
        }
        self.sab_project_ids.append(self.package.project_id)
        self.sab_procurement_bom_ids.append(self.package)
        return True

    def create_line(self, vals):
        assert self.locked
        self.creations += 1
        line = NS(id=10 + self.creations, order_id=self,
                  valid=True, bound=True, sab_material_allocation_tracked=self.new_tracked,
                  date_planned=vals['date_planned'], env=NS())
        rows = AllocationRows([NS(stock_article_id=vals['sab_free_stock_article_id'])]
                              if self.new_tracked and vals.get('sab_free_stock_article_id') else [])
        line._sab_allocation_rows = lambda: rows
        self.order_line.append(line)
        if self.corrupt_after_add:
            self.order_line[0].valid = False
        return line

    def _sab_consolidate_material_lines(self, *, only_line_id):
        # The real wizard must try mixed grouping only for an explicit timestamp.
        # This isolated provenance fixture has no compatible native group.
        assert self.locked
        self.native_group_attempts.append(only_line_id)
        return False

    def consolidate(self, line, *, same_timestamp=False):
        self.consolidate_exact_time = same_timestamp
        if self.absorb_invalid:
            self.order_line[:] = [row for row in self.order_line if row.valid]
        return line


class Parent:
    def write(self, vals):
        self.__dict__.update(vals)
        return True


class Wizard(Parent):
    def __init__(self, usage):
        self.id = 1
        self.order_id = Order()
        self.supplier_id = self.order_id.sab_supplier_id
        self.catalog_product_id = False
        self.usage = usage
        self.source_package_id = False
        self.package_usage = False
        self.package_id = self.cabinet_id = False
        self.access_checks = []
        if usage in ('project_internal', 'project_ntg'):
            def record_access(record):
                return lambda mode: self.access_checks.append((record, mode, self.order_id.locked))

            project = NS(id=19, check_access=record_access('project'))
            source = NS(company_id=self.order_id.company_id, state='sale', sab_project_id=project)
            self.cabinet_id = NS(id=4, state='released', check_access=record_access('cabinet'))
            self.order_id.package = self.package_id = NS(
                id=12, project_id=project, sab_cabinet_first=True, bom_scope='procurement',
                state='released', purchase_release_state='released', source_cabinet_bom_ids=[self.cabinet_id],
                check_access=record_access('package'),
                _sab_purchase_workflow_order=lambda: source, _sab_lock_material_edit=lambda: None)
            self.cabinet_id.sab_handover_package_id = self.package_id
        self.article_id = NS(id=5, delivery_time_days=0)
        self.product_id = NS(id=6, uom_id=NS(id=7))
        self.price_unit = 25.0
        self.zero_price_confirmed = False
        self.quantity = 3.0
        self.requested_delivery_at = False
        self.completed = False
        self.result_line_id = False
        self.env = NS(company=self.order_id.company_id, user=NS(lang='de_DE'),
                      cr=NS(execute=lambda *args: None, savepoint=self.savepoint))
        class Env(NS):
            def __getitem__(self, key):
                assert key == 'purchase.order.line'
                return NS(create=self.order.create_line)
        self.env = Env(**vars(self.env), order=self.order_id)

    def ensure_one(self):
        pass

    def check_access(self, mode):
        pass

    def invalidate_recordset(self):
        pass

    def _sab_add_project_material_requirement(self, *args, **kwargs):
        return NS(id=99, _sab_native_supplier_line_description=lambda partner: 'SYN project article')

    @contextmanager
    def savepoint(self):
        old_rows = list(self.order_id.order_line)
        projects = list(self.order_id.sab_project_ids)
        packages = list(self.order_id.sab_procurement_bom_ids)
        old_values = [dict(vars(row)) for row in old_rows]
        old_result, old_completed = self.result_line_id, self.completed
        try:
            yield
        except Exception:
            self.order_id.order_line[:] = old_rows
            self.order_id.sab_project_ids[:] = projects
            self.order_id.sab_procurement_bom_ids[:] = packages
            for row, vals in zip(old_rows, old_values):
                vars(row).clear()
                vars(row).update(vals)
            self.result_line_id, self.completed = old_result, old_completed
            raise


(Wizard.action_add, Wizard._sab_attach_project_package, Wizard._add_draft_material,
 Wizard._sab_add_project_purchase_extra) = load_methods()


class DraftAdditionProvenanceTests(unittest.TestCase):
    def setup_wizard(self, usage, *, valid=True, bound=True):
        wizard = Wizard(usage)
        wizard.order_id.order_line.append(NS(id=8, order_id=wizard.order_id,
            valid=valid, bound=bound, sab_material_allocation_tracked=True))
        return wizard

    def test_explicit_and_default_delivery_dates_reach_native_line_creation(self):
        for usage in ('stock', 'project_internal', 'project_ntg'):
            for explicit in (False, datetime(2026, 12, 31, 14, 30)):
                with self.subTest(usage=usage, explicit=explicit):
                    wizard = self.setup_wizard(usage)
                    wizard.requested_delivery_at = explicit
                    wizard.article_id.delivery_time_days = 4
                    wizard.action_add()
                    self.assertEqual(wizard.order_id.order_line[-1].date_planned,
                                     explicit or datetime(2026, 12, 25, 8))
                    if usage == 'stock':
                        self.assertEqual(wizard.order_id.consolidate_exact_time, bool(explicit))
                    self.assertEqual(wizard.order_id.native_group_attempts,
                                     [wizard.result_line_id] if usage == 'stock' and explicit else [])

    def test_invalid_absorbed_stock_row_rejected_before_creation(self):
        wizard = self.setup_wizard('stock', valid=False)
        wizard.order_id.absorb_invalid = True
        with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'):
            wizard.action_add()
        self.assertEqual(wizard.order_id.creations, 0)
        self.assertFalse(wizard.completed)
        self.assertEqual(len(wizard.order_id.order_line), 1)

    def test_supplier_change_rejects_stale_dialog_before_creation(self):
        wizard = self.setup_wizard('stock')
        wizard.order_id.sab_supplier_id = NS(id=10)
        with self.assertRaisesRegex(ValidationError, 'Lieferant geändert'):
            wizard.action_add()
        self.assertEqual(wizard.order_id.creations, 0)
        self.assertFalse(wizard.completed or wizard.result_line_id)

    def test_invalid_existing_project_identity_rejected_before_mutation(self):
        for usage in ('project_internal', 'project_ntg'):
            with self.subTest(usage=usage):
                wizard = self.setup_wizard(usage, bound=False)
                with self.assertRaisesRegex(ValidationError, 'Artikel des Materialbedarfs'):
                    wizard.action_add()
                self.assertEqual(wizard.order_id.creations, 0)
                self.assertFalse(wizard.completed)

    def test_new_result_requires_persisted_source(self):
        for usage in ('stock', 'project_internal', 'project_ntg'):
            with self.subTest(usage=usage):
                wizard = self.setup_wizard(usage)
                wizard.order_id.new_tracked = False
                with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'):
                    wizard.action_add()
                self.assertFalse(wizard.completed or wizard.result_line_id)
                self.assertEqual(len(wizard.order_id.order_line), 1)

    def test_explicit_delivery_rejects_missing_allocation_before_grouping(self):
        wizard = self.setup_wizard('stock')
        wizard.requested_delivery_at = datetime(2026, 12, 31, 14, 30)
        wizard.order_id.new_tracked = False
        with self.assertRaisesRegex(ValidationError, 'persistierte Lagerzuordnung'):
            wizard.action_add()
        self.assertEqual(wizard.order_id.native_group_attempts, [])
        self.assertFalse(wizard.completed or wizard.result_line_id)
        self.assertEqual(len(wizard.order_id.order_line), 1)

    def test_postcheck_rolls_back_all_mutations(self):
        for usage in ('stock', 'project_internal', 'project_ntg'):
            with self.subTest(usage=usage):
                wizard = self.setup_wizard(usage)
                wizard.order_id.corrupt_after_add = True
                with self.assertRaisesRegex(ValidationError, 'persistierte Materialzuordnung'):
                    wizard.action_add()
                self.assertFalse(wizard.completed or wizard.result_line_id)
                self.assertEqual(len(wizard.order_id.order_line), 1)
                self.assertTrue(wizard.order_id.order_line[0].valid)
                self.assertEqual(wizard.order_id.sab_project_ids, [])
                self.assertEqual(wizard.order_id.sab_procurement_bom_ids, [])

    def test_project_must_still_be_released_after_lock(self):
        wizard = self.setup_wizard('project_internal')
        package = wizard.package_id
        package._sab_lock_material_edit = lambda: setattr(package, 'purchase_release_state', 'draft')
        with self.assertRaisesRegex(ValidationError, 'freigegebenes Beschaffungspaket'):
            wizard.action_add()
        self.assertEqual(wizard.order_id.creations, 0)
        self.assertFalse(wizard.order_id.sab_project_ids or wizard.order_id.sab_procurement_bom_ids)

    def test_valid_material_additions_complete_once(self):
        for usage in ('stock', 'project_internal', 'project_ntg'):
            with self.subTest(usage=usage):
                wizard = self.setup_wizard(usage)
                wizard.action_add()
                wizard.action_add()
                self.assertTrue(wizard.completed)
                self.assertEqual(wizard.order_id.creations, 1)
                self.assertEqual(wizard.result_line_id, wizard.order_id.order_line[-1].id)
                if usage == 'stock':
                    self.assertFalse(wizard.order_id.sab_project_ids or wizard.order_id.sab_procurement_bom_ids)
                else:
                    self.assertEqual(wizard.order_id.sab_project_ids, [wizard.package_id.project_id])
                    self.assertEqual(wizard.order_id.sab_procurement_bom_ids, [wizard.package_id])
                    for target in ('package', 'cabinet'):
                        self.assertIn((target, 'write', False), wizard.access_checks)
                        self.assertIn((target, 'write', True), wizard.access_checks)
                    self.assertIn(('project', 'read', True), wizard.access_checks)

    def test_price_confirmation_before_draft_mutation(self):
        for usage in ('stock', 'project_internal', 'project_ntg'):
            for price, confirmed in ((0.0, False), (-1.0, True),
                                     (float('nan'), True), (float('inf'), True)):
                with self.subTest(usage=usage, price=price, confirmed=confirmed):
                    wizard = self.setup_wizard(usage)
                    wizard.price_unit = price
                    wizard.zero_price_confirmed = confirmed
                    with self.assertRaises(ValidationError):
                        wizard.action_add()
                    self.assertEqual(wizard.order_id.creations, 0)
                    self.assertEqual(len(wizard.order_id.order_line), 1)
                    self.assertFalse(wizard.completed or wizard.result_line_id)
                    self.assertFalse(wizard.order_id.sab_project_ids or
                                     wizard.order_id.sab_procurement_bom_ids)
            with self.subTest(usage=usage, confirmed_zero=True):
                wizard = self.setup_wizard(usage)
                wizard.price_unit = 0.0
                wizard.zero_price_confirmed = True
                wizard.action_add()
                wizard.action_add()
                self.assertTrue(wizard.completed)
                self.assertEqual(wizard.order_id.creations, 1)

    def test_package_usage_is_rejected_on_native_order(self):
        wizard = self.setup_wizard('stock')
        wizard.package_usage = 'project_ntg'
        with self.assertRaisesRegex(ValidationError, 'Materialverwendung'):
            wizard.action_add()
        self.assertEqual(wizard.order_id.creations, 0)
        self.assertFalse(wizard.completed or wizard.result_line_id)

    def test_legacy_and_persisted_stock_are_separate_commercial_groups(self):
        tree = ast.parse((ROOT / 'sab_free_stock_aggregation.py').read_text(encoding='utf-8'))
        nodes = [node for node in tree.body if isinstance(node, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id in ('_SPECIAL', '_TERMS') for t in node.targets)]
        nodes += [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_key']
        namespace = dict(isfinite=isfinite)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), '<aggregation key>', 'exec'), namespace)
        key = namespace['_key']
        values = dict(order_id=NS(state='draft'), display_type=False, sab_free_stock_article_id=1,
            sab_purchase_requirement_id=False, product_id=2, product_uom_id=3,
            date_planned=datetime(2026, 12, 21, 8), move_ids=[], invoice_lines=[],
            qty_received=0, qty_invoiced=0, product_qty=2, price_unit=25, discount=0,
            name='SYN-1', _fields=set())
        legacy = NS(**values, sab_material_allocation_tracked=False)
        new = NS(**values, sab_material_allocation_tracked=True)
        self.assertNotEqual(key(legacy), key(new))
        self.assertEqual(key(new), key(NS(**{**values, 'product_qty': 3}, sab_material_allocation_tracked=True)))


if __name__ == '__main__':
    unittest.main()
