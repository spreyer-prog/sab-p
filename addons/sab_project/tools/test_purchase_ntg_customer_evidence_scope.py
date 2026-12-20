"""Exercise the shared customer evidence scope with synthetic record doubles."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_approval.py'
if not path.exists():
    path = Path(__file__).with_name('customer_approval_helpers.py')
parsed = ast.parse(path.read_text(encoding='utf-8'))


class Records(list):
    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))

    def sorted(self, key):
        return Records(sorted(self, key=lambda row: getattr(row, key)))

    @property
    def ids(self):
        return [row.id for row in self]

    def __getattr__(self, key):
        if len(self) != 1:
            raise AttributeError(key)
        return getattr(self[0], key)


ctx = {
    'ValidationError': ValueError,
    '_': lambda message: message,
    'nonbilling_scope_aligned': lambda review: review.aligned,
    '_purchase_ntg_requirement_matches': lambda source, product: source.requirement_matches,
    '_approved_delta_row': lambda source, line, components: dict(line.entry),
    '_purchase_ntg_source_snapshot': lambda review: [[row.id, row.quantity, row.unit_purchase_price]
                                                     for row in sorted(review.sab_purchase_ntg_source_ids, key=lambda row: row.id)
                                                     if not row.sab_material_removed],
}
names = {'_customer_approval_snapshot', '_customer_approval_proposal', '_require_customer_approval_proposal'}
functions = [node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name in names]
exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), ctx)
snapshot = ctx['_customer_approval_snapshot']
proposal = ctx['_customer_approval_proposal']
require = ctx['_require_customer_approval_proposal']


class CustomerApprovalEvidence(unittest.TestCase):
    def setUp(self):
        self.origin = NS(id=7)
        self.cabinet = NS(id=8, order_id=self.origin)
        self.package = NS(id=9, order_id=self.origin, bom_scope='procurement', source_cabinet_bom_ids=[self.cabinet])
        self.review = NS(id=12, sab_revision_of_id=self.origin, currency_id=NS(id=1), aligned=True,
                         sab_purchase_ntg_approval_proposal=False)
        self.line = NS(id=11, order_id=self.review, component_snapshot_ids=[NS(id=3)],
                       sab_purchase_ntg_origin_line_id=False,
                       entry={'lv_position': 'NTG 1', 'description': 'SYN Material', 'quantity': 2, 'net': 84.30})
        self.source = NS(id=10, bom_id=self.package, source_cabinet_bom_id=self.cabinet,
                         sab_purchase_ntg_calculation_ids=Records([self.line]), odoo_product_id=NS(id=5),
                         sab_material_removed=False, requirement_matches=True, quantity=2, unit_purchase_price=19)
        self.review.sab_purchase_ntg_source_ids = Records([self.source])
        self.review.sab_calculation_line_ids = Records([self.line, NS(id=99, sab_purchase_ntg_origin_line_id=True)])
        self.reference = 'SYN customer order'

    def save(self):
        self.review.sab_purchase_ntg_approval_proposal = json.loads(json.dumps(proposal(self.review, self.reference)))

    def verify(self, reference=None):
        return require(self.review, self.reference if reference is None else reference, snapshot(self.review, self.origin))

    def test_exact_snapshot_and_reference(self):
        self.save()
        current = self.verify()
        self.assertEqual(current['origin_id'], 7)
        self.assertEqual(current['currency_id'], 1)
        self.assertEqual(current['source'], [[10, 2, 19]])
        self.assertEqual(current['lines'], [self.line.entry])
        self.assertEqual(self.verify('  ' + self.reference + '  '), current)

    def test_changed_valid_price_requires_resave(self):
        self.save()
        self.line.entry['net'] = 95.0
        with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
            self.verify()
        self.save()
        self.assertEqual(self.verify()['lines'][0]['net'], 95.0)

    def test_changed_description_quantity_and_source_require_resave(self):
        for field, value in [('description', 'different cabinet equipment'), ('quantity', 3)]:
            with self.subTest(field=field):
                self.save()
                self.line.entry[field] = value
                with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
                    self.verify()
        self.save()
        self.source.quantity = 3
        with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
            self.verify()

    def test_reference_currency_and_missing_proposal(self):
        with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
            self.verify()
        self.save()
        with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
            self.verify('another order')
        self.review.currency_id.id = 2
        with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
            self.verify()

    def test_incomplete_scope_can_save_reference_but_not_approve(self):
        self.review.aligned = False
        self.save()
        self.assertFalse(self.review.sab_purchase_ntg_approval_proposal)
        self.review.aligned = True
        with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
            self.verify()
        self.save()
        self.assertTrue(self.verify())

    def test_unmatched_requirement_and_uncalculated_material(self):
        self.source.requirement_matches = False
        self.assertFalse(proposal(self.review, self.reference))
        with self.assertRaisesRegex(ValueError, 'Materialbedarf'):
            self.verify()
        self.source.requirement_matches = True
        self.source.sab_purchase_ntg_calculation_ids = Records()
        self.assertFalse(proposal(self.review, self.reference))
        with self.assertRaisesRegex(ValueError, 'Nachtragskalkulation'):
            self.verify()

    def test_copied_rows_excluded_but_unmapped_new_rows_rejected(self):
        self.save()
        self.review.sab_calculation_line_ids.append(NS(id=100, sab_purchase_ntg_origin_line_id=True))
        self.assertTrue(self.verify())
        self.review.sab_calculation_line_ids.append(NS(id=101, sab_purchase_ntg_origin_line_id=False))
        self.assertFalse(proposal(self.review, self.reference))
        with self.assertRaisesRegex(ValueError, 'Nicht zugeordnete'):
            self.verify()

    def test_clearing_reference_never_authorizes(self):
        self.save()
        self.assertFalse(proposal(self.review, '  '))
        with self.assertRaisesRegex(ValueError, 'Nachweis speichern'):
            self.verify(' ')


if __name__ == '__main__':
    unittest.main()
