import json
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "models"))
from sab_purchase_signal_group_labels import group_quantity_labels


class TestGroupLabels(unittest.TestCase):
    def key(self, maximum, total):
        return json.dumps(['sab-purchase-signal-group-v1', [1, 2, 3], [], [], 4, 'yellow',
                           'purchasing_manager', maximum, total, []])

    def test_exact_total_and_limit(self):
        self.assertEqual(group_quantity_labels(self.key([10, 1], [21, 2]), 'Stk'),
                         {'quantity_label': '21/2 Stk', 'maximum_label': '10 Stk'})

    def test_no_limit(self):
        self.assertEqual(group_quantity_labels(self.key(None, [12, 1]), 'Stk'),
                         {'quantity_label': '12 Stk', 'maximum_label': False})

    def test_invalid_ratios(self):
        for total in ([0, 1], [1, 0], [True, 1], [1.5, 1]):
            with self.assertRaises(ValueError):
                group_quantity_labels(self.key([1, 1], total), 'Stk')

    def test_invalid_version(self):
        with self.assertRaises(ValueError):
            group_quantity_labels('["legacy"]', 'Stk')


if __name__ == '__main__':
    unittest.main(verbosity=2)
