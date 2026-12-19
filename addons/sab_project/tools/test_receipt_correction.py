"""Isolated checks of the actual correction guards (not Odoo integration)."""
import ast
import unittest
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from math import isfinite
from pathlib import Path
from types import SimpleNamespace as NS


ROOT = Path(__file__).resolve().parents[1]


class ValidationError(Exception):
    pass


def load_functions():
    ns = dict(Decimal=Decimal, InvalidOperation=InvalidOperation, isfinite=isfinite,
              ValidationError=ValidationError,
              _entry_stock_quantities=lambda line: line.evidence,
              _pending_receipt_quantities=lambda line, active, unit: (sum(m.quantity for m in active), 0))
    for path, names in (
        ('wizard/sab_receipt_move_distribution.py', {'_entry_grid_quantity'}),
        ('models/sab_odoo_purchase_project_status.py', {'_check_entry_unit'}),
        ('wizard/sab_receipt_correction.py', {'_correction_amounts', '_stock_amount', '_open_receipt_gaps', '_correction_balance'}),
    ):
        tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        if {n.name for n in nodes} != names:
            raise AssertionError('Missing actual implementation: ' + path)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), path, 'exec'), ns)
    return ns


class Unit:
    def __init__(self, factor=1, rounding=1, reference='pcs'):
        self.factor, self.rounding, self.reference = factor, rounding, reference

    def _has_common_reference(self, target):
        return self.reference == target.reference

    def _compute_quantity(self, quantity, target, *, round):
        if round:
            raise AssertionError('No rounding of a physical correction permitted')
        return quantity * self.factor / target.factor


class Rows(list):
    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))


class ReceiptCorrectionTest(unittest.TestCase):
    def setUp(self):
        self.ns = load_functions()
        self.select = self.ns['_correction_amounts']
        self.rows = [(10, 6, 2, 1), (20, 3, 0, 1)]

    def test_partial_correction_with_previous_return(self):
        self.assertEqual(self.select(self.rows, [(10, 4), (20, 0)]), {10: 4.0})

    def test_multiple_origins(self):
        self.assertEqual(self.select(self.rows, [(20, 3), (10, 1)]), {10: 1.0, 20: 3.0})

    def test_overcorrection_is_blocked(self):
        with self.assertRaises(ValueError):
            self.select(self.rows, [(10, 5)])

    def test_invalid_prior_history_is_blocked(self):
        with self.assertRaises(ValueError):
            self.select([(10, 6, 7, 1)], [(10, 1)])

    def test_duplicate_or_foreign_origin_is_blocked(self):
        for entries in ([(10, 1), (10, 1)], [(10, 0), (10, 1)], [(99, 1)]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.select(self.rows, entries)
        with self.assertRaises(ValueError):
            self.select(self.rows + self.rows, [(10, 1)])

    def test_zero_negative_fraction_nonfinite_are_blocked(self):
        for amount in (0, -1, 0.1, float('nan'), float('inf')):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                self.select(self.rows, [(10, amount)])

    def test_fractional_stock_unit(self):
        self.assertEqual(self.select([(10, 12.5, 2.5, 0.5)], [(10, 9.5)]), {10: 9.5})

    def test_pack_conversion(self):
        self.assertEqual(self.ns['_stock_amount'](2, Unit(6), Unit()), 12.0)
        self.assertEqual(self.ns['_stock_amount'](0.5, Unit(6, 0.5), Unit()), 3.0)

    def test_unit_mismatch_and_unrepresentable_amount(self):
        convert = self.ns['_stock_amount']
        with self.assertRaises(ValidationError):
            convert(2, Unit(reference='kg'), Unit())
        with self.assertRaises(ValueError):
            convert(0.1, Unit(6, 0.1), Unit())

    def order(self, ordered, received, pending):
        line = NS(id=10, evidence=(Unit(), ordered, received),
                  move_ids=Rows([NS(state='assigned', quantity=q) for q in pending]
                                + [NS(state='done', quantity=received)]))
        return NS(_sab_receipt_stock_lines=lambda: [line])

    def test_recovery_gap_after_full_receipt(self):
        gaps = self.ns['_open_receipt_gaps']
        self.assertEqual(gaps(self.order(6, 4, [])), {10: 2.0})
        self.assertEqual(gaps(self.order(6, 4, [2]), require_complete=True), {})

    def test_recovery_gap_after_partial_receipt(self):
        gaps = self.ns['_open_receipt_gaps']
        self.assertEqual(gaps(self.order(6, 1, [4])), {10: 1.0})
        self.assertEqual(gaps(self.order(6, 1, [4, 1]), require_complete=True), {})
        self.assertEqual(gaps(self.order(6, 7, []), require_complete=True), {})

    def test_existing_unexplained_gap_or_excess_is_blocked(self):
        gaps = self.ns['_open_receipt_gaps']
        with self.assertRaises(ValidationError):
            gaps(self.order(6, 4, [1]), require_complete=True)
        with self.assertRaises(ValidationError):
            gaps(self.order(6, 4, [3]))

    def test_audit_fields_cannot_be_forged_in_create_or_write(self):
        path = ROOT / 'wizard/sab_receipt_correction.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        original = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                        and n.name == 'StockPickingSabReceiptCorrection')
        methods = [n for n in original.body if isinstance(n, ast.FunctionDef)
                   and n.name in ('create', 'write')]
        for method in methods:
            method.decorator_list = []
        audit = next(n for n in tree.body if isinstance(n, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == '_AUDIT_FIELDS'
                             for target in n.targets))
        class Base:
            def create(self, vals):
                return vals
            def write(self, vals):
                return vals
        ns = dict(ValidationError=ValidationError, Base=Base)
        original.bases = [ast.Name(id='Base', ctx=ast.Load())]
        original.body = methods
        exec(compile(ast.fix_missing_locations(ast.Module(body=[audit, original], type_ignores=[])),
                     str(path), 'exec'), ns)
        model = ns['StockPickingSabReceiptCorrection']()
        model.env = NS(context={})
        for key in ns['_AUDIT_FIELDS']:
            with self.subTest(field=key), self.assertRaises(ValidationError):
                model.create([{key: 1}])
            with self.subTest(field=key), self.assertRaises(ValidationError):
                model.write({key: False})
            model.env.context = {'default_' + key: 1}
            with self.subTest(default=key), self.assertRaises(ValidationError):
                model.create([{}])
            model.env.context = {}
        self.assertEqual(model.create([{'name': 'normal'}]),
                         [dict(name='normal', **{key: False for key in ns['_AUDIT_FIELDS']})])
        self.assertEqual(model.write({'name': 'normal'}), {'name': 'normal'})

    def test_correction_view_is_explicit_and_role_limited(self):
        root = ET.parse(ROOT / 'wizard/sab_receipt_correction_views.xml').getroot()
        book = root.find(".//button[@name='action_sab_book_receipt_correction']")
        self.assertTrue(book.get('confirm'))
        self.assertEqual(book.get('type'), 'object')
        open_button = root.find(".//button[@name='action_sab_open_receipt_correction']")
        self.assertIn('sab_project.group_sab_purchasing', open_button.get('groups'))
        self.assertIn("state != 'done'", open_button.get('invisible'))
        self.assertEqual(root.find(".//field[@name='sab_correction_reason']").get('required'), '1')


class ReceiptCorrectionBalanceTest(unittest.TestCase):
    def setUp(self):
        self.balance = load_functions()['_correction_balance']
        self.unit = Unit()
        self.origin = NS(id=1, state='done', purchase_line_id=5, origin_returned_move_id=False,
                         product_id=NS(uom_id=self.unit, is_storable=True, tracking='none'),
                         company_id=8, location_id=11, location_dest_id=12,
                         quantity=6, product_uom=self.unit)

    def prior(self, **kw):
        vals = dict(id=2, state='done', to_refund=True, purchase_line_id=5,
                    origin_returned_move_id=self.origin, product_id=self.origin.product_id,
                    company_id=8, location_id=12, location_dest_id=11,
                    quantity=2, product_uom=self.unit)
        vals.update(kw)
        return NS(**vals)

    def test_initial_multiple_and_exhausted(self):
        self.assertEqual(self.balance(self.origin, []), (6, 0, 6))
        self.assertEqual(self.balance(self.origin, [self.prior(), self.prior(id=3, quantity=1)]), (6, 3, 3))
        self.assertEqual(self.balance(self.origin, [self.prior(quantity=6)]), (6, 6, 0))

    def test_compatible_pack_and_unrelated_move(self):
        self.origin.product_uom = Unit(6)
        self.origin.quantity = 2
        self.assertEqual(self.balance(self.origin, [self.prior(quantity=5)]), (12, 5, 7))
        self.assertEqual(self.balance(self.origin, [self.prior(origin_returned_move_id=False)]), (12, 0, 12))

    def test_open_or_inconsistent_return(self):
        for kw in (dict(state='assigned'), dict(state='cancel'), dict(to_refund=False),
                   dict(purchase_line_id=6), dict(company_id=9), dict(location_id=13),
                   dict(product_id=NS()), dict(location_dest_id=14)):
            with self.subTest(kw=kw), self.assertRaises(ValidationError):
                self.balance(self.origin, [self.prior(**kw)])

    def test_duplicate_excess_and_bad_unit(self):
        for moves in ([self.prior(), self.prior()], [self.prior(quantity=7)],
                      [self.prior(product_uom=Unit(reference='kg'))]):
            with self.subTest(moves=moves), self.assertRaises(ValidationError):
                self.balance(self.origin, moves)

    def test_exact_decimal_balance_and_invalid_origin(self):
        self.unit.rounding = 0.1
        self.origin.quantity = 0.3
        self.assertEqual(self.balance(self.origin, [self.prior(quantity=0.1),
                         self.prior(id=3, quantity=0.2)]), (0.3, 0.3, 0))
        self.origin.state = 'assigned'
        with self.assertRaises(ValidationError):
            self.balance(self.origin, [])

    def test_view_exposes_balance_without_editing_it(self):
        tree = ET.parse(ROOT / 'wizard/sab_receipt_correction_views.xml')
        for field in ('sab_correction_returned_stock_qty', 'sab_correction_remaining_stock_qty',
                      'sab_correction_stock_uom_id', 'sab_correction_balance_issue'):
            self.assertEqual(tree.find(".//field[@name='%s']" % field).get('readonly'), '1')
        self.assertIn('sab_correction_remaining_stock_qty == 0',
                      tree.find(".//field[@name='quantity']").get('readonly'))


if __name__ == '__main__':
    unittest.main()
