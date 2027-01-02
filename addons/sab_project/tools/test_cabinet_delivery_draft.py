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
        self.assertEqual(self.totals(3, [('assigned', 2, 2), ('draft', 1, 0)]), (3, 0, 0, False))
        self.assertEqual(self.totals(3, [('assigned', 2, 1)]), (0, 0, 0, True))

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
        from contextvars import ContextVar
        namespace = {'Native': Native, '_blocked': blocked, '_POSTING': ContextVar('test_posting', default=frozenset())}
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
                self.ids = [1]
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
        cancellation = ContextVar('test_cancel', default=frozenset())
        namespace = {'Native': Native, 'ValidationError': Blocked, '_': lambda text: text,
                     '_CREATION': ContextVar('test_create', default=False), '_CANCELLATION': cancellation,
                     '_RESERVATION': ContextVar('test_reservation', default=frozenset()),
                     '_POSTING': ContextVar('test_posting', default=frozenset())}
        load_defs(path, {'_cancellation_covers'}, namespace)
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(path), 'exec'), namespace)
        move = namespace['CandidateMove']()
        for vals in ({'picked': False}, {'state': 'cancel'}, {'quantity': 1}):
            with self.assertRaises(Blocked):
                move.write(vals)
        self.assertTrue(move._action_cancel())
        self.assertEqual(len(move.writes), 3)
        self.assertFalse(cancellation.get())
        token = cancellation.set(frozenset([1]))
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
        names = {'action_create_delivery_draft', 'action_sab_release_and_prepare_delivery', '_sab_create_delivery_draft'}
        methods = [node for node in original.body if isinstance(node, ast.FunctionDef) and node.name in names]
        ns = {'ValidationError': Blocked, 'LockNotAvailable': LockNotAvailable, '_': lambda text: text}
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), 'exec'), ns)
        cr = SimpleNamespace(execute=lambda *args: None, fetchone=lambda: (1,), fetchall=lambda: [], savepoint=nullcontext)
        env = SimpleNamespace(cr=cr, flush_all=lambda: None, invalidate_all=lambda **kwargs: None)
        wizard = SimpleNamespace(env=env, id=1, ensure_one=lambda: None, check_access=lambda _: None,
                                 _check_scope=lambda: None, picking_id=False,
                                 line_ids=SimpleNamespace(filtered=lambda _: []))
        wizard._sab_create_delivery_draft = ns['_sab_create_delivery_draft'].__get__(wizard)
        for action in ('action_create_delivery_draft', 'action_sab_release_and_prepare_delivery'):
            with self.subTest(action=action), self.assertRaisesRegex(Blocked, 'positive ganze Liefermengen'):
                ns[action](wizard)



class HistoryReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse((ROOT / 'models/sab_cabinet_delivery.py').read_text(encoding='utf-8'))
        wizard = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SabCabinetDeliveryWizard')
        method = next(n for n in wizard.body if isinstance(n, ast.FunctionDef) and n.name == '_has_unlinked_customer_delivery')
        ns = {}
        helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_has_unlinked_customer_delivery')
        exec(compile(ast.Module(body=[helper], type_ignores=[]), 'history.py', 'exec'), ns)
        # Compile the wrapper separately: its global must point to the shared helper.
        wrapper_ns = dict(ns)
        exec(compile(ast.Module(body=[method], type_ignores=[]), 'history.py', 'exec'), wrapper_ns)
        wrapper = wrapper_ns['_has_unlinked_customer_delivery']
        wrapper_ns['_has_unlinked_customer_delivery'] = ns['_has_unlinked_customer_delivery']
        cls.check = staticmethod(wrapper)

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
        self.assertFalse(self.check(SimpleNamespace(ensure_one=lambda: None, order_id=False, env={})))



class ExistingDraftReview(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace as N
        class Moves(list):
            @property
            def sab_dispatch_production_id(self):
                return {m.sab_dispatch_production_id.id for m in self}
            def filtered(self, f):
                return Moves(m for m in self if f(m))
            @property
            def product_id(self):
                return self[0].product_id if len({id(m.product_id) for m in self}) == 1 else None
        class Env(dict):
            def ref(self, name):
                return 'unit'
        self.history = False
        self.over = False
        ns = {'_': lambda x: x, '_has_unlinked_customer_delivery': lambda env, order: self.history,
              'dispatch_state': lambda p: p.status,
              'dispatch_quantity': lambda q: q if q > 0 and q == int(q) else 0,
              '_cabinet_history_totals': lambda *args: (0, 0, 0, self.over)}
        tree = ast.parse((ROOT / 'models/sab_cabinet_delivery.py').read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'StockPickingCabinetDelivery')
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'sab_cabinet_draft_review_reason')
        class EmptyMaterial(list):
            def __or__(self, other):
                return EmptyMaterial(self + other)

        helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                      and n.name == '_cabinet_delivery_type_eligible')
        exec(compile(ast.Module(body=[helper, method], type_ignores=[]), 'review.py', 'exec'), ns)
        self.check = ns['sab_cabinet_draft_review_reason']
        read = lambda mode: None
        source = N(id=5, usage='internal', company_id=2)
        destination = N(id=6, usage='customer')
        partner = N(id=3, with_company=lambda company: N(property_stock_customer=destination))
        warehouse = N(company_id=2, delivery_steps='ship_only', lot_stock_id=source)
        picking_type = N(active=True, code='outgoing', company_id=2, warehouse_id=warehouse,
                         default_location_src_id=source)
        order = N(state='sale', sab_purchase_ntg_review=False, sab_project_id=1, company_id=2,
                  partner_shipping_id=partner, check_access=read)
        production = N(id=10, order_id=order, project_id=1, status='released',
                       sab_dispatch_approved_cabinet_name='UV1', sab_dispatch_approved_quantity=3, check_access=read,
                       bom_id=N(line_ids=N(mapped=lambda path: EmptyMaterial()), cabinet_line_id=N(odoo_product_id=False)))
        product = N(active=True, company_id=2, type='consu', is_storable=True, tracking='none', uom_id='unit',
                    product_tmpl_id=N(sab_is_finished_switchboard=True, sab_is_cabinet_product=False), check_access=read)
        self.move = N(sab_dispatch_production_id=production, product_id=product, sab_dispatch_cabinet_label='UV1',
                      state='draft', quantity=0, product_uom_qty=1, company_id=2, location_id=source,
                      location_dest_id=destination, product_uom='unit', move_orig_ids=False, move_dest_ids=False,
                      rule_id=False, origin_returned_move_id=False, procure_method='make_to_stock', location_final_id=False)
        moves = Moves([self.move])
        env = Env({'stock.move': N(sudo=lambda: N(search=lambda domain: moves))})
        env.company = 2
        self.p = N(ensure_one=lambda: None, check_access=read, sab_dispatch_order_id=order, state='draft', return_id=False,
                   company_id=2, env=env, partner_id=partner, move_ids=moves, location_id=source,
                   location_dest_id=destination, picking_type_id=picking_type, sab_direct_dispatch=False)
        self.move.picking_id = self.p

    def test_valid(self):
        self.assertFalse(self.check(self.p))

    def test_stale_address(self):
        self.p.partner_id = 4
        self.assertIn('Lieferadresse', self.check(self.p))

    def test_native_history(self):
        self.history = True
        self.assertIn('Kundenbewegungen', self.check(self.p))

    def test_changed_release(self):
        self.move.sab_dispatch_production_id.status = 'review'
        self.assertIn('Verteilerfreigabe', self.check(self.p))

    def test_changed_product(self):
        self.move.product_id.product_tmpl_id.sab_is_finished_switchboard = False
        self.assertIn('Fertigprodukt', self.check(self.p))

    def test_overallocation(self):
        self.over = True
        self.assertIn('Liefermengen', self.check(self.p))

    def test_cancelled(self):
        self.p.state = 'cancel'
        self.assertIn('Kein gültiger', self.check(self.p))

    def test_empty(self):
        self.p.move_ids.clear()
        self.assertIn('Lieferverteiler', self.check(self.p))

    def test_wrong_unit(self):
        self.move.product_uom = 'pack'
        self.assertIn('Fertigprodukt', self.check(self.p))



class ExactNativeReservation(unittest.TestCase):
    def setUp(self):
        from contextvars import ContextVar
        from types import SimpleNamespace as N
        self.N = N
        tree = ast.parse((ROOT / 'models/sab_cabinet_delivery.py').read_text(encoding='utf-8'))
        ns = {'_RESERVATION': ContextVar('test_scope', default=frozenset()), 'math': math}
        load_defs(ROOT / 'models/sab_production_dispatch.py', {'dispatch_quantity'}, ns)
        methods = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                   and node.name in ('_reservation_covers', '_cabinet_reservation_is_exact')]
        exec(compile(ast.Module(body=methods, type_ignores=[]), 'reservation.py', 'exec'), ns)
        self.exact, self.covers, self.scope = (ns['_cabinet_reservation_is_exact'], ns['_reservation_covers'], ns['_RESERVATION'])
        source = N(usage='internal', company_id=1, _child_of=lambda source: True)
        self.p = N(company_id=1, location_id=source, location_dest_id=8)
        self.m = N(product_uom_qty=2, state='assigned', picked=False, quantity=2, product_id=5,
                   product_uom=6, move_line_ids=[])
        self.line = N(quantity=2, picked=False, owner_id=False, lot_id=False, package_id=False,
                      result_package_id=False, company_id=1, move_id=self.m, picking_id=self.p,
                      product_id=5, product_uom_id=6, location_id=source, location_dest_id=8)
        self.m.move_line_ids.append(self.line)

    def test_exact(self):
        self.assertTrue(self.exact(self.m, self.p))

    def test_invalid_moves(self):
        for key, value in [('state', 'confirmed'), ('picked', True), ('quantity', 1),
                           ('quantity', 2.1), ('product_uom_qty', 0)]:
            old = getattr(self.m, key)
            setattr(self.m, key, value)
            with self.subTest(key=key, value=value):
                self.assertFalse(self.exact(self.m, self.p))
            setattr(self.m, key, old)

    def test_scope_and_foreign_stock(self):
        for key, value in [('owner_id', 12), ('lot_id', 3), ('package_id', 7), ('result_package_id', 9),
                           ('company_id', 2), ('product_id', 4), ('product_uom_id', 7),
                           ('location_dest_id', 9), ('quantity', 1), ('quantity', 2.5), ('picked', True),
                           ('picking_id', False), ('move_id', False),
                           ('location_id', self.N(usage='internal', company_id=1, _child_of=lambda _: False))]:
            old = getattr(self.line, key)
            setattr(self.line, key, value)
            with self.subTest(key=key, value=value):
                self.assertFalse(self.exact(self.m, self.p))
            setattr(self.line, key, old)

    def test_multiple_lines(self):
        self.line.quantity = 1
        self.m.move_line_ids.append(self.N(**vars(self.line)))
        self.assertTrue(self.exact(self.m, self.p))
        self.m.move_line_ids.append(self.N(**vars(self.line)))
        self.assertFalse(self.exact(self.m, self.p))

    def test_only_exact_scope_is_allowed(self):
        class Records(list):
            @property
            def ids(self):
                return list(self)
        self.assertFalse(self.covers(Records([1])))
        token = self.scope.set(frozenset([1, 2]))
        try:
            self.assertTrue(self.covers(Records([1])))
            self.assertFalse(self.covers(Records([1, 3])))
            self.assertFalse(self.covers(Records([])))
        finally:
            self.scope.reset(token)
        self.assertFalse(self.covers(Records([1])))



class ScopedNativeCancellation(unittest.TestCase):
    def setUp(self):
        from contextvars import ContextVar
        from types import SimpleNamespace as N

        class Blocked(Exception):
            pass

        def blocked():
            raise Blocked()

        class Empty:
            sab_dispatch_production_id = False
            sab_dispatch_order_id = False
            picking_id = N(sab_dispatch_order_id=False)

        class Records(list):
            @property
            def ids(self):
                return [record.id for record in self]

            def filtered(self, predicate):
                return type(self)(record for record in self if predicate(record))

            @property
            def env(self):
                return {'stock.move': N(browse=lambda _: Empty()),
                        'stock.picking': N(browse=lambda _: Empty())}

        class NativeLine(Records):
            @property
            def move_id(self):
                return Records(line.move_id for line in self)

            def write(self, vals):
                for line in self:
                    line.__dict__.update(vals)
                return True

            def unlink(self):
                for line in self:
                    line.unlinked = True
                return True

        class NativeMove(Records):
            def write(self, vals):
                for move in self:
                    move.__dict__.update(vals)
                if 'picked' in vals:
                    CandidateLine(line for move in self for line in move.lines).write({'picked': vals['picked']})
                return True

            def _action_cancel(self, *args, **kwargs):
                # Native Odoo order: reset move.picked (inverse writes line.picked),
                # unreserve/delete move lines, recompute state, cancel.
                self.write({'picked': False})
                CandidateLine(line for move in self for line in move.lines).unlink()
                self.write({'state': 'confirmed'})
                self.write({'state': 'cancel'})
                self.write({'move_orig_ids': [(5, 0, 0)], 'procure_method': 'make_to_stock'})
                return True

        path = ROOT / 'models/sab_cabinet_delivery.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        scope = ContextVar('test_cancel', default=frozenset())
        ns = {'_CANCELLATION': scope, '_CREATION': ContextVar('test_create', default=False),
              '_RESERVATION': ContextVar('test_reserve', default=frozenset()),
              '_POSTING': ContextVar('test_posting', default=frozenset()),
              '_blocked': blocked, 'ValidationError': Blocked, '_': lambda x: x,
              'NativeLine': NativeLine, 'NativeMove': NativeMove}
        load_defs(path, {'_reservation_covers', '_cancellation_covers', '_cancellation_covers_lines', '_posting_covers'}, ns)
        for old, new, base, methods in (
                ('StockMoveLineCabinetDelivery', 'CandidateLine', 'NativeLine', {'write', 'unlink'}),
                ('StockMoveCabinetDelivery', 'CandidateMove', 'NativeMove', {'write', '_action_cancel'})):
            original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == old)
            candidate = ast.ClassDef(name=new, bases=[ast.Name(id=base, ctx=ast.Load())], keywords=[],
                decorator_list=[], body=[node for node in original.body
                    if isinstance(node, ast.FunctionDef) and node.name in methods])
            exec(compile(ast.fix_missing_locations(ast.Module(body=[candidate], type_ignores=[])), str(path), 'exec'), ns)
        CandidateLine = ns['CandidateLine']
        self.Line, self.Move, self.scope, self.Blocked = CandidateLine, ns['CandidateMove'], scope, Blocked
        self.posting_scope = ns['_POSTING']

        def fixture(i):
            picking = N(id=i, sab_dispatch_order_id=True)
            move = N(id=i, sab_dispatch_production_id=True, picking_id=picking,
                     state='assigned', picked=False, lines=[], move_dest_ids=[])
            line = N(id=i+10, move_id=move, picking_id=picking,
                     picked=False, unlinked=False, quantity=2)
            move.lines = [line]
            return move, line

        self.m1, self.l1 = fixture(1)
        self.m2, self.l2 = fixture(2)
        self.moves = self.Move([self.m1])
        self.lines = self.Line([self.l1])

    def test_native_cancel_reserved(self):
        self.assertTrue(self.moves._action_cancel())
        self.assertEqual(self.m1.state, 'cancel')
        self.assertTrue(self.l1.unlinked)
        self.assertEqual(self.m2.state, 'assigned')
        self.assertFalse(self.l2.unlinked)
        self.assertFalse(self.scope.get())

    def test_direct_writes_and_unlink_blocked(self):
        for vals in ({'picked': False}, {'picked': True}, {'quantity': 0}, {'state': 'done'}):
            with self.assertRaises(self.Blocked):
                self.moves.write(vals)
            with self.assertRaises(self.Blocked):
                self.lines.write(vals)
        with self.assertRaises(self.Blocked):
            self.lines.unlink()

    def test_cancel_only_scoped_false_flag(self):
        token = self.scope.set(frozenset([1]))
        try:
            self.assertTrue(self.lines.write({'picked': False}))
            for vals in ({'picked': True}, {'quantity': 0}, {'picked': False, 'quantity': 0}, {'move_id': 2}):
                with self.assertRaises(self.Blocked):
                    self.lines.write(vals)
            with self.assertRaises(self.Blocked):
                self.Line([self.l2]).write({'picked': False})
            with self.assertRaises(self.Blocked):
                self.Line([self.l2]).unlink()
            with self.assertRaises(self.Blocked):
                self.Move([self.m2]).write({'picked': False})
            with self.assertRaises(self.Blocked):
                self.Line([self.l1, self.l2]).write({'picked': False})
        finally:
            self.scope.reset(token)

    def test_done_or_wrong_picking_cannot_change(self):
        token = self.scope.set(frozenset([1]))
        try:
            self.m1.state = 'done'
            with self.assertRaises(self.Blocked):
                self.lines.unlink()
            with self.assertRaises(self.Blocked):
                self.lines.write({'picked': False})
            self.m1.state = 'assigned'
            self.l1.picking_id = self.m2.picking_id
            with self.assertRaises(self.Blocked):
                self.lines.unlink()
        finally:
            self.scope.reset(token)

    def test_scope_reset_on_failure(self):
        self.l1.picking_id = self.m2.picking_id
        with self.assertRaises(self.Blocked):
            self.moves._action_cancel()
        self.assertFalse(self.scope.get())
    

    def test_native_terminal_push_cleanup(self):
        token = self.posting_scope.set(frozenset([1]))
        try:
            self.m1.state = 'done'
            self.assertTrue(self.moves.write({'move_dest_ids': []}))
            self.assertEqual(self.m1.move_dest_ids, [])
        finally:
            self.posting_scope.reset(token)

    def test_direct_empty_push_cleanup_denied(self):
        with self.assertRaises(self.Blocked):
            self.moves.write({'move_dest_ids': []})

    def test_push_cleanup_cannot_touch_other_moves(self):
        token = self.posting_scope.set(frozenset([1]))
        try:
            with self.assertRaises(self.Blocked):
                self.Move([self.m1, self.m2]).write({'move_dest_ids': []})
        finally:
            self.posting_scope.reset(token)

    def test_push_cleanup_cannot_touch_existing_links(self):
        self.m1.move_dest_ids = [42]
        token = self.posting_scope.set(frozenset([1]))
        try:
            with self.assertRaises(self.Blocked):
                self.moves.write({'move_dest_ids': []})
            self.assertEqual(self.m1.move_dest_ids, [42])
        finally:
            self.posting_scope.reset(token)

    def test_push_cleanup_does_not_allow_graph_or_quantity_changes(self):
        token = self.posting_scope.set(frozenset([1]))
        try:
            for vals in ({'move_dest_ids': [(4, 3, 0)]},
                         {'move_dest_ids': [(3, 3, 0)]},
                         {'move_dest_ids': [(5, 0, 0)]},
                         {'move_dest_ids': False},
                         {'move_dest_ids': [], 'quantity': 0},
                         {'move_orig_ids': []}):
                with self.subTest(vals=vals), self.assertRaises(self.Blocked):
                    self.moves.write(vals)
        finally:
            self.posting_scope.reset(token)


class PostedCabinetHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from collections import defaultdict
        namespace = {'math': math, 'defaultdict': defaultdict}
        load_defs(ROOT / 'models/sab_production_dispatch.py', {'dispatch_quantity'}, namespace)
        load_defs(ROOT / 'models/sab_cabinet_delivery.py', {'cabinet_history_totals'}, namespace)
        cls.totals = staticmethod(namespace['cabinet_history_totals'])

    def test_outgoing_and_second_delivery(self):
        self.assertEqual(self.totals(3, [(1,'done',2,2,True,0)]), (0,2,1,False))
        self.assertEqual(self.totals(3, [(1,'done',2,2,True,0),(2,'assigned',1,1,False,0)]), (1,2,0,False))

    def test_pending_return_never_reopens_quantity(self):
        out = (1,'done',2,2,True,0)
        self.assertEqual(self.totals(3,[out,(2,'assigned',2,2,False,1)]),(0,2,1,False))
        self.assertEqual(self.totals(3,[out,(2,'done',2,2,True,1)]),(0,0,3,False))

    def test_unknown_posting_fails_closed(self):
        self.assertTrue(self.totals(3,[(1,'done',2,2,False,0)])[3])

    def test_partial_return_reopens_only_posted_quantity(self):
        out = (1,'done',3,3,True,0)
        first = (2,'done',1,1,True,1)
        pending = (3,'assigned',2,2,False,1)
        self.assertEqual(self.totals(3,[out,first]), (0,2,1,False))
        self.assertEqual(self.totals(3,[out,first,pending]), (0,2,1,False))
        self.assertEqual(self.totals(3,[out,first,(3,'done',2,2,True,1)]), (0,0,3,False))
        self.assertEqual(self.totals(3,[out,first,(3,'cancel',2,0,False,1)]), (0,2,1,False))

    def test_partial_return_with_new_delivery(self):
        rows = [(1,'done',2,2,True,0), (2,'done',1,1,True,0), (3,'done',1,1,True,1)]
        self.assertEqual(self.totals(3,rows), (0,2,1,False))
        self.assertEqual(self.totals(3,rows+[(4,'assigned',1,1,False,0)]), (1,2,0,False))

    def test_excess_or_unknown_return_fails_closed(self):
        out=(1,'done',2,2,True,0)
        for rows in [[out,(2,'done',1,1,True,1),(3,'assigned',2,2,False,1)],
                     [out,(2,'done',2,2,True,1),(3,'assigned',2,2,False,1)],
                     [out,(2,'done',1,1,True,1),(2,'done',1,1,True,1)],
                     [(2,'done',2,2,True,1)]]:
            self.assertTrue(self.totals(3,rows)[3])
            self.assertEqual(self.totals(3,rows)[2],0)

    def test_cancelled_return_does_not_count(self):
        self.assertEqual(self.totals(3,[(1,'done',2,2,True,0),(2,'cancel',2,0,False,1)]),(0,2,1,False))

    def test_overdelivery_fails_closed(self):
        self.assertEqual(self.totals(3,[(1,'done',2,2,True,0),(2,'draft',2,0,False,0)]),(2,2,0,True))


if __name__ == '__main__':
    unittest.main()
