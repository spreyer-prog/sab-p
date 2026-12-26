import unittest
from pathlib import Path
from runpy import run_path

source = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_skip_history.py'
functions = run_path(str(source))
normalize_skip_history = functions['normalize_skip_history']
undo_skip_selection = functions['undo_skip_selection']


class TestReceiptSkipHistory(unittest.TestCase):
    def test_group_skip_then_split_is_one_undo(self):
        self.assertEqual(normalize_skip_history([[10, 11], [12]], {7: [10], 8: [11], 9: [12]}), [[10, 11], [12]])
        self.assertEqual(undo_skip_selection([[10, 11]], {7: [10], 8: [11]}), ([7, 8], False))

    def test_independent_skips_then_group_require_split(self):
        self.assertEqual(undo_skip_selection([[10], [11]], {7: [10, 11]}), ([7], True))
        self.assertEqual(undo_skip_selection([[10], [11]], {8: [10], 9: [11]}), ([9], False))

    def test_direct_restore_prunes_only_actual_members(self):
        self.assertEqual(normalize_skip_history([[10, 11], [12]], {8: [11], 9: [12]}), [[11], [12]])

    def test_legacy_and_duplicate_batches(self):
        self.assertEqual(normalize_skip_history([7, [10, 11], [11]], {7: [10], 8: [11]}), [[10], [11]])
        self.assertEqual(normalize_skip_history([999], {7: [10]}), [])

    def test_untracked_does_not_invent_chronology(self):
        self.assertEqual(undo_skip_selection([], {7: [10]}), ([], False))

    def test_invalid_items_not_restored(self):
        self.assertEqual(normalize_skip_history([None, {}, [False, '10', 10, 99]], {7: [10]}), [[10]])


if __name__ == '__main__':
    unittest.main()
