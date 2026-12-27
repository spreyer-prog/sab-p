"""Isolated checks of the actual review methods, not an Odoo runtime."""
import ast
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest


class ValidationError(Exception):
    pass


class ReviewEnvironment(dict):
    def __init__(self, plan):
        super().__init__({'sab.production.order': SimpleNamespace(_sab_plan_cabinet_jobs=plan)})
        self.context = {}
        self.cr = SimpleNamespace(savepoint=nullcontext)


def fingerprint(rows):
    return repr(rows)


def visibility(baseline, rows, known):
    return (known and all(r['price'] for r in baseline), all(r['price'] for r in rows))


class Base:
    def __iter__(self):
        return iter([self])

    def invalidate_recordset(self, fields):
        self.invalidated = fields

    def web_read(self, specification):
        return specification

    def ensure_one(self):
        pass

    def _check_reviewer(self, kind):
        self.checked = kind


def load_review():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_bom_material_wizards.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == 'MaterialCostReview')
    cls.bases = [ast.Name(id='Base', ctx=ast.Load())]
    cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef)
                and node.name in ('_compute_review_price_visibility', 'web_read', 'action_confirm')]
    for node in cls.body:
        node.decorator_list = []
    module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
    namespace = dict(Base=Base, fingerprint=fingerprint, review_cost_visibility=visibility,
                     totals=lambda rows: {'zero_prices': sum(not r['price'] for r in rows)},
                     ValidationError=ValidationError, _=lambda s: s)
    exec(compile(module, str(path), 'exec'), namespace)
    return namespace['MaterialCostReview']


class ReviewRefreshTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{'price': 10}]
        self.baseline = [{'price': 10}]
        self.calls = []
        self.known = True
        self.review = load_review()()
        self.review.env = ReviewEnvironment(self.plan)
        self.review.bom_id = SimpleNamespace(
            purchase_release_state='not_released',
            sab_cabinet_first=True, bom_scope='cabinet', state='draft',
            invalidate_recordset=lambda names: self.assertEqual(names, ['purchase_release_state']),
            _sab_material_rows=lambda: self.rows,
            _sab_material_baseline_rows=lambda: (self.known, self.baseline),
            _sab_lock_technical_boms=lambda: self.calls.append('lock'),
            action_release=self.approve,
            action_release_for_purchase=lambda: self.calls.append('purchase'))
        self.review.release_kind = 'technical'
        self.review.acknowledge_unknown = False
        self.review.expected_fingerprint = fingerprint(self.rows)

    def approve(self):
        self.calls.append('technical')
        self.review.bom_id.state = 'released'

    def plan(self, cabinet):
        self.assertIs(cabinet, self.review.bom_id)
        self.assertEqual(cabinet.state, 'released')
        self.calls.append('plan')

    def test_browser_refreshes_all_amounts_and_flags_together(self):
        spec = {'current_ek': {}}
        self.assertEqual(self.review.web_read(spec), spec)
        self.assertEqual(set(self.review.invalidated), {
            'calculated_ek', 'current_ek', 'delta', 'delta_percent', 'comparison_known',
            'percent_known', 'zero_price_count', 'offer_price_complete',
            'current_price_complete', 'delta_price_complete', 'source_changed'})

    def test_unrelated_browser_read_does_not_invalidate(self):
        self.review.web_read({'id': {}})
        self.assertFalse(hasattr(self.review, 'invalidated'))

    def test_changed_rows_warn_without_replacing_fingerprint(self):
        self.review._compute_review_price_visibility()
        self.assertFalse(self.review.source_changed)
        old = self.review.expected_fingerprint
        self.rows[0]['price'] = 0
        self.review._compute_review_price_visibility()
        self.assertTrue(self.review.offer_price_complete)
        self.assertFalse(self.review.current_price_complete)
        self.assertFalse(self.review.delta_price_complete)
        self.assertTrue(self.review.source_changed)
        self.assertEqual(self.review.expected_fingerprint, old)

    def test_stale_review_never_releases_even_if_acknowledged(self):
        self.rows[0]['price'] = 12
        self.review.acknowledge_unknown = True
        with self.assertRaises(ValidationError):
            self.review.action_confirm()
        self.assertEqual(self.calls, ['lock'])

    def test_fresh_unpriced_review_uses_live_rows_not_cached_count(self):
        self.rows[0]['price'] = 0
        self.review.expected_fingerprint = fingerprint(self.rows)
        self.review.zero_price_count = 0
        self.review.comparison_known = True
        with self.assertRaises(ValidationError):
            self.review.action_confirm()
        self.assertEqual(self.calls, ['lock'])
        self.review.acknowledge_unknown = True
        self.review.action_confirm()
        self.assertEqual(self.calls, ['lock', 'lock', 'technical', 'plan'])

    def test_missing_baseline_uses_live_known_flag(self):
        self.known = False
        self.review.zero_price_count = 0
        self.review.comparison_known = True
        with self.assertRaises(ValidationError):
            self.review.action_confirm()
        self.assertEqual(self.calls, ['lock'])

    def test_known_prices_release_with_existing_role(self):
        self.review.zero_price_count = 1  # stale cache must not create false block
        self.review.comparison_known = False
        self.review.action_confirm()
        self.assertEqual(self.review.checked, 'technical')
        self.assertEqual(self.calls, ['lock', 'technical', 'plan'])

    def test_only_new_cabinet_release_plans_production(self):
        for scope, state in [('procurement', 'draft'), ('cabinet', 'released')]:
            with self.subTest(scope=scope, state=state):
                self.calls.clear()
                self.review.bom_id.bom_scope = scope
                self.review.bom_id.state = state
                self.review.action_confirm()
                self.assertEqual(self.calls, ['lock', 'technical'])

    def test_purchase_uses_same_guard_without_technical_release(self):
        self.review.zero_price_count = 0
        self.review.comparison_known = True
        self.review.release_kind = 'purchase'
        self.review.action_confirm()
        self.assertEqual(self.review.checked, 'purchase')
        self.assertEqual(self.calls, ['lock', 'purchase'])

    def test_purchase_rechecks_live_handover_status_and_closes_the_matrix_dialog(self):
        self.review.release_kind = 'purchase'
        self.review.env.context['sab_matrix_handover'] = True
        self.assertEqual(self.review.action_confirm(), {'type': 'ir.actions.act_window_close'})
        self.review.bom_id.purchase_release_state = 'released'
        with self.assertRaisesRegex(ValidationError, 'bereits an den Einkauf'):
            self.review.action_confirm()
        self.assertEqual(self.calls, ['lock', 'purchase', 'lock'])


if __name__ == '__main__':
    unittest.main()
