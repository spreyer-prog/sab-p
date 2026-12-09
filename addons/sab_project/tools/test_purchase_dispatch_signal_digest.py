"""Pure dispatch signal snapshot regression; no ORM or mail delivery."""
from importlib import import_module
from pathlib import Path
import sys
from types import ModuleType
import unittest

package = ModuleType('_sab_dispatch_signal_digest_test')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
module = import_module(package.__name__ + '.sab_purchase_signal_group_key')


def member(line=1, product=3, signal='green', qty='2', **stamps):
    demand = module.SignalDemand(1, 2, line, product, 4, signal, '10', qty)
    fields = dict(demand=demand, order_uom_id=4, quantity=qty, rule_revision=1,
                  line_revision=1, order_revision=1, membership_revision=1,
                  order_uom_chain=((4, 1),), reference_uom_chain=((4, 1),))
    return module.SignalMember(**{**fields, **stamps})


def digest(members, **stamps):
    header = dict(company_id=1, order_id=2, order_revision=1, membership_revision=1)
    return module.dispatch_signal_digest(members, **{**header, **stamps})


class DispatchSignalDigestTests(unittest.TestCase):
    def test_ungated_changes_are_visible_even_when_approval_keys_empty(self):
        for signal in ('green', 'yellow'):
            a, b = member(signal=signal), member(signal=signal, qty='3')
            self.assertEqual(module.group_approval_keys([a]), {})
            self.assertEqual(module.group_approval_keys([b]), {})
            self.assertNotEqual(digest([a]), digest([b]))
            self.assertNotEqual(digest([a]), digest([a._replace(line_revision=2)]))
            self.assertNotEqual(digest([a]), digest([a._replace(rule_revision=2)]))

    def test_canonical_order_and_numeric_representation(self):
        a, b = member(), member(2, 8, 'red')
        self.assertEqual(digest([a, b]), digest([b, member(qty='2.000')]))
        self.assertRegex(digest([a, b]), r'^[0-9a-f]{64}$')
        self.assertNotEqual(digest([a, b]), digest([a]))

    def test_rule_and_unit_changes_are_visible(self):
        a = member(signal='yellow')
        for changed in (a._replace(demand=a.demand._replace(maximum='11')),
                        a._replace(demand=a.demand._replace(signal='red')),
                        a._replace(order_uom_chain=((4, 2),), reference_uom_chain=((4, 2),))):
            self.assertNotEqual(digest([a]), digest([changed]))

    def test_empty_scope_retains_header_identity_and_revisions(self):
        original = digest([])
        for stamps in (dict(company_id=9), dict(order_id=9), dict(order_revision=2),
                       dict(membership_revision=2)):
            self.assertNotEqual(original, digest([], **stamps))
        self.assertNotEqual(digest([member()]), digest([]))
        self.assertNotEqual(digest([member()]), digest([member(membership_revision=2)], membership_revision=2))

    def test_inconsistent_scope_fails_closed(self):
        a = member()
        for rows, stamps in (([a, a], {}), ([a], dict(order_id=3)),
                             ([a], dict(company_id=3)), ([a], dict(order_revision=2)),
                             ([a], dict(membership_revision=2)), ([], dict(order_id=True)),
                             ([a._replace(line_revision=0)], {}), ([a._replace(quantity='NaN')], {})):
            with self.subTest(rows=rows, stamps=stamps), self.assertRaises(ValueError):
                digest(rows, **stamps)

    def test_existing_approval_key_format_unchanged(self):
        red = member(signal='red')
        self.assertEqual(module.group_approval_keys([red]), {(1, 2, 3): ('management',
            '["sab-purchase-signal-group-v1",[1,2,3],[1,1],[1,[[4,1]]],4,"red","management",null,[2,1],[[1,1,4,[2,1],[2,1],[[4,1]]]]]')})


if __name__ == '__main__':
    unittest.main(verbosity=2)
