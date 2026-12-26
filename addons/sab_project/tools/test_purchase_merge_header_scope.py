"""Isolated checks of the native supplier merge's actual grouping helpers."""
import ast
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_purchase_bulk_and_merge.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
NSPACE = {}
exec(compile(ast.Module(body=[node for node in TREE.body if isinstance(node, ast.FunctionDef)
                            and node.name in ('_sab_merge_header_fields', '_sab_merge_group_key')],
                        type_ignores=[]), str(SOURCE), 'exec'), NSPACE)
key = NSPACE['_sab_merge_group_key']


def order(identity, **overrides):
    fields = dict(partner_id=NS(id=1), company_id=NS(id=2), currency_id=NS(id=3),
                  picking_type_id=NS(id=4), sab_supplier_id=NS(id=5),
                  user_id=NS(id=6), priority='0', receipt_reminder_email=False,
                  reminder_date_before_receipt=2, note=False)
    lines = overrides.pop('order_line', [NS(display_type=False)])
    fields.update(overrides)
    return NS(id=identity, _fields=dict.fromkeys(fields), order_line=lines, **fields)


class HeaderScopeTests(unittest.TestCase):
    def test_equal_ordinary_drafts_still_group(self):
        self.assertEqual(key(order(1)), key(order(2)))

    def test_different_buyer_priority_and_reminders_do_not_group(self):
        for field, value in (('user_id', NS(id=8)), ('priority', '1'),
                             ('receipt_reminder_email', True),
                             ('reminder_date_before_receipt', 5)):
            with self.subTest(field=field):
                self.assertNotEqual(key(order(1)), key(order(2, **{field: value})))

    def test_equal_enabled_reminder_policy_still_groups(self):
        self.assertEqual(key(order(1, receipt_reminder_email=True, reminder_date_before_receipt=5)),
                         key(order(2, receipt_reminder_email=True, reminder_date_before_receipt=5)))

    def test_sections_subsections_and_notes_keep_the_document_intact(self):
        for kind in ('line_section', 'line_subsection', 'line_note'):
            with self.subTest(kind=kind):
                lines = [NS(display_type=kind), NS(display_type=False)]
                left = order(1, order_line=lines)
                right = order(2, order_line=lines)
                self.assertNotEqual(key(left), key(right))
                self.assertNotEqual(key(left), key(order(3)))
                self.assertEqual(key(left), key(left))

    def test_mixed_selection_still_groups_compatible_plain_drafts(self):
        orders = [order(1), order(2, priority='1'), order(3),
                  order(4, order_line=[NS(display_type='line_note')]),
                  order(5, order_line=[NS(display_type='line_note')])]
        grouped = defaultdict(list)
        for row in orders:
            grouped[key(row)].append(row.id)
        self.assertEqual(list(grouped.values()), [[1, 3], [2], [4], [5]])


if __name__ == '__main__':
    unittest.main()
