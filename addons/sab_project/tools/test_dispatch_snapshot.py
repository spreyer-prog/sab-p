"""Isolated checks for cabinet approval evidence; no live records."""
import unittest
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as Record

helper = run_path(str(Path(__file__).resolve().parents[1] / 'models' / 'sab_production_dispatch.py'))
state = helper['dispatch_state']
scope = helper['dispatch_scope']


def production():
    company = Record(id=1)
    project = Record(id=2, company_id=company)
    order = Record(id=3, company_id=company, sab_project_id=project, state='sale', sab_purchase_ntg_review=False)
    cabinet = Record(id=4, line_type='cabinet', order_id=order, quantity=3.0,
                     description='UV1', odoo_product_id=Record(id=5))
    bom = Record(id=6, state='released', bom_scope='cabinet', cabinet_line_id=cabinet,
                 order_id=order, project_id=project)
    return Record(id=7, bom_id=bom, order_id=order, project_id=project,
                  state='done', finished_at='finished', env=Record(company=company),
                  step_ids=[Record(state='done', finished_at='finished')],
                  sab_dispatch_approved_at=False, sab_dispatch_approved_by_id=False,
                  sab_dispatch_approved_scope=False)


def approve(p):
    p.sab_dispatch_approved_at = 'approved'
    p.sab_dispatch_approved_by_id = 42
    p.sab_dispatch_approved_scope = scope(p)


class DispatchSnapshotTest(unittest.TestCase):
    def test_exact_scope_released(self):
        p = production()
        self.assertEqual(state(p), 'ready')
        approve(p)
        self.assertEqual(state(p), 'released')
        self.assertEqual(p.sab_dispatch_approved_scope['quantity'], 3)

    def test_changed_valid_quantity_requires_review(self):
        p = production(); approve(p)
        p.bom_id.cabinet_line_id.quantity = 5
        self.assertEqual(state(p), 'review')
        self.assertEqual(p.sab_dispatch_approved_scope['quantity'], 3)

    def test_changed_identity_requires_review(self):
        for field, value in [('id', 11), ('description', 'UV2'), ('odoo_product_id', Record(id=12))]:
            with self.subTest(field=field):
                p = production(); approve(p)
                setattr(p.bom_id.cabinet_line_id, field, value)
                self.assertEqual(state(p), 'review')

    def test_legacy_or_incomplete_approval_not_released(self):
        p = production(); approve(p)
        p.sab_dispatch_approved_scope = False
        self.assertEqual(state(p), 'review')
        p.sab_dispatch_approved_scope = scope(p)
        p.sab_dispatch_approved_at = False
        self.assertEqual(state(p), 'blocked')
        p.sab_dispatch_approved_by_id = False
        self.assertEqual(state(p), 'blocked')

    def test_changed_order_state_still_blocks(self):
        p = production(); approve(p)
        p.order_id.state = 'cancel'
        self.assertEqual(state(p), 'blocked')


if __name__ == '__main__':
    unittest.main()
