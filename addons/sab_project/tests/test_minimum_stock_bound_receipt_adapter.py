"""Native receipt-history evidence on synthetic orders, never operational planning.

Fixtures use standard purchase/stock workflows. Evidence is read with an ordinary
purchase/stock user, with no SAB-P requirement and no supplier messages sent.
"""
from fractions import Fraction

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import Form
from odoo.tests.common import TransactionCase, new_test_user

from ..models.sab_minimum_stock_bound_receipt_adapter import (
    read_bound_native_receipt_history,
)


class TestSabMinimumStockBoundReceiptAdapter(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].create({
            'name': 'Receipt history synthetic warehouse', 'code': 'HRA',
            'company_id': cls.env.company.id, 'reception_steps': 'one_step',
        })
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.product = cls.env['product.product'].create({
            'name': 'Receipt history synthetic material',
            'type': 'consu', 'is_storable': True, 'uom_id': cls.unit.id,
        })
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Receipt history synthetic vendor',
        })
        cls.reader = new_test_user(
            cls.env, login='sab_history_evidence_reader',
            groups='purchase.group_purchase_user,stock.group_stock_user',
            company_id=cls.env.company.id,
            company_ids=[Command.set([cls.env.company.id])],
        )

    def _order(self, quantity=10, unit=None):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'company_id': self.env.company.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'name': self.product.name, 'product_id': self.product.id,
                'product_qty': quantity, 'product_uom_id': (unit or self.unit).id,
                'date_planned': fields.Datetime.now(), 'price_unit': 5,
                'tax_ids': [Command.clear()],
            })],
        })
        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve()
        order._sab_dispatch_write({'sab_order_dispatch_state': 'sent', 'sab_order_sent_at': fields.Datetime.now()})
        self.assertEqual(order.state, 'purchase')
        self.assertFalse(order.sab_is_suite_order)
        order.order_line.ensure_one()
        order.picking_ids.ensure_one()
        return order.order_line, order.picking_ids

    def _finish(self, picking, quantity):
        picking.move_ids.ensure_one()
        picking.move_ids.quantity = quantity
        picking.move_ids.picked = True
        action = picking.button_validate()
        if isinstance(action, dict) and action.get('res_model') == 'stock.backorder.confirmation':
            Form(self.env['stock.backorder.confirmation'].with_context(
                action['context'],
            )).save().process()
        self.assertEqual(picking.state, 'done')
        return picking

    def _return(self, picking, quantity, *, refund=True, done=True):
        wizard = Form(self.env['stock.return.picking'].with_context(
            active_model='stock.picking', active_id=picking.id,
            active_ids=picking.ids,
        )).save()
        wizard.product_return_moves.ensure_one()
        wizard.product_return_moves.write({'quantity': quantity, 'to_refund': refund})
        action = wizard.action_create_returns()
        result = self.env['stock.picking'].browse(action['res_id'])
        if done:
            self._finish(result, quantity)
        return result

    def _evidence(self, line, warehouse=None):
        env = self.env['purchase.order.line'].with_user(self.reader).with_context(
            allowed_company_ids=[self.env.company.id],
        ).env
        self.assertFalse(env.su)
        return read_bound_native_receipt_history(
            env['stock.warehouse'].browse((warehouse or self.warehouse).id),
            env['purchase.order.line'].browse(line.id),
        )

    def _business_snapshot(self, line):
        """Detect persisted changes to the complete synthetic product workflow."""
        self.env.flush_all()
        result = {}
        for model, domain, names in (
            ('purchase.order', [('id', '=', line.order_id.id)],
             ['state', 'amount_total', 'write_date']),
            ('purchase.order.line', [('id', '=', line.id)],
             ['product_qty', 'qty_received', 'product_uom_id', 'write_date']),
            ('stock.move', [('product_id', '=', self.product.id)],
             ['state', 'quantity', 'product_uom_qty', 'product_uom',
              'purchase_line_id', 'origin_returned_move_id', 'write_date']),
            ('stock.move.line', [('product_id', '=', self.product.id)],
             ['quantity', 'location_id', 'location_dest_id', 'write_date']),
            ('stock.quant', [('product_id', '=', self.product.id)],
             ['quantity', 'reserved_quantity', 'location_id', 'write_date']),
        ):
            result[model] = self.env[model].search(domain, order='id').read(names)
        result['ledger_count'] = self.env['sab.stock.movement'].search_count([
            ('odoo_stock_move_id.product_id', '=', self.product.id),
        ])
        return result

    def test_partial_receipt_and_cancelled_backorder_are_read_only(self):
        line, receipt = self._order()
        initial = self._evidence(line)
        self.assertEqual(initial.history, (0, 0, 0, 10, 0, 0))
        self._finish(receipt, 4)
        backorder = receipt.backorder_ids
        backorder.ensure_one()
        before = self._business_snapshot(line)
        evidence = self._evidence(line)
        self.assertEqual(evidence.history, (4, 0, 4, 6, 0, 0))
        self.assertEqual(evidence.line_id, line.id)
        self.assertEqual(evidence.order_id, line.order_id.id)
        self.assertEqual(evidence.scope, (
            self.env.company.id, self.warehouse.id, self.product.id, self.unit.id,
        ))
        self.assertEqual(self._business_snapshot(line), before)
        backorder.action_cancel()
        before = self._business_snapshot(line)
        evidence = self._evidence(line)
        self.assertEqual(evidence.history, (4, 0, 4, 0, 6, 0))
        self.assertEqual({row.kind for row in evidence.moves}, {'receipt', 'cancel'})
        self.assertEqual(self._business_snapshot(line), before)

    def test_return_needs_real_replacement_to_count_future_supply(self):
        line, receipt = self._order()
        self._finish(receipt, 10)
        returned = self._return(receipt, 3)
        self.assertEqual(line.qty_received, 7)
        before = self._business_snapshot(line)
        evidence = self._evidence(line)
        self.assertEqual(evidence.history, (10, 3, 7, 0, 3, 0))
        returns = [row for row in evidence.moves if row.kind == 'return']
        self.assertEqual([(row.move_id, row.origin_id) for row in returns],
                         [(returned.move_ids.id, receipt.move_ids.id)])
        self.assertEqual(self._business_snapshot(line), before)
        # Native replenishment of this still-open purchase line is an explicit
        # fixture action. Reading evidence itself must never create it.
        line._create_or_update_picking()
        self.assertEqual(self._evidence(line).history, (10, 3, 7, 3, 0, 0))

    def test_unlinked_return_is_discovered_and_commercial_mismatch_blocks(self):
        line, receipt = self._order()
        self._finish(receipt, 10)
        returned = self._return(receipt, 3)
        returned.move_ids.write({'purchase_line_id': False})
        self.assertEqual(line.qty_received, 10)
        before = self._business_snapshot(line)
        with self.assertRaisesRegex(ValueError, 'Native and reported receipt history differ'):
            self._evidence(line)
        self.assertEqual(self._business_snapshot(line), before)

    def test_return_without_refund_adjustment_blocks_diagnosis(self):
        line, receipt = self._order()
        self._finish(receipt, 10)
        self._return(receipt, 3, refund=False)
        self.assertEqual(line.qty_received, 10)
        with self.assertRaisesRegex(ValueError, 'Native and reported receipt history differ'):
            self._evidence(line)

    def test_unfinished_return_and_return_of_return_are_not_guessed(self):
        line, receipt = self._order()
        self._finish(receipt, 10)
        returned = self._return(receipt, 3, done=False)
        with self.assertRaisesRegex(ValueError, 'Unfinished supplier return'):
            self._evidence(line)
        self._finish(returned, 3)
        self.assertEqual(self._evidence(line).history, (10, 3, 7, 0, 3, 0))
        self._return(returned, 1)
        with self.assertRaises(ValueError):
            self._evidence(line)

    def test_purchase_pack_is_normalized_to_product_reference_unit(self):
        pack = self.env['uom.uom'].create({
            'name': 'Receipt evidence pack of 12', 'relative_uom_id': self.unit.id,
            'relative_factor': 12,
        })
        line, receipt = self._order(quantity=2, unit=pack)
        self.assertEqual(self._evidence(line).history.open_incoming, 24)
        self._finish(receipt, receipt.move_ids.product_uom_qty / 2)
        evidence = self._evidence(line)
        self.assertEqual(line.qty_received, 1)
        self.assertEqual(evidence.history, (12, 0, 12, 12, 0, 0))
        self.assertTrue(all(isinstance(row.quantity, Fraction) for row in evidence.moves))

    def test_hidden_unlinked_return_fails_complete_visibility_check(self):
        line, receipt = self._order()
        self._finish(receipt, 10)
        returned = self._return(receipt, 3)
        returned.move_ids.write({'purchase_line_id': False})
        self.env['ir.rule'].create({
            'name': 'Synthetic hidden receipt return',
            'model_id': self.env['ir.model']._get_id('stock.move'),
            'domain_force': repr([('id', 'not in', returned.move_ids.ids)]),
        })
        with self.assertRaisesRegex(ValueError, 'Complete native history is not visible'):
            self._evidence(line)

    def test_dated_accounting_context_cannot_read_current_history(self):
        line, receipt = self._order()
        self._finish(receipt, 10)
        before = self._business_snapshot(line)
        env = self.env['purchase.order.line'].with_user(self.reader).with_context(
            allowed_company_ids=[self.env.company.id],
            accrual_entry_date='2000-01-01',
        ).env
        with self.assertRaisesRegex(ValueError, 'Dated accounting context'):
            read_bound_native_receipt_history(
                env['stock.warehouse'].browse(self.warehouse.id),
                env['purchase.order.line'].browse(line.id),
            )
        self.assertEqual(self._business_snapshot(line), before)

    def test_other_warehouse_and_company_are_rejected(self):
        line, _receipt = self._order()
        other = self.env['stock.warehouse'].create({
            'name': 'Synthetic other warehouse', 'code': 'HRO',
            'company_id': self.env.company.id,
        })
        with self.assertRaisesRegex(ValueError, 'Invalid native history receiving operation'):
            self._evidence(line, warehouse=other)
        company = self.env['res.company'].create({'name': 'Synthetic hidden history company'})
        foreign = self.env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
        if not foreign:
            foreign = self.env['stock.warehouse'].create({
                'name': 'Synthetic foreign warehouse', 'code': 'HRF',
                'company_id': company.id,
            })
        with self.assertRaises(AccessError):
            self._evidence(line, warehouse=foreign)
