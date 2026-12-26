"""Isolate the actual receipt navigation methods; no simulated stock bookings."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as N

SOURCE = Path(__file__).resolve().parents[1] / 'wizard' / 'sab_receipt_entry.py'
METHODS = {'_sab_receipt_workspace_is_readonly', 'action_sab_open_receipt_workspace', '_sab_receipt_form'}
cls = next(n for n in ast.parse(SOURCE.read_text(encoding='utf-8')).body
           if isinstance(n, ast.ClassDef) and n.name == 'StockPickingReceiptEntry')
methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in METHODS]
assert {n.name for n in methods} == METHODS
ns = {}
exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), 'exec'), ns)


class Picking:
    _name = 'stock.picking'
    id = 42

    def __init__(self, *, role='buyer', ready=True, write=True, read=True, same_company=True,
                 state='assigned', suite=True, code='incoming', returned=False):
        company = object()
        self.env = N(company=company, is_superuser=lambda: role == 'sudo',
                     user=N(has_group=lambda group: group == {
                         'warehouse': 'sab_project.group_sab_warehouse',
                         'admin': 'base.group_system',
                         'buyer': 'sab_project.group_sab_purchasing',
                     }.get(role)), ref=lambda xmlid: N(id=19))
        self.company_id = company if same_company else object()
        self.sab_is_suite_receipt = suite
        self.sab_receipt_dispatch_ready = ready
        self.picking_type_id = N(code=code)
        self.return_id, self.state = returned, state
        self.read, self.write = read, write
        self.calls = 0

    def ensure_one(self):
        pass

    def check_access(self, mode):
        if mode != 'read' or not self.read:
            raise PermissionError(mode)

    def has_access(self, mode):
        assert mode == 'write'
        return self.write

    def action_sab_open_grouped_receipt(self):
        self.calls += 1
        return {'res_model': 'sab.receipt.entry'}


for name in METHODS:
    setattr(Picking, name, ns[name])


class TestReceiptWorkspaceNavigation(unittest.TestCase):
    def test_buyer_or_blocked_warehouse_opens_exact_receipt_without_entry(self):
        for options in ({}, {'role': 'warehouse', 'ready': False},
                        {'role': 'warehouse', 'write': False},
                        {'role': 'warehouse', 'same_company': False}):
            with self.subTest(options=options):
                picking = Picking(**options)
                action = picking.action_sab_open_receipt_workspace()
                self.assertEqual((action['res_model'], action['res_id']), ('stock.picking', 42))
                self.assertFalse(action['context']['edit'])
                self.assertFalse(action['context']['sab_receipt_show_moves'])
                self.assertEqual(picking.calls, 0)
                details = picking._sab_receipt_form(details=True)
                self.assertTrue(details['context']['sab_receipt_show_moves'])
                self.assertFalse(details['context']['edit'])

    def test_authorized_warehouse_and_admin_delegate_to_existing_guard(self):
        for role in ('warehouse', 'admin', 'sudo'):
            picking = Picking(role=role)
            self.assertEqual(picking.action_sab_open_receipt_workspace()['res_model'], 'sab.receipt.entry')
            self.assertEqual(picking.calls, 1)

    def test_no_read_access_is_not_bypassed(self):
        picking = Picking(role='warehouse', read=False)
        with self.assertRaises(PermissionError):
            picking.action_sab_open_receipt_workspace()
        self.assertEqual(picking.calls, 0)

    def test_other_transfer_and_closed_states_keep_existing_route(self):
        for options in ({'suite': False}, {'code': 'outgoing'}, {'returned': True},
                        {'state': 'done'}, {'state': 'cancel'}):
            picking = Picking(**options)
            picking.action_sab_open_receipt_workspace()
            self.assertEqual(picking.calls, 1)
            self.assertNotIn('edit', picking._sab_receipt_form(details=True)['context'])


if __name__ == '__main__':
    unittest.main()
