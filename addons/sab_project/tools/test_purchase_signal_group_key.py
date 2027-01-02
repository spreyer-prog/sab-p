"""Isolated group key tests: no ORM, SQL or approval side effects."""
from decimal import localcontext
from importlib import import_module
from pathlib import Path
import sys
from types import ModuleType
import unittest


package = ModuleType('_sab_signal_group_test')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
module = import_module(package.__name__ + '.sab_purchase_signal_group_key')
SignalMember = module.SignalMember
SignalDemand = module.SignalDemand
keys = module.group_approval_keys


def member(line=1, ref_quantity='6', **changes):
    row = SignalDemand(1, 2, line, 3, 4, 'yellow', '10', ref_quantity)
    values = dict(demand=row, order_uom_id=4, quantity=ref_quantity, rule_revision=1,
                  line_revision=1, order_revision=1, membership_revision=1,
                  order_uom_chain=((4, 1),), reference_uom_chain=((4, 1),))
    return SignalMember(**{**values, **changes})


class TestSignalGroupKey(unittest.TestCase):
    def test_split_group_and_canonical_key(self):
        a, b = member(1), member(2)
        original = keys([a, b])
        self.assertEqual(original, keys([b, a]))
        self.assertEqual(original, keys([member(1, '6.000'), b]))
        self.assertEqual(original[(1, 2, 3)][0], 'purchasing_manager')
        self.assertIn('sab-purchase-signal-group-v1', original[(1, 2, 3)][1])
        self.assertEqual(keys([a, member(2, '4')]), {})
        self.assertEqual(keys([a]), {})

    def test_same_total_changed_distribution_or_member_invalidates(self):
        original = keys([member(1), member(2)])
        self.assertNotEqual(original, keys([member(1, '5'), member(2, '7')]))
        self.assertNotEqual(original, keys([member(1), member(3)]))
        self.assertNotEqual(original, keys([member(1), member(2), member(3, '1')]))

    def test_restored_values_do_not_revive_key(self):
        original = keys([member(1), member(2)])
        for change in ('membership_revision', 'order_revision', 'rule_revision'):
            with self.subTest(change=change):
                self.assertNotEqual(original, keys([member(1, **{change: 3}), member(2, **{change: 3})]))
        self.assertNotEqual(original, keys([member(1, line_revision=3), member(2)]))
        self.assertNotEqual(original, keys([member(1, order_uom_chain=((4, 3),), reference_uom_chain=((4, 3),)),
                                            member(2, order_uom_chain=((4, 3),), reference_uom_chain=((4, 3),))]))

    def test_mixed_units_and_exact_quantities(self):
        pack = member(2, '6', quantity='1', order_uom_id=5, order_uom_chain=((5, 1), (4, 1)))
        original = keys([member(1), pack])
        self.assertNotEqual(original, keys([member(1), pack._replace(order_uom_chain=((5, 2), (4, 1)))]))
        with localcontext() as context:
            context.prec = 2
            self.assertNotEqual(keys([member(1, '6.000000000000000001'), pack]), original)

    def test_inconsistent_revisions_fail_closed(self):
        for second in (member(1), member(2, rule_revision=2), member(2, order_revision=2),
                       member(2, membership_revision=2), member(2, line_revision=0),
                       member(2, quantity='NaN'), member(2, order_uom_chain=((4, 2),)),
                       member(2, order_uom_chain=((4, 1), (4, 1))),
                       member(2, order_uom_id=5, order_uom_chain=((5, 1),))):
            with self.subTest(second=second), self.assertRaises(ValueError):
                keys([member(1), second])

    def test_role_and_order_separation(self):
        red = member(1)._replace(demand=member(1).demand._replace(signal='red', maximum=None))
        other = member(2)._replace(demand=member(2).demand._replace(order_id=9))
        self.assertEqual(keys([red, other])[(1, 2, 3)][0], 'management')
        self.assertNotIn((1, 9, 3), keys([red, other]))
        self.assertEqual(keys([]), {})


if __name__ == '__main__':
    unittest.main(verbosity=2)
