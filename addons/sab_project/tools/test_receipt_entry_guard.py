"""Isolated checks for the server-owned receipt review boundary."""
import unittest
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS

G = run_path(str(Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_entry_guard.py'))
create_reviewed_entry = G['create_reviewed_entry']
assert_review_creation = G['assert_review_creation']
assert_header_edit = G['assert_header_edit']
receipt_document_values = G['receipt_document_values']
receipt_rejection_values = G['receipt_rejection_values']
assert_line_edit = G['assert_line_edit']


class Model:
    def __init__(self, cr, uid=1):
        self.env = NS(cr=cr, uid=uid, context={'sab_receipt_entry_review_creation': True})

    def create(self, vals):
        assert_review_creation(self)
        assert_review_creation(Model(self.env.cr, self.env.uid))
        return vals


class TestReceiptEntryGuard(unittest.TestCase):
    def setUp(self):
        self.model = Model(object())

    def test_direct_creation_denied_even_with_context(self):
        with self.assertRaises(ValueError):
            self.model.create({'snapshot': []})

    def test_review_factory_and_nested_creation(self):
        self.assertEqual(create_reviewed_entry(self.model, {'snapshot': [1]}), {'snapshot': [1]})
        with self.assertRaises(ValueError):
            assert_review_creation(self.model)

    def test_scope_not_inherited_by_other_cursor_or_user(self):
        def create(vals):
            for foreign in (Model(object()), Model(self.model.env.cr, 2)):
                with self.assertRaises(ValueError):
                    assert_review_creation(foreign)
            assert_review_creation(self.model)
            return vals
        self.model.create = create
        create_reviewed_entry(self.model, {})

    def test_creation_failure_resets_scope(self):
        def fail(vals):
            assert_review_creation(self.model)
            raise RuntimeError('synthetic failure')
        self.model.create = fail
        with self.assertRaises(RuntimeError):
            create_reviewed_entry(self.model, {})
        with self.assertRaises(ValueError):
            assert_review_creation(self.model)

    def test_header_identity_cannot_be_replaced(self):
        for field in ('snapshot', 'order_id', 'picking_id', 'group_compatible', 'superseded'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                assert_header_edit({field: False})

    def test_header_normal_edit(self):
        assert_header_edit({'delivery_note': 'SYN-123', 'delivery_date': '2026-12-21'})
        assert_header_edit({'line_ids': [(1, 8, {'delivery_qty': 2}), [1, 9, {'confirm_overdelivery': True}]]}, [8, 9])
        assert_header_edit({'line_ids': []}, [8, 9])

    def test_receipt_document_and_discrepancy(self):
        assert_header_edit({'delivery_file': b'YWJj', 'delivery_filename': 'scan.pdf',
                            'discrepancy_note': 'beschädigt'})
        values = receipt_document_values(' 123 ', '2026-12-24', b'YWJj',
                                         'C:\\fakepath\\scan.pdf', ' beschädigt ')
        self.assertEqual(values['sab_supplier_delivery_note_number'], '123')
        self.assertEqual(values['sab_supplier_delivery_note_file'], b'YWJj')
        self.assertEqual(values['sab_supplier_delivery_note_filename'], 'scan.pdf')
        self.assertEqual(values['sab_supplier_receipt_discrepancy'], 'beschädigt')
        self.assertEqual(receipt_document_values('123', '2026-12-24', False, 'old', ' '),
                         {'sab_supplier_delivery_note_number': '123',
                          'sab_supplier_delivery_note_date': '2026-12-24'})
        for invalid in ('!', '123', True, b'%%%%'):
            with self.subTest(data=invalid), self.assertRaises(ValueError):
                receipt_document_values('123', '2026-12-24', invalid, 'scan.pdf', None)
        with self.assertRaises(ValueError):
            receipt_document_values('123', '2026-12-24', b'YWJj', 'bad\nname', None)

    def test_rejection_requires_zero_quantities_and_reason(self):
        result = receipt_rejection_values([(1, 0), (2, 0)], ' REJECT-1 ', '2026-12-24',
                                          b'YWJj', 'scan.pdf', ' Falsche Ware ')
        self.assertEqual(result['sab_supplier_delivery_note_number'], 'REJECT-1')
        self.assertEqual(result['sab_supplier_receipt_discrepancy'], 'Falsche Ware')
        self.assertEqual(result['sab_supplier_delivery_note_file'], b'YWJj')
        for entries in ([], [(1, 1)], [(1, -1)], [(1, 0.00001)], [(1, float('nan'))],
                        [(1, 0), (2, float('inf'))]):
            with self.subTest(entries=entries), self.assertRaisesRegex(ValueError, 'exakt 0'):
                receipt_rejection_values(entries, 'R', '2026-12-24', False, None, 'Grund')
        with self.assertRaisesRegex(ValueError, 'Begründung'):
            receipt_rejection_values([(1, 0)], 'R', '2026-12-24', False, None, ' ')
        with self.assertRaisesRegex(ValueError, 'Lieferscheinnummer'):
            receipt_rejection_values([(1, 0)], '', '2026-12-24', False, None, 'Grund')
        with self.assertRaisesRegex(ValueError, 'Lieferscheindatei'):
            receipt_rejection_values([(1, 0)], 'R', '2026-12-24', b'%%%%', 'scan.pdf', 'Grund')

    def test_line_identity_cannot_be_replaced(self):
        for field in ('wizard_id', 'purchase_line_id', 'member_line_ids', 'open_member_count', 'allocation_label',
                      'product_id', 'uom_id', 'ordered_qty', 'received_qty', 'open_qty', 'is_open'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                assert_line_edit({field: False})

    def test_line_normal_skip_and_restore(self):
        assert_line_edit({'delivery_qty': 0, 'is_skipped': True, 'previous_delivery_qty': 2, 'confirm_overdelivery': False})
        assert_line_edit({'delivery_qty': 2, 'is_skipped': False, 'previous_delivery_qty': 0, 'confirm_overdelivery': False})

    def test_no_membership_change_by_command(self):
        for command in [(0, 0, {}), (2, 8, 0), (3, 8, 0), (4, 8, 0), (5, 0, 0), (6, 0, [8, 9]), (1, 10, {'delivery_qty': 1}), (1, 8, {'open_qty': 0})]:
            with self.subTest(command=command), self.assertRaises(ValueError):
                assert_header_edit({'line_ids': [command]}, [8, 9])
        for value in (False, None, {}, 1, "bad"):
            with self.assertRaises(ValueError):
                assert_header_edit({'line_ids': value}, [8, 9])

    def test_duplicate_updates_rejected(self):
        with self.assertRaises(ValueError):
            assert_header_edit({'line_ids': [(1, 8, {'delivery_qty': 2}), (1, 8, {'delivery_qty': 3})]}, [8])


if __name__ == '__main__':
    unittest.main()
