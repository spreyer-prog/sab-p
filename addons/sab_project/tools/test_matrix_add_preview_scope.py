"""Isolated checks for persisted scope and Odoo onchange pseudo-identities."""
from types import SimpleNamespace
import unittest
import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_add.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
NS = {}
exec(compile(ast.Module(body=[node for node in TREE.body if isinstance(node, ast.FunctionDef)
                            and node.name == '_matrix_add_preview_scope'], type_ignores=[]), str(SOURCE), 'exec'), NS)
scope = NS['_matrix_add_preview_scope']


class Records:
    def __init__(self, ids=(), origins=None, revisions=None):
        self.ids = tuple(ids)
        self.origins = origins
        self.revisions = revisions or {}
        self.access = []

    @property
    def _origin(self):
        if self.origins is None:
            return self
        return Records([i for i in self.origins if i is not None], revisions=self.revisions)

    def __len__(self):
        return len(self.ids)

    def __sub__(self, other):
        return Records([i for i in self.ids if i not in other.ids], revisions=self.revisions)

    def __iter__(self):
        return iter(SimpleNamespace(id=i, sab_material_revision=self.revisions.get(i, 0)) for i in self.ids)

    def check_access(self, mode):
        self.access.append(mode)


class Order:
    def __init__(self, editable):
        self.editable = editable
        self._origin = self
        self.access = []

    def check_access(self, mode):
        self.access.append(mode)

    def _sab_matrix_editable_cabinets(self):
        return self.editable


class Source:
    def __init__(self, order):
        self.order_id = order
        self.available_cabinet_ids = Records([1, 3])
        self.source_revisions = {'1': 2, '3': 4}
        self.applied = False
        self.access = []

    def check_access(self, mode):
        self.access.append(mode)


class PreviewScopeTests(unittest.TestCase):
    def setUp(self):
        self.order = Order(Records([1, 3]))
        self.source = Source(self.order)
        self.wizard = SimpleNamespace(_origin=self.source, order_id=self.order,
            cabinet_ids=Records(['NewId_1', 'NewId_3'], [1, 3], {1: 2, 3: 4}))

    def test_onchange_uses_real_ids_and_server_scope(self):
        order, selected = scope(self.wizard)
        self.assertIs(order, self.order)
        self.assertEqual(selected.ids, (1, 3))
        self.assertEqual(self.source.access, ['read'])
        self.assertEqual(self.order.access, ['read'])
        self.assertEqual(selected.access, ['read'])

    def test_persisted_selection_unchanged(self):
        self.wizard.cabinet_ids = Records([1, 3], revisions={1: 2, 3: 4})
        self.assertEqual(scope(self.wizard)[1].ids, (1, 3))

    def test_unsaved_or_empty_selection_rejected(self):
        for selected in (Records(), Records(['NewId_1', 'fresh'], [1, None], {1: 2})):
            self.wizard.cabinet_ids = selected
            self.assertIsNone(scope(self.wizard))

    def test_foreign_or_released_selection_rejected(self):
        self.wizard.cabinet_ids = Records(['NewId_9'], [9])
        self.assertIsNone(scope(self.wizard))
        self.wizard.cabinet_ids = Records(['NewId_3'], [3], {3: 4})
        self.order.editable = Records([1])
        self.assertIsNone(scope(self.wizard))

    def test_stale_revision_rejected(self):
        self.wizard.cabinet_ids = Records(['NewId_3'], [3], {3: 5})
        self.assertIsNone(scope(self.wizard))

    def test_applied_or_wrong_order_rejected(self):
        self.source.applied = True
        self.assertIsNone(scope(self.wizard))
        self.source.applied = False
        self.wizard.order_id = Order(Records([1, 3]))
        self.assertIsNone(scope(self.wizard))

    def test_cannot_forge_scope_using_onchange_fields(self):
        self.wizard.available_cabinet_ids = Records([9])
        self.wizard.source_revisions = {'9': 0}
        self.wizard.cabinet_ids = Records(['NewId_9'], [9])
        self.assertIsNone(scope(self.wizard))

    def test_no_persisted_origin_rejected(self):
        self.wizard._origin = None
        self.assertIsNone(scope(self.wizard))

    def test_read_access_not_bypassed(self):
        def deny(mode):
            raise PermissionError(mode)
        self.source.check_access = deny
        with self.assertRaises(PermissionError):
            scope(self.wizard)

if __name__ == '__main__':
    unittest.main()
