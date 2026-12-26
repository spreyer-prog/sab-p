"""Isolated tests of the exact native relocation adapter (no ORM)."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_draft_line_relocation.py'
spec = importlib.util.spec_from_file_location('sab_draft_line_relocation', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Row(NS):
    def __getitem__(self, name):
        return getattr(self, name)


class Rows(list):
    def flush_recordset(self):
        pass

    def with_context(self, **context):
        self.context = context
        return self

    def write(self, vals):
        self.writes += 1
        assert vals == {'order_id': self.target.id}
        for row in self:
            row.order_id = self.target
            if not self.context.get('skip_uom_conversion'):
                row.price_unit = 0
            if self.mutate:
                self.mutate(row)


class TestDraftLineRelocation(unittest.TestCase):
    def setUp(self):
        self.source = NS(id=1, state='draft', sab_is_suite_order=True)
        self.target = NS(id=2, state='draft', sab_is_suite_order=True, ensure_one=lambda: None)
        self.row = Row(order_id=self.source, sab_free_stock_article_id=False,
                       sab_purchase_requirement_id=False, product_id=5,
                       price_unit=25, product_qty=4, discount=3, name='SYN',
                       date_planned='2026-12-20 12:00', price_subtotal=97,
                       analytic_distribution={'1': 100}, move_ids=[], invoice_lines=[],
                       qty_received=0, qty_invoiced=0)
        self.row._fields = set(vars(self.row))
        self.requirement = NS(odoo_purchase_line_id=self.row)
        self.row.sab_purchase_requirement_id = self.requirement
        self.lines = Rows([self.row])
        self.lines.target = self.target
        self.lines.writes = 0
        self.lines.mutate = None

    def test_move_preserves_reviewed_terms_and_requirement(self):
        before = module._snapshot(self.row)
        module.relocate_nonstock_draft_lines(self.lines, self.target)
        self.assertIs(self.row.order_id, self.target)
        self.assertEqual(module._snapshot(self.row), before)
        self.assertIs(self.requirement.odoo_purchase_line_id, self.row)
        self.assertEqual(self.lines.context, {'skip_uom_conversion': True})

    def test_detects_native_change(self):
        for field, value in [('price_unit', 26), ('discount', 4), ('name', 'other'),
                             ('date_planned', '2026-12-21'), ('product_qty', 5),
                             ('price_subtotal', 98), ('product_id', 6)]:
            with self.subTest(field=field):
                original = getattr(self.row, field)
                self.lines.mutate = lambda row: setattr(row, field, value)
                with self.assertRaisesRegex(ValueError, 'Bestellkonditionen'):
                    module.relocate_nonstock_draft_lines(self.lines, self.target)
                setattr(self.row, field, original)
                self.row.order_id = self.source

    def test_in_place_analytic_change_detected(self):
        self.lines.mutate = lambda row: row.analytic_distribution.update({'1': 50})
        with self.assertRaisesRegex(ValueError, 'Bestellkonditionen'):
            module.relocate_nonstock_draft_lines(self.lines, self.target)

    def test_history_rejected_before_write(self):
        for field, value in [('move_ids', [1]), ('invoice_lines', [1]),
                             ('qty_received', 1), ('qty_invoiced', 1)]:
            with self.subTest(field=field):
                original = getattr(self.row, field)
                setattr(self.row, field, value)
                with self.assertRaises(ValueError):
                    module.relocate_nonstock_draft_lines(self.lines, self.target)
                setattr(self.row, field, original)
        self.assertEqual(self.lines.writes, 0)

    def test_bad_inverse_rejected_before_write(self):
        self.requirement.odoo_purchase_line_id = False
        with self.assertRaisesRegex(ValueError, 'Materialzuordnung'):
            module.relocate_nonstock_draft_lines(self.lines, self.target)
        self.assertEqual(self.lines.writes, 0)

    def test_free_stock_and_sent_not_relocated(self):
        self.row.sab_free_stock_article_id = 1
        with self.assertRaises(ValueError):
            module.relocate_nonstock_draft_lines(self.lines, self.target)
        self.row.sab_free_stock_article_id = False
        self.source.state = 'sent'
        with self.assertRaises(ValueError):
            module.relocate_nonstock_draft_lines(self.lines, self.target)
        self.assertEqual(self.lines.writes, 0)

    def test_target_must_be_suite_draft(self):
        self.target.state = 'sent'
        with self.assertRaises(ValueError):
            module.relocate_nonstock_draft_lines(self.lines, self.target)
        self.assertEqual(self.lines.writes, 0)


if __name__ == '__main__':
    unittest.main()
