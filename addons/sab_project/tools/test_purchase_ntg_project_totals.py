"""Isolated checks of the actual project aggregate method; no Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def aggregate_method():
    tree = ast.parse((ROOT / 'models/project_project.py').read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ProjectProject')
    return next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '_compute_sab_offer_totals')


def run_aggregate(projects):
    method = aggregate_method()
    method.decorator_list = []
    ns = {}
    exec(compile(ast.Module(body=[method], type_ignores=[]), '<actual project aggregate>', 'exec'), ns)
    ns[method.name](projects)


class Rows(list):
    def filtered(self, predicate):
        return Rows(row for row in self if predicate(row))

    def mapped(self, field):
        return [getattr(row, field) for row in self]


def order(state, amount, hours, technical=False):
    return SimpleNamespace(state=state, amount_total=amount, sab_calculated_hours=hours,
                           sab_purchase_ntg_review=technical)


def project(*rows):
    return SimpleNamespace(sab_sale_order_ids=Rows(rows))


class TestPurchaseNtgProjectTotals(unittest.TestCase):
    def test_internal_copy_and_additional_ntg_never_inflate_project(self):
        p = project(order('sale', 1000, 10), order('draft', 1250, 12, True))
        run_aggregate([p])
        self.assertEqual((p.sab_offer_amount, p.sab_calculated_hours), (1000, 10))

    def test_normal_drafts_and_separate_orders_remain_in_existing_sum(self):
        p = project(order('sale', 1000, 10), order('draft', 200, 2),
                    order('sent', 300, 3), order('cancel', 400, 4),
                    order('draft', 5000, 50, True))
        run_aggregate([p])
        self.assertEqual((p.sab_offer_amount, p.sab_calculated_hours), (1500, 15))

    def test_no_bill_and_multiple_revisions_are_excluded(self):
        p = project(order('sale', 80, 8), order('cancel', 90, 9, True),
                    order('draft', 100, 10, True), order('draft', 110, 11, True))
        run_aggregate([p])
        self.assertEqual((p.sab_offer_amount, p.sab_calculated_hours), (80, 8))

    def test_flag_is_explicit_not_a_name_or_state_heuristic(self):
        regular = order('draft', 50, 5)
        regular.name = 'NTG normal'
        p = project(regular, order('sale', 70, 7, True))
        run_aggregate([p])
        self.assertEqual((p.sab_offer_amount, p.sab_calculated_hours), (50, 5))

    def test_empty_project_and_project_isolation(self):
        a, b = project(), project(order('draft', 7, 1, True))
        c = project(order('sale', 300, 4))
        run_aggregate([a, b, c])
        self.assertEqual([(p.sab_offer_amount, p.sab_calculated_hours) for p in (a, b, c)],
                         [(0, 0), (0, 0), (300, 4)])

    def test_stored_field_dependencies_include_review_flag(self):
        method = aggregate_method()
        deps = {arg.value for dec in method.decorator_list if isinstance(dec, ast.Call)
                for arg in dec.args if isinstance(arg, ast.Constant)}
        self.assertTrue({'sab_sale_order_ids.state', 'sab_sale_order_ids.amount_total',
                         'sab_sale_order_ids.sab_calculated_hours',
                         'sab_sale_order_ids.sab_purchase_ntg_review'}.issubset(deps))

    def test_project_list_distinguishes_review_and_original(self):
        root = ET.parse(ROOT / 'views/project_project_views.xml')
        view = root.find(".//page[@name='sab_quotations']/field[@name='sab_sale_order_ids']/list")
        self.assertIsNotNone(view)
        self.assertEqual(view.get('decoration-muted'), 'sab_purchase_ntg_review')
        for name in ('sab_purchase_ntg_review', 'sab_revision_of_id', 'sab_purchase_ntg_pending_billing',
                     'sab_purchase_ntg_no_bill_current'):
            self.assertEqual(view.find(f"field[@name='{name}']").get('readonly'), '1')


if __name__ == '__main__':
    unittest.main()
