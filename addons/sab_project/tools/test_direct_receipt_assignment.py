import unittest
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as Record

check = run_path(str(Path(__file__).resolve().parents[1] / 'models' / 'sab_direct_receipt_assignment.py'))['check_direct_receipt_assignment']


class DirectReceiptAssignmentTests(unittest.TestCase):
    def setUp(self):
        company, product, project, package, cabinet = (object() for _ in range(5))
        order = Record(sab_is_suite_order=True, company_id=company)
        self.line = Record(order_id=order, product_id=product)
        self.req = Record(odoo_purchase_line_id=self.line, odoo_product_id=product,
                          project_id=project, bom_id=package, source_cabinet_bom_id=cabinet)
        self.line.sab_purchase_requirement_id = self.req
        self.move = Record(purchase_line_id=self.line, company_id=company, product_id=product,
                           sab_purchase_requirement_id=self.req, sab_project_id=project,
                           sab_procurement_bom_id=package, sab_source_cabinet_bom_id=cabinet)

    def reject(self):
        with self.assertRaisesRegex(ValueError, 'Materialzuordnung'):
            check(self.move)

    def test_exact_assignment(self):
        check(self.move)

    def test_each_missing_assignment(self):
        for field in ('sab_purchase_requirement_id', 'sab_project_id', 'sab_procurement_bom_id', 'sab_source_cabinet_bom_id'):
            with self.subTest(field=field):
                original = getattr(self.move, field)
                setattr(self.move, field, False)
                self.reject()
                setattr(self.move, field, original)

    def test_each_foreign_assignment(self):
        for field in ('sab_purchase_requirement_id', 'sab_project_id', 'sab_procurement_bom_id', 'sab_source_cabinet_bom_id'):
            with self.subTest(field=field):
                original = getattr(self.move, field)
                setattr(self.move, field, object())
                self.reject()
                setattr(self.move, field, original)

    def test_no_purchase_line(self):
        self.move.purchase_line_id = False
        self.reject()

    def test_missing_inverse(self):
        self.req.odoo_purchase_line_id = False
        self.reject()

    def test_wrong_company(self):
        self.move.company_id = object()
        self.reject()

    def test_wrong_product(self):
        self.move.product_id = object()
        self.reject()

    def test_wrong_requirement_product(self):
        self.req.odoo_product_id = object()
        self.reject()

    def test_foreign_order_marker(self):
        self.line.order_id.sab_is_suite_order = False
        self.reject()

    def test_free_stock_no_assignment(self):
        self.line.sab_purchase_requirement_id = False
        for field in ('sab_purchase_requirement_id', 'sab_project_id', 'sab_procurement_bom_id', 'sab_source_cabinet_bom_id'):
            setattr(self.move, field, False)
        check(self.move)
        self.move.sab_project_id = object()
        self.reject()

    def test_legacy_cabinet_absent_on_both(self):
        self.req.source_cabinet_bom_id = False
        self.move.sab_source_cabinet_bom_id = False
        check(self.move)


if __name__ == '__main__':
    unittest.main()
