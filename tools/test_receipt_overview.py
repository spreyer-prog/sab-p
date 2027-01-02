"""Execute the actual receipt overview compute body without an Odoo runtime."""
import ast
import types
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "addons/sab_project/models/sab_receipt_line_delete_fix.py"
tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
method = next(n for c in tree.body if isinstance(c, ast.ClassDef)
              for n in c.body if isinstance(n, ast.FunctionDef)
              and n.name == "_compute_sab_receipt_overview")
method.decorator_list = []
class ValidationError(Exception):
    pass


def overview(line):
    ordered, received = line.product_qty, line.qty_received
    if received < 0:
        raise ValidationError("negative net quantity")
    if abs(received - round(received, 2)) > 1e-9:
        raise ValidationError("nonrepresentable quantity")
    state = ("over" if received > ordered else "full" if received == ordered
             else "partial" if received else "open")
    return line.product_uom_id, ordered, received, max(ordered-received, 0), state


namespace = {"ValidationError": ValidationError, "_receipt_overview_values": overview}
exec(compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE), "exec"), namespace)
compute = namespace[method.name]
N = types.SimpleNamespace


class TestReceiptOverview(unittest.TestCase):
    def check(self, ordered, received, expected, qty, **kw):
        line = N(order_id=N(sab_is_suite_order=True, state="purchase"),
                 display_type=False, product_id=N(type="consu"),
                 product_uom_id=N(compare=lambda a, b: (round(a-b, 2)>0)-(round(a-b, 2)<0),
                                  _compute_quantity=lambda qty, target, round=False: qty),
                 product_qty=ordered, qty_received=received)
        line.__dict__.update(kw)
        compute([line])
        self.assertEqual((line.sab_receipt_line_status, line.sab_receipt_open_qty), (expected, qty))

    def test_open(self): self.check(4, 0, "open", 4)
    def test_partial(self): self.check(4, 2, "partial", 2)
    def test_full(self): self.check(4, 4, "full", 0)
    def test_over(self): self.check(4, 5, "over", 0)
    def test_net_return(self): self.check(4, -1, "issue", 0)
    def test_rounding(self): self.check(4, 3.999, "issue", 0)
    def test_non_suite(self): self.check(4, 0, "na", 0, order_id=N(sab_is_suite_order=False, state="purchase"))
    def test_draft(self): self.check(4, 0, "na", 0, order_id=N(sab_is_suite_order=True, state="draft"))
    def test_service(self): self.check(4, 0, "na", 0, product_id=N(type="service"))
    def test_section(self): self.check(4, 0, "na", 0, display_type="line_section")
