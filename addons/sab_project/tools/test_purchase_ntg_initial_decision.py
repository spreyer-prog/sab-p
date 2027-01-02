"""Exercise the actual first-decision proposal helpers without an Odoo runtime."""
import ast
import json
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_billing.py'
parsed = ast.parse(path.read_text(encoding='utf-8'))
context = {'nonbilling_scope_aligned': run_path(str(path.with_name('sab_purchase_ntg_scope.py')))['nonbilling_scope_aligned'],
           'ValidationError': ValueError, '_': lambda message: message}
names = {'_purchase_ntg_source_snapshot', '_first_no_bill_proposal', '_require_first_no_bill_proposal'}
constants = [n for n in parsed.body if isinstance(n, ast.Assign)
             and all(isinstance(t, ast.Name) and t.id in ('_SOURCE_FIELDS', '_SOURCE_VALUES') for t in n.targets)]
functions = [n for n in parsed.body if isinstance(n, ast.FunctionDef) and n.name in names]
exec(compile(ast.Module(body=constants + functions, type_ignores=[]), str(path), 'exec'), context)
proposal = context['_first_no_bill_proposal']
require = context['_require_first_no_bill_proposal']


class FirstNoBillDecision(unittest.TestCase):
    def setUp(self):
        origin = NS(id=20)
        cabinet = NS(id=21, order_id=origin, bom_scope='cabinet')
        product = NS(id=7)
        package = NS(id=22, order_id=origin, bom_scope='procurement', source_cabinet_bom_ids=[cabinet])
        values = dict(quantity=2, unit='pcs', unit_purchase_price=13, optional=False,
                      sab_material_removed=False, sab_extra_material_usage='ntg', odoo_product_id=product,
                      product_id=NS(id=False))
        physical = NS(id=23, bom_id=cabinet, **values)
        self.row = NS(id=24, bom_id=package, source_cabinet_bom_id=cabinet,
                      source_cabinet_line_id=physical, supplier_product_id=NS(id=30), note='SYN', **values)
        self.review = NS(sab_revision_of_id=origin, sab_purchase_ntg_source_ids=[self.row],
                         sab_purchase_ntg_no_bill_proposal=False)
        self.reason = 'SYN first decision'

    def save(self):
        self.review.sab_purchase_ntg_no_bill_proposal = json.loads(json.dumps(proposal(self.review, self.reason)))

    def test_exact_scope_and_reason_roundtrip(self):
        self.save()
        self.assertEqual(require(self.review, self.reason), context['_purchase_ntg_source_snapshot'](self.review))
        self.assertEqual(require(self.review, '  ' + self.reason + ' '), require(self.review, self.reason))

    def test_old_reason_without_snapshot_requires_review(self):
        with self.assertRaisesRegex(ValueError, 'erneut prüfen'):
            require(self.review, self.reason)

    def test_changed_material_requires_new_saved_reason(self):
        self.save()
        self.row.quantity = self.row.source_cabinet_line_id.quantity = 3
        with self.assertRaisesRegex(ValueError, 'erneut prüfen'):
            require(self.review, self.reason)
        self.save()
        self.assertEqual(require(self.review, self.reason), context['_purchase_ntg_source_snapshot'](self.review))

    def test_changed_reason_does_not_inherit_prior_scope(self):
        self.save()
        with self.assertRaisesRegex(ValueError, 'erneut prüfen'):
            require(self.review, 'SYN different reason')

    def test_physical_mismatch_and_no_material_are_blocked(self):
        self.save()
        self.row.source_cabinet_line_id.quantity = 99
        with self.assertRaisesRegex(ValueError, 'eindeutig zugeordnetes'):
            require(self.review, self.reason)
        self.review.sab_purchase_ntg_source_ids = []
        with self.assertRaisesRegex(ValueError, 'eindeutig zugeordnetes'):
            proposal(self.review, self.reason)

    def test_clear_reason_removes_proposal(self):
        self.save()
        self.assertFalse(proposal(self.review, '   '))
        with self.assertRaisesRegex(ValueError, 'erneut prüfen'):
            require(self.review, '')


if __name__ == '__main__':
    unittest.main()
