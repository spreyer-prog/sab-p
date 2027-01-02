"""Isolated finalizer regression; no native Odoo runtime is required."""
import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

MODELS = Path(__file__).resolve().parents[1] / "models"
spec = importlib.util.spec_from_file_location("boundary", MODELS / "sab_stock_booking_boundary.py")
boundary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boundary)


class Records(list):
    @property
    def ids(self):
        return [row.id for row in self]

    def filtered(self, predicate):
        return Records(row for row in self if predicate(row))

    @property
    def move_ids(self):
        return Records(move for picking in self for move in picking.move_ids)


def move(identity, state, *, supplier=True, requirement=True):
    return SimpleNamespace(
        id=identity, state=state, sab_purchase_requirement_id=requirement,
        location_dest_id=SimpleNamespace(usage="supplier" if supplier else "internal"),
        _is_purchase_return=lambda: False,
    )


class NativeFinalizer(Records):
    def _action_done(self):
        for picking in self:
            for row in picking.move_ids:
                if row.state == "assigned":
                    row.state = "done"
            picking.move_ids.extend(picking.new_moves)
        return "native-result"


def load_finalizer():
    source = MODELS / "sab_odoo_supplier_return_assignment_fix.py"
    node = next(n for n in ast.parse(source.read_text()).body
                if isinstance(n, ast.ClassDef) and n.name == "StockPickingSabSupplierReturnFinalize")
    node.bases = [ast.Name(id="NativeFinalizer", ctx=ast.Load())]
    calls = []
    bindings = []

    def preflight(row, **kw):
        calls.append((row.id, kw))
        return {"verified_id": row.id}

    def bind(picking, row, values):
        # The real binder is covered separately by test_direct_return_purchase_link.
        # Here verify its position and input at the finalizer boundary.
        assert row in picking.move_ids
        assert row.state not in ("done", "cancel")
        assert values == {"verified_id": row.id}
        assert calls[-1] == (row.id, {"check_existing": True})
        bindings.append(row.id)

    namespace = dict(NativeFinalizer=NativeFinalizer,
                     _project_return_assignment=preflight,
                     _bind_missing_direct_return_line=bind,
                     completed_move_ids=boundary.completed_move_ids,
                     newly_completed_moves=boundary.newly_completed_moves)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), str(source), "exec"), namespace)
    return namespace[node.name], calls, bindings


class TestStockBookingBoundary(unittest.TestCase):
    def test_snapshot_is_immutable_after_native_mutation(self):
        old, pending = move(1, "done"), move(2, "assigned")
        rows = Records([old, pending])
        seen = boundary.completed_move_ids(rows)
        pending.state = "done"
        self.assertEqual(seen, frozenset({1}))
        self.assertEqual(boundary.newly_completed_moves(rows, seen).ids, [2])

    def test_native_split_new_identity_is_included(self):
        rows = Records([move(1, "done"), move(2, "assigned")])
        seen = boundary.completed_move_ids(rows)
        rows.append(move(3, "done"))
        self.assertEqual(boundary.newly_completed_moves(rows, seen).ids, [3])

    def test_open_cancelled_and_draft_never_count(self):
        rows = Records([move(1, "done"), move(2, "assigned"), move(3, "cancel"), move(4, "draft")])
        self.assertFalse(boundary.newly_completed_moves(rows, {1}))

    def test_empty_recordset(self):
        self.assertFalse(boundary.completed_move_ids(Records()))
        self.assertFalse(boundary.newly_completed_moves(Records(), set()))

    def _run_finalizer(self, rows, new_moves=(), other_rows=()):
        finalizer, preflight, bindings = load_finalizer()
        mirrored = []
        def picking(items, extra):
            return SimpleNamespace(move_ids=Records(items), new_moves=list(extra),
                                   _sab_bridge_done_purchase_move=lambda row: mirrored.append(row.id))
        value = finalizer([picking(rows, new_moves), picking(other_rows, ())])._action_done()
        self.assertEqual(value, "native-result")
        self.assertEqual(bindings, [identity for identity, _ in preflight])
        return mirrored, preflight

    def test_existing_completed_return_is_not_replayed(self):
        mirrored, preflight = self._run_finalizer([move(1, "done"), move(2, "assigned")])
        self.assertEqual(mirrored, [2])
        self.assertEqual(preflight, [(2, {"check_existing": True})])

    def test_old_done_only_has_no_mirroring_or_preflight(self):
        self.assertEqual(self._run_finalizer([move(1, "done")]), ([], []))

    def test_new_split_return_is_mirrored(self):
        mirrored, _ = self._run_finalizer([move(1, "done")], new_moves=[move(2, "done")])
        self.assertEqual(mirrored, [2])

    def test_multi_picking_excludes_old_and_unrelated(self):
        mirrored, preflight = self._run_finalizer(
            [move(1, "done"), move(2, "assigned", supplier=False)],
            other_rows=[move(3, "assigned"), move(4, "assigned", requirement=False), move(5, "cancel")])
        self.assertEqual(mirrored, [3])
        self.assertEqual(preflight, [(i, {"check_existing": True}) for i in (2, 3, 4)])


if __name__ == "__main__":
    unittest.main()
