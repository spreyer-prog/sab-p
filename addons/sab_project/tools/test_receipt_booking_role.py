"""Exercise the actual security override without requiring an Odoo runtime."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


class AccessError(Exception):
    pass


class ValidationError(Exception):
    pass


class Orders(list):
    @property
    def ids(self):
        return list(range(1, len(self) + 1))

    def sudo(self):
        return self

    def __or__(self, other):
        return Orders([*self, *other])

    def invalidate_recordset(self, fields):
        pass


class Env(SimpleNamespace):
    def __getitem__(self, model):
        assert model == "purchase.order"
        return Orders()


class Base:
    def __init__(self, rows, groups=(), sudo=False):
        self.rows = rows
        self.env = Env(is_superuser=lambda: sudo,
                       user=SimpleNamespace(has_group=lambda group: group in groups),
                       cr=SimpleNamespace(execute=lambda *args: None))
        self.calls = []

    def filtered(self, predicate):
        return [row for row in self.rows if predicate(row)]

    def button_validate(self):
        self.calls.append("button")
        return "button"

    def _action_done(self):
        self.calls.append("done")
        return "done"


def movement(*, ident=1, suite=False, source='internal', destination='supplier',
             state='assigned', origin=False):
    return SimpleNamespace(id=ident, state=state,
        location_id=SimpleNamespace(usage=source), location_dest_id=SimpleNamespace(usage=destination),
        purchase_line_id=SimpleNamespace(order_id=SimpleNamespace(sab_is_suite_order=suite)),
        origin_returned_move_id=origin)


def row(*, suite=False, state='assigned', moves=(), orders=()):
    result = SimpleNamespace(sab_is_suite_receipt=suite, state=state, move_ids=moves)
    result.sudo = lambda: result
    result._sab_incoming_orders = lambda: Orders(orders)
    return result


path = Path(__file__).resolve().parents[1] / "models" / "sab_odoo_receipt_security_fix.py"
source = ast.parse(path.read_text(encoding="utf-8"))
source.body = [node for node in source.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))]
# Isolate actual methods without evaluating Odoo field declarations/decorators.
for node in source.body:
    if isinstance(node, ast.ClassDef):
        node.body = [member for member in node.body if isinstance(member, ast.FunctionDef)]
        for member in node.body:
            member.decorator_list = []
namespace = {"models": SimpleNamespace(Model=Base), "AccessError": AccessError,
             "ValidationError": ValidationError, "_": lambda message: message}
exec(compile(source, str(path), "exec"), namespace)
Picking = namespace["StockPickingSabReceiptSecurityFix"]


class TestReceiptBookingRole(unittest.TestCase):
    def test_direct_receipt_requires_warehouse_and_actual_dispatch(self):
        order = SimpleNamespace(state="purchase", sab_order_dispatch_state="sent", sab_order_sent_at=True)
        for method in ("button_validate", "_action_done"):
            with self.subTest(method=method):
                buyer = Picking([row(suite=True, orders=[order])], ("sab_project.group_sab_purchasing",))
                with self.assertRaises(AccessError):
                    getattr(buyer, method)()
                self.assertEqual(buyer.calls, [])
                warehouse = Picking([row(suite=True, orders=[order])], ("sab_project.group_sab_warehouse",))
                for state, sent_at in (("pending", False), ("failed", False), ("sent", False)):
                    order.sab_order_dispatch_state, order.sab_order_sent_at = state, sent_at
                    with self.assertRaises(ValidationError):
                        getattr(warehouse, method)()
                self.assertEqual(warehouse.calls, [])
                order.sab_order_dispatch_state, order.sab_order_sent_at = "sent", True
                getattr(warehouse, method)()
                self.assertEqual(len(warehouse.calls), 1)

    def test_denied_at_both_boundaries_before_super(self):
        for method in ("button_validate", "_action_done"):
            for state in ("draft", "assigned", "waiting"):
                with self.subTest(method=method, state=state):
                    picking = Picking([row(suite=True, state=state)], ("sab_project.group_sab_purchase_approval",))
                    with self.assertRaises(AccessError):
                        getattr(picking, method)()
                    self.assertEqual(picking.calls, [])

    def test_allowed_roles_and_sudo_preserve_native_result(self):
        for groups, sudo in [((), True), (("sab_project.group_sab_warehouse",), False),
                             (("sab_project.group_sab_purchasing",), False)]:
            with self.subTest(groups=groups, sudo=sudo):
                picking = Picking([row(suite=True)], groups, sudo)
                self.assertEqual(picking.button_validate(), "button")
                self.assertEqual(picking._action_done(), "done")
                self.assertEqual(picking.calls, ["button", "done"])

    def test_ordinary_and_completed_records_keep_native_behavior(self):
        picking = Picking([row(), row(suite=True, state='done'), row(suite=True, state='cancel')])
        self.assertEqual(picking.button_validate(), "button")
        self.assertEqual(picking._action_done(), "done")

    def test_mixed_recordset_denied_atomically(self):
        picking = Picking([row(), row(suite=True)])
        with self.assertRaises(AccessError):
            picking._action_done()
        self.assertEqual(picking.calls, [])

    def test_missing_direct_link_does_not_remove_supplier_role_gate(self):
        original = movement(ident=10, suite=True, source='supplier', destination='internal', state='done')
        returned = movement(origin=original)
        for method in ('button_validate', '_action_done'):
            with self.subTest(method=method):
                picking = Picking([row(moves=(returned,))])
                with self.assertRaises(AccessError):
                    getattr(picking, method)()
                self.assertEqual(picking.calls, [])
                allowed = Picking([row(moves=(returned,))], ('sab_project.group_sab_warehouse',))
                getattr(allowed, method)()
                self.assertEqual(len(allowed.calls), 1)

    def test_supplier_origin_chain_and_mixed_recordset(self):
        original = movement(ident=10, suite=True, source='supplier', destination='internal', state='done')
        returned = movement(ident=11, origin=original, state='done')
        replacement = movement(ident=12, origin=returned, source='supplier', destination='internal')
        picking = Picking([row(), row(moves=(replacement,))])
        with self.assertRaises(AccessError):
            picking.button_validate()
        self.assertFalse(picking.calls)

    def test_non_supplier_or_closed_moves_keep_native_behavior(self):
        original = movement(ident=10, suite=True, state='done')
        cyclic = movement(ident=20)
        cyclic.origin_returned_move_id = cyclic
        for move in (movement(origin=original, destination='customer'),
                     movement(origin=original, destination='internal'),
                     movement(origin=original, state='done'), movement(origin=original, state='cancel'),
                     movement(), cyclic):
            with self.subTest(move=move.id):
                self.assertEqual(Picking([row(moves=(move,))]).button_validate(), 'button')


if __name__ == "__main__":
    unittest.main()
