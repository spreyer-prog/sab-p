"""Synthetic native ORM coverage for atomic SAB-P ledger batch creation."""
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestSabStockLedgerBatch(TransactionCase):
    def setUp(self):
        super().setUp()
        self.Movement = self.env['sab.stock.movement']
        self.product = self.env['sab.product'].create({'name': 'SYN Ledger Batch A'})
        self.other = self.env['sab.product'].create({'name': 'SYN Ledger Batch B'})
        self.Movement.create(self._entry(self.product, 'receipt', 10, cost=5))

    def _entry(self, product, kind, quantity, *, cost=None, native=False):
        vals = {'movement_type': kind, 'quantity': quantity, 'unit': 'pcs'}
        if native:
            vals['odoo_product_id'] = product.odoo_product_id.id
        else:
            vals['product_id'] = product.id
        if cost is not None:
            vals['unit_cost'] = cost
        return vals

    def _rows(self, product):
        return self.Movement.search([('odoo_product_id', '=', product.odoo_product_id.id)])

    def _reject(self, entries):
        before = (self._rows(self.product) | self._rows(self.other)).ids
        # No outer savepoint: the operation itself must leave no partial rows
        # when its caller handles a business validation error.
        with self.assertRaises(ValidationError):
            self.Movement.create(entries)
        self.assertEqual(set((self._rows(self.product) | self._rows(self.other)).ids), set(before))

    def test_batch_reserve_issue_and_release_cannot_overallocate(self):
        for kinds, amounts in ((('reserve', 'reserve'), (6, 6)),
                               (('issue', 'issue'), (6, 6)),
                               (('reserve', 'issue'), (6, 5))):
            self._reject([self._entry(self.product, kinds[0], amounts[0]),
                          self._entry(self.product, kinds[1], amounts[1], native=True)])
        self.Movement.create(self._entry(self.product, 'reserve', 6))
        self._reject([self._entry(self.product, 'release', 4),
                      self._entry(self.product, 'release', 4)])
        self.assertEqual(sum(self._rows(self.product).filtered(
            lambda row: row.movement_type == 'reserve').mapped('quantity')), 6)

    def test_batch_weighted_value_and_order(self):
        rows = self.Movement.create([self._entry(self.product, 'receipt', 10, cost=7),
                                     self._entry(self.product, 'issue', 5)])
        self.assertEqual(rows.mapped('movement_type'), ['receipt', 'issue'])
        self.assertAlmostEqual(rows[1].unit_cost, 6)
        self.assertAlmostEqual(rows[1].total_value, 30)
        rows = self.Movement.create([self._entry(self.other, 'receipt', 8, cost=9),
                                     self._entry(self.other, 'reserve', 8),
                                     self._entry(self.other, 'release', 3),
                                     self._entry(self.other, 'issue', 3)])
        self.assertEqual(rows.mapped('quantity'), [8, 8, 3, 3])
        self.assertAlmostEqual(rows[-1].unit_cost, 9)

    def test_late_error_rolls_back_other_product(self):
        self._reject([self._entry(self.other, 'receipt', 5, cost=9),
                      self._entry(self.product, 'issue', 11)])
        self.assertFalse(self._rows(self.other))
        self.assertEqual(len(self._rows(self.product)), 1)

    def test_project_reservation_release_scope_and_rollback(self):
        project_a = self.env['project.project'].sudo().create({'name': 'SYN Ledger project A'})
        project_b = self.env['project.project'].sudo().create({'name': 'SYN Ledger project B'})
        self.Movement.create([
            dict(self._entry(self.product, 'reserve', 6), project_id=project_a.id),
            dict(self._entry(self.product, 'reserve', 4), project_id=project_b.id),
        ])
        self._reject([dict(self._entry(self.product, 'release', 7), project_id=project_a.id)])
        self._reject([dict(self._entry(self.product, 'release', 3), project_id=project_a.id),
                      dict(self._entry(self.product, 'release', 5), project_id=project_b.id)])
        before = self._rows(self.product).ids
        with self.assertRaisesRegex(ValidationError, 'Freigabe überschreitet die Reservierung'):
            self.Movement.with_context(default_project_id=project_b.id).create(
                self._entry(self.product, 'release', 5))
        self.assertEqual(self._rows(self.product).ids, before)
        released = self.Movement.with_context(default_project_id=project_a.id).create(
            self._entry(self.product, 'release', 2))
        self.assertEqual(released.project_id, project_a)
        self.assertEqual(released.quantity, 2)
        for vals in ({'project_id': project_b.id}, {'user_id': self.env.user.id}):
            with self.assertRaises(ValidationError):
                released.write(vals)
        self.assertEqual(released.project_id, project_a)
        self.assertTrue(released.write({'note': 'SYN scope test'}))

    def test_journal_fence_uses_canonical_product_and_is_private(self):
        store = self.env['sab.stock.ledger.gate'].sudo()
        domain = [('identity_kind', '=', 'native'),
                  ('product_snapshot_id', '=', self.product.odoo_product_id.id)]
        row = store.search(domain)
        row.ensure_one()
        initial = row.flip
        self.Movement.create(self._entry(self.product, 'reserve', 1, native=True))
        row.invalidate_recordset(['flip'])
        self.assertNotEqual(row.flip, initial)
        self.assertEqual(store.search(domain), row)
        with self.assertRaises(AccessError):
            row.write({'flip': initial})
        with self.assertRaises(AccessError):
            row.unlink()
        with self.assertRaises(AccessError):
            store.create({'identity_kind': 'legacy', 'product_snapshot_id': self.product.id})

    def test_journal_rejected_batch_rolls_back_fences_and_invalid_identity(self):
        store = self.env['sab.stock.ledger.gate'].sudo()
        row = store.search([('identity_kind', '=', 'native'),
                            ('product_snapshot_id', '=', self.product.odoo_product_id.id)])
        row.ensure_one()
        initial = row.flip
        other_domain = [('identity_kind', '=', 'native'),
                        ('product_snapshot_id', '=', self.other.odoo_product_id.id)]
        self.assertFalse(store.search(other_domain))
        self._reject([self._entry(self.other, 'receipt', 5, cost=9),
                      self._entry(self.product, 'reserve', 11)])
        row.invalidate_recordset(['flip'])
        self.assertEqual(row.flip, initial)
        self.assertFalse(store.search(other_domain))
        self._reject([dict(self._entry(self.product, 'receipt', 1, cost=5),
                           odoo_product_id=self.other.odoo_product_id.id)])
        self.assertEqual(len(self._rows(self.product)), 1)
        self.assertFalse(self._rows(self.other))

    def test_invalid_numeric_values_leave_no_journal_or_fence_changes(self):
        gate = self.env['sab.stock.ledger.gate'].sudo().search([
            ('identity_kind', '=', 'native'),
            ('product_snapshot_id', '=', self.product.odoo_product_id.id)])
        gate.ensure_one()
        initial = gate.flip
        for kind in ('receipt', 'reserve', 'issue', 'release'):
            for quantity in (float('nan'), float('inf'), float('-inf'), 0, -1):
                self._reject([self._entry(self.product, kind, quantity)])
        for kind in ('receipt', 'issue'):
            for cost in (float('nan'), float('inf'), float('-inf'), -1):
                self._reject([self._entry(self.product, kind, 1, cost=cost)])
        self._reject([self._entry(self.product, 'receipt', 1e308, cost=1e308)])
        before = self._rows(self.product).ids
        for bad in (float('nan'), float('inf'), float('-inf'), 'bad', -1):
            with self.subTest(default_unit_cost=bad):
                with self.assertRaises(ValidationError):
                    self.Movement.with_context(default_unit_cost=bad).create(
                        self._entry(self.product, 'receipt', 1))
                self.assertEqual(self._rows(self.product).ids, before)
                gate.invalidate_recordset(['flip'])
                self.assertEqual(gate.flip, initial)
        vals = self._entry(self.product, 'receipt', 1, cost=5)
        vals.pop('quantity')
        for bad in (float('nan'), float('inf'), float('-inf'), 'bad', -1, 0):
            with self.subTest(default_quantity=bad):
                with self.assertRaises(ValidationError):
                    self.Movement.with_context(default_quantity=bad).create(vals)
                self.assertEqual(self._rows(self.product).ids, before)
                gate.invalidate_recordset(['flip'])
                self.assertEqual(gate.flip, initial)
        row = self.Movement.with_context(default_unit_cost=float('nan')).create(
            self._entry(self.product, 'issue', 2))
        self.assertEqual(row.unit_cost, 5)
        vals = self._entry(self.product, 'receipt', 1)
        vals.pop('quantity')
        row = self.Movement.with_context(default_quantity=2, default_unit_cost=7).create(vals)
        self.assertEqual((row.quantity, row.unit_cost), (2, 7))
        row = self.Movement.with_context(
            default_quantity=float('nan'), default_unit_cost=float('inf')).create(
                self._entry(self.product, 'receipt', 1, cost=3))
        self.assertEqual((row.quantity, row.unit_cost), (1, 3))
