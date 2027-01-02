"""Isolated checks of the readiness and lock functions used by the ORM action."""
import unittest
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as Record


helper = run_path(str(Path(__file__).resolve().parents[1] / 'models' / 'sab_production_dispatch.py'))
state = helper['dispatch_state']
scope = helper['dispatch_scope']
lock = helper['lock_dispatch_rows']


def production():
    company = Record(id=1)
    project = Record(id=2, company_id=company)
    order = Record(id=3, company_id=company, sab_project_id=project, state='sale', sab_purchase_ntg_review=False)
    cabinet = Record(id=4, line_type='cabinet', order_id=order, quantity=1.0,
                     description='UV1', odoo_product_id=Record(id=5))
    bom = Record(id=6, state='released', bom_scope='cabinet', cabinet_line_id=cabinet,
                 order_id=order, project_id=project)
    return Record(id=7, bom_id=bom, order_id=order, project_id=project,
                  state='done', finished_at='finished', env=Record(company=company),
                  step_ids=[Record(state='done', finished_at='finished'),
                            Record(state='skipped', finished_at='finished')],
                  sab_dispatch_approved_at=False, sab_dispatch_approved_by_id=False,
                  sab_dispatch_approved_scope=False)


class Cursor:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))

    def fetchall(self):
        return self.rows


class DispatchReleaseTest(unittest.TestCase):
    def test_completion_and_dispatch_share_actual_step_evidence(self):
        def step(value, timestamp=True):
            return Record(state=value, finished_at=timestamp)
        for steps, expected in (
                ([], 'empty'), ([step('skipped')], 'skipped'),
                ([step('done'), step('pending', False)], 'open'),
                ([step('done', False), step('skipped')], 'timestamp'),
                ([step('done'), step('skipped', False)], 'timestamp'),
                ([step('done'), step('skipped')], False), ([step('done')], False)):
            with self.subTest(expected=expected):
                self.assertEqual(helper['dispatch_step_problem'](steps), expected)
                p = production()
                p.step_ids = steps
                self.assertEqual(state(p), 'blocked' if expected else 'ready')

    def test_completed_cabinet_needs_explicit_approval(self):
        p = production()
        self.assertEqual(state(p), 'ready')
        p.sab_dispatch_approved_at = 'approved'
        self.assertEqual(state(p), 'blocked')
        p.sab_dispatch_approved_by_id = 42
        self.assertEqual(state(p), 'review')
        p.sab_dispatch_approved_scope = scope(p)
        self.assertEqual(state(p), 'released')

    def test_incomplete_or_unstamped_production(self):
        for field, value in [('state', 'planned'), ('state', 'in_progress'),
                             ('state', 'cancel'), ('finished_at', False)]:
            with self.subTest(field=field, value=value):
                p = production()
                setattr(p, field, value)
                self.assertEqual(state(p), 'blocked')

    def test_missing_and_all_skipped_steps(self):
        p = production()
        p.step_ids = []
        self.assertEqual(state(p), 'blocked')
        p.step_ids = [Record(state='skipped', finished_at='finished')]
        self.assertEqual(state(p), 'blocked')

    def test_pending_or_unstamped_step(self):
        for step in [Record(state='pending', finished_at='finished'),
                     Record(state='done', finished_at=False),
                     Record(state='skipped', finished_at=False)]:
            with self.subTest(step=step):
                p = production()
                p.step_ids.append(step)
                self.assertEqual(state(p), 'blocked')

    def test_only_released_physical_cabinet(self):
        for field, value in [('state', 'draft'), ('bom_scope', 'total'),
                             ('bom_scope', 'procurement'), ('cabinet_line_id', False)]:
            with self.subTest(field=field, value=value):
                p = production()
                setattr(p.bom_id, field, value)
                self.assertEqual(state(p), 'blocked')

    def test_wrong_cabinet_or_order_relation(self):
        p = production()
        p.bom_id.cabinet_line_id.line_type = 'item'
        self.assertEqual(state(p), 'blocked')
        p = production()
        p.bom_id.cabinet_line_id.order_id = object()
        self.assertEqual(state(p), 'blocked')
        p = production()
        p.bom_id.order_id = object()
        self.assertEqual(state(p), 'blocked')

    def test_wrong_project_or_company(self):
        for target in ('bom', 'order', 'company', 'project_company'):
            with self.subTest(target=target):
                p = production()
                if target == 'bom':
                    p.bom_id.project_id = object()
                elif target == 'order':
                    p.order_id.sab_project_id = object()
                elif target == 'company':
                    p.env.company = 2
                else:
                    p.project_id.company_id = 2
                self.assertEqual(state(p), 'blocked')

    def test_unconfirmed_or_technical_revision_not_eligible(self):
        for value in ('draft', 'sent', 'cancel'):
            p = production()
            p.order_id.state = value
            self.assertEqual(state(p), 'blocked')
        p = production()
        p.order_id.sab_purchase_ntg_review = True
        self.assertEqual(state(p), 'blocked')

    def test_old_approval_does_not_override_current_scope(self):
        p = production()
        p.sab_dispatch_approved_at = 'approved'
        p.sab_dispatch_approved_by_id = 42
        p.order_id.state = 'cancel'
        self.assertEqual(state(p), 'blocked')
        self.assertEqual(p.sab_dispatch_approved_by_id, 42)

    def test_lock_is_sorted_unique_and_nowait(self):
        cr = Cursor([(2,), (5,)])
        lock(cr, 'sab_production_order', [5, 2, 5])
        self.assertEqual(cr.calls, [('SELECT id FROM sab_production_order WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [(2, 5)])])

    def test_lock_rejects_missing_invalid_or_unrelated_rows(self):
        for table, ids in [('res_users', [2]), ('sale_order', [False]),
                           ('sale_order', [0]), ('sale_order', [2, 3])]:
            with self.subTest(table=table, ids=ids), self.assertRaises(ValueError):
                lock(Cursor([(2,)]), table, ids)
        cr = Cursor([])
        lock(cr, 'sale_order', [])
        self.assertFalse(cr.calls)


if __name__ == '__main__':
    unittest.main()
