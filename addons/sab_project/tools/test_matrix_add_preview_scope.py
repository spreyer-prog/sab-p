"""Isolated checks for persisted project/order scope and onchange pseudo-identities."""
from types import SimpleNamespace
import unittest
import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'models/sab_material_matrix_add.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
NAMES = {'_matrix_add_preview_scope', '_matrix_add_scope', '_matrix_add_company'}
NS = {'_': lambda value: value, 'ValidationError': ValueError, 'AccessError': PermissionError,
      '_project_matrix_members': lambda orders, project, company:
          [(o, b) for o in orders for b in o.sab_matrix_cabinet_ids]}
exec(compile(ast.Module(body=[node for node in TREE.body if isinstance(node, ast.FunctionDef)
                            and node.name in NAMES], type_ignores=[]), str(SOURCE), 'exec'), NS)
scope = NS['_matrix_add_preview_scope']
resolve = NS['_matrix_add_scope']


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

    def __and__(self, other):
        return Records([i for i in self.ids if i in other.ids], revisions=self.revisions)

    def __or__(self, other):
        return Records(dict.fromkeys(self.ids + other.ids), revisions={**self.revisions, **other.revisions})

    def __iter__(self):
        return iter(SimpleNamespace(id=i, sab_material_revision=self.revisions.get(i, 0),
                                    sab_material_baseline_known=True) for i in self.ids)

    def browse(self, ids=()):
        return Records(ids, revisions=self.revisions)

    def sorted(self, field):
        assert field == 'id'
        return self.browse(sorted(self.ids))

    def filtered(self, field):
        return self.browse([r.id for r in self if getattr(r, field)])

    def check_access(self, mode):
        self.access.append(mode)


class Order:
    def __init__(self, editable, id=1, cabinets=None):
        self.editable = editable
        self.id = id
        self.ids = [id]
        self.company_id = 1
        self.sab_matrix_cabinet_ids = editable if cabinets is None else cabinets
        self._origin = self
        self.access = []

    def ensure_one(self):
        pass

    def __iter__(self):
        return iter([self])

    def check_access(self, mode):
        self.access.append(mode)

    def _sab_matrix_editable_cabinets(self):
        self.check_access('read')
        return self.editable


class Orders(list):
    @property
    def ids(self):
        return [o.id for o in self]


class Empty:
    company_id = False

    @property
    def _origin(self):
        return self

    def __bool__(self):
        return False


class Project:
    def __init__(self, orders):
        self.orders = Orders(orders)
        self._origin = self
        self.env = self

    company = 1

    def ensure_one(self):
        pass

    def _sab_project_matrix_orders(self):
        return self.orders

    def __getitem__(self, name):
        assert name == 'sab.project.bom'
        return Records()


class Source:
    def __init__(self, order, project=None):
        self.order_id = order
        self.project_id = project or Empty()
        self.scope_company_id = 1
        self.scope_order_ids = sorted(project.orders.ids) if project else order.ids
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
            project_id=self.source.project_id,
            cabinet_ids=Records(['NewId_1', 'NewId_3'], [1, 3], {1: 2, 3: 4}))

    def project_scope(self):
        self.order = Order(Records([1]), id=1, cabinets=Records([1, 2]))
        second = Order(Records([3]), id=2)
        project = Project([self.order, second])
        self.source = Source(Empty(), project)
        self.wizard._origin = self.source
        self.wizard.order_id = self.source.order_id
        self.wizard.project_id = project
        return project

    def test_onchange_uses_real_ids_and_server_scope(self):
        company, cabinets, selected = scope(self.wizard)
        self.assertEqual(company, 1)
        self.assertEqual(cabinets.ids, (1, 3))
        self.assertEqual(selected.ids, (1, 3))
        self.assertEqual(self.source.access, ['read'])
        self.assertEqual(self.order.access, ['read'])
        self.assertEqual(selected.access, ['read'])

    def test_project_scope_combines_orders_but_not_released_cabinets(self):
        project = self.project_scope()
        company, cabinets, selected = scope(self.wizard)
        self.assertEqual(company, 1)
        self.assertEqual(cabinets.ids, (1, 2, 3))
        self.assertEqual(selected.ids, (1, 3))
        self.wizard.cabinet_ids = Records([2], revisions={2: 1})
        self.assertIsNone(scope(self.wizard))
        self.wizard.cabinet_ids = Records([1, 3], revisions={1: 2, 3: 4})
        project.orders.append(Order(Records([4]), id=4))
        self.assertIsNone(scope(self.wizard))

    def test_project_company_and_scope_are_not_forgeable(self):
        project = self.project_scope()
        project.company = 2
        self.assertIsNone(scope(self.wizard))
        project.company = 1
        self.wizard.project_id = Project(project.orders)
        self.assertIsNone(scope(self.wizard))
        with self.assertRaises(ValueError):
            resolve(self.order, project, 1)
        with self.assertRaises(ValueError):
            resolve(Empty(), Empty(), 1)

    def test_persisted_selection_unchanged(self):
        self.wizard.cabinet_ids = Records([1, 3], revisions={1: 2, 3: 4})
        self.assertEqual(scope(self.wizard)[2].ids, (1, 3))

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
