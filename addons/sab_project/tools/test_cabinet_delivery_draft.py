"""Pure draft accounting and booking boundary regressions, without Odoo runtime."""
import ast
import math
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_defs(path, names, namespace):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(path), 'exec'), namespace)


class DraftAccounting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        namespace = {'math': math}
        load_defs(ROOT / 'models/sab_production_dispatch.py', {'dispatch_quantity'}, namespace)
        load_defs(ROOT / 'models/sab_cabinet_delivery.py', {'draft_totals'}, namespace)
        cls.totals = staticmethod(namespace['draft_totals'])

    def test_partial_drafts_and_cancellation(self):
        self.assertEqual(self.totals(3, []), (0, 0, 3, False))
        self.assertEqual(self.totals(3, [('draft', 1, 0)]), (1, 0, 2, False))
        self.assertEqual(self.totals(3, [('draft', 1, 0), ('draft', 2, 0)]), (3, 0, 0, False))
        self.assertEqual(self.totals(3, [('cancel', 1, 0), ('draft', 2, 0)]), (2, 0, 1, False))

    def test_unreleased_or_overallocated(self):
        self.assertEqual(self.totals(0, []), (0, 0, 0, False))
        self.assertEqual(self.totals(1, [('draft', 2, 0)]), (2, 0, 0, True))
        self.assertEqual(self.totals(0, [('draft', 1, 0)]), (1, 0, 0, True))

    def test_unknown_or_posted_movements_block(self):
        self.assertEqual(self.totals(3, [('done', 1, 1)]), (0, 1, 0, True))
        for entry in [('done', 2, 1), ('assigned', 1, 0), ('draft', 1, 1), ('draft', 1.5, 0), ('draft', float('nan'), 0), ('draft', -1, 0)]:
            with self.subTest(entry=entry):
                self.assertEqual(self.totals(3, [entry]), (0, 0, 0, True))


class DraftGuard(unittest.TestCase):
    def test_picking_block_and_native_delegation(self):
        class Native:
            def __init__(self, linked):
                self.linked = linked
            def filtered(self, field):
                return self.linked
            def action_confirm(self):
                return 'native'
            def action_assign(self):
                return 'native'
            def button_validate(self):
                return 'native'
            def _action_done(self):
                return 'native'
            def copy_data(self, default=None):
                return 'native'
        class DraftBlocked(Exception):
            pass
        def blocked():
            raise DraftBlocked()
        path = ROOT / 'models/sab_cabinet_delivery.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'StockPickingCabinetDelivery')
        names = ('action_confirm', 'action_assign', 'button_validate', '_action_done', 'copy_data')
        cls = ast.ClassDef(name='Candidate', bases=[ast.Name(id='Native', ctx=ast.Load())], keywords=[], decorator_list=[], body=[node for node in original.body if isinstance(node, ast.FunctionDef) and node.name in names])
        module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
        namespace = {'Native': Native, '_blocked': blocked}
        exec(compile(module, str(path), 'exec'), namespace)
        for name in names:
            with self.subTest(name=name):
                with self.assertRaises(DraftBlocked):
                    getattr(namespace['Candidate'](True), name)()
                self.assertEqual(getattr(namespace['Candidate'](False), name)(), 'native')


if __name__ == '__main__':
    unittest.main()
