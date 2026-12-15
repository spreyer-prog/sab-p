"""Receipt history adapter regressions with ORM doubles, not Odoo integration.

Searches evaluate their domains against independent evidence. Elevated access
can count matching records only; fetching hidden records or writing raises.
"""
import importlib
from fractions import Fraction as F
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys
import unittest
from unittest.mock import patch


package = ModuleType('_sab_bound_receipt_adapter_test_models')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'models')]
sys.modules[package.__name__] = package
m = importlib.import_module(package.__name__ + '.sab_minimum_stock_bound_receipt_adapter')


class Record(SimpleNamespace):
    def ensure_one(self):
        return self

    def check_access(self, operation):
        if operation != 'read' or getattr(self, 'deny_read', False):
            raise PermissionError(operation)

    def _has_common_reference(self, other):
        return self.reference == other.reference

    def write(self, values):
        raise AssertionError('The history reader must not write business records')


class Records(list):
    @property
    def ids(self):
        return [row.id for row in self]

    def check_access(self, operation):
        for row in self:
            row.check_access(operation)

    def __or__(self, other):
        return Records({r.id: r for r in list(self) + list(other)}.values())

    def sorted(self, key):
        return Records(sorted(self, key=(lambda r: getattr(r, key)) if isinstance(key, str) else key))


def matches(row, domain):
    """Evaluate the conjunctive ORM domains supported by these fixtures."""
    for field, operator, expected in domain:
        value = row
        for part in field.split('.'):
            value = getattr(value, part) if value else False
        if isinstance(value, Record):
            value = value.id
        if isinstance(value, Records):
            value = value.ids
        if operator == 'child_of':
            acceptable = expected if isinstance(expected, (list, tuple)) else [expected]
            actual = [row.id] + getattr(row, 'ancestors', [])
            ok = bool(set(acceptable) & set(actual))
        elif operator == '=':
            ok = value == expected
        elif operator == '!=':
            ok = value != expected
        elif operator == 'in':
            ok = bool(set(value) & set(expected)) if isinstance(value, list) else value in expected
        elif operator == 'not in':
            ok = not (set(value) & set(expected)) if isinstance(value, list) else value not in expected
        else:
            raise AssertionError('Unsupported fixture domain operator: %s' % operator)
        if not ok:
            return False
    return True


class SearchModel:
    def __init__(self, rows):
        self.rows = rows
        self.contexts = []
        self.searches = []
        self.counts = []

    def with_context(self, **context):
        self.contexts.append(context)
        return self

    def search(self, domain, **options):
        self.searches.append(domain)
        return Records(sorted((r for r in self.rows if matches(r, domain)
                               and not getattr(r, 'hidden', False)), key=lambda r: r.id))

    def sudo(self):
        model = self

        class CountOnly:
            def search_count(self, domain):
                model.counts.append(domain)
                return sum(matches(r, domain) for r in model.rows)

            def search(self, *args, **kwargs):
                raise AssertionError('Elevated history record reads are forbidden')

        return CountOnly()

    def create(self, values):
        raise AssertionError('The history reader must not create records')


class Environment(dict):
    def __init__(self):
        super().__init__()
        self.companies = SimpleNamespace(ids=[1])
        self.context = {}


class TestBoundReceiptAdapter(unittest.TestCase):
    def setUp(self):
        self.env = Environment()
        self.company = Record(id=1)
        self.other_company = Record(id=2)
        self.root = Record(id=100, usage='internal', company_id=self.company, active=True)
        self.bin = Record(id=101, usage='internal', company_id=self.company,
                          active=True, ancestors=[100])
        self.vendor = Record(id=102, usage='supplier', company_id=False, active=True)
        self.unit = Record(id=200, factor=1, reference=200, active=True)
        self.box = Record(id=201, factor=6, reference=200, active=True)
        self.warehouse = Record(id=10, env=self.env, company_id=self.company,
                                active=True, reception_steps='one_step', lot_stock_id=self.root)
        self.product = Record(id=20, env=self.env, company_id=False, active=True,
                              is_storable=True, type='consu', uom_id=self.unit)
        self.incoming = Record(id=50, code='incoming', warehouse_id=self.warehouse,
                               company_id=self.company, active=True,
                               default_location_src_id=self.vendor,
                               default_location_dest_id=self.root)
        self.outgoing = Record(id=51, code='outgoing', warehouse_id=self.warehouse,
                               company_id=self.company, active=True,
                               default_location_src_id=self.root,
                               default_location_dest_id=self.vendor)
        self.incoming.return_picking_type_id = self.outgoing
        self.order = Record(id=30, env=self.env, state='purchase', company_id=self.company,
                            picking_type_id=self.incoming, dest_address_id=False)
        self.line = Record(id=40, env=self.env, order_id=self.order, company_id=self.company,
                           product_id=self.product, product_uom_id=self.unit,
                           product_qty=10, qty_received=0, qty_received_method='stock_moves',
                           display_type=False, move_ids=Records())
        self.moves = []
        self.env['stock.location'] = SearchModel([self.root, self.bin])
        self.env['stock.move'] = SearchModel(self.moves)

    def move(self, identity, state, quantity, *, actual=None, origin=False,
             linked=True, unit=None):
        returning = bool(origin)
        picking_type = self.outgoing if returning else self.incoming
        source, destination = ((self.bin, self.vendor) if returning else (self.vendor, self.bin))
        picking = Record(id=identity + 1000, state=state, company_id=self.company,
                         picking_type_id=picking_type, location_id=source,
                         location_dest_id=destination)
        record = Record(id=identity, env=self.env, state=state, company_id=self.company,
                        product_id=self.product, purchase_line_id=self.line if linked else False,
                        product_uom=unit or self.unit, product_uom_qty=quantity,
                        quantity=quantity if actual is None else actual,
                        location_id=source, location_dest_id=destination,
                        location_final_id=False, origin_returned_move_id=origin,
                        move_orig_ids=Records(), move_dest_ids=Records(),
                        returned_move_ids=Records(), picking_type_id=picking_type,
                        picking_id=picking, scrapped=False, to_refund=True,
                        scrap_id=False, restrict_partner_id=False,
                        move_line_ids=Records())
        self.moves.append(record)
        if linked:
            self.line.move_ids.append(record)
        if origin:
            origin.returned_move_ids.append(record)
            origin.move_dest_ids.append(record)
            record.move_orig_ids.append(origin)
        return record

    def read(self):
        return m.read_bound_native_receipt_history(self.warehouse, self.line)

    def assert_history(self, expected):
        result = self.read()
        self.assertEqual(tuple(result.scope), (1, 10, 20, 200))
        self.assertEqual((result.line_id, result.order_id), (40, 30))
        self.assertEqual(tuple(result.history), tuple(F(q) for q in expected))
        self.assertEqual([row.move_id for row in result.moves], sorted(r.id for r in self.moves))
        return result

    def test_partial_receipt_uses_done_quantity_and_actual_open_backorders(self):
        self.line.qty_received = 4
        self.move(80, 'done', 10, actual=4)
        self.move(81, 'assigned', 6, actual=2)
        self.assert_history((4, 0, 4, 6, 0, 0))

    def test_canceled_backorder_never_invents_replacement_supply(self):
        self.line.qty_received = 4
        self.move(80, 'done', 4)
        self.move(81, 'cancel', 6, actual=0)
        self.assert_history((4, 0, 4, 0, 6, 0))

    def test_done_line_is_history_not_future_supply(self):
        self.line.qty_received = 10
        self.order.state = 'done'
        self.move(80, 'done', 10)
        self.assert_history((10, 0, 10, 0, 0, 0))

    def test_linked_return_is_not_double_counted_when_discovered_twice(self):
        self.line.qty_received = 7
        original = self.move(80, 'done', 10)
        self.move(81, 'done', 3, origin=original)
        result = self.assert_history((10, 3, 7, 0, 3, 0))
        self.assertEqual(len(result.moves), 2)

    def test_unlinked_return_is_discovered_from_origin(self):
        self.line.qty_received = 7
        original = self.move(80, 'done', 10)
        self.move(81, 'done', 3, origin=original, linked=False)
        self.assert_history((10, 3, 7, 0, 3, 0))

    def test_commercially_unadjusted_return_blocks_diagnosis(self):
        self.line.qty_received = 10
        original = self.move(80, 'done', 10)
        self.move(81, 'done', 3, origin=original, linked=False)
        with self.assertRaises(ValueError):
            self.read()

    def test_return_and_real_replacement_are_distinct(self):
        self.line.qty_received = 7
        original = self.move(80, 'done', 10)
        self.move(81, 'done', 3, origin=original)
        self.move(82, 'confirmed', 3, actual=0)
        self.assert_history((10, 3, 7, 3, 0, 0))

    def test_return_type_can_fall_back_to_original_incoming_type(self):
        self.line.qty_received = 7
        self.incoming.return_picking_type_id = False
        original = self.move(80, 'done', 10)
        returned = self.move(81, 'done', 3, origin=original)
        returned.picking_type_id = returned.picking_id.picking_type_id = self.incoming
        self.assert_history((10, 3, 7, 0, 3, 0))

    def test_canceled_supplier_return_does_not_reduce_received_stock(self):
        self.line.qty_received = 10
        original = self.move(80, 'done', 10)
        self.move(81, 'cancel', 3, actual=0, origin=original)
        self.assert_history((10, 0, 10, 0, 0, 0))

    def test_nonunit_reference_factor_and_package_units(self):
        self.unit.factor = 2
        self.line.product_uom_id = self.box
        self.line.product_qty = 2
        self.line.qty_received = 1
        self.move(80, 'done', 2, actual=1, unit=self.box)
        self.move(81, 'confirmed', 1, unit=self.box)
        self.assert_history((3, 0, 3, 3, 0, 0))

    def test_exact_recovery_history_preserves_default_and_validates_actual_returns(self):
        self.box.factor = 250
        self.line.product_uom_id = self.box
        self.line.product_qty = self.line.qty_received = 1
        original = self.move(80, "done", 250)
        self.move(81, "done", 1, origin=original)
        with self.assertRaises(ValueError):
            self.read()
        # The independent commercial per-move verifier supplies the exact
        # physical amount; the complete-history reconciler still checks it.
        with patch.object(m, "_verified_recovery_reported_quantity", return_value=F(249)):
            result = m.read_bound_native_receipt_history(
                self.warehouse, self.line, exact_stock_quantity=True)
            self.assertEqual(tuple(result.history), (F(250), F(1), F(249), F(0), F(1), F(0)))
        with patch.object(m, "_verified_recovery_reported_quantity", return_value=F(248)):
            with self.assertRaises(ValueError):
                m.read_bound_native_receipt_history(self.warehouse, self.line, exact_stock_quantity=True)

    def test_hidden_return_blocks_without_reading_hidden_record(self):
        self.line.qty_received = 10
        original = self.move(80, 'done', 10)
        hidden = self.move(81, 'done', 3, origin=original, linked=False)
        hidden.hidden = hidden.deny_read = True
        with self.assertRaises(ValueError):
            self.read()

    def test_hidden_line_move_blocks_before_partial_result(self):
        self.move(80, 'confirmed', 10).hidden = True
        with self.assertRaises(ValueError):
            self.read()

    def test_hidden_stock_bin_blocks_complete_scope(self):
        self.move(80, 'confirmed', 10)
        self.bin.hidden = True
        with self.assertRaises(ValueError):
            self.read()

    def test_record_access_error_is_not_bypassed(self):
        self.move(80, 'confirmed', 10)
        self.line.deny_read = True
        with self.assertRaises(PermissionError):
            self.read()
        self.assertEqual(self.env['stock.move'].searches, [])

    def test_dated_accounting_context_cannot_mix_with_current_history(self):
        class GuardedLine(Record):
            def __getattribute__(self, name):
                if name == 'qty_received':
                    raise AssertionError('Do not read a context-sensitive receipt total')
                return super().__getattribute__(name)

        self.line.qty_received = 10
        self.line = GuardedLine(**vars(self.line))
        self.move(80, 'done', 10)
        self.env.context['accrual_entry_date'] = '2026-01-01'
        with self.assertRaises(ValueError):
            self.read()
        for model in self.env.values():
            self.assertEqual(model.searches, [])
            self.assertEqual(model.counts, [])

    def test_unauthorized_company_and_different_environment_are_rejected(self):
        self.env.companies.ids = [2]
        with self.assertRaises(ValueError):
            self.read()
        self.env.companies.ids = [1]
        self.line.env = Environment()
        with self.assertRaises(ValueError):
            self.read()

    def test_foreign_move_company_or_product_blocks(self):
        row = self.move(80, 'confirmed', 10)
        row.company_id = self.other_company
        with self.assertRaises(ValueError):
            self.read()
        row.company_id = self.company
        row.product_id = Record(id=999)
        with self.assertRaises(ValueError):
            self.read()

    def test_foreign_purchase_link_on_return_blocks(self):
        self.line.qty_received = 7
        original = self.move(80, 'done', 10)
        row = self.move(81, 'done', 3, origin=original, linked=False)
        row.purchase_line_id = Record(id=999)
        with self.assertRaises(ValueError):
            self.read()

    def test_foreign_internal_destination_is_not_this_warehouse(self):
        row = self.move(80, 'confirmed', 10)
        row.location_dest_id = Record(id=999, usage='internal', company_id=self.company)
        with self.assertRaises(ValueError):
            self.read()

    def test_unfinished_return_and_return_of_return_block(self):
        self.line.qty_received = 10
        original = self.move(80, 'done', 10)
        returned = self.move(81, 'assigned', 3, origin=original, linked=False)
        with self.assertRaises(ValueError):
            self.read()
        returned.state = returned.picking_id.state = 'done'
        self.line.qty_received = 7
        self.move(82, 'done', 1, origin=returned, linked=False)
        with self.assertRaises(ValueError):
            self.read()

    def test_multistep_or_chained_receipt_blocks(self):
        row = self.move(80, 'confirmed', 10)
        self.warehouse.reception_steps = 'two_steps'
        with self.assertRaises(ValueError):
            self.read()
        self.warehouse.reception_steps = 'one_step'
        chain = self.move(81, 'confirmed', 10, linked=False)
        chain.location_id = self.bin
        chain.move_orig_ids = Records([row])
        row.move_dest_ids = Records([chain])
        with self.assertRaises(ValueError):
            self.read()

    def test_hidden_route_chain_is_detected_by_complete_reverse_search(self):
        original = self.move(80, 'confirmed', 10)
        chain = self.move(81, 'confirmed', 10, linked=False)
        chain.location_id = self.bin
        chain.move_orig_ids = Records([original])
        chain.hidden = chain.deny_read = True
        # The current user's relational view cannot show the hidden edge.
        original.move_dest_ids = Records()
        with self.assertRaises(ValueError):
            self.read()

    def test_consignment_or_scrap_move_requires_separate_reconciliation(self):
        row = self.move(80, 'confirmed', 10)
        for field in ('restrict_partner_id', 'scrap_id'):
            setattr(row, field, Record(id=999))
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.read()
            setattr(row, field, False)

    def test_unconfirmed_order_and_manual_receipts_are_rejected(self):
        self.move(80, 'confirmed', 10)
        for state in ('draft', 'sent', 'to approve', 'cancel'):
            self.order.state = state
            with self.subTest(state=state), self.assertRaises(ValueError):
                self.read()
        self.order.state = 'purchase'
        self.line.qty_received_method = 'manual'
        with self.assertRaises(ValueError):
            self.read()

    def test_incompatible_unit_and_invalid_factors_are_rejected(self):
        row = self.move(80, 'confirmed', 10, unit=self.box)
        self.box.reference = 999
        with self.assertRaises(ValueError):
            self.read()
        self.box.reference = 200
        for factor in (0, -1):
            self.box.factor = factor
            with self.subTest(factor=factor), self.assertRaises(ValueError):
                self.read()
        self.box.factor = 6
        row.product_uom_qty = -1
        with self.assertRaises(ValueError):
            self.read()


if __name__ == '__main__':
    unittest.main(verbosity=2)
