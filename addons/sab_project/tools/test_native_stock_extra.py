"""Isolated checks for the native free-stock addition (no Odoo runtime)."""
import ast
import datetime
import math
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock


class ValidationError(Exception):
    pass


path = Path(__file__).with_name('sab_native_stock_extra.py')
if not path.exists():
    path = Path(__file__).resolve().parents[1] / 'models' / 'sab_native_stock_extra.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
context = {'_': lambda value: value, 'ValidationError': ValidationError,
           'isfinite': math.isfinite, 'fields': NS(Date=NS(today=lambda: datetime.date(2026, 12, 12)))}
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
functions += [node for cls in tree.body if isinstance(cls, ast.ClassDef)
              for node in cls.body if isinstance(node, ast.FunctionDef)
              and node.name in ('_sab_mirror_free_stock_move', 'action_sab_add_free_stock')]
exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), context)
cost_path = Path(__file__).resolve().parents[1] / 'models' / 'sab_receipt_cost.py'
cost_tree = ast.parse(cost_path.read_text(encoding='utf-8'))
exec(compile(ast.Module(body=[node for node in cost_tree.body if isinstance(node, ast.FunctionDef)
                              and node.name == 'check_receipt_company_currency'],
                        type_ignores=[]), str(cost_path), 'exec'), context)


class Records(list):
    def __getattr__(self, name):
        if len(self) == 1:
            return getattr(self[0], name)
        raise AttributeError(name)

    def mapped(self, name):
        return [getattr(row, name) for row in self]


class MovementStore:
    def __init__(self):
        self.rows = Records()

    def sudo(self):
        return self

    def search(self, domain):
        result = Records(self.rows)
        for field, operator, value in domain:
            assert operator == '='
            if field == 'odoo_stock_move_id':
                result = Records(r for r in result if r.odoo_stock_move_id == value)
            elif field == 'odoo_stock_move_id.origin_returned_move_id':
                result = Records(r for r in result if r.origin_id == value)
            else:
                result = Records(r for r in result if getattr(r, field) == value)
        return result

    def create(self, vals):
        row = NS(**vals, origin_id=0, sab_receipt_allocation_known=False, sab_receipt_project_quantity=0)
        def set_allocation(qty):
            row.sab_receipt_allocation_known = True
            row.sab_receipt_project_quantity = qty
        row._sab_set_receipt_allocation = set_allocation
        self.rows.append(row)
        return row


class TestFreeStockExtra(unittest.TestCase):
    def setUp(self):
        self.quantity = context['_exact_quantity']
        self.source = context['_check_stock_source']
        self.uom = NS(id=1)
        self.company = NS(id=2, currency_id=3)
        self.product = NS(id=4, active=True, purchase_ok=True, is_storable=True,
                          company_id=False, uom_id=self.uom)
        self.partner = NS(id=6, active=True, company_id=False)
        self.supplier = NS(id=5, active=True, partner_id=self.partner)
        self.warehouse = NS(lot_stock_id=7, company_id=self.company)
        self.order = NS(sab_is_suite_order=True, picking_type_id=NS(warehouse_id=self.warehouse,
                        code='incoming', default_location_dest_id=7), dest_address_id=False,
                        company_id=self.company, currency_id=3, partner_id=self.partner,
                        sab_supplier_id=self.supplier, env=NS(ref=lambda xmlid: self.uom if xmlid.endswith('_unit') else None))
        self.article = NS(active=True, odoo_product_id=self.product, supplier_id=self.supplier,
                          supplier_article_number='SYN-A', valid_from=False, valid_until=False,
                          _sab_odoo_uom=lambda: self.uom)

    def test_open_wizard_supplies_required_price(self):
        class Store:
            def create(self, vals):
                if 'price_unit' not in vals:
                    raise RuntimeError('simulated required price')
                self.vals = vals
                return NS(id=7, _name='sab.native.stock.extra')
        store = Store()
        order = NS(id=3, state='draft', sab_is_suite_order=True,
                   ensure_one=lambda: None, check_access=lambda mode: None,
                   _sab_check_purchase_action_user=lambda: None,
                   _sab_check_order_vendor=Mock(),
                   env={'sab.native.stock.extra': store})
        action = context['action_sab_add_free_stock'](order)
        order._sab_check_order_vendor.assert_called_once_with()
        self.assertEqual(store.vals, {'order_id': 3, 'price_unit': 0.0, 'usage': 'stock'})
        self.assertEqual(action['res_id'], 7)

    def test_price_defaults_follow_selected_article_not_previous_price(self):
        derive = context['_stock_extra_price_values']
        env = {'sab.supplier.product': NS(browse=lambda i: NS(net_purchase_price={1: 25.5, 2: 14}[i]))}
        original = {'article_id': 1}
        self.assertEqual(derive(env, original), {'article_id': 1, 'price_unit': 25.5})
        self.assertEqual(original, {'article_id': 1})
        self.assertEqual(derive(env, {'article_id': 2})['price_unit'], 14)
        self.assertEqual(derive(env, {'article_id': False})['price_unit'], 0.0)
        self.assertEqual(derive(env, {'article_id': 1, 'price_unit': 12})['price_unit'], 12)
        self.assertEqual(derive(env, {'quantity': 3}), {'quantity': 3})

    def test_new_extra_zero_price_requires_explicit_confirmation(self):
        check = context['_check_extra_unit_price']
        with self.assertRaisesRegex(ValidationError, 'Nullpreis'):
            check(0, False)
        check(0, True)
        check(17.5, False)
        for price in (-1, math.nan, math.inf, -math.inf):
            with self.subTest(price=price), self.assertRaises(ValidationError):
                check(price, True)
        write = context['_stock_extra_write_values']
        env = {'sab.supplier.product': NS(browse=lambda i: NS(net_purchase_price={1:0,2:17.5}[i]))}
        self.assertEqual(write(env, {'article_id':1}), {'article_id':1,'price_unit':0,'zero_price_confirmed':False})
        self.assertEqual(write(env, {'catalog_product_id':2}), {'catalog_product_id':2,'zero_price_confirmed':False})
        self.assertEqual(write(env, {'price_unit':0}), {'price_unit':0,'zero_price_confirmed':False})
        self.assertEqual(write(env, {'price_unit':0,'zero_price_confirmed':True}), {'price_unit':0,'zero_price_confirmed':True})
        self.assertEqual(write(env, {'quantity':3}), {'quantity':3})

    def test_free_stock_net_cost_valid_and_invalid_terms(self):
        cost = context['_free_stock_net_cost']
        for price, discount, expected in ((25, 0, 25), (25, 20, 20), (25, 100, 0),
                                          (0, 0, 0), (25, -20, 30)):
            with self.subTest(price=price, discount=discount):
                self.assertAlmostEqual(cost(NS(price_unit=price, discount=discount)), expected)
        for price, discount in ((25, 101), (0, 101), (25, math.nan), (25, math.inf),
                                (25, -math.inf), (1e308, -1e308), (-1, 0),
                                (math.inf, 0), (math.nan, 0)):
            with self.subTest(price=price, discount=discount), self.assertRaises(ValidationError):
                cost(NS(price_unit=price, discount=discount))

    def test_invalid_new_receipt_does_not_create_mirror(self):
        store = MovementStore()
        receiver = NS(env={'sab.stock.movement': store}, _sab_validate_free_stock_move=lambda *_: 'pcs')
        move = NS(id=100, quantity=5, product_id=NS(id=4),
                  origin_returned_move_id=False, picking_id=NS(name='SYN'), company_id=self.company)
        with self.assertRaisesRegex(ValidationError, 'Rabatt'):
            context['_sab_mirror_free_stock_move'](receiver, move, NS(price_unit=25, discount=101, order_id=self.order))
        self.assertFalse(store.rows)

    def test_exact_quantity_and_reject_invalid(self):
        self.assertEqual(self.quantity(2.125), 2.125)
        for qty in (0, -1, float('nan'), float('inf'), 1.0001):
            with self.subTest(qty=qty), self.assertRaises(ValidationError):
                self.quantity(qty)

    def test_matching_source(self):
        self.source(self.order, self.article, self.product)

    def test_supplier_reference_is_single_line_before_native_creation(self):
        for number in (False, '', '  ', 'A\n1', 'A\r1', 'A\u20281', 'A\u20291', 'A\v1', 'A\x851', 'A\n'):
            self.article.supplier_article_number = number
            with self.subTest(number=number), self.assertRaisesRegex(ValidationError, 'Lieferantenartikelnummer'):
                self.source(self.order, self.article, self.product)

    def test_source_returns_normalized_commercial_reference(self):
        self.article.supplier_article_number = ' 0001 '
        self.assertEqual(self.source(self.order, self.article, self.product), '0001')

    def test_stock_description_has_one_reference_and_no_seller_context(self):
        self.partner.lang = 'de_DE'
        calls = []
        self.product.with_context = lambda **ctx: (calls.append(ctx) or NS(display_name='[ART] Platte'))
        text = context['_stock_supplier_line_description'](self.product, self.partner, 'en_US', '0001')
        self.assertEqual(text, '[ART] Platte\nLieferanten-Art.-Nr.: 0001')
        self.assertEqual(calls, [dict(lang='de_DE', partner_id=False, seller_id=False, display_default_code=True)])

    def test_stock_description_rejects_duplicate_reference_before_creation(self):
        self.partner.lang = 'de_DE'
        self.product.with_context = lambda **ctx: NS(display_name='Artikel\nLieferanten-Art.-Nr.: 2')
        with self.assertRaisesRegex(ValidationError, 'bereits eine Lieferantenartikelnummer'):
            context['_stock_supplier_line_description'](self.product, self.partner, 'en_US', '0001')

    def test_wrong_supplier(self):
        self.order.partner_id = 88
        with self.assertRaises(ValidationError):
            self.source(self.order, self.article, self.product)

    def test_archived_supplier_or_contact(self):
        for record in (self.supplier, self.partner):
            with self.subTest(record=record):
                record.active = False
                try:
                    with self.assertRaisesRegex(ValidationError, 'inaktiv oder fehlt'):
                        self.source(self.order, self.article, self.product)
                finally:
                    record.active = True

    def test_supplier_contact_company(self):
        self.partner.company_id = self.company
        self.source(self.order, self.article, self.product)
        self.partner.company_id = NS(id=99)
        with self.assertRaisesRegex(ValidationError, 'anderen Unternehmen'):
            self.source(self.order, self.article, self.product)

    def test_missing_supplier_or_contact(self):
        self.supplier.partner_id = False
        self.order.partner_id = False
        with self.assertRaisesRegex(ValidationError, 'inaktiv oder fehlt'):
            self.source(self.order, self.article, self.product)
        self.article.supplier_id = False
        self.order.sab_supplier_id = False
        with self.assertRaisesRegex(ValidationError, 'inaktiv oder fehlt'):
            self.source(self.order, self.article, self.product)

    def test_expired_article(self):
        self.article.valid_until = datetime.date(2026, 12, 11)
        with self.assertRaises(ValidationError):
            self.source(self.order, self.article, self.product)

    def test_wrong_route_and_currency(self):
        self.order.dest_address_id = 99
        with self.assertRaises(ValidationError):
            self.source(self.order, self.article, self.product)
        self.order.dest_address_id = False
        self.order.currency_id = 99
        with self.assertRaises(ValidationError):
            self.source(self.order, self.article, self.product)

    def test_wrong_unit(self):
        self.article._sab_odoo_uom = lambda: NS(id=99)
        with self.assertRaises(ValidationError):
            self.source(self.order, self.article, self.product)

    def test_free_receipt_and_retry(self):
        store = MovementStore()
        receiver = NS(env={'sab.stock.movement': store}, _sab_validate_free_stock_move=lambda *_: 'pcs')
        # ID-like objects also compare to the native scalar used by create.
        class Id(int):
            @property
            def id(self):
                return int(self)
        move = NS(id=100, quantity=5, product_id=Id(4), origin_returned_move_id=False,
                  picking_id=NS(name='SYN'), company_id=self.company)
        line = NS(price_unit=20, discount=10, order_id=self.order)
        mirror = context['_sab_mirror_free_stock_move']
        self.order.currency_id = 99
        with self.assertRaisesRegex(ValidationError, 'Firmenwährung'):
            mirror(receiver, move, line)
        self.assertFalse(store.rows)
        self.order.currency_id = self.company.currency_id
        mirror(receiver, move, line)
        self.order.currency_id = 99
        mirror(receiver, move, line)
        self.order.currency_id = self.company.currency_id
        self.assertEqual(len(store.rows), 1)
        row = store.rows[0]
        self.assertEqual((row.quantity, row.unit_cost, row.movement_type), (5, 18, 'receipt'))
        self.assertFalse(row.project_id or row.purchase_requirement_id)
        self.assertTrue(row.sab_receipt_allocation_known)
        self.assertEqual(row.sab_receipt_project_quantity, 0)
        move.quantity = 6
        with self.assertRaises(ValidationError):
            mirror(receiver, move, line)

    def test_return_without_origin_evidence_rejected(self):
        store = MovementStore()
        receiver = NS(env={'sab.stock.movement': store}, _sab_validate_free_stock_move=lambda *_: 'pcs')
        move = NS(id=101, quantity=2, product_id=NS(id=4), origin_returned_move_id=NS(id=100), picking_id=NS(name='SYN'))
        with self.assertRaises(ValidationError):
            context['_sab_mirror_free_stock_move'](receiver, move, NS())
        self.assertFalse(store.rows)


class TestMaterialUsage(unittest.TestCase):
    def order(self, **kw):
        v = dict(sab_is_suite_order=True, sab_supplier_id=1, sab_project_ids=[],
                 sab_procurement_bom_ids=[], order_line=[], state='draft')
        v.update(kw)
        return NS(**v)

    def line(self, order, **kw):
        v = dict(order_id=order, display_type=False, product_id=NS(display_name='SYN-A'),
                 sab_purchase_requirement_id=False, sab_free_stock_article_id=False)
        v.update(kw)
        row = NS(**v)
        order.order_line.append(row)
        return row

    def test_missing_blocks_each_pending_state(self):
        for state in ('draft', 'sent', 'to approve'):
            with self.subTest(state=state):
                order = self.order(state=state)
                row = self.line(order)
                self.assertEqual(context['_material_usage_state'](row), 'unclassified')
                with self.assertRaisesRegex(ValidationError, 'Materialverwendung ungeklärt'):
                    context['_check_material_usage'](order)

    def test_mixed_project_stock_and_text_pass(self):
        order = self.order()
        state = context['_material_usage_state']
        self.assertEqual(state(self.line(order, sab_purchase_requirement_id=1)), 'project')
        self.assertEqual(state(self.line(order, sab_free_stock_article_id=2)), 'stock')
        self.assertFalse(state(self.line(order, display_type='line_note', product_id=False)))
        context['_check_material_usage'](order)

    def test_nonmaterial_legacy_and_regular_untouched(self):
        for order in (self.order(sab_is_suite_order=False), self.order(sab_supplier_id=False)):
            self.assertFalse(context['_material_usage_state'](self.line(order)))
            context['_check_material_usage'](order)

    def test_scope_by_requirement_even_without_supplier(self):
        order = self.order(sab_supplier_id=False)
        self.line(order, sab_purchase_requirement_id=1)
        self.line(order)
        with self.assertRaises(ValidationError):
            context['_check_material_usage'](order)

    def test_scope_by_project_or_package(self):
        for key in ('sab_project_ids', 'sab_procurement_bom_ids'):
            order = self.order(sab_supplier_id=False, **{key: [1]})
            self.line(order)
            with self.assertRaises(ValidationError):
                context['_check_material_usage'](order)

    def test_history_not_rechecked(self):
        order = self.order(state='purchase')
        self.line(order)
        context['_check_material_usage'](order)

    def test_conflicting_assignment_blocks(self):
        order = self.order()
        row = self.line(order, sab_purchase_requirement_id=1, sab_free_stock_article_id=2)
        self.assertEqual(context['_material_usage_state'](row), 'unclassified')
        with self.assertRaises(ValidationError):
            context['_check_material_usage'](order)


class TestProjectExtra(unittest.TestCase):
    def setUp(self):
        self.order = NS(company_id=1, sab_project_ids=[1])
        self.package = NS(project_id=1, sab_cabinet_first=True, bom_scope='procurement',
                          state='released', purchase_release_state='released',
                          _sab_purchase_workflow_order=lambda: NS(company_id=1))
        self.cabinet = NS(sab_handover_package_id=self.package, state='released')
        self.package.source_cabinet_bom_ids = [self.cabinet]
        self.order.sab_procurement_bom_ids = [self.package]

    def test_explicit_stock_without_project(self):
        context['_check_extra_usage']('stock', False, False)
        for package, cabinet in [(self.package, False), (False, self.cabinet), (self.package, self.cabinet)]:
            with self.assertRaises(ValidationError):
                context['_check_extra_usage']('stock', package, cabinet)

    def test_project_requires_both(self):
        context['_check_extra_usage']('project_internal', self.package, self.cabinet)
        for package, cabinet in [(False, False), (self.package, False), (False, self.cabinet)]:
            with self.assertRaises(ValidationError):
                context['_check_extra_usage']('project_internal', package, cabinet)

    def test_explicit_ntg_requires_exact_scope(self):
        context['_check_extra_usage']('project_ntg', self.package, self.cabinet)
        for usage, package, cabinet in [(False, self.package, self.cabinet), ('other', self.package, self.cabinet), ('project_ntg', False, self.cabinet), ('project_ntg', self.package, False)]:
            with self.assertRaises(ValidationError):
                context['_check_extra_usage'](usage, package, cabinet)

    def test_valid_target(self):
        context['_check_project_extra_target'](self.order, self.package, self.cabinet)

    def test_foreign_package(self):
        self.order.sab_procurement_bom_ids = []
        with self.assertRaises(ValidationError):
            context['_check_project_extra_target'](self.order, self.package, self.cabinet)

    def test_foreign_project(self):
        self.order.sab_project_ids = [2]
        with self.assertRaises(ValidationError):
            context['_check_project_extra_target'](self.order, self.package, self.cabinet)

    def test_legacy_or_unreleased(self):
        for key, value in [('sab_cabinet_first', False), ('bom_scope', 'total'),
                           ('state', 'draft'), ('purchase_release_state', 'draft')]:
            old = getattr(self.package, key)
            setattr(self.package, key, value)
            with self.assertRaises(ValidationError):
                context['_check_project_extra_target'](self.order, self.package, self.cabinet)
            setattr(self.package, key, old)

    def test_foreign_cabinet(self):
        self.package.source_cabinet_bom_ids = []
        with self.assertRaises(ValidationError):
            context['_check_project_extra_target'](self.order, self.package, self.cabinet)

    def test_wrong_handover(self):
        self.cabinet.sab_handover_package_id = False
        with self.assertRaises(ValidationError):
            context['_check_project_extra_target'](self.order, self.package, self.cabinet)

    def test_foreign_company(self):
        self.package._sab_purchase_workflow_order = lambda: NS(company_id=2)
        with self.assertRaises(ValidationError):
            context['_check_project_extra_target'](self.order, self.package, self.cabinet)

    def test_shortage_match(self):
        context['_check_project_extra_shortage'](NS(shortage_quantity=2), 2)
        for shortage in (0, 1, 3):
            with self.assertRaises(ValidationError):
                context['_check_project_extra_shortage'](NS(shortage_quantity=shortage), 2)

 
class TestPurchaseNtgReview(unittest.TestCase):
    def setUp(self):
        class Id(int):
            @property
            def id(self):
                return int(self)
        self.Id = Id
        self.source = NS(state='sale', sab_offer_release_state='released', sab_project_id=Id(3),
                         company_id=Id(1), partner_id=Id(2), currency_id=Id(4))
        self.cabinet = NS(order_id=self.source, project_id=Id(3),
                          cabinet_line_id=NS(order_id=self.source, line_type='cabinet'))
        self.purchase = NS(company_id=Id(1))
        self.review = NS(sab_revision_of_id=self.source, state='draft', sab_offer_release_state='draft',
                         sab_project_id=Id(3), company_id=Id(1), partner_id=Id(2), currency_id=Id(4),
                         pricelist_id=Id(5), sab_bom_ids=[], invoice_ids=[], sab_purchase_ntg_review=True,
                         sab_purchase_ntg_approved_at=False)

    def test_origin(self):
        context['_check_purchase_ntg_origin'](self.source, self.cabinet, self.purchase)

    def test_wrong_state(self):
        self.source.state = 'draft'
        with self.assertRaises(ValidationError):
            context['_check_purchase_ntg_origin'](self.source, self.cabinet, self.purchase)

    def test_wrong_cabinet(self):
        self.cabinet.cabinet_line_id.order_id = NS()
        with self.assertRaises(ValidationError):
            context['_check_purchase_ntg_origin'](self.source, self.cabinet, self.purchase)

    def test_wrong_company(self):
        self.purchase.company_id = self.Id(9)
        with self.assertRaises(ValidationError):
            context['_check_purchase_ntg_origin'](self.source, self.cabinet, self.purchase)

    def test_valid_review(self):
        context['_check_purchase_ntg_review'](self.source, self.review)

    def test_stale_review(self):
        for field, value in [('state', 'sent'), ('sab_offer_release_state', 'released'),
                             ('partner_id', self.Id(9)), ('company_id', self.Id(9)),
                             ('currency_id', self.Id(9)), ('sab_project_id', self.Id(9)),
                             ('invoice_ids', [1]), ('sab_bom_ids', [1]), ('sab_revision_of_id', NS()),
                             ('sab_purchase_ntg_approved_at', '2026-12-13 08:00:00')]:
            with self.subTest(field=field):
                old = getattr(self.review, field)
                setattr(self.review, field, value)
                with self.assertRaises(ValidationError):
                    context['_check_purchase_ntg_review'](self.source, self.review)
                setattr(self.review, field, old)

    def test_released_and_confirmed_write_blocked(self):
        for vals in [{'state': 'sale'}, {'state': 'sent'}, {'sab_offer_release_state': 'released'}]:
            with self.assertRaises(ValidationError):
                context['_check_purchase_ntg_review_write'](self.review, vals)

    def test_origin_change_blocked(self):
        for key in ('sab_project_id', 'company_id', 'partner_id', 'currency_id', 'pricelist_id'):
            with self.assertRaises(ValidationError):
                context['_check_purchase_ntg_review_write'](self.review, {key: 99})

    def test_normal_edit_and_cancel(self):
        for vals in [{'note': 'review'}, {'state': 'cancel'}, {'partner_id': 2}]:
            context['_check_purchase_ntg_review_write'](self.review, vals)

    def test_cancelled_review_cannot_reopen(self):
        self.review.state = 'cancel'
        with self.assertRaises(ValidationError):
            context['_check_purchase_ntg_review_write'](self.review, {'state': 'draft'})

    def test_non_review_untouched(self):
        self.review.sab_purchase_ntg_review = False
        context['_check_purchase_ntg_review_write'](self.review, {'state': 'sale'})


if __name__ == '__main__':
    unittest.main()
