"""Exercise the real booking boundaries with transactional stand-ins."""
import ast
import unittest
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace as NS


ROOT = Path(__file__).resolve().parents[1] / 'models'


class ValidationError(Exception):
    pass


class Cursor:
    def __init__(self, state):
        self.state = state
        self.opened = 0

    @contextmanager
    def savepoint(self):
        self.opened += 1
        snapshot = list(self.state)
        try:
            yield
        except BaseException:
            self.state[:] = snapshot
            raise


class PickingBase:
    def button_validate(self):
        return self.callback()

    def _action_done(self):
        return self.callback()


class WizardBase:
    def action_create_returns(self):
        self.state.append('native return')
        return self.result


class Env(dict):
    pass


def load_actual():
    path = ROOT / 'sab_receipt_bill_boundary.py'
    ns = {'contextmanager': contextmanager, 'ContextVar': ContextVar,
          'PickingBase': PickingBase}
    tree = ast.parse(path.read_text(encoding='utf-8'))
    nodes = [node for node in tree.body if isinstance(node, (ast.Assign, ast.FunctionDef))]
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == 'StockPickingSabReceiptBillBoundary')
    cls.bases = [ast.Name(id='PickingBase', ctx=ast.Load())]
    nodes.append(cls)
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), str(path), 'exec'), ns)
    return ns


def load_wizard(assignment):
    path = ROOT / 'sab_odoo_supplier_return_assignment_fix.py'
    cls = next(node for node in ast.parse(path.read_text(encoding='utf-8')).body
               if isinstance(node, ast.ClassDef) and node.name == 'StockReturnPickingSabSupplierReturnAssignment')
    cls.bases = [ast.Name(id='WizardBase', ctx=ast.Load())]
    ns = {'WizardBase': WizardBase, 'ValidationError': ValidationError,
          '_supplier_return': lambda move: True, '_project_return_assignment': assignment}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(path), 'exec'), ns)
    return ns[cls.name]


class TestReceiptBookingAtomicity(unittest.TestCase):
    def picking(self, *, protected=True):
        ns = load_actual()
        picking = ns['StockPickingSabReceiptBillBoundary']()
        state = ['existing']
        picking.env = NS(cr=Cursor(state))
        picking._sab_requires_receipt_bill_boundary = lambda: protected
        return picking, state, ns['_RECEIPT_BILL_SCOPE']

    def test_both_booking_paths_rollback_after_native_and_ledger_changes(self):
        for method in ('button_validate', '_action_done'):
            with self.subTest(method=method):
                picking, state, active = self.picking()
                def fail():
                    self.assertTrue(active.get())
                    state.extend(['restored purchase link', 'native movement', 'ledger release'])
                    raise ValidationError('late booking error')
                picking.callback = fail
                with self.assertRaisesRegex(ValidationError, 'late booking error'):
                    getattr(picking, method)()
                self.assertEqual(state, ['existing'])
                self.assertEqual(picking.env.cr.opened, 1)
                self.assertFalse(active.get())

    def test_success_and_ordinary_transfer_keep_native_result(self):
        for protected in (True, False):
            with self.subTest(protected=protected):
                picking, state, active = self.picking(protected=protected)
                result = {'res_id': 123}
                def success():
                    self.assertEqual(active.get(), protected)
                    state.append('native result')
                    return result
                picking.callback = success
                self.assertIs(picking.button_validate(), result)
                self.assertEqual(state, ['existing', 'native result'])
                self.assertEqual(picking.env.cr.opened, int(protected))
                self.assertFalse(active.get())

    def test_nested_failed_booking_is_rolled_back_even_if_native_catches(self):
        picking, state, active = self.picking()
        def inner():
            state.append('inner change')
            raise ValidationError('inner error')
        def outer():
            state.append('outer change')
            picking.callback = inner
            with self.assertRaisesRegex(ValidationError, 'inner error'):
                picking._action_done()
            self.assertTrue(active.get())
            self.assertEqual(state, ['existing', 'outer change'])
            return True
        picking.callback = outer
        self.assertTrue(picking.button_validate())
        self.assertEqual(picking.env.cr.opened, 2)
        self.assertFalse(active.get())

    def wizard(self, fail_second=False):
        state = ['existing']
        def assignment(move):
            if fail_second and move.id == 2:
                raise ValidationError('second source invalid')
            return {'sab_purchase_requirement_id': move.id}
        Wizard = load_wizard(assignment)
        wizard = Wizard()
        wizard.state = state
        wizard.result = {'res_id': 123}
        moves = []
        for identity in (1, 2):
            move = NS(id=identity, state='assigned', check_access=lambda mode: None)
            move.sudo = lambda move=move: move
            move.write = lambda vals, identity=identity: state.append(('assignment', identity))
            moves.append(move)
        wizard.env = Env({'stock.picking': NS(browse=lambda identity: NS(exists=lambda: NS(move_ids=moves)))})
        wizard.env.cr = Cursor(state)
        return wizard, state

    def test_return_wizard_rollback_after_second_invalid_source(self):
        wizard, state = self.wizard(fail_second=True)
        with self.assertRaisesRegex(ValidationError, 'second source invalid'):
            wizard.action_create_returns()
        self.assertEqual(state, ['existing'])
        self.assertEqual(wizard.env.cr.opened, 1)

    def test_return_wizard_keeps_native_result_and_both_assignments(self):
        wizard, state = self.wizard()
        self.assertIs(wizard.action_create_returns(), wizard.result)
        self.assertEqual(state, ['existing', 'native return', ('assignment', 1), ('assignment', 2)])
        self.assertEqual(wizard.env.cr.opened, 1)


if __name__ == '__main__':
    unittest.main()
