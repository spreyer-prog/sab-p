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


    def test_native_cancel_clears_picked_without_opening_booking_fields(self):
        from contextvars import ContextVar
        from types import SimpleNamespace

        class Native:
            def __init__(self, linked=True):
                self.linked = linked
                self.env = {'stock.picking': SimpleNamespace(browse=lambda ids: SimpleNamespace(sab_dispatch_order_id=False))}
                self.writes = []
            def filtered(self, predicate):
                return self.linked
            def write(self, vals):
                self.writes.append(vals)
                return True
            def _action_cancel(self):
                # Actual Odoo 19 stock.move cancellation writes these values.
                self.write({'picked': False})
                self.write({'state': 'cancel'})
                self.write({'move_orig_ids': [(5, 0, 0)], 'procure_method': 'make_to_stock'})
                return True
        class Blocked(Exception):
            pass
        path = ROOT / 'models/sab_cabinet_delivery.py'
        original = next(node for node in ast.parse(path.read_text(encoding='utf-8')).body
                        if isinstance(node, ast.ClassDef) and node.name == 'StockMoveCabinetDelivery')
        cls = ast.ClassDef(name='CandidateMove', bases=[ast.Name(id='Native', ctx=ast.Load())], keywords=[], decorator_list=[],
                           body=[node for node in original.body if isinstance(node, ast.FunctionDef) and node.name in ('write', '_action_cancel')])
        cancellation = ContextVar('test_cancel', default=False)
        namespace = {'Native': Native, 'ValidationError': Blocked, '_': lambda text: text,
                     '_CREATION': ContextVar('test_create', default=False), '_CANCELLATION': cancellation}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(path), 'exec'), namespace)
        move = namespace['CandidateMove']()
        for vals in ({'picked': False}, {'state': 'cancel'}, {'quantity': 1}):
            with self.assertRaises(Blocked):
                move.write(vals)
        self.assertTrue(move._action_cancel())
        self.assertEqual(len(move.writes), 3)
        self.assertFalse(cancellation.get())
        token = cancellation.set(True)
        try:
            for vals in ({'picked': True}, {'state': 'done'}, {'quantity': 1}):
                with self.assertRaises(Blocked):
                    move.write(vals)
        finally:
            cancellation.reset(token)
        self.assertTrue(namespace['CandidateMove'](False).write({'quantity': 1}))


    def test_empty_selection_raises_business_validation_not_unbound_translation(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        class Blocked(Exception):
            pass
        class LockNotAvailable(Exception):
            pass
        path = ROOT / 'models/sab_cabinet_delivery.py'
        original = next(node for node in ast.parse(path.read_text(encoding='utf-8')).body
                        if isinstance(node, ast.ClassDef) and node.name == 'SabCabinetDeliveryWizard')
        method = next(node for node in original.body if isinstance(node, ast.FunctionDef)
                      and node.name == 'action_create_delivery_draft')
        ns = {'ValidationError': Blocked, 'LockNotAvailable': LockNotAvailable, '_': lambda text: text}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), ns)
        cr = SimpleNamespace(execute=lambda *args: None, fetchone=lambda: (1,), fetchall=lambda: [], savepoint=nullcontext)
        env = SimpleNamespace(cr=cr, flush_all=lambda: None, invalidate_all=lambda **kwargs: None)
        wizard = SimpleNamespace(env=env, id=1, ensure_one=lambda: None, check_access=lambda _: None,
                                 _check_scope=lambda: None, picking_id=False,
                                 line_ids=SimpleNamespace(filtered=lambda _: []))
        with self.assertRaisesRegex(Blocked, 'positive ganze Liefermengen'):
            ns['action_create_delivery_draft'](wizard)



class HistoryReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse((ROOT / 'models/sab_cabinet_delivery.py').read_text(encoding='utf-8'))
        wizard = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SabCabinetDeliveryWizard')
        method = next(n for n in wizard.body if isinstance(n, ast.FunctionDef) and n.name == '_has_unlinked_customer_delivery')
        ns = {}
        exec(compile(ast.Module(body=[method], type_ignores=[]), 'history.py', 'exec'), ns)
        cls.check = staticmethod(ns['_has_unlinked_customer_delivery'])

    def test_scoped_domain(self):
        from types import SimpleNamespace
        for optional in (False, True):
            with self.subTest(optional=optional):
                queries = []
                move = SimpleNamespace(_fields={'sale_line_id': True} if optional else {},
                    search_count=lambda domain, limit: queries.append((domain, limit)) or 1)
                move.sudo = lambda: move
                wizard = SimpleNamespace(ensure_one=lambda: None,
                    order_id=SimpleNamespace(name='SYN-001', id=12, company_id=SimpleNamespace(id=4)),
                    env={'stock.move': move, 'stock.picking': SimpleNamespace(_fields={'sale_id': True} if optional else {})})
                self.assertTrue(self.check(wizard))
                domain, limit = queries[0]
                self.assertEqual(limit, 1)
                self.assertEqual(domain[:3], [('company_id', '=', 4), ('state', '!=', 'cancel'), ('sab_dispatch_production_id', '=', False)])
                self.assertEqual(domain[3:6], ['|', ('location_id.usage', '=', 'customer'), ('location_dest_id.usage', '=', 'customer')])
                self.assertIn(('origin', '=', 'SYN-001'), domain)
                self.assertIn(('picking_id.origin', '=', 'SYN-001'), domain)
                self.assertEqual(domain.count('|'), 4 if optional else 2)
                self.assertEqual(('sale_line_id.order_id', '=', 12) in domain, optional)
                self.assertEqual(('picking_id.sale_id', '=', 12) in domain, optional)
                move.search_count = lambda domain, limit: 0
                self.assertFalse(self.check(wizard))

    def test_empty_order_no_search(self):
        from types import SimpleNamespace
        self.assertFalse(self.check(SimpleNamespace(ensure_one=lambda: None, order_id=False)))


if __name__ == '__main__':
    unittest.main()
