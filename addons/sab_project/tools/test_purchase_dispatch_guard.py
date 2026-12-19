"""Exercise the real dispatch methods against isolated recordset doubles."""
import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import unittest
import sys


class AccessError(Exception):
    pass


class ValidationError(Exception):
    pass


class Base:
    def action_rfq_send(self):
        self.calls.append('open')
        return 'open'

    def print_quotation(self):
        self.calls.append('print')
        return 'print'

    def _action_send_mail_comment(self, res_ids):
        self.calls.append(('comment', res_ids))
        return 'comment'

    def _action_send_mail_mass_mail(self, res_ids, auto_commit=False):
        self.calls.append(('mass', res_ids, auto_commit))
        return 'mass'


odoo = ModuleType('odoo')
odoo.models = SimpleNamespace(Model=Base, TransientModel=Base)
exceptions = ModuleType('odoo.exceptions')
exceptions.AccessError = AccessError
exceptions.ValidationError = ValidationError
path = Path(__file__).resolve().parents[1] / 'models/sab_odoo_purchase_action_security.py'
spec = importlib.util.spec_from_file_location('sab_dispatch_test_model', path)
module = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'odoo': odoo, 'odoo.exceptions': exceptions}):
    spec.loader.exec_module(module)


class Orders(module.PurchaseOrderSabActionSecurity):
    def __init__(self, rows=(), calls=None, role=True):
        self.rows = tuple(rows)
        self.calls = [] if calls is None else calls
        self.role = role

    def __bool__(self):
        return bool(self.rows)

    def filtered(self, condition):
        if isinstance(condition, str):
            field = condition
            condition = lambda row: getattr(row, field)
        return Orders([row for row in self.rows if condition(row)], self.calls, self.role)

    def browse(self, ids):
        return self.filtered(lambda row: row.id in ids)

    def check_access(self, mode):
        self.calls.append(('access', mode))

    def _sab_check_purchase_action_user(self):
        self.calls.append('role')
        if not self.role:
            raise AccessError('role')

    def _sab_assert_signal_group_approvals(self):
        self.calls.append(('gate', [row.id for row in self.rows]))
        if any(not row.approved for row in self.rows):
            raise ValidationError('approval')


    def _sab_check_bound_purchase_sources(self):
        self.calls.append(('source', [row.id for row in self.rows]))
        if any(not row.source_valid for row in self.rows):
            raise ValidationError('source')


class Composer(module.MailComposeSabPurchaseDispatch):
    def __init__(self, orders, model='purchase.order'):
        self.model = model
        model_recordset = Orders((), orders.calls, orders.role)
        model_recordset.browse = orders.browse
        self.env = {'purchase.order': model_recordset}
        self.calls = orders.calls

    def ensure_one(self):
        pass


def row(id=1, suite=True, state='draft', approved=False, source_valid=True):
    return SimpleNamespace(id=id, sab_is_suite_order=suite, state=state,
                           approved=approved, source_valid=source_valid)


class DispatchTests(unittest.TestCase):
    def test_open_and_print_block_before_native_action(self):
        for action in ('action_rfq_send', 'print_quotation'):
            orders = Orders([row()])
            with self.assertRaises(ValidationError):
                getattr(orders, action)()
            self.assertNotIn('open', orders.calls)
            self.assertNotIn('print', orders.calls)

    def test_green_or_approved_can_continue_and_recheck(self):
        item = row(approved=True)
        orders = Orders([item])
        self.assertEqual(orders.action_rfq_send(), 'open')
        item.approved = False
        with self.assertRaises(ValidationError):
            Composer(orders)._action_send_mail_comment([1])
        self.assertNotIn(('comment', [1]), orders.calls)

    def test_supplier_source_is_rechecked_before_send_and_print(self):
        item = row(approved=True)
        orders = Orders([item])
        self.assertEqual(orders.action_rfq_send(), 'open')
        item.source_valid = False
        with self.assertRaisesRegex(ValidationError, 'source'):
            orders.print_quotation()
        with self.assertRaisesRegex(ValidationError, 'source'):
            Composer(orders)._action_send_mail_comment([1])
        self.assertEqual(orders.calls.count(('source', [1])), 3)
        self.assertNotIn('print', orders.calls)
        self.assertNotIn(('comment', [1]), orders.calls)

    def test_comment_checks_complete_target_set_before_native_send(self):
        orders = Orders([row(1, approved=True), row(2), row(3, suite=False)])
        with self.assertRaises(ValidationError):
            Composer(orders)._action_send_mail_comment([1, 2, 3])
        self.assertIn(('gate', [1, 2]), orders.calls)
        self.assertNotIn(('comment', [1, 2, 3]), orders.calls)

    def test_comment_enforces_role(self):
        orders = Orders([row(approved=True)], role=False)
        with self.assertRaises(AccessError):
            Composer(orders)._action_send_mail_comment([1])
        self.assertNotIn(('comment', [1]), orders.calls)

    def test_mass_rejects_pending_even_with_approval(self):
        for auto_commit in (False, True):
            orders = Orders([row(approved=True)])
            with self.assertRaises(ValidationError):
                Composer(orders)._action_send_mail_mass_mail([1], auto_commit)
            self.assertFalse(any(isinstance(call, tuple) and call[0] == 'mass' for call in orders.calls))

    def test_regular_and_history_and_other_model_not_regated(self):
        orders = Orders([row(1, suite=False), row(2, state='purchase'), row(3, state='cancel')])
        wizard = Composer(orders)
        self.assertEqual(wizard._action_send_mail_comment([1, 2, 3]), 'comment')
        self.assertEqual(wizard._action_send_mail_mass_mail([1, 2, 3], True), 'mass')
        self.assertFalse(any(isinstance(call, tuple) and call[0] in ('gate', 'source') for call in orders.calls))
        other = Orders([row()])
        self.assertEqual(Composer(other, 'sale.order')._action_send_mail_comment([1]), 'comment')
        self.assertEqual(other.calls, [('comment', [1])])


if __name__ == '__main__':
    unittest.main(verbosity=2)
