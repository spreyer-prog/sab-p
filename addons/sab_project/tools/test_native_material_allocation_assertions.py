"""Test the acceptance assertion itself, not Odoo's actual persistence."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as Record
import unittest

path = Path(__file__).resolve().parents[1] / 'tests' / 'native_material_allocation_assertions.py'
spec = importlib.util.spec_from_file_location('native_material_allocation_assertions', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
check = module.assert_project_allocation_snapshot


class Records(list):
    def invalidate_recordset(self):
        pass

    def _sab_allocation_rows(self):
        return self.rows


def fixture(aggregated):
    product_ids = (10, 11, 12, 10, 10, 10, 12)
    uom = Record(id=1)
    products = {pid: Record(id=pid) for pid in set(product_ids)}
    lines, requirements, rows = Records(), Records(), Records()
    grouped = {}
    for index, product_id in enumerate(product_ids, 1):
        key = product_id if aggregated else index
        if key not in grouped:
            line = Record(id=len(lines) + 1, product_id=products[product_id],
                          product_uom_id=uom, product_qty=0.0, sab_material_allocation_tracked=True)
            grouped[key] = line
            lines.append(line)
        line = grouped[key]
        line.product_qty += 1
        req = Record(id=index, odoo_purchase_line_id=line, odoo_product_id=products[product_id])
        requirements.append(req)
        rows.append(Record(id=index, purchase_line_id=line, requirement_id=req,
                           stock_article_id=False, allocation_key='requirement:%s' % index,
                           product_id=products[product_id], uom_id=uom, quantity=1.0,
                           initial_uom_id=uom, initial_quantity=1.0))
    lines.rows = rows
    return lines, requirements, dict.fromkeys(range(1, 8), 1.0)


class TestNativeAllocationAssertions(unittest.TestCase):
    def test_baseline_and_target(self):
        for aggregate, count in ((False, 7), (True, 3)):
            with self.subTest(aggregate=aggregate):
                lines, requirements, expected = fixture(aggregate)
                self.assertEqual(len(lines), count)
                self.assertEqual(len(check(self, lines, requirements, expected)), 7)

    def test_duplicate_and_missing_requirement_rejected(self):
        lines, requirements, expected = fixture(True)
        lines.rows[-1].requirement_id = lines.rows[0].requirement_id
        with self.assertRaises(AssertionError):
            check(self, lines, requirements, expected)
        lines, requirements, expected = fixture(True)
        lines.rows.pop()
        with self.assertRaises(AssertionError):
            check(self, lines, requirements, expected)

    def test_equal_totals_do_not_hide_wrong_project_quantities(self):
        lines, requirements, expected = fixture(True)
        lines.rows[0].quantity = 0.5
        lines.rows[3].quantity = 1.5
        with self.assertRaises(AssertionError):
            check(self, lines, requirements, expected)

    def test_source_product_uom_and_reverse_link_rejected(self):
        for field, value in (('product_id', Record(id=999)), ('uom_id', Record(id=2)),
                             ('allocation_key', 'requirement:999'), ('stock_article_id', True),
                             ('initial_uom_id', Record(id=2)), ('initial_quantity', 2.0)):
            with self.subTest(field=field):
                lines, requirements, expected = fixture(True)
                setattr(lines.rows[0], field, value)
                with self.assertRaises(AssertionError):
                    check(self, lines, requirements, expected)
        lines, requirements, expected = fixture(True)
        requirements[0].odoo_purchase_line_id = lines[1]
        with self.assertRaises(AssertionError):
            check(self, lines, requirements, expected)

    def test_recreated_row_and_commercial_quantity_rejected(self):
        lines, requirements, expected = fixture(True)
        before = check(self, lines, requirements, expected)
        self.assertEqual(check(self, lines, requirements, expected, snapshot=before), before)
        lines.rows[0].id = 999
        with self.assertRaises(AssertionError):
            check(self, lines, requirements, expected, snapshot=before)
        lines, requirements, expected = fixture(True)
        lines[0].product_qty += 1.0
        with self.assertRaises(AssertionError):
            check(self, lines, requirements, expected)

    def test_cross_project_topup_not_double_counted(self):
        lines, requirements, expected = fixture(True)
        line = lines[0]
        lines = Records([line])
        rows = [r for r in requirements if r.odoo_purchase_line_id == line][:2]
        requirements = Records(rows)
        lines.rows = Records([Record(id=r.id, purchase_line_id=line, requirement_id=r,
                            stock_article_id=False, allocation_key='requirement:%s' % r.id,
                            product_id=line.product_id, uom_id=line.product_uom_id, quantity=q,
                            initial_uom_id=line.product_uom_id, initial_quantity=q)
                            for r, q in zip(requirements, (11.0, 4.0))])
        expected = {r.id: q for r, q in zip(requirements, (11.0, 4.0))}
        line.product_qty = 15.0
        self.assertEqual(len(check(self, lines, requirements, expected)), 2)
        lines.rows[1].quantity = 9.0
        line.product_qty = 20.0
        with self.assertRaises(AssertionError):
            check(self, lines, requirements, expected)


if __name__ == '__main__':
    unittest.main()
