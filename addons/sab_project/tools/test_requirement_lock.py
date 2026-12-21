"""Isolated execution of production guard with mocked cursor (not PostgreSQL)."""
import ast
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase, main
from unittest.mock import Mock

class AccessError(Exception): pass
class ValidationError(Exception): pass
class LockNotAvailable(Exception): pass

class Cursor:
    def __init__(self, trace, *, rows=None, conflict=False):
        self.trace, self.rows, self.conflict = trace, rows, conflict
    @contextmanager
    def savepoint(self, *, flush):
        self.trace.append(('savepoint', flush))
        try:
            yield
        except Exception:
            self.trace.append(('rollback',))
            raise
    def execute(self, query, params):
        self.trace.append(('lock', query, params))
        self.ids = params[0]
        if self.conflict:
            raise LockNotAvailable()
    def fetchall(self):
        return self.rows if self.rows is not None else [(i,) for i in self.ids]

class Requirements:
    def __init__(self, trace, ids=(), **kw):
        self.trace, self.ids, self.kw = trace, list(ids), kw
        self.env = NS(cr=Cursor(trace, rows=kw.get('rows'), conflict=kw.get('conflict',False)))
    def browse(self, ids):
        return Requirements(self.trace, ids, **self.kw)
    def check_access(self, mode):
        self.trace.append(('access', mode))
        if self.kw.get('denied'):
            raise AccessError()
    def invalidate_recordset(self, fields):
        self.trace.append(('invalidate', fields))

class Orders:
    def __init__(self, ids=()): self.ids = ids
    def browse(self, ids): return Orders(ids)
    def __iter__(self): return iter(NS(id=i,sab_is_suite_order=i in (1,3)) for i in self.ids)
    def _sab_lock_membership_heads(self): pass
    def flush_recordset(self, fields): pass
    def invalidate_recordset(self, fields, flush=False): pass

class Lines:
    def __init__(self, *, defaults=None, exists=False, **kw):
        self.trace = []
        self.defaults, self.exists = defaults or {}, exists
        self.env = {'purchase.order': Orders(), 'sab.purchase.requirement': Requirements(self.trace, **kw)}
        self.env['sab.purchase.material.allocation'] = NS(sudo=lambda: NS(search_count=self.allocation_count))
    def allocation_count(self, domain, limit):
        self.trace.append(('allocation_search', domain, limit))
        return 0
    def default_get(self, fields): return self.defaults
    def sudo(self): return self
    def search_count(self, domain, limit):
        self.trace.append(('search', domain, limit))
        return int(self.exists)
    def create(self, vals):
        self.trace.append(('create', vals))
        return vals

path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_line_assignment_guard.py'
tree = ast.parse(path.read_text(encoding='utf-8'))
tree.body = [node for node in tree.body if not (isinstance(node, ast.ImportFrom)
             and node.module.startswith(('odoo', 'psycopg2')))]
ns = {'api':NS(model_create_multi=lambda f:f), 'models':NS(Model=Lines),
      'AccessError':AccessError, 'ValidationError':ValidationError, 'LockNotAvailable':LockNotAvailable}
exec(compile(tree, str(path), 'exec'), ns)
Guard = ns['PurchaseOrderLineSabAssignmentGuard']

def value(order, req=None):
    return {'order_id':order,'sab_purchase_requirement_id':req}

class RequirementLockTests(TestCase):
    def test_shared_id_lock_before_duplicate_query_across_heads(self):
        m=Guard()
        m.create([value(3,10),value(1,9)])
        self.assertEqual([x[0] for x in m.trace], ['access','savepoint','lock','invalidate','allocation_search','search','create'])
        self.assertEqual(m.trace[2][2],[(9,10)])
        self.assertIn('ORDER BY id FOR UPDATE NOWAIT', m.trace[2][1])
    def test_conflict_blocks_every_line_before_search_or_write(self):
        m=Guard(conflict=True)
        with self.assertRaisesRegex(ValidationError,'gleichzeitig'):
            m.create([value(1,9),value(3,10),value(1)])
        self.assertEqual([x[0] for x in m.trace],['access','savepoint','lock','rollback'])
    def test_deleted_identity_fails_closed(self):
        m=Guard(rows=[(9,)])
        with self.assertRaisesRegex(ValidationError,'gelöscht'):
            m.create([value(1,9),value(3,10)])
        self.assertEqual(m.trace[-1],('rollback',))
    def test_hidden_identity_not_locked(self):
        m=Guard(denied=True)
        with self.assertRaises(AccessError): m.create([value(1,9)])
        self.assertEqual(m.trace,[('access','read')])
    def test_context_requirement_also_locked(self):
        m=Guard(defaults=value(1,9))
        m.create([{}])
        self.assertEqual(m.trace[2][2],[(9,)])
    def test_duplicate_after_lock_rejected(self):
        m=Guard(exists=True)
        with self.assertRaisesRegex(ValidationError,'aktiven'):
            m.create([value(1,9)])
        self.assertEqual([x[0] for x in m.trace],['access','savepoint','lock','invalidate','allocation_search','search'])
    def test_batch_duplicate_rejected_before_lock(self):
        m=Guard()
        with self.assertRaises(ValidationError): m.create([value(1,9),value(3,9)])
        self.assertEqual(m.trace,[])
    def test_normal_unbound_line_unchanged(self):
        m=Guard()
        m.create([value(1),value(2)])
        self.assertEqual([x[0] for x in m.trace],['create'])

if __name__=='__main__': main(verbosity=2)
