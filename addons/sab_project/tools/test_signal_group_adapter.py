import ast
from collections import namedtuple
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

SignalDemand = namedtuple('SignalDemand', 'company_id order_id line_id product_id reference_uom_id signal maximum reference_quantity')
SignalMember = namedtuple('SignalMember', 'demand order_uom_id quantity rule_revision line_revision order_revision membership_revision order_uom_chain reference_uom_chain')
path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_signal_order_membership.py'
tree = ast.parse(path.read_text())
namespace = dict(Decimal=Decimal, InvalidOperation=InvalidOperation, Fraction=Fraction,
                 SignalDemand=SignalDemand, SignalMember=SignalMember)
exec(compile(ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)
     and node.name in ('exact_reference_quantity', 'signal_member_from_line')], type_ignores=[]), str(path), 'exec'), namespace)
adapt = namespace['signal_member_from_line']


def line():
    target = NS(id=4, factor=1, _sab_signal_revision_chain=lambda: ((4, 7),))
    source = NS(id=5, factor=6, _sab_signal_revision_chain=lambda: ((5, 8), (4, 7)))
    return NS(id=3, product_qty=2, product_uom_id=source, sab_purchase_line_revision=11,
              order_id=NS(id=2, company_id=NS(id=1), sab_purchase_order_revision=12,
                          sab_purchase_membership_revision=13),
              product_id=NS(id=6, uom_id=target, product_tmpl_id=NS(sab_purchase_signal='yellow',
                  sab_purchase_max_quantity=10, sab_purchase_rule_revision=14)))


class TestAdapter(unittest.TestCase):
    def test_exact_member_fields(self):
        member = adapt(line())
        self.assertEqual(member, SignalMember(SignalDemand(1, 2, 3, 6, 4, 'yellow', 10, Fraction(12)),
                         5, 2, 14, 11, 12, 13, ((5, 8), (4, 7)), ((4, 7),)))

    def test_membership_restoration_revision(self):
        row = line()
        before = adapt(row)
        row.order_id.sab_purchase_membership_revision += 2
        after = adapt(row)
        self.assertEqual(before.demand, after.demand)
        self.assertEqual(after.membership_revision, 15)
        self.assertNotEqual(before, after)

    def test_invalid_quantity(self):
        row = line()
        row.product_qty = 0
        with self.assertRaises(ValueError):
            adapt(row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
