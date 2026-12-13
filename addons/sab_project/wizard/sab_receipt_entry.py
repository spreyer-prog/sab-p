"""Enter quantities against one simple native incoming picking, then validate it."""
from decimal import Decimal, InvalidOperation
from math import isfinite

from psycopg2.errors import LockNotAvailable
from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_round
from ..models.sab_purchase_signal_locking import lock_rows
from ..models.sab_odoo_purchase_project_status import _native_line_quantities_in_uom
from .sab_receipt_move_distribution import _entry_move_distribution


def _entry_stock_quantities(line):
    """Use the product unit and native completed moves, not rounded pack counts."""
    target = line.product_id.uom_id
    purchase_uom = line.product_uom_id
    if not target or not purchase_uom or line.qty_received_method != 'stock_moves':
        raise ValidationError('Bestell- und Empfangsmengen sind nicht eindeutig.')
    ordered, received = _native_line_quantities_in_uom(
        line, target, lambda unit: _check_entry_unit(unit, target), round_quantity=False,
    )
    # Round once after summing, never back-convert rounded package displays.
    ordered = _entry_rounded_quantity(ordered, target)
    received = _entry_rounded_quantity(received, target)
    if not isfinite(line.qty_received):
        raise ValidationError('Ungültige gebuchte Menge.')
    reported = target._compute_quantity(received, purchase_uom, round=False)
    if purchase_uom.compare(reported, line.qty_received) != 0:
        raise ValidationError('Bestell- und Lagerhistorie stimmen nicht überein.')
    if received < 0 or ordered < 0:
        raise ValidationError('Bestell- und Empfangsmengen sind nicht eindeutig.')
    return target, ordered, received


def _check_entry_unit(source, target):
    if (not source or not target or not isfinite(source.factor) or not isfinite(target.factor)
            or source.factor <= 0 or target.factor <= 0
            or not isfinite(source.rounding) or source.rounding <= 0
            or not isfinite(target.rounding) or target.rounding <= 0
            or (source != target and not source._has_common_reference(target))):
        raise ValidationError('Nicht kompatible Mengeneinheit: bitte nativen Wareneingang prüfen.')


def _entry_rounded_quantity(quantity, target):
    if not isfinite(quantity):
        raise ValidationError('Ungültige Liefermenge.')
    rounded = float_round(quantity, precision_rounding=target.rounding)
    if abs(quantity - rounded) > max(1e-9, abs(quantity) * 1e-12):
        raise ValidationError('Die Menge ist in der Lagereinheit nicht eindeutig darstellbar.')
    return rounded


def _checked_entry_quantities(rows, entries, *, confirmed_overdelivery_ids=()):
    """Rows: (line id, open quantity, unit rounding); entries: (line id, qty)."""
    limits = {key: (Decimal(str(open_qty)), Decimal(str(rounding)))
              for key, open_qty, rounding in rows}
    if len(limits) != len(rows) or len(entries) != len(limits):
        raise ValueError('Die Bestellpositionen sind nicht vollständig oder doppelt vorhanden.')
    confirmed = set(confirmed_overdelivery_ids)
    if not confirmed <= limits.keys():
        raise ValueError('Ungültige Überlieferungsbestätigung.')
    result = {}
    for key, raw in entries:
        if key not in limits or key in result:
            raise ValueError('Ungültige oder doppelte Bestellposition.')
        limit, rounding = limits[key]
        try:
            qty = Decimal(str(raw))
            if (not qty.is_finite() or not limit.is_finite() or not rounding.is_finite()
                    or rounding <= 0 or limit < 0 or qty < 0 or qty % rounding != 0):
                raise ValueError('Liefermenge ist negativ oder passt nicht zur Mengeneinheit.')
            if limit == 0 and qty > 0:
                raise ValueError('Vollständig gelieferte Positionen sind gesperrt.')
            if qty > limit and key not in confirmed:
                raise ValueError('Überlieferung muss je betroffener Position ausdrücklich bestätigt werden.')
        except (InvalidOperation, TypeError) as exc:
            raise ValueError('Ungültige Liefermenge.') from exc
        result[key] = float(qty)
    if not any(result.values()):
        raise ValueError('Bitte mindestens eine positive Liefermenge eingeben.')
    return result


def _entry_quantities_and_kind(rows, entries, *, confirmed_overdelivery_ids=()):
    """Validate exactly the open rows; retain closed rows only for postchecks."""
    open_rows = [row for row in rows if row[1] > 0]
    quantities = _checked_entry_quantities(
        open_rows, entries, confirmed_overdelivery_ids=confirmed_overdelivery_ids,
    )
    kind = 'full' if all(Decimal(str(quantities[key])) >= Decimal(str(qty))
                         for key, qty, rounding in open_rows) else 'partial'
    return {key: quantities.get(key, 0.0) for key, qty, rounding in rows}, kind


class PurchaseOrderReceiptEntry(models.Model):
    _inherit = 'purchase.order'

    def _sab_receipt_entry_data(self):
        self.ensure_one()
        self.check_access('read')
        self._sab_check_purchase_action_user()
        if not self.sab_is_suite_order or self.state != 'purchase' or self.company_id != self.env.company:
            raise ValidationError('Nur bestätigte SAB-P-Bestellungen der aktiven Firma sind zulässig.')
        pickings = self.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        if len(pickings) != 1:
            raise ValidationError('Genau ein offener Wareneingang erforderlich. Fehlende Eingänge zuerst wiederherstellen oder native Eingänge separat bearbeiten.')
        picking = pickings
        picking.check_access('write')
        picking._sab_check_receipt_booking_role()
        warehouse = self.picking_type_id.warehouse_id
        source = self.partner_id.property_stock_supplier
        dest = self.picking_type_id.default_location_dest_id
        if (not warehouse or warehouse.reception_steps != 'one_step' or self.dest_address_id
                or picking.picking_type_id != self.picking_type_id or picking.picking_type_id.code != 'incoming'
                or picking.company_id != self.company_id or not picking.sab_is_suite_receipt or picking.return_id
                or picking.sab_supplier_delivery_note_number or source.usage != 'supplier'
                or dest != warehouse.lot_stock_id):
            raise ValidationError('Nur ein noch nicht erfasster direkter Lieferanteneingang ist für die Sammelerfassung geeignet. Bitte sonst den nativen Wareneingang öffnen.')
        rows = []
        snapshot = []
        active_moves = self.env['stock.move']
        lines = self._sab_receipt_stock_lines().sorted('id')
        lines.check_access('read')
        for line in lines:
            line.move_ids.check_access('read')
            uom, ordered_qty, received_qty = _entry_stock_quantities(line)
            open_qty = max(float_round(ordered_qty - received_qty, precision_rounding=uom.rounding), 0.0)
            moves = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')).sorted('id')
            if uom.compare(open_qty, 0) > 0:
                if not moves:
                    raise ValidationError('Fehlende Restbewegung: bitte zunächst native Eingänge prüfen.')
                demands = []
                for move in moves:
                    _check_entry_unit(move.product_uom, uom)
                    demand = _entry_rounded_quantity(
                        move.product_uom._compute_quantity(move.product_uom_qty, uom, round=False), uom,
                    )
                    if (move.picking_id != picking or move.company_id != self.company_id
                            or move.product_id != line.product_id
                            or move.location_id != source or move.location_dest_id != dest
                            or move.origin_returned_move_id or move.move_orig_ids or move.move_dest_ids
                            or move.picked or move.product_id.tracking != 'none'
                            or any(ml.picked or ml.lot_id or ml.lot_name or ml.package_id
                                   or ml.result_package_id or ml.owner_id for ml in move.move_line_ids)):
                        raise ValidationError('Abweichende Einheit, erfasste Mengen, Seriennummern oder komplexer Lagerweg: bitte nativen Wareneingang verwenden.')
                    move.check_access('write')
                    demands.append((move.id, demand))
                if len(moves) > 1:
                    # Multiple existing moves are safe only for one verified
                    # allocation. Cross-requirement aggregation needs its own
                    # persistent allocation model; never guess project ownership.
                    req = line.sab_purchase_requirement_id
                    expected = (req.id, req.project_id.id, req.bom_id.id, req.source_cabinet_bom_id.id) if req else (False,) * 4
                    if any((m.sab_purchase_requirement_id.id, m.sab_project_id.id,
                            m.sab_procurement_bom_id.id, m.sab_source_cabinet_bom_id.id) != expected
                           for m in moves):
                        raise ValidationError('Mehrere unterschiedliche Materialzuordnungen: bitte nativen Wareneingang verwenden.')
                try:
                    _entry_move_distribution(demands, 0, open_qty, uom.rounding)
                except ValueError as exc:
                    raise ValidationError(str(exc)) from exc
                active_moves |= moves
            else:
                if moves:
                    raise ValidationError('Vollständig gelieferte Position besitzt noch offene Bewegungen. Bitte nativ prüfen.')
                open_qty = 0.0
                moves = self.env['stock.move']
            rows.append((line, moves, open_qty, uom, ordered_qty, received_qty))
            snapshot.append([line.id, line.product_id.id, uom.id, uom.rounding, uom.factor,
                             line.product_uom_id.id, line.product_uom_id.factor,
                             line.product_qty, line.qty_received, ordered_qty, received_qty, open_qty,
                             line.sab_purchase_requirement_id.id,
                             [[m.id, m.state, m.product_uom.id, m.product_uom.factor,
                               m.product_uom_qty, m.quantity,
                               m.sab_purchase_requirement_id.id, m.sab_project_id.id,
                               m.sab_procurement_bom_id.id, m.sab_source_cabinet_bom_id.id,
                               [[ml.id, ml.quantity, ml.picked] for ml in m.move_line_ids.sorted('id')]]
                              for m in moves],
                             [[m.id, m.state, m.quantity, m.product_uom.id, m.product_uom.factor,
                               m.origin_returned_move_id.id, m.to_refund]
                              for m in line.move_ids.sorted('id')]])
        if not active_moves or active_moves != picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            raise ValidationError('Offener Eingang enthält fremde oder keine buchbaren Bewegungen.')
        return picking, rows, snapshot

    def action_sab_receipt_entry(self):
        picking, rows, snapshot = self._sab_receipt_entry_data()
        wizard = self.env['sab.receipt.entry'].create({
            'order_id': self.id, 'picking_id': picking.id, 'snapshot': snapshot,
            'line_ids': [Command.create({
                'purchase_line_id': line.id, 'product_id': line.product_id.id,
                'uom_id': uom.id, 'ordered_qty': ordered_qty,
                'received_qty': received_qty, 'open_qty': open_qty,
                'is_open': True, 'delivery_qty': open_qty,
            }) for line, move, open_qty, uom, ordered_qty, received_qty in rows if move],
        })
        return {'type': 'ir.actions.act_window', 'name': 'Wareneingang buchen',
                'res_model': wizard._name, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_receipt_entry_form').id, 'form')],
                'res_id': wizard.id, 'target': 'new'}


class PurchaseOrderLineReceiptEntry(models.Model):
    _inherit = 'purchase.order.line'

    def action_sab_receipt_entry(self):
        order = self._sab_check_receipt_overview_action()
        return order.action_sab_receipt_entry()


class SabReceiptEntry(models.TransientModel):
    _name = 'sab.receipt.entry'
    _description = 'SAB-P Liefermengen erfassen'

    order_id = fields.Many2one('purchase.order', required=True, readonly=True, ondelete='cascade')
    picking_id = fields.Many2one('stock.picking', required=True, readonly=True, ondelete='cascade')
    snapshot = fields.Json(required=True, readonly=True)
    delivery_note = fields.Char(string='Lieferanten-Lieferscheinnummer')
    delivery_date = fields.Date(string='Lieferscheindatum', required=True, default=fields.Date.context_today)
    line_ids = fields.One2many('sab.receipt.entry.line', 'wizard_id', string='Liefermengen')

    booking_kind = fields.Selection(
        [('invalid', 'Liefermengen prüfen'), ('partial', 'Teilwareneingang'),
         ('full', 'Kompletter Wareneingang')], compute='_compute_booking_kind',
    )

    def _sab_delivery_entries(self):
        entries = []
        for row in self.line_ids:
            if row.is_skipped and row.delivery_qty != 0:
                raise ValueError('Zurückgestellte Position muss Liefermenge 0 haben.')
            entries.append((row.purchase_line_id.id, row.delivery_qty))
        return entries

    @api.depends('line_ids', 'line_ids.purchase_line_id', 'line_ids.open_qty',
                 'line_ids.is_skipped',
                 'line_ids.delivery_qty', 'line_ids.uom_id.rounding',
                 'line_ids.confirm_overdelivery')
    def _compute_booking_kind(self):
        for wizard in self:
            try:
                _, kind = _entry_quantities_and_kind(
                    [(row.purchase_line_id.id, row.open_qty, row.uom_id.rounding or 0.0)
                     for row in wizard.line_ids],
                    wizard._sab_delivery_entries(),
                    confirmed_overdelivery_ids=[row.purchase_line_id.id for row in wizard.line_ids
                                                if row.confirm_overdelivery],
                )
            except (ValueError, InvalidOperation, TypeError):
                kind = 'invalid'
            wizard.booking_kind = kind

    def action_restore_all(self):
        """Reset only the transient entry quantities, never native stock moves."""
        self.ensure_one()
        self.check_access('write')
        picking, rows, snapshot = self.order_id._sab_receipt_entry_data()
        if picking.id != self.picking_id.id or snapshot != self.snapshot:
            raise ValidationError('Wareneingang wurde zwischenzeitlich geändert. Bitte neu öffnen.')
        opened = {line.id: open_qty for line, move, open_qty, uom, ordered_qty, received_qty in rows if move}
        if (len(self.line_ids) != len(opened)
                or set(self.line_ids.mapped('purchase_line_id').ids) != set(opened)):
            raise ValidationError('Bestellpositionen wurden verändert. Bitte neu öffnen.')
        for row in self.line_ids:
            row.write({'delivery_qty': opened[row.purchase_line_id.id],
                       'confirm_overdelivery': False,
                       'is_skipped': False, 'previous_delivery_qty': 0.0})
        return self._sab_reopen()

    def _sab_reopen(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': 'Wareneingang buchen',
                'res_model': self._name, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_receipt_entry_form').id, 'form')],
                'res_id': self.id, 'target': 'new'}

    def action_book(self):
        return self._sab_book()

    def action_book_full(self):
        return self._sab_book(expected_kind='full')

    def action_book_partial(self):
        return self._sab_book(expected_kind='partial')

    def _sab_book(self, expected_kind=None):
        self.ensure_one()
        self.check_access('write')
        if not (self.delivery_note or '').strip() or not self.delivery_date:
            raise ValidationError('Bitte Lieferscheinnummer und Datum angeben.')
        order = self.order_id.with_context({'allowed_company_ids': [self.env.company.id]})
        env = order.env
        env.flush_all()
        try:
            with env.cr.savepoint():
                order.check_access('read')
                order._sab_check_purchase_action_user()
                lock_rows(env.cr, 'purchase_order', order.ids)
                env.invalidate_all(flush=False)
                lock_rows(env.cr, 'purchase_order_line', order.order_line.ids)
                picking, rows, snapshot = order._sab_receipt_entry_data()
                history_moves = order.order_line.move_ids | picking.move_ids
                lock_rows(env.cr, 'stock_picking', (history_moves.picking_id | picking).ids)
                lock_rows(env.cr, 'stock_move', history_moves.ids)
                lock_rows(env.cr, 'stock_move_line', history_moves.move_line_ids.ids)
                env.invalidate_all(flush=False)
                current, rows, current_snapshot = order._sab_receipt_entry_data()
                if current != picking or current.id != self.picking_id.id or current_snapshot != snapshot or current_snapshot != self.snapshot:
                    raise ValidationError('Wareneingang wurde zwischenzeitlich geändert. Bitte neu öffnen.')
                # Transient readonly fields are not a server-side permission
                # boundary. Never interpret a quantity displayed in another unit.
                expected_rows = {line.id: (line.product_id, uom, ordered_qty, received_qty, open_qty)
                                 for line, move, open_qty, uom, ordered_qty, received_qty in rows if move}
                for entry in self.line_ids:
                    expected = expected_rows.get(entry.purchase_line_id.id)
                    if not expected:
                        raise ValidationError('Ungültige oder abgeschlossene Bestellposition.')
                    product, unit, ordered_qty, received_qty, open_qty = expected
                    if (entry.product_id != product or entry.uom_id != unit or not entry.is_open
                            or any(unit.compare(actual, wanted) != 0 for actual, wanted in (
                                (entry.ordered_qty, ordered_qty), (entry.received_qty, received_qty),
                                (entry.open_qty, open_qty)))):
                        raise ValidationError('Artikel, Einheit oder Bestellmengen des Dialogs wurden verändert. Bitte neu öffnen.')
                quantities, kind = _entry_quantities_and_kind(
                    [(line.id, open_qty, uom.rounding) for line, move, open_qty, uom, ordered_qty, received_qty in rows],
                    self._sab_delivery_entries(),
                    confirmed_overdelivery_ids=[row.purchase_line_id.id for row in self.line_ids
                                                if row.confirm_overdelivery],
                )
                if expected_kind and kind != expected_kind:
                    raise ValidationError('Die Liefermengen passen nicht zur gewählten Voll-/Teilbuchung.')
                old_received = {line.id: received_qty for line, move, open_qty, uom, ordered_qty, received_qty in rows}
                old_invoices = order.invoice_ids.ids
                old_ordered = {line.id: line.product_qty for line in order.order_line}
                excess = [(line, quantities[line.id], open_qty, uom)
                          for line, move, open_qty, uom, ordered_qty, received_qty in rows
                          if uom.compare(quantities[line.id], open_qty) > 0]
                move_deliveries = []
                for line, moves, open_qty, uom, ordered_qty, received_qty in rows:
                    if not moves:
                        continue
                    demands = [
                        (move.id, _entry_rounded_quantity(
                            move.product_uom._compute_quantity(move.product_uom_qty, uom, round=False), uom,
                        )) for move in moves
                    ]
                    distribution = _entry_move_distribution(
                        demands, quantities[line.id], open_qty, uom.rounding,
                    )
                    for move in moves:
                        move_deliveries.append((move, uom._compute_quantity(
                            distribution[move.id], move.product_uom, round=False,
                        )))
                # All rows must validate before touching any native movement.
                for move, delivery in move_deliveries:
                    move.quantity = delivery
                current.write({'sab_supplier_delivery_note_number': self.delivery_note.strip(),
                               'sab_supplier_delivery_note_date': self.delivery_date})
                current.button_validate()
                env.flush_all()
                env.invalidate_all(flush=False)
                if current.state != 'done' or order.invoice_ids.ids != old_invoices:
                    raise ValidationError('Native Buchung benötigt weitere Eingaben oder erzeugte eine Rechnung. Keine Änderung gespeichert; bitte nativen Eingang verwenden.')
                if {line.id: line.product_qty for line in order.order_line} != old_ordered:
                    raise ValidationError('Die Wareneingangsbuchung darf die bestellten Mengen nicht ändern.')
                for line, move, open_qty, uom, ordered_qty, received_qty in rows:
                    current_uom, current_ordered, current_received = _entry_stock_quantities(line)
                    if (current_uom != uom or uom.compare(current_ordered, ordered_qty) != 0
                            or uom.compare(current_received, old_received[line.id] + quantities[line.id]) != 0):
                        raise ValidationError('Gebuchte Menge stimmt nicht mit der Eingabe überein.')
                    active = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
                    remaining = 0.0
                    for rest in active:
                        _check_entry_unit(rest.product_uom, uom)
                        remaining += rest.product_uom._compute_quantity(rest.product_uom_qty, uom, round=False)
                    remaining = _entry_rounded_quantity(remaining, uom)
                    if uom.compare(remaining, max(current_ordered - current_received, 0.0)) != 0:
                        raise ValidationError('Offene Restmenge wurde nicht vollständig erhalten.')
                if excess:
                    details = '; '.join(
                        f'{line.product_id.display_name}: offen {open_qty:g}, geliefert {qty:g}, '
                        f'Übermenge {qty - open_qty:g} {uom.name}'
                        for line, qty, open_qty, uom in excess
                    )
                    current.with_context(mail_notify_force_send=False).message_post(
                        body='Überlieferung bestätigt: ' + details,
                        subtype_xmlid='mail.mt_note', message_type='comment',
                    )
                return {'type': 'ir.actions.act_window_close'}
        except LockNotAvailable as exc:
            raise ValidationError('Bestellung oder Wareneingang wird gleichzeitig bearbeitet. Bitte erneut öffnen.') from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


class SabReceiptEntryLine(models.TransientModel):
    _name = 'sab.receipt.entry.line'
    _description = 'SAB-P Liefermenge je Bestellposition'

    wizard_id = fields.Many2one('sab.receipt.entry', required=True, ondelete='cascade')
    purchase_line_id = fields.Many2one('purchase.order.line', required=True, readonly=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', readonly=True)
    uom_id = fields.Many2one('uom.uom', readonly=True)
    ordered_qty = fields.Float(string='Bestellt', digits='Product Unit', readonly=True)
    received_qty = fields.Float(string='Bereits erhalten (netto)', digits='Product Unit', readonly=True)
    open_qty = fields.Float(string='Offene Menge', digits='Product Unit', readonly=True)
    status = fields.Selection([('open', 'Offen'), ('partial', 'Teilgeliefert')],
                              string='Lieferstatus', compute='_compute_entry_status')
    is_open = fields.Boolean(readonly=True)
    delivery_qty = fields.Float(string='Jetzt geliefert', digits='Product Unit')
    overdelivery_qty = fields.Float(string='Übermenge', digits='Product Unit', compute='_compute_overdelivery_qty')
    confirm_overdelivery = fields.Boolean(string='Überlieferung bestätigen', default=False)

    is_skipped = fields.Boolean(string='Nicht geliefert', readonly=True, default=False)
    previous_delivery_qty = fields.Float(string='Vorherige Liefermenge', digits='Product Unit', readonly=True)

    def action_skip_delivery(self):
        self.ensure_one()
        self.check_access('write')
        self.wizard_id.check_access('write')
        if not self.is_open:
            raise ValidationError('Nur offene Bestellpositionen können zurückgestellt werden.')
        if not self.is_skipped:
            self.write({'is_skipped': True, 'previous_delivery_qty': self.delivery_qty,
                        'delivery_qty': 0.0, 'confirm_overdelivery': False})
        return self.wizard_id._sab_reopen()

    def action_restore_delivery(self):
        self.ensure_one()
        self.check_access('write')
        self.wizard_id.check_access('write')
        if not self.is_open:
            raise ValidationError('Nur offene Bestellpositionen können wiederhergestellt werden.')
        if self.is_skipped:
            self.write({'is_skipped': False, 'delivery_qty': self.previous_delivery_qty,
                        'previous_delivery_qty': 0.0, 'confirm_overdelivery': False})
        return self.wizard_id._sab_reopen()

    def write(self, vals):
        # An onchange is not executed by ORM/RPC callers. Do not carry an
        # old approval forward to a different quantity or allocation. A new
        # explicit confirmation in the same quantity write remains valid.
        if (set(vals) & {'delivery_qty', 'purchase_line_id', 'wizard_id', 'product_id', 'uom_id'}
                and 'confirm_overdelivery' not in vals):
            vals = dict(vals, confirm_overdelivery=False)
        return super().write(vals)

    @api.depends('received_qty')
    def _compute_entry_status(self):
        for row in self:
            row.status = 'partial' if row.received_qty > 0 else 'open'

    @api.depends('delivery_qty', 'open_qty')
    def _compute_overdelivery_qty(self):
        for row in self:
            row.overdelivery_qty = max(row.delivery_qty - row.open_qty, 0.0)

    @api.onchange('delivery_qty')
    def _onchange_delivery_qty_overdelivery(self):
        self.confirm_overdelivery = False
