"""Exact transaction/record authorization for a complete separate NTG reversal."""
import ast
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace as NS
import unittest


path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_ntg_billing.py'
names = {'_is_sab_ntg_invoice', '_is_authorized_ntg_correction_copy', '_is_authorized_separate_ntg_correction',
         '_is_authorized_final_ntg_correction'}
context = {'_CORRECTION_CREATE': ContextVar('create', default=None),
           '_CORRECTION_POST': ContextVar('post', default=None)}
exec(compile(ast.Module(body=[node for node in ast.parse(path.read_text(encoding='utf-8')).body
                              if isinstance(node, ast.FunctionDef) and node.name in names],
                        type_ignores=[]), str(path), 'exec'), context)
can_copy = context['_is_authorized_ntg_correction_copy']
can_post = context['_is_authorized_separate_ntg_correction']
can_post_final = context['_is_authorized_final_ntg_correction']


class Record(NS):
    def __len__(self):
        return 1


class SeparateCorrectionScopeTest(unittest.TestCase):
    def setUp(self):
        self.env = NS(cr=object(), uid=11)
        self.source = Record(id=20, env=self.env, state='posted', move_type='out_invoice', company_id=1,
                             sab_purchase_ntg_final_origin_id=False, sab_purchase_ntg_draft_review_id=7)
        self.credit = Record(id=21, env=self.env, move_type='out_refund', company_id=1,
                             sab_purchase_ntg_correction_of_id=self.source, reversed_entry_id=self.source)
        self.values = {'move_type': 'out_refund', 'reversed_entry_id': 20, 'sab_purchase_ntg_correction_of_id': 20}

    def test_external_copy_and_post_denied(self):
        self.assertFalse(can_copy(self.source, self.values))
        self.assertFalse(can_post(self.credit))

    def test_copy_only_exact_scoped_reversal(self):
        token = context['_CORRECTION_CREATE'].set((self.env.cr, 11, 20))
        try:
            self.assertTrue(can_copy(self.source, self.values))
            for field, value in [('move_type', 'out_invoice'), ('reversed_entry_id', 22),
                                 ('sab_purchase_ntg_correction_of_id', False)]:
                self.assertFalse(can_copy(self.source, dict(self.values, **{field: value})))
            self.source.state = 'draft'
            self.assertFalse(can_copy(self.source, self.values))
        finally:
            context['_CORRECTION_CREATE'].reset(token)

    def test_post_only_exact_scoped_credit(self):
        token = context['_CORRECTION_POST'].set((self.env.cr, 11, 21))
        try:
            self.assertTrue(can_post(self.credit))
            for field, value in [('id', 22), ('company_id', 2), ('move_type', 'out_invoice'),
                                 ('reversed_entry_id', False), ('sab_purchase_ntg_correction_of_id', False),
                                 ('env', NS(cr=object(), uid=11)), ('env', NS(cr=self.env.cr, uid=12))]:
                original = getattr(self.credit, field)
                setattr(self.credit, field, value)
                self.assertFalse(can_post(self.credit), field)
                setattr(self.credit, field, original)
            self.source.sab_purchase_ntg_final_origin_id = 4
            self.assertFalse(can_post(self.credit))
            self.source.sab_purchase_ntg_final_origin_id = False
            self.source.state = 'draft'
            self.assertFalse(can_post(self.credit))
        finally:
            context['_CORRECTION_POST'].reset(token)
        self.assertFalse(can_post(self.credit))

    def test_final_credit_only_for_the_exact_review_and_transaction(self):
        origin = 4
        review = NS(sab_purchase_ntg_review=True, sab_revision_of_id=origin, company_id=1)
        self.source.sab_purchase_ntg_final_origin_id = origin
        self.source.sab_purchase_ntg_draft_review_id = False
        self.source.invoice_line_ids = NS(sale_line_ids=NS(order_id=[review]))
        self.assertFalse(can_post_final(self.credit, review))
        token = context['_CORRECTION_POST'].set((self.env.cr, 11, 21))
        try:
            self.assertTrue(can_post_final(self.credit, review))
            for field, value in [('company_id', 2), ('sab_revision_of_id', 99),
                                 ('sab_purchase_ntg_review', False)]:
                old = getattr(review, field)
                setattr(review, field, value)
                self.assertFalse(can_post_final(self.credit, review))
                setattr(review, field, old)
            self.source.invoice_line_ids.sale_line_ids.order_id = []
            self.assertFalse(can_post_final(self.credit, review))
            self.source.invoice_line_ids.sale_line_ids.order_id = [review]
            self.credit.env = NS(cr=object(), uid=11)
            self.assertFalse(can_post_final(self.credit, review))
        finally:
            context['_CORRECTION_POST'].reset(token)


if __name__ == '__main__':
    unittest.main()
