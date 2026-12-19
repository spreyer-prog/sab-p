"""Same-transaction PostgreSQL/ORM checks; not a two-worker proof."""
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase

from ..models.sab_minimum_stock_transaction_gate import acquire_transaction_gates


class TestMinimumStockTransactionGate(TransactionCase):
    def test_upsert_and_private_store(self):
        company = self.env.company.id
        product = self.env['product.product'].create({'name': 'Gate test material'})
        scope = (company, 1, product.id, product.uom_id.id)
        store = self.env['sab.minimum.stock.transaction.gate'].sudo()
        domain = [('company_snapshot_id', '=', company), ('product_snapshot_id', '=', product.id)]
        self.assertFalse(store.search(domain))
        self.assertEqual(acquire_transaction_gates(self.env.cr, [scope]), ((company, product.id),))
        record = store.search(domain)
        record.ensure_one()
        self.assertTrue(record.flip)
        acquire_transaction_gates(self.env.cr, [scope])
        record.invalidate_recordset(['flip'])
        self.assertFalse(record.flip)
        self.assertEqual(store.search(domain), record)
        with self.assertRaises(AccessError):
            record.write({'flip': True})
        with self.assertRaises(AccessError):
            record.unlink()
        with self.assertRaises(AccessError):
            store.create({'company_snapshot_id': company, 'product_snapshot_id': product.id})
