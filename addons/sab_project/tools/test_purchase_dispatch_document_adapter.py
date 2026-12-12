"""Odoo field mapping and locked snapshot contract; no real ORM/database."""
import ast
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock


models = Path(__file__).resolve().parents[1] / 'models'
spec = spec_from_file_location('dispatch_document_adapter', models / 'sab_purchase_dispatch_document.py')
module = module_from_spec(spec)
spec.loader.exec_module(module)


def rel(id=False):
    return NS(id=id)


def fixture():
    date = datetime(2026, 12, 10, 8, 15, 2)
    order = NS(id=2, ensure_one=Mock(), company_id=rel(1), partner_id=rel(3),
               currency_id=rel(4), payment_term_id=rel(5), dest_address_id=rel(6),
               picking_type_id=rel(7), incoterm_id=rel(8), fiscal_position_id=rel(),
               name='P002', partner_ref=False, origin='A26', date_order=date,
               date_planned=False, note='<p>Lieferhinweis</p>', incoterm_location='Köln')
    line = NS(id=11, order_id=order, sequence=10, display_type=False,
              product_id=rel(12), product_uom_id=rel(13), name='Kupfer', product_qty=2.0,
              price_unit=12.34567, discount=1.5, date_planned=date, tax_ids=NS(ids=[14, 15]))
    note = NS(id=16, order_id=order, sequence=20, display_type='line_note',
              product_id=rel(), product_uom_id=rel(), name='Hinweis', product_qty=0.0,
              price_unit=0.0, discount=0.0, date_planned=False, tax_ids=NS(ids=[]))
    return order, line, note


class TestDocumentAdapter(unittest.TestCase):
    def test_exact_native_mapping(self):
        order, line, note = fixture()
        date = '2026-12-10 08:15:02.000000'
        header = dict(company_id=1, order_id=2, partner_id=3, currency_id=4,
                      payment_term_id=5, destination_id=6, picking_type_id=7,
                      incoterm_id=8, fiscal_position_id=None, name='P002', partner_ref='',
                      origin='A26', date_order=date, date_planned='',
                      notes='<p>Lieferhinweis</p>', incoterm_location='Köln')
        rows = [dict(line_id=11, sequence=10, display_type='', product_id=12, uom_id=13,
                     name='Kupfer', quantity=2, price_unit=12.34567, discount=1.5,
                     date_planned=date, tax_ids=[14, 15]),
                dict(line_id=16, sequence=20, display_type='line_note', product_id=None,
                     uom_id=None, name='Hinweis', quantity=0, price_unit=0, discount=0,
                     date_planned='', tax_ids=[])]
        self.assertEqual(module.dispatch_document_digest_from_order(order, [note, line]),
                         module.dispatch_document_digest(header, rows))

    def test_price_note_and_header_changes(self):
        order, line, note = fixture()
        digest = lambda: module.dispatch_document_digest_from_order(order, [line, note])
        initial = digest()
        line.price_unit += 0.00001
        price_changed = digest()
        self.assertNotEqual(initial, price_changed)
        note.name = 'Neuer Hinweis'
        note_changed = digest()
        self.assertNotEqual(price_changed, note_changed)
        order.partner_id = rel(99)
        self.assertNotEqual(note_changed, digest())

    def test_invalid_or_missing_data_not_silently_substituted(self):
        order, line, note = fixture()
        line.order_id = rel(99)
        with self.assertRaises(ValueError):
            module.dispatch_document_digest_from_order(order, [line])
        line.order_id = order
        order.date_order = order.date_order.replace(tzinfo=timezone.utc)
        with self.assertRaises(ValueError):
            module.dispatch_document_digest_from_order(order, [line])
        order.date_order = False
        del order.note
        with self.assertRaises(AttributeError):
            module.dispatch_document_digest_from_order(order, [line])


class AccessError(Exception):
    pass


class ValidationError(Exception):
    pass


class LockNotAvailable(Exception):
    pass


class Lines(list):
    def check_access(self, mode):
        assert mode == 'read'

    def _sab_locked_signal_scopes(self):
        pass

    def filtered(self, predicate):
        return Lines(row for row in self if predicate(row))


class TestCombinedSnapshot(unittest.TestCase):
    def setUp(self):
        path = models / 'sab_purchase_signal_order_membership.py'
        cls = next(node for node in ast.parse(path.read_text()).body
                   if isinstance(node, ast.ClassDef) and node.name == 'PurchaseOrderSignalMembership')
        names = ('_sab_locked_signal_group_snapshot', '_sab_locked_dispatch_document_snapshot',
                 '_sab_locked_dispatch_signal_snapshot')
        methods = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in names]
        order, line, note = fixture()
        self.rows = ((11, 2), (16, 2))
        self.lock = Mock(return_value=self.rows)
        self.inside = False
        self.lines = Lines([line, note])
        self.adapt = Mock(side_effect=self.document)
        ns = dict(AccessError=AccessError, ValidationError=ValidationError, LockNotAvailable=LockNotAvailable,
                  lock_order_line_membership=self.lock, signal_member_from_line=lambda row: NS(demand=row.id),
                  aggregate_signal_demand=lambda rows: list(rows), group_approval_keys=lambda members: {'key': 1},
                  dispatch_signal_digest=lambda *a, **k: 'signal', dispatch_document_digest_from_order=self.adapt)
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), ns)
        class Order:
            pass
        for name in names:
            setattr(Order, name, ns[name])
        self.order = Order()
        self.order.__dict__.update(vars(order), ids=[2], check_access=Mock(),
                                   sab_purchase_order_revision=1, sab_purchase_membership_revision=2)
        env = type('Env', (), {'__getitem__': lambda env, name: NS(browse=lambda ids: self.lines)})()
        env.companies = [order.company_id]
        env.cr = NS(savepoint=self.savepoint)
        env.flush_all = Mock()
        env.invalidate_all = Mock()
        self.order.env = env

    @contextmanager
    def savepoint(self, *, flush):
        self.inside = True
        try:
            yield
        finally:
            self.inside = False

    def document(self, order, lines):
        self.assertTrue(self.inside)
        self.assertEqual(self.lock.call_count, 2)
        self.assertEqual(list(lines), list(self.lines))
        return module.dispatch_document_digest_from_order(order, lines)

    def test_combined_snapshot_inside_same_scope_and_includes_display_lines(self):
        result = self.order._sab_locked_dispatch_document_snapshot()
        self.assertEqual(result[:2], ({'key': 1}, 'signal'))
        self.assertEqual(result[2], module.dispatch_document_digest_from_order(self.order, self.lines))
        self.adapt.assert_called_once()
        self.assertEqual(self.order.env.invalidate_all.call_count, 2)

    def test_existing_contract_does_not_read_commercial_fields(self):
        self.assertEqual(self.order._sab_locked_dispatch_signal_snapshot(), ({'key': 1}, 'signal'))
        self.adapt.assert_not_called()

    def test_changed_membership_stops_before_document(self):
        self.lock.side_effect = [self.rows, ((11, 2),)]
        with self.assertRaises(ValidationError):
            self.order._sab_locked_dispatch_document_snapshot()
        self.adapt.assert_not_called()

    def test_document_value_error_is_validation_error(self):
        self.adapt.side_effect = ValueError('invalid document')
        with self.assertRaisesRegex(ValidationError, 'invalid document'):
            self.order._sab_locked_dispatch_document_snapshot()


if __name__ == '__main__':
    unittest.main(verbosity=2)
