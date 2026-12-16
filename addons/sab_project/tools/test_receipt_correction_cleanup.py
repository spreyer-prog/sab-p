"""Isolated checks of the actual private correction-dialog cleanup without Odoo."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


def load_methods():
    path = Path(__file__).resolve().parents[1] / 'wizard/sab_receipt_correction.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    model = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                 and n.name == 'StockReturnPickingSabReceiptCorrection')
    names = {'_sab_check_correction_dialog_owner', '_sab_discard_completed_correction'}
    methods = [n for n in model.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in methods} != names:
        raise AssertionError('Missing actual cleanup methods')
    ns = {'ValidationError': ValidationError}
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), ns)
    return ns


class Dialog:
    def __init__(self):
        self.env = NS(uid=44)
        self.create_uid = NS(id=44)
        self.picking_id = 100
        self.present = True
        self.allowed = True
        self.elevations = 0
        self.deletions = 0

    def ensure_one(self):
        pass

    def exists(self):
        return self.present

    def check_access(self, mode):
        if mode != 'write' or not self.allowed:
            raise AccessError(mode)

    def unlink(self):
        raise AccessError('native return dialog has no unlink ACL')

    def sudo(self):
        self.elevations += 1
        return NS(unlink=self._delete)

    def _delete(self):
        self.present = False
        self.deletions += 1


class CleanupTest(unittest.TestCase):
    def setUp(self):
        ns = load_methods()
        for name in ('_sab_check_correction_dialog_owner', '_sab_discard_completed_correction'):
            setattr(Dialog, name, ns[name])
        self.dialog = Dialog()
        self.correction = NS(state='done', sab_receipt_correction_at=True, return_id=100,
                             sab_receipt_correction_source_id=100,
                             sab_receipt_correction_by_id=NS(id=44),
                             ensure_one=lambda: None, check_access=lambda mode: None)

    def test_native_unlink_acl_failure_reproduced_and_cleanup_succeeds(self):
        with self.assertRaises(AccessError):
            self.dialog.unlink()
        self.dialog._sab_discard_completed_correction(self.correction)
        self.assertFalse(self.dialog.present)
        self.assertEqual((self.dialog.elevations, self.dialog.deletions), (1, 1))

    def test_repeat_is_rejected_without_elevation(self):
        self.dialog.present = False
        with self.assertRaises(ValidationError):
            self.dialog._sab_discard_completed_correction(self.correction)
        self.assertEqual(self.dialog.elevations, 0)

    def test_foreign_creator_is_rejected(self):
        self.dialog.create_uid.id = 45
        with self.assertRaises(ValidationError):
            self.dialog._sab_discard_completed_correction(self.correction)
        self.assertEqual(self.dialog.elevations, 0)

    def test_write_permission_is_not_bypassed(self):
        self.dialog.allowed = False
        with self.assertRaises(AccessError):
            self.dialog._sab_discard_completed_correction(self.correction)
        self.assertEqual(self.dialog.elevations, 0)

    def test_incomplete_or_foreign_correction_is_rejected(self):
        for name, value in [('state', 'assigned'), ('sab_receipt_correction_at', False),
                            ('return_id', 101), ('sab_receipt_correction_source_id', 101),
                            ('sab_receipt_correction_by_id', NS(id=45))]:
            with self.subTest(field=name):
                original = getattr(self.correction, name)
                setattr(self.correction, name, value)
                with self.assertRaises(ValidationError):
                    self.dialog._sab_discard_completed_correction(self.correction)
                setattr(self.correction, name, original)
        self.assertEqual(self.dialog.elevations, 0)

    def test_correction_read_access_is_not_bypassed(self):
        def denied(mode):
            raise AccessError(mode)
        self.correction.check_access = denied
        with self.assertRaises(AccessError):
            self.dialog._sab_discard_completed_correction(self.correction)
        self.assertEqual(self.dialog.elevations, 0)


if __name__ == '__main__':
    unittest.main()
