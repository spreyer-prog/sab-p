"""Explicit, atomic correction of direct SAB-P supplier receipts."""
from collections import defaultdict
from decimal import Decimal

from psycopg2.errors import LockNotAvailable
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_receipt_move_distribution import _entry_grid_quantity
from ..models.sab_minimum_stock_transaction_gate import acquire_company_product_gates
from ..models.sab_purchase_signal_locking import lock_rows
from ..models.sab_odoo_purchase_project_status import _entry_stock_quantities, _check_entry_unit
from ..models.sab_receipt_line_delete_fix import _pending_receipt_quantities
from ..models.sab_receipt_bill_boundary import _receipt_bill_scope


_AUDIT_FIELDS = frozenset((
    'sab_receipt_correction_reason', 'sab_receipt_correction_by_id',
    'sab_receipt_correction_at', 'sab_receipt_correction_source_id', 'sab_receipt_correction_replacement_id',
))


def _correction_amounts(rows, entries):
    """Validate complete origin limits in the product stock unit, without rounding away stock."""
    limits = {}
    for key, received, returned, rounding in rows:
        if key in limits:
            raise ValueError('Doppelte Wareneingangsbewegung.')
        remaining = _entry_grid_quantity(received, rounding) - _entry_grid_quantity(returned, rounding)
        if remaining < 0:
            raise ValueError('Bisherige Korrekturmengen überschreiten den ursprünglichen Zugang.')
        limits[key] = remaining, rounding
    selected, seen = {}, set()
    for key, amount in entries:
        if key not in limits or key in seen:
            raise ValueError('Fremde oder doppelte Wareneingangsbewegung.')
        seen.add(key)
        remaining, rounding = limits[key]
        amount = _entry_grid_quantity(amount, rounding)
        if amount > remaining:
            raise ValueError('Korrekturmenge überschreitet den noch nicht zurückgebuchten Zugang.')
        if amount:
            selected[key] = float(amount)
    if not selected:
        raise ValueError('Bitte mindestens eine positive Korrekturmenge eingeben.')
    return selected


def _stock_amount(amount, source, target):
    _check_entry_unit(source, target)
    amount = _entry_grid_quantity(amount, source.rounding)
    return float(_entry_grid_quantity(source._compute_quantity(float(amount), target, round=False), target.rounding))


def _correction_balance(move, prior_moves):
    """Physical correction capacity, shared by the read-only dialog and booking."""
    target = move.product_id.uom_id
    if (move.state != 'done' or not move.purchase_line_id or move.origin_returned_move_id
            or not move.product_id.is_storable or move.product_id.tracking != 'none'):
        raise ValidationError('Kein eindeutig korrigierbarer direkter Lagerzugang.')
    received = _entry_grid_quantity(_stock_amount(move.quantity, move.product_uom, target), target.rounding)
    returned = Decimal(0)
    seen = set()
    for prior in prior_moves:
        if prior.origin_returned_move_id != move:
            continue
        if (prior.id in seen or prior.state != 'done' or not prior.to_refund
                or prior.purchase_line_id != move.purchase_line_id
                or prior.product_id != move.product_id or prior.company_id != move.company_id
                or prior.location_id != move.location_dest_id or prior.location_dest_id != move.location_id):
            raise ValidationError('Offene oder nicht eindeutig bestellmengenwirksame Retoure zuerst klären.')
        seen.add(prior.id)
        returned += _entry_grid_quantity(_stock_amount(prior.quantity, prior.product_uom, target), target.rounding)
    if returned > received:
        raise ValidationError('Bisherige Korrekturmengen überschreiten den ursprünglichen Zugang.')
    return float(received), float(returned), float(received - returned)


def _plain_stock_details(move):
    return all(not (row.owner_id or row.lot_id or row.lot_name or row.package_id or row.result_package_id)
               and row.location_id == move.location_id and row.location_dest_id == move.location_dest_id
               and row.product_id == move.product_id and row.company_id == move.company_id
               for row in move.move_line_ids)


def _move_snapshot(moves):
    # Native returns add origin/destination relations. Do not prohibit those
    # standard links; protect the existing quantities, dates and identities.
    return {move.id: (move.state, move.product_uom_qty, move.quantity, move.picked,
                     move.purchase_line_id.id, move.product_id.id, move.product_uom.id,
                     move.location_id.id, move.location_dest_id.id, move.date,
                     tuple(sorted((row.id, row.quantity, row.picked, row.product_uom_id.id,
                                   row.location_id.id, row.location_dest_id.id)
                                  for row in move.move_line_ids))) for move in moves}


def _order_snapshot(order):
    return (order.state, order.invoice_ids.ids,
            {line.id: (line.product_id.id, line.product_uom_id.id, line.product_qty,
                       line.price_unit, line.discount, line.qty_invoiced,
                       tuple(sorted(line.invoice_lines.ids))) for line in order.order_line})


def _open_receipt_gaps(order, *, require_complete=False):
    """Use the existing independently reconciled physical and pending quantities."""
    gaps = {}
    for line in order._sab_receipt_stock_lines():
        uom, ordered, received = _entry_stock_quantities(line)
        active = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        pending, _native = _pending_receipt_quantities(line, active, uom)
        remaining = max(_entry_grid_quantity(ordered, uom.rounding)
                        - _entry_grid_quantity(received, uom.rounding), Decimal(0))
        gap = remaining - _entry_grid_quantity(pending, uom.rounding)
        if gap < 0 or (require_complete and gap):
            raise ValidationError('Offene Lagerbewegungen stimmen nicht mit der Bestellrestmenge überein.')
        if gap:
            gaps[line.id] = float(gap)
    return gaps


class StockPickingSabReceiptCorrection(models.Model):
    _inherit = 'stock.picking'

    sab_receipt_correction_reason = fields.Text(string='Grund der Wareneingangskorrektur', readonly=True, copy=False)
    sab_receipt_correction_by_id = fields.Many2one('res.users', string='Korrigiert durch', readonly=True, copy=False, ondelete='restrict')
    sab_receipt_correction_at = fields.Datetime(string='Korrigiert am', readonly=True, copy=False)
    sab_receipt_correction_source_id = fields.Many2one('stock.picking', string='Ursprünglicher Wareneingang', readonly=True, copy=False, ondelete='restrict')
    sab_receipt_correction_replacement_id = fields.Many2one('stock.picking', string='Offener Restwareneingang', readonly=True, copy=False, ondelete='restrict')

    @api.model_create_multi
    def create(self, vals_list):
        if (any(vals.get(name) for vals in vals_list for name in _AUDIT_FIELDS)
                or any(self.env.context.get('default_' + name) for name in _AUDIT_FIELDS)):
            raise ValidationError('Korrekturvermerke entstehen ausschließlich durch die gebuchte Korrekturaktion.')
        # Explicit empty defaults also neutralize ir.default on these fields.
        return super().create([dict(vals, **{name: False for name in _AUDIT_FIELDS}) for vals in vals_list])

    def write(self, vals):
        if _AUDIT_FIELDS.intersection(vals):
            raise ValidationError('Korrekturvermerke dürfen nicht direkt geändert werden.')
        return super().write(vals)

    def _sab_receipt_correction_order(self):
        self.ensure_one()
        self.check_access('read')
        moves = self.move_ids
        orders = moves.mapped('purchase_line_id.order_id')
        if (self.state != 'done' or not self.sab_is_suite_receipt or self.return_id
                or self.picking_type_id.code != 'incoming' or len(orders) != 1
                or not moves.filtered(lambda m: m.state == 'done' and m.quantity > 0)):
            raise ValidationError('Nur ein gebuchter direkter SAB-P-Wareneingang kann korrigiert werden.')
        order = orders
        order.check_access('write')
        order._sab_check_purchase_action_user()
        warehouse = order.picking_type_id.warehouse_id
        supplier = order.partner_id.property_stock_supplier
        return_type = order.picking_type_id.return_picking_type_id
        if (not order.sab_is_suite_order or order.state != 'purchase' or order.company_id != self.env.company
                or self.company_id != order.company_id or self.picking_type_id != order.picking_type_id
                or not warehouse or warehouse.reception_steps != 'one_step' or order.dest_address_id
                or supplier.usage != 'supplier' or self.location_id != supplier
                or self.location_dest_id != warehouse.lot_stock_id
                or order.picking_type_id.default_location_dest_id != warehouse.lot_stock_id
                or not return_type or return_type.code != 'outgoing'
                or return_type.company_id != order.company_id or return_type.warehouse_id != warehouse
                or any(not m.purchase_line_id or m.purchase_line_id.order_id != order
                       or m.company_id != order.company_id or m.origin_returned_move_id
                       or m.location_id != supplier or m.location_dest_id != warehouse.lot_stock_id
                       or m.state not in ('done', 'cancel') for m in moves)):
            raise ValidationError('Korrektur nur für eindeutige direkte Lieferanteneingänge der aktiven Firma mit Rücknahmeroute möglich.')
        return order

    def action_sab_open_receipt_correction(self):
        order = self._sab_receipt_correction_order()
        wizard = self.env['stock.return.picking'].with_context({
            'allowed_company_ids': [order.company_id.id],
        }).create({'picking_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': 'Wareneingang korrigieren',
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_receipt_correction').id, 'form')],
                'target': 'new'}

    def _sab_record_receipt_correction(self, reason, replacement):
        self.ensure_one()
        if self.state != 'done' or not self.return_id or self.sab_receipt_correction_at:
            raise ValidationError('Korrekturvermerk erfordert eine neue gebuchte Gegenbewegung.')
        # Private metadata-only ORM path; public create/write cannot set it.
        return models.Model.write(self, {'sab_receipt_correction_reason': reason,
            'sab_receipt_correction_by_id': self.env.uid, 'sab_receipt_correction_at': fields.Datetime.now(),
            'sab_receipt_correction_source_id': self.return_id.id,
            'sab_receipt_correction_replacement_id': replacement.id or False})


class StockReturnPickingSabReceiptCorrection(models.TransientModel):
    _inherit = 'stock.return.picking'

    sab_correction_reason = fields.Text(string='Korrekturgrund')

    def _sab_correction_selection(self, old_moves):
        source = self.picking_id
        origins = source.move_ids.filtered(lambda m: m.state == 'done' and m.quantity > 0)
        rows, entries = [], []
        for move in origins:
            target = move.product_id.uom_id
            if (not move.product_id.is_storable or move.product_id.tracking != 'none'
                    or not _plain_stock_details(move) or not move.move_line_ids):
                raise ValidationError('Chargen, Seriennummern, Fremdbestand und verpackte oder nicht direkte Bewegungen separat prüfen.')
            move._sab_check_direct_purchase_assignment()
            free_line = source._sab_free_stock_purchase_line(move)
            if free_line:
                source._sab_validate_free_stock_move(move, free_line)
            elif not move.sab_purchase_requirement_id:
                raise ValidationError('Materialverwendung des Wareneingangs ist nicht eindeutig.')
            received, returned, _remaining = _correction_balance(move, old_moves)
            rows.append((move.id, received, returned, target.rounding))
        for row in self.product_return_moves:
            move = row.move_id
            if move not in origins or row.product_id != move.product_id or row.uom_id != move.product_uom:
                raise ValidationError('Korrekturzeile gehört nicht zum ursprünglichen Zugang.')
            entries.append((move.id, _stock_amount(row.quantity, row.uom_id, move.product_id.uom_id)))
        return _correction_amounts(rows, entries)

    def _sab_check_correction_dialog_owner(self):
        self.ensure_one()
        if not self.exists():
            raise ValidationError('Dieser Korrekturdialog wurde bereits verarbeitet. Bitte neu öffnen.')
        self.check_access('write')
        if self.create_uid.id != self.env.uid:
            raise ValidationError('Nur der Ersteller darf diesen Korrekturdialog ausführen.')

    def _sab_discard_completed_correction(self, correction):
        self._sab_check_correction_dialog_owner()
        correction.ensure_one()
        correction.check_access('read')
        if (correction.state != 'done' or not correction.sab_receipt_correction_at
                or correction.return_id != self.picking_id
                or correction.sab_receipt_correction_source_id != self.picking_id
                or correction.sab_receipt_correction_by_id.id != self.env.uid):
            raise ValidationError('Korrekturdialog darf erst nach eigener gebuchter Gegenbewegung entfernt werden.')
        # Native return wizards have no unlink ACL for the purchasing user.
        # Elevate only the already verified, single, owned transient record.
        self.sudo().unlink()

    def action_sab_book_receipt_correction(self):
        self._sab_check_correction_dialog_owner()
        reason = (self.sab_correction_reason or '').strip()
        if not reason:
            raise ValidationError('Bitte einen nachvollziehbaren Korrekturgrund angeben.')
        order = self.picking_id._sab_receipt_correction_order()
        # Do not let caller context supply native defaults or skip validations.
        wizard = self.with_context({'allowed_company_ids': [order.company_id.id]})
        env = wizard.env
        order = order.with_env(env)
        env.flush_all()
        try:
            with env.cr.savepoint(), _receipt_bill_scope(True):
                lines = order._sab_receipt_stock_lines()
                keys = {(order.company_id.id, line.product_id.id) for line in lines}
                acquire_company_product_gates(env.cr, keys)
                lock_rows(env.cr, 'purchase_order', order.ids)
                lock_rows(env.cr, 'purchase_order_line', order.order_line.ids)
                old_pickings = order.picking_ids
                old_moves = order.order_line.move_ids
                lock_rows(env.cr, 'stock_picking', (old_pickings | old_moves.picking_id).ids)
                lock_rows(env.cr, 'stock_move', old_moves.ids)
                lock_rows(env.cr, 'stock_move_line', old_moves.move_line_ids.ids)
                env.invalidate_all(flush=False)
                wizard._sab_check_correction_dialog_owner()
                if (wizard.picking_id._sab_receipt_correction_order() != order
                        or old_pickings != order.picking_ids or old_moves != order.order_line.move_ids
                        or lines != order._sab_receipt_stock_lines()
                        or keys != {(order.company_id.id, line.product_id.id) for line in lines}):
                    raise ValidationError('Wareneingang wurde gleichzeitig geändert. Bitte neu öffnen.')
                reason = (wizard.sab_correction_reason or '').strip()
                if not reason:
                    raise ValidationError('Bitte einen nachvollziehbaren Korrekturgrund angeben.')
                active = old_pickings.filtered(lambda p: p.state not in ('done', 'cancel'))
                warehouse = order.picking_type_id.warehouse_id
                supplier = order.partner_id.property_stock_supplier
                if (len(active) > 1 or any(p.return_id or p.picking_type_id != order.picking_type_id
                        or p.sab_supplier_delivery_note_number for p in active)):
                    raise ValidationError('Offene Retouren oder erfasste Wareneingänge zuerst abschließen.')
                order._sab_validate_recovery_moves(lines, old_moves, active, supplier,
                    warehouse.lot_stock_id, warehouse, exact_stock_quantity=True)
                _open_receipt_gaps(order, require_complete=True)
                amounts = wizard._sab_correction_selection(old_moves)
                totals = defaultdict(Decimal)
                for move in wizard.picking_id.move_ids:
                    if move.id in amounts:
                        totals[move.purchase_line_id.id] += Decimal(str(amounts[move.id]))
                before = {line.id: _entry_stock_quantities(line) for line in lines}
                historical = _move_snapshot(old_moves)
                commercial = _order_snapshot(order)
                wizard.product_return_moves.filtered(lambda row: row.move_id.id in amounts).write({'to_refund': True})
                action = wizard.action_create_returns()
                correction = env['stock.picking'].browse(action.get('res_id')).exists()
                if (len(correction) != 1 or correction.return_id != wizard.picking_id
                        or correction.company_id != order.company_id
                        or correction.picking_type_id != order.picking_type_id.return_picking_type_id
                        or correction.location_id != warehouse.lot_stock_id or correction.location_dest_id != supplier
                        or len(correction.move_ids) != len(amounts)
                        or set(correction.move_ids.origin_returned_move_id.ids) != set(amounts)):
                    raise ValidationError('Native Gegenbewegung ist nicht eindeutig.')
                correction._sab_check_receipt_booking_role()
                for move in correction.move_ids:
                    origin = move.origin_returned_move_id
                    target = origin.product_id.uom_id
                    if (move.state != 'assigned' or not move.to_refund or move.purchase_line_id != origin.purchase_line_id
                            or move.product_id != origin.product_id or move.company_id != order.company_id
                            or not move.move_line_ids or not _plain_stock_details(move)
                            or _stock_amount(move.product_uom_qty, move.product_uom, target) != amounts[origin.id]
                            or _stock_amount(move.quantity, move.product_uom, target) != amounts[origin.id]):
                        raise ValidationError('Die Korrekturmenge konnte nicht vollständig aus eigenem freiem Lagerbestand reserviert werden.')
                correction.move_ids.picked = True
                correction.button_validate()
                env.flush_all()
                env.invalidate_all(flush=False)
                if (correction.state != 'done' or len(correction.move_ids) != len(amounts)
                        or any(move.state != 'done' or not move.to_refund
                               or move.origin_returned_move_id.id not in amounts
                               or _stock_amount(move.quantity, move.product_uom, move.product_id.uom_id)
                                  != amounts[move.origin_returned_move_id.id] for move in correction.move_ids)
                        or _move_snapshot(old_moves) != historical or _order_snapshot(order) != commercial):
                    raise ValidationError('Gegenbuchung oder ursprüngliche Belege stimmen nicht überein; keine Änderung gespeichert.')
                for line in lines:
                    unit, ordered, received = _entry_stock_quantities(line)
                    old_unit, old_ordered, old_received = before[line.id]
                    if (unit != old_unit or ordered != old_ordered or
                            _entry_grid_quantity(received, unit.rounding) !=
                            _entry_grid_quantity(old_received, unit.rounding) - totals[line.id]):
                        raise ValidationError('Netto-Empfangsmenge stimmt nicht mit der Korrektur überein.')
                if _open_receipt_gaps(order):
                    order.action_sab_recover_receipt()
                env.flush_all()
                env.invalidate_all(flush=False)
                _open_receipt_gaps(order, require_complete=True)
                replacement = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
                if replacement:
                    ready, _rows, _snapshot = order._sab_receipt_entry_data()
                    if replacement != ready:
                        raise ValidationError('Restwareneingang ist nicht eindeutig buchbar.')
                if _move_snapshot(old_moves) != historical or _order_snapshot(order) != commercial:
                    raise ValidationError('Ursprüngliche Belege wurden verändert; Korrektur abgebrochen.')
                correction._sab_record_receipt_correction(reason, replacement)
                order.message_post(body='SAB-P Wareneingangskorrektur %s: %s' % (correction.name, reason))
                # A stale double click cannot re-use the completed transient.
                wizard._sab_discard_completed_correction(correction)
                return {'type': 'ir.actions.act_window', 'name': 'Gebuchte Wareneingangskorrektur',
                        'res_model': 'stock.picking', 'res_id': correction.id,
                        'view_mode': 'form', 'target': 'current'}
        except LockNotAvailable as exc:
            raise ValidationError('Wareneingang wird gleichzeitig bearbeitet. Bitte neu öffnen.') from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


class StockReturnPickingLineSabReceiptCorrection(models.TransientModel):
    _inherit = 'stock.return.picking.line'

    sab_correction_stock_uom_id = fields.Many2one('uom.uom', string='Lagereinheit',
        compute='_compute_sab_correction_balance', compute_sudo=False)
    sab_correction_returned_stock_qty = fields.Float(string='Bereits zurückgebucht',
        digits='Product Unit', compute='_compute_sab_correction_balance', compute_sudo=False)
    sab_correction_remaining_stock_qty = fields.Float(string='Noch korrigierbar',
        digits='Product Unit', compute='_compute_sab_correction_balance', compute_sudo=False)
    sab_correction_balance_issue = fields.Char(string='Korrekturhinweis',
        compute='_compute_sab_correction_balance', compute_sudo=False)

    @api.depends('move_id', 'wizard_id.picking_id', 'move_id.state', 'move_id.quantity',
                 'move_id.product_uom', 'move_id.product_uom.factor', 'move_id.product_uom.rounding',
                 'move_id.product_id.uom_id', 'move_id.product_id.uom_id.factor',
                 'move_id.product_id.uom_id.rounding', 'move_id.returned_move_ids',
                 'move_id.returned_move_ids.state', 'move_id.returned_move_ids.quantity',
                 'move_id.returned_move_ids.to_refund', 'move_id.returned_move_ids.product_uom',
                 'move_id.returned_move_ids.product_uom.factor', 'move_id.returned_move_ids.product_uom.rounding')
    def _compute_sab_correction_balance(self):
        for row in self:
            row.sab_correction_stock_uom_id = False
            row.sab_correction_returned_stock_qty = 0.0
            row.sab_correction_remaining_stock_qty = 0.0
            row.sab_correction_balance_issue = False
            try:
                move = row.move_id
                if (not move or move.picking_id != row.wizard_id.picking_id
                        or not move.picking_id.sab_is_suite_receipt
                        or row.product_id != move.product_id or row.uom_id != move.product_uom
                        or not _plain_stock_details(move) or not move.move_line_ids):
                    raise ValidationError('Keine eindeutig zugeordnete Korrekturposition.')
                # Never use sudo to reveal return quantities. A missing or
                # inaccessible purchase history must not be shown as zero.
                move.check_access('read')
                prior = move.returned_move_ids
                prior.check_access('read')
                line = move.purchase_line_id
                line.check_access('read')
                if (line.company_id != self.env.company
                        or set(prior.ids) != set(line.move_ids.filtered(
                            lambda m: m.origin_returned_move_id == move).ids)):
                    raise ValidationError('Retourenhistorie nicht vollständig zugeordnet.')
                # Count only this origin under sudo, without exposing hidden
                # quantities or identities. Hidden returns invalidate the preview.
                count = self.env['stock.move'].sudo().with_context(active_test=False).search_count([
                    ('origin_returned_move_id', '=', move.id)])
                if count != len(prior):
                    raise ValidationError('Retourenhistorie nicht vollständig lesbar.')
                _received, returned, remaining = _correction_balance(move, prior)
                row.sab_correction_stock_uom_id = move.product_id.uom_id
                row.sab_correction_returned_stock_qty = returned
                row.sab_correction_remaining_stock_qty = remaining
            except (ValidationError, ValueError, AccessError):
                row.sab_correction_balance_issue = 'Mengen-/Retourenhistorie prüfen.'
