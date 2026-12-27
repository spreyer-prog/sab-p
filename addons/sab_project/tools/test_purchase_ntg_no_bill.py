import ast
import json
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).with_name('sab_purchase_ntg_billing.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_billing.py'
parsed = ast.parse(path.read_text(encoding='utf-8'))
scope = run_path(str(path.with_name('sab_purchase_ntg_scope.py')))
context = {key: scope[key] for key in ('PHYSICAL_SCOPE_DEPENDS', 'review_has_active_material', 'nonbilling_scope_aligned')}
history_policy = run_path(str(path.with_name('sab_purchase_ntg_decision_history.py')))
context['effective_no_bill_snapshot'] = history_policy['effective_no_bill_snapshot']
# Execute the actual candidate constants and helpers, not an Odoo runtime.
constants = [n for n in parsed.body if isinstance(n, ast.Assign)
             and all(isinstance(t, ast.Name) and t.id in ('_NO_BILL_REASON', '_NO_BILL_FIELDS', '_SOURCE_FIELDS',
                 '_SOURCE_VALUES', '_SOURCE_DEPENDS', '_QUANTITY_DEPENDS', '_DECISION_DEPENDS') for t in n.targets)]
functions = [n for n in parsed.body if isinstance(n, ast.FunctionDef)
             and n.name in ('_purchase_ntg_source_snapshot', '_no_bill_current', '_pending_purchase_ntg', '_lock_ntg_source_rows')]
exec(compile(ast.Module(body=constants + functions, type_ignores=[]), str(path), 'exec'), context)
snapshot = context['_purchase_ntg_source_snapshot']
current = context['_no_bill_current']
pending = context['_pending_purchase_ntg']

class NoBillDecision(unittest.TestCase):
    def setUp(self):
        self.row = NS(id=7, sab_material_removed=False, quantity=2, unit='pcs',
                      unit_purchase_price=13, optional=False, note='SYN', sab_extra_material_usage='ntg',
                      **{k: NS(id=i) for i, k in enumerate(context['_SOURCE_FIELDS'], 1)})
        origin = NS(id=20)
        cabinet = NS(id=21, order_id=origin, bom_scope='cabinet')
        self.row.bom_id = NS(id=22, order_id=origin, bom_scope='procurement', source_cabinet_bom_ids=[cabinet])
        self.row.source_cabinet_bom_id = cabinet
        self.row.source_cabinet_line_id = NS(id=23, bom_id=cabinet,
            **{key: getattr(self.row, key) for key in ('sab_material_removed', 'sab_extra_material_usage',
                'optional', 'odoo_product_id', 'product_id', 'quantity', 'unit', 'unit_purchase_price')})
        self.review = NS(sab_purchase_ntg_review=True, state='cancel', sab_revision_of_id=origin,
                         sab_purchase_ntg_source_ids=[self.row], sab_calculation_line_ids=[],
                         sab_purchase_ntg_no_bill_reason='SYN',
                         sab_purchase_ntg_no_bill_at='2026-12-13 06:00:00', sab_purchase_ntg_no_bill_by_id=NS(id=1),
                         sab_purchase_ntg_no_bill_snapshot=False, sab_purchase_ntg_no_bill_reassessments=False)
        self.order = NS(sab_purchase_ntg_review_ids=[self.review])

    def decide(self):
        self.review.sab_purchase_ntg_no_bill_snapshot = json.loads(json.dumps(snapshot(self.review)))

    def test_cancel_without_decision_stays_pending(self):
        self.assertTrue(pending(self.order))
        self.assertFalse(current(self.review))

    def test_decision_is_exact_and_json_roundtrip(self):
        self.decide()
        self.assertTrue(current(self.review))
        self.assertFalse(pending(self.order))

    def test_new_source_reopens(self):
        self.decide()
        self.review.sab_purchase_ntg_source_ids.append(NS(**dict(vars(self.row), id=8)))
        self.assertFalse(current(self.review))
        self.assertTrue(pending(self.order))

    def test_changed_material_reopens(self):
        self.decide()
        for field in context['_SOURCE_VALUES']:
            with self.subTest(field=field):
                before = getattr(self.row, field)
                setattr(self.row, field, 'changed')
                self.assertTrue(pending(self.order))
                setattr(self.row, field, before)
        for field in context['_SOURCE_FIELDS']:
            with self.subTest(field=field):
                before = getattr(self.row, field)
                setattr(self.row, field, NS(id=99))
                self.assertTrue(pending(self.order))
                setattr(self.row, field, before)
        self.assertFalse(pending(self.order))

    def test_draft_remains_pending_even_if_metadata_present(self):
        self.decide()
        self.review.state = 'draft'
        self.assertTrue(pending(self.order))

    def test_missing_reason_actor_timestamp(self):
        self.decide()
        for field in ('sab_purchase_ntg_no_bill_reason', 'sab_purchase_ntg_no_bill_at', 'sab_purchase_ntg_no_bill_by_id'):
            before = getattr(self.review, field)
            setattr(self.review, field, False)
            self.assertTrue(pending(self.order))
            setattr(self.review, field, before)

    def test_removed_sources_keep_legacy_behavior(self):
        self.row.sab_material_removed = True
        self.row.source_cabinet_line_id.sab_material_removed = True
        self.assertFalse(pending(self.order))
        self.assertFalse(current(self.review))

    def test_new_review_remains_pending(self):
        self.decide()
        self.order.sab_purchase_ntg_review_ids.append(NS(**dict(vars(self.review), state='draft')))
        self.assertTrue(pending(self.order))

    def test_deterministic_snapshot(self):
        other = NS(**dict(vars(self.row.source_cabinet_line_id), id=24))
        self.review.sab_purchase_ntg_source_ids.append(NS(**dict(vars(self.row), id=1, source_cabinet_line_id=other)))
        self.decide()
        self.review.sab_purchase_ntg_source_ids.reverse()
        self.assertTrue(current(self.review))

    def test_physical_change_invalidates_unchanged_procurement_decision(self):
        self.decide()
        before = snapshot(self.review)
        self.row.source_cabinet_line_id.quantity += 1
        self.assertEqual(snapshot(self.review), before)
        self.assertFalse(current(self.review))
        self.assertTrue(pending(self.order))

    def test_removed_procurement_only_stays_pending(self):
        self.decide()
        self.row.sab_material_removed = True
        self.assertFalse(current(self.review))
        self.assertTrue(pending(self.order))

    def test_latest_decision_only_controls_billing(self):
        self.decide()
        initial = self.review.sab_purchase_ntg_no_bill_snapshot
        self.row.note = 'SYN geändert'
        self.assertTrue(pending(self.order))
        history = history_policy['append_no_bill_reassessment'](
            initial, False, snapshot(self.review), 'SYN erneut entschieden', 1, 'SYN Manager', '2026-12-19 18:47:00')
        self.review.sab_purchase_ntg_no_bill_reassessments = history
        self.assertTrue(current(self.review))
        self.assertFalse(pending(self.order))
        self.assertEqual(self.review.sab_purchase_ntg_no_bill_snapshot, initial)
        self.row.note = 'SYN'
        self.assertFalse(current(self.review))
        self.assertTrue(pending(self.order))
        self.review.sab_purchase_ntg_no_bill_reassessments = {'invalid': True}
        self.assertFalse(current(self.review))
        self.assertTrue(pending(self.order))

    def test_reassessment_does_not_override_physical_mismatch(self):
        self.decide()
        self.row.note = 'SYN erneut'
        self.review.sab_purchase_ntg_no_bill_reassessments = history_policy['append_no_bill_reassessment'](
            self.review.sab_purchase_ntg_no_bill_snapshot, False, snapshot(self.review),
            'SYN', 1, 'SYN Manager', '2026-12-19 18:47:00')
        self.assertTrue(current(self.review))
        self.row.source_cabinet_line_id.quantity += 1
        self.assertFalse(current(self.review))
        self.assertTrue(pending(self.order))

    def test_source_rows_lock_order(self):
        calls = []
        rows = NS(ids=[7, 1, 2], env=NS(cr=NS(execute=lambda sql, params: calls.append((sql, params)))),
                  invalidate_recordset=lambda: calls.append('invalidate'))
        context['_lock_ntg_source_rows'](rows)
        self.assertEqual(calls[0][1], [(1, 2, 7)])
        self.assertIn('FOR UPDATE', calls[0][0])
        self.assertEqual(calls[1], 'invalidate')

if __name__ == '__main__':
    unittest.main()
