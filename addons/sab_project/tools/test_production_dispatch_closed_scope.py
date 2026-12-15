"""Isolated checks for physical dispatch quantities and closed production scope."""
import unittest
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as Record

helper = run_path(str(Path(__file__).resolve().parents[1] / 'models' / 'sab_production_dispatch.py'))
quantity = helper['dispatch_quantity']
allowed = helper['step_parent_mutation_allowed']
state = helper['dispatch_state']
scope = helper['dispatch_scope']


class ClosedDispatchScopeTest(unittest.TestCase):
    def test_exact_positive_physical_count(self):
        for value in (1, 3.0, 250.0):
            self.assertEqual(quantity(value), int(value))

    def test_invalid_count_is_never_rounded(self):
        for value in (0, -1, 0.5, 2.5, float('inf'), float('nan'), False, True, None, '3'):
            with self.subTest(value=value):
                self.assertEqual(quantity(value), 0)

    def test_old_approval_cannot_override_invalid_physical_count(self):
        company = Record(id=1)
        project = Record(id=2, company_id=company)
        order = Record(id=3, company_id=company, sab_project_id=project, state='sale', sab_purchase_ntg_review=False)
        cabinet = Record(id=4, line_type='cabinet', order_id=order, quantity=3.0,
                         description='UV1', odoo_product_id=Record(id=5))
        bom = Record(id=6, state='released', bom_scope='cabinet', cabinet_line_id=cabinet,
                     order_id=order, project_id=project)
        production = Record(id=7, bom_id=bom, order_id=order, project_id=project,
                            state='done', finished_at='finished', env=Record(company=company),
                            step_ids=[Record(state='done', finished_at='finished')],
                            sab_dispatch_approved_at='approved', sab_dispatch_approved_by_id=42,
                            sab_dispatch_approved_scope=False)
        production.sab_dispatch_approved_scope = scope(production)
        self.assertEqual(state(production), 'released')
        cabinet.quantity = 2.5
        self.assertEqual(state(production), 'blocked')
        self.assertEqual(production.sab_dispatch_approved_by_id, 42)

    def test_open_orders_allow_normal_work(self):
        for operation in ('create', 'write', 'unlink'):
            self.assertTrue(allowed([Record(state='planned'), Record(state='in_progress')], operation))

    def test_mixed_closed_scope_blocks_membership_changes(self):
        for status in ('done', 'cancel'):
            parents = [Record(state='planned'), Record(state=status)]
            for operation in ('create', 'unlink'):
                self.assertFalse(allowed(parents, operation, legacy_metadata=True))
            self.assertFalse(allowed(parents, 'write', ['production_order_id'], True))

    def test_legacy_assignment_is_narrow_and_explicit(self):
        parents = [Record(state='done')]
        fields = ['work_area_id', 'responsible_employee_id', 'responsible_user_id']
        self.assertTrue(allowed(parents, 'write', fields, True))
        self.assertFalse(allowed(parents, 'write', fields, False))
        for field in ('state', 'finished_at', 'checked_by_id', 'note', 'production_order_id'):
            self.assertFalse(allowed(parents, 'write', fields + [field], True))


if __name__ == '__main__':
    unittest.main()
