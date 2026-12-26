from math import isfinite
from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from psycopg2.errors import LockNotAvailable
from .sab_purchase_signal_locking import lock_rows
from .sab_minimum_stock_bound_receipt_adapter import read_bound_native_receipt_history
from .sab_odoo_purchase_project_status import _entry_stock_quantities, _entry_rounded_quantity, _check_entry_unit
from odoo.tools.float_utils import float_round


def _receipt_overview_values(line):
    """The same exact product-unit evidence as the receipt entry wizard."""
    uom, ordered, received = _entry_stock_quantities(line)
    remainder = max(float_round(ordered - received, precision_rounding=uom.rounding), 0.0)
    comparison = uom.compare(received, ordered)
    if comparison > 0:
        state = "over"
    elif comparison == 0:
        state = "full"
    else:
        state = "partial" if uom.compare(received, 0.0) > 0 else "open"
    return uom, ordered, received, remainder, state


def _check_receipt_recovery_native_quantity(line):
    """Do not let the native recovery's rounded purchase units hide a piece.

    The existing native creation path is only admitted when its purchase-unit
    remainder agrees with independently verified stock-unit evidence. A
    fractional pack that native procurement cannot represent is not repaired
    by changing an old stock move or increasing the ordered quantity.
    """
    uom, _ordered, _received, remainder, _state = _receipt_overview_values(line)
    purchase_uom = line.product_uom_id
    native_remainder = max(line.product_qty - line.qty_received, 0.0)
    native_stock = purchase_uom._compute_quantity(native_remainder, uom, round=False)
    if (uom.compare(native_stock, remainder) != 0
            or (purchase_uom.compare(line.product_qty, line.qty_received) > 0)
            != (uom.compare(remainder, 0.0) > 0)):
        raise ValidationError(
            "Die exakte offene Lagermenge ist in der nativen Bestelleinheit "
            "nicht eindeutig wiederherstellbar. Bitte den Lagerweg separat prüfen; "
            "keine historischen Mengen ändern."
        )


def _pending_receipt_quantities(line, moves, uom):
    """Return exact stock demand and native per-move rounded purchase demand."""
    purchase_uom = line.product_uom_id
    _check_entry_unit(purchase_uom, uom)
    stock_total = native_total = 0.0
    for move in moves:
        if (move.product_id != line.product_id or move.origin_returned_move_id
                or move.location_id.usage != 'supplier'):
            raise ValidationError('Offene Bewegungen sind nicht eindeutig zugeordnet.')
        source = move.product_uom
        _check_entry_unit(source, uom)
        raw = move.product_uom_qty
        if not isfinite(raw) or raw <= 0:
            raise ValidationError('Ungültige offene Bewegungsmenge.')
        quantity = _entry_rounded_quantity(float(source._compute_quantity(raw, uom, round=False)), uom)
        if uom.compare(quantity, 0.0) <= 0:
            raise ValidationError('Ungültige offene Bewegungsmenge.')
        native = float(source._compute_quantity(raw, purchase_uom, rounding_method='HALF-UP'))
        if not isfinite(native) or native < 0:
            raise ValidationError('Ungültige offene Bestellmenge.')
        stock_total += quantity
        native_total += native
    return _entry_rounded_quantity(stock_total, uom), _entry_rounded_quantity(native_total, purchase_uom)


def _receipt_line_needs_recovery(line):
    if line.sab_receipt_line_status not in ('open', 'partial'):
        return False
    active = line.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
    if not active:
        return True
    uom = line.product_id.uom_id
    try:
        pending, _native_pending = _pending_receipt_quantities(line, active, uom)
    except ValidationError:
        return False
    return uom.compare(pending, line.sab_receipt_open_stock_qty) < 0


def _exact_receipt_gap(line, uom, remainder):
    active = line.move_ids.filtered(lambda move: move.state not in ('done', 'cancel'))
    pending, native_pending = _pending_receipt_quantities(line, active, uom) if active else (0.0, 0.0)
    purchase_uom = line.product_uom_id
    if purchase_uom.compare(line._get_qty_procurement(), line.qty_received + native_pending) != 0:
        raise ValidationError('Bestell- und Lagerhistorie stimmen nicht eindeutig überein.')
    if uom.compare(pending, remainder) > 0:
        raise ValidationError('Offene Bewegungsmenge überschreitet die offene Bestellmenge.')
    return _entry_rounded_quantity(remainder - pending, uom)


class PurchaseOrderSabReceiptRecovery(models.Model):
    _inherit = "purchase.order"

    sab_receipt_recovery_needed = fields.Boolean(
        string="Offene Menge ohne Wareneingang",
        compute="_compute_sab_receipt_recovery_needed", store=True, index=True,
    )

    sab_receipt_has_open_qty = fields.Boolean(
        string="Liefermenge offen", compute="_compute_sab_receipt_recovery_needed",
        store=True, index=True,
    )
    sab_receipt_has_quantity_issue = fields.Boolean(
        string="Liefermengen prüfen", compute="_compute_sab_receipt_recovery_needed",
        store=True, index=True,
    )

    @api.depends("sab_is_suite_order", "state", "order_line.sab_receipt_line_status",
                 "order_line.sab_receipt_open_stock_qty", "order_line.product_uom_id",
                 "order_line.product_uom_id.factor", "order_line.product_uom_id.rounding",
                 "order_line.product_id.uom_id", "order_line.product_id.uom_id.factor", "order_line.product_id.uom_id.rounding",
                 "order_line.move_ids", "order_line.move_ids.state",
                 "order_line.move_ids.product_uom_qty", "order_line.move_ids.product_uom",
                 "order_line.move_ids.product_uom.factor", "order_line.move_ids.product_uom.rounding",
                 "order_line.move_ids.product_id", "order_line.move_ids.origin_returned_move_id",
                 "order_line.move_ids.location_id.usage")
    def _compute_sab_receipt_recovery_needed(self):
        for order in self:
            lines = (order._sab_receipt_stock_lines()
                     if order.sab_is_suite_order and order.state == "purchase" else [])
            open_lines = [line for line in lines if line.sab_receipt_line_status in ("open", "partial")]
            order.sab_receipt_has_open_qty = bool(open_lines)
            order.sab_receipt_has_quantity_issue = any(
                line.sab_receipt_line_status == "issue" for line in lines)
            order.sab_receipt_recovery_needed = any(
                _receipt_line_needs_recovery(line) for line in open_lines
            )

    def _sab_receipt_stock_lines(self):
        return self.order_line.filtered(
            lambda line: not line.display_type and line.product_id.type == "consu"
        )

    def _sab_validate_recovery_moves(self, lines, moves, active_pickings, source, dest, warehouse, *, exact_stock_quantity=False):
        """Accept only direct receipts and fully reconciled completed returns."""
        return_moves = moves.filtered("origin_returned_move_id")
        # A return can lose its purchase_line_id. Never create replacements
        # from a partial history. Elevated access is limited to a scoped count.
        reverse_count = self.env["stock.move"].with_context(active_test=False).sudo().search_count([
            ("origin_returned_move_id", "in", moves.ids),
        ])
        if reverse_count != len(return_moves) or self.order_line.move_dest_ids:
            raise ValidationError("Unvollständige Retourenhistorie oder verknüpfter Lagerweg: separat prüfen.")
        direct_moves = moves - return_moves
        for move in moves:
            if (move.purchase_line_id not in lines or not move.picking_id
                    or move.company_id != self.company_id
                    or move.product_id != move.purchase_line_id.product_id):
                raise ValidationError("Lagerbewegung gehört nicht eindeutig zur Bestellung.")
            if move in return_moves:
                origin = move.origin_returned_move_id
                if (move.state != "done" or not move.to_refund
                        or origin not in direct_moves or origin.state != "done"
                        or origin.purchase_line_id != move.purchase_line_id
                        or move.location_id != dest or move.location_dest_id != source):
                    raise ValidationError("Nur vollständig gebuchte, bestellmengenwirksame direkte Retouren können wieder geöffnet werden.")
            elif (move.picking_id.return_id or move.location_id != source
                    or move.location_dest_id != dest
                    or (move.state not in ("done", "cancel") and (
                        move.picking_id not in active_pickings or move.picked))):
                raise ValidationError("Verknüpfte Lagerwege oder erfasste Bewegungen separat prüfen.")
        for line in lines:
            line_moves = line.move_ids
            if (line_moves & return_moves) or (exact_stock_quantity and line_moves):
                evidence = read_bound_native_receipt_history(
                    warehouse, line, exact_stock_quantity=exact_stock_quantity,
                )
                if {row.move_id for row in evidence.moves} != set(line_moves.ids):
                    raise ValidationError("Die vollständige Retourenhistorie muss mit der Bestellposition verknüpft sein.")
            elif line_moves.move_orig_ids or line_moves.move_dest_ids:
                raise ValidationError("Verknüpfte Lagerwege separat prüfen.")

    def _sab_receipt_recovery_quantities(self, *, exact_stock_quantity=False):
        """Only simple supplier-to-stock paths with unambiguous remaining demand."""
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id
        source = self.partner_id.property_stock_supplier
        dest = self.picking_type_id.default_location_dest_id
        if (self.picking_type_id.code != "incoming" or not warehouse
                or warehouse.reception_steps != "one_step" or self.dest_address_id
                or source.usage != "supplier" or dest != warehouse.lot_stock_id):
            raise ValidationError("Restwareneingang nur für eindeutige direkte Lieferanteneingänge möglich.")
        lines = self._sab_receipt_stock_lines()
        moves = self.order_line.move_ids
        active_pickings = self.picking_ids.filtered(lambda p: p.state not in ("done", "cancel"))
        if (len(active_pickings) > 1 or any(p.picking_type_id != self.picking_type_id
                or p.company_id != self.company_id or p.return_id
                or p.sab_supplier_delivery_note_number for p in active_pickings)):
            raise ValidationError("Mehrere, abweichende oder bereits erfasste offene Eingänge separat prüfen.")
        if exact_stock_quantity:
            # An existing direct picking is admitted only for a proven partial
            # gap on an existing line, not as a general repair of open routes.
            if active_pickings and not any(
                    _receipt_line_needs_recovery(line)
                    and line.move_ids.filtered(lambda move: move.state not in ("done", "cancel"))
                    for line in lines):
                raise ValidationError("Exakte Restwiederherstellung bei offenem Eingang nur für eine eindeutig fehlende Teilmenge möglich.")
            lines.check_access("read")
            moves.check_access("read")
            complete_count = self.env["stock.move"].with_context(active_test=False).sudo().search_count([
                ("purchase_line_id", "in", lines.ids),
            ])
            if complete_count != len(moves):
                raise ValidationError("Nicht vollständig sichtbare Lagerhistorie: Restwareneingang separat prüfen.")
        self._sab_validate_recovery_moves(
            lines, moves, active_pickings, source, dest, warehouse,
            exact_stock_quantity=exact_stock_quantity,
        )
        if exact_stock_quantity:
            return self._sab_exact_recovery_plan(lines)
        expected = {}
        for line in lines:
            uom = line.product_uom_id
            if (not uom or line.qty_received_method != "stock_moves"
                    or uom.compare(line.qty_received, 0.0) < 0
                    or uom.compare(line.qty_received, line.product_qty) > 0):
                raise ValidationError("Bestell- und Lagerhistorie stimmen nicht eindeutig überein.")
            active = line.move_ids.filtered(lambda move: move.state not in ("done", "cancel"))
            pending = sum(move.product_uom._compute_quantity(move.product_uom_qty, uom,
                                                             rounding_method="HALF-UP") for move in active)
            if uom.compare(line._get_qty_procurement(), line.qty_received + pending) != 0:
                raise ValidationError("Bestell- und Lagerhistorie stimmen nicht eindeutig überein.")
            remainder = line.product_qty - line.qty_received
            if active:
                if uom.compare(pending, remainder) != 0:
                    raise ValidationError("Teilweise fehlende oder doppelte Bewegungen einer Position separat prüfen.")
            elif uom.compare(remainder, 0.0) > 0:
                expected[line.id] = remainder
        if not expected:
            raise ValidationError("Keine offene Liefermenge vorhanden.")
        return expected

    def _sab_exact_recovery_plan(self, lines):
        """Quantities in the product stock unit, after complete history validation."""
        expected = {}
        for line in lines:
            if (not line.product_id.active or not line.product_id.is_storable
                    or line.product_id.tracking != 'none'):
                raise ValidationError('Exakte Restwiederherstellung nur für aktive Lagerartikel ohne Serien-/Chargenführung.')
            uom, _ordered, _received, remainder, state = _receipt_overview_values(line)
            purchase_uom = line.product_uom_id
            if (state == 'over' or purchase_uom.compare(line.qty_received, 0.0) < 0
                    or purchase_uom.compare(line.qty_received, line.product_qty) > 0):
                raise ValidationError('Bestell- und Lagerhistorie stimmen nicht eindeutig überein.')
            missing = _exact_receipt_gap(line, uom, remainder)
            if uom.compare(missing, 0.0) > 0:
                expected[line.id] = missing
        if not expected:
            raise ValidationError('Keine offene Liefermenge vorhanden.')
        return expected

    def _sab_create_exact_recovery_moves(self, expected, *, existing_picking=None):
        """Prepare native stock moves with exact stock-unit demand, never book."""
        if not self.reference_ids:
            raise ValidationError('Bestellreferenz fehlt: Restwareneingang separat prüfen.')
        picking = existing_picking or self.env['stock.picking'].create(self._prepare_picking())
        values = []
        for line in self.order_line:
            if line.id not in expected:
                continue
            template = line._prepare_stock_move_vals(
                picking, line._get_stock_move_price_unit(), expected[line.id], line.product_id.uom_id,
            )
            values.extend(line._sab_split_grouped_receipt_values([template]))
        moves = self.env['stock.move'].create(values)
        moves = moves._action_confirm(merge=False)
        moves._action_assign()
        if not existing_picking:
            picking.action_confirm()

    def action_sab_recover_receipt(self):
        """Create only a missing native receipt; never reopen or validate old moves."""
        self.ensure_one()
        self.check_access("write")
        self._sab_check_purchase_action_user()
        if not self.sab_is_suite_order or self.company_id != self.env.company:
            raise ValidationError("Nur SAB-P-Bestellungen der aktiven Firma sind zulässig.")
        order = self.with_context({"allowed_company_ids": [self.company_id.id]})
        env = order.env
        env.flush_all()
        try:
            with env.cr.savepoint():
                lock_rows(env.cr, "purchase_order", order.ids)
                env.invalidate_all(flush=False)
                lock_rows(env.cr, "purchase_order_line", order.order_line.ids)
                env.invalidate_all(flush=False)
                order.check_access("write")
                order._sab_check_purchase_action_user()
                if (not order.sab_is_suite_order or order.company_id != env.company
                        or order.state != "purchase"):
                    raise ValidationError("Kein fehlender Restwareneingang: Bestellung und offene Eingänge prüfen.")
                old_pickings = order.picking_ids
                old_moves = order.order_line.move_ids
                lock_rows(env.cr, "stock_picking", (old_pickings | old_moves.picking_id).ids)
                lock_rows(env.cr, "stock_move", old_moves.ids)
                lock_rows(env.cr, "stock_move_line", old_moves.move_line_ids.ids)
                env.invalidate_all(flush=False)
                if old_pickings != order.picking_ids or old_moves != order.order_line.move_ids:
                    raise ValidationError("Wareneingänge wurden gleichzeitig geändert. Bitte erneut prüfen.")
                exact_stock_quantity = any(
                    _receipt_line_needs_recovery(line)
                    and line.move_ids.filtered(lambda move: move.state not in ("done", "cancel"))
                    for line in order._sab_receipt_stock_lines()
                )
                try:
                    for line in order._sab_receipt_stock_lines():
                        _check_receipt_recovery_native_quantity(line)
                except ValidationError:
                    # A rounded purchase pack can conceal real remaining stock demand.
                    # The exact path independently reconciles the complete history.
                    exact_stock_quantity = True
                expected = order._sab_receipt_recovery_quantities(
                    exact_stock_quantity=exact_stock_quantity,
                )
                active_pickings = old_pickings.filtered(lambda p: p.state not in ("done", "cancel"))
                if active_pickings:
                    active_pickings.check_access("write")
                    if active_pickings.move_ids - old_moves:
                        raise ValidationError("Offener Wareneingang enthält fremde Bewegungen.")
                old_received = {line.id: line.qty_received for line in order.order_line}
                old_ordered = {line.id: line.product_qty for line in order.order_line}
                old_invoices = order.invoice_ids.ids
                def history():
                    return {
                        move.id: (move.state, move.product_uom_qty, move.quantity, move.picked,
                                  move.picking_id.id, move.purchase_line_id.id,
                                  move.origin_returned_move_id.id, move.product_uom.id,
                                  move.location_id.id, move.location_dest_id.id,
                                  tuple(sorted(move.move_orig_ids.ids)), tuple(sorted(move.move_dest_ids.ids)),
                                  tuple(sorted((ml.id, ml.quantity, ml.picked)
                                                                   for ml in move.move_line_ids)))
                        for move in old_moves
                    }
                old_history = history()
                if exact_stock_quantity:
                    order._sab_create_exact_recovery_moves(
                        expected, existing_picking=active_pickings or None,
                    )
                else:
                    order._create_picking()
                env.flush_all()
                env.invalidate_all(flush=False)
                new_moves = order.order_line.move_ids - old_moves
                created_pickings = order.picking_ids - old_pickings
                # Native Odoo reuses an existing open picking when one exists.
                # Otherwise keep the original recovery path that creates one.
                new_picking = active_pickings or created_pickings
                if ((active_pickings and created_pickings)
                        or len(new_picking) != 1 or new_picking.state in ("done", "cancel")
                        or new_picking.company_id != order.company_id or new_picking.return_id
                        or new_picking.picking_type_id != order.picking_type_id or not new_moves
                        or new_picking.move_ids - old_moves != new_moves
                        or any(move.state in ("done", "cancel") or move.move_orig_ids or move.move_dest_ids
                               or move.purchase_line_id.id not in expected
                               or move.product_id != move.purchase_line_id.product_id
                               or move.product_uom.compare(move.product_uom_qty, 0.0) <= 0
                               or move.location_id != order.partner_id.property_stock_supplier
                               or move.location_dest_id != order.picking_type_id.warehouse_id.lot_stock_id
                               for move in new_moves)):
                    raise ValidationError("Restwareneingang nicht eindeutig erzeugt; keine Änderung gespeichert.")
                for line in order.order_line.filtered(lambda line: line.id in expected):
                    matching = new_moves.filtered(lambda move: move.purchase_line_id == line)
                    if line.sab_material_allocation_grouped:
                        matching._sab_check_direct_purchase_assignment()
                        if line._sab_grouped_receipt_gaps():
                            raise ValidationError("Restwareneingang deckt die Materialzuordnungen nicht vollständig ab.")
                    if exact_stock_quantity:
                        target = line.product_id.uom_id
                        if (not matching or (not line.sab_material_allocation_grouped and len(matching) != 1)
                                or any(move.product_uom != target for move in matching)
                                or target.compare(sum(_entry_rounded_quantity(move.product_uom_qty, target)
                                                      for move in matching), expected[line.id]) != 0):
                            raise ValidationError("Erzeugte exakte Restmenge stimmt nicht mit der Bestellung überein.")
                    else:
                        actual = sum(move.product_uom._compute_quantity(move.product_uom_qty, line.product_uom_id,
                                                                       rounding_method="HALF-UP")
                                     for move in new_moves if move.purchase_line_id == line)
                        if line.product_uom_id.compare(actual, expected[line.id]) != 0:
                            raise ValidationError("Erzeugte Restmenge stimmt nicht mit der Bestellung überein.")
                if any(line.qty_received != old_received[line.id] for line in order.order_line):
                    raise ValidationError("Die Wiederherstellung darf keine Liefermenge buchen.")
                new_moves.write({"picked": False, "quantity": 0.0})
                env.flush_all()
                env.invalidate_all(flush=False)
                if (any(move.picked or not move.product_uom.is_zero(move.quantity) for move in new_moves)
                        or any(line.qty_received != old_received[line.id] for line in order.order_line)
                        or {line.id: line.product_qty for line in order.order_line} != old_ordered
                        or order.invoice_ids.ids != old_invoices
                        or old_moves.exists() != old_moves or old_history != history()):
                    raise ValidationError("Restwareneingang oder historische Mengen nicht unverändert; Vorgang abgebrochen.")
                if exact_stock_quantity:
                    # Check the real booking entry before committing the new, unbooked
                    # receipt. This also proves allocation, UoM, scope and pending demand.
                    ready, _rows, _snapshot = order._sab_receipt_entry_data()
                    if ready != new_picking:
                        raise ValidationError("Neuer Restwareneingang ist nicht eindeutig buchbar.")
                order.message_post(body="SAB-P: Fehlenden Restwareneingang neu angelegt; keine Ware gebucht.")
                return order._get_action_view_picking(new_picking)
        except LockNotAvailable as error:
            raise ValidationError("Bestellung wird gleichzeitig bearbeitet. Bitte erneut versuchen.") from error
        except ValueError as error:
            raise ValidationError(str(error)) from error


class StockPickingSabReceiptLineDeleteFix(models.Model):
    _inherit = "stock.picking"

    def _sab_keep_open_receipt_move_commands(self, commands):
        """Treat a deleted receipt row as received quantity zero.

        Removing the stock move itself breaks Odoo's purchase/backorder chain.
        Keeping its ordered demand and setting only the processed quantity to
        zero lets the standard backorder flow create the next receipt with the
        exact remaining product and quantity.
        """
        self.ensure_one()
        normalized = []
        for command in commands:
            operation = command[0]
            move_id = command[1] if len(command) > 1 else False
            move = self.env["stock.move"].browse(move_id).exists()
            keep_open = (
                operation in (Command.DELETE, Command.UNLINK)
                and move
                and move.picking_id == self
                and move.purchase_line_id
                and move.purchase_line_id.order_id.sab_is_suite_order
                and self.picking_type_id.code == "incoming"
                and self.state not in ("done", "cancel")
            )
            if keep_open:
                normalized.append(Command.update(move.id, {"quantity": 0.0}))
            else:
                normalized.append(command)
        return normalized

    def _sab_check_receipt_move_bulk_commands(self, values):
        """Never detach a purchase demand through bulk receipt-row replacement."""
        receipts = self.filtered(
            lambda picking: picking.sab_is_suite_receipt
            and picking.picking_type_id.code == "incoming"
            and picking.state not in ("done", "cancel")
        )
        for receipt in receipts:
            for field_name in ("move_ids", "move_ids_without_package"):
                if field_name not in values or field_name not in receipt._fields:
                    continue
                protected = set(receipt[field_name].filtered(
                    lambda move: move.purchase_line_id
                    and move.purchase_line_id.order_id.sab_is_suite_order
                ).ids)
                if not protected:
                    continue
                for command in values[field_name]:
                    operation = command[0]
                    if (operation == Command.CLEAR
                            or (operation == Command.SET and protected.difference(command[2]))
                            or (len(self) != 1 and operation in (Command.DELETE, Command.UNLINK)
                                and command[1] in protected)):
                        raise ValidationError(
                            "Bestellte Wareneingangspositionen dürfen nicht gesammelt entfernt "
                            "werden. Bitte die tatsächlich gelieferte Menge je Artikel erfassen "
                            "oder nicht gelieferte Artikel auf 0 setzen."
                        )

    def write(self, values):
        if "move_ids" in values or "move_ids_without_package" in values:
            self._sab_check_receipt_move_bulk_commands(values)
        if len(self) != 1 or not self.sab_is_suite_receipt:
            return super().write(values)

        normalized = dict(values)
        for field_name in ("move_ids", "move_ids_without_package"):
            if field_name in normalized and field_name in self._fields:
                normalized[field_name] = self._sab_keep_open_receipt_move_commands(
                    normalized[field_name]
                )
        return super().write(normalized)


class PurchaseOrderReceiptOverview(models.Model):
    _inherit = "purchase.order"

    def action_sab_receipt_overview(self):
        self.ensure_one()
        self.check_access("read")
        if not self.sab_is_suite_order or self.state != "purchase":
            raise ValidationError("Nur bestätigte SAB-P-Bestellungen sind zulässig.")
        return {
            "type": "ir.actions.act_window",
            "name": "Wareneingangsübersicht",
            "res_model": "purchase.order.line",
            "view_mode": "list",
            "views": [(self.env.ref("sab_project.view_sab_receipt_overview_list").id, "list")],
            "search_view_id": [self.env.ref("sab_project.view_sab_receipt_overview_search").id, "Wareneingangsübersicht"],
            "domain": [("order_id", "=", self.id), ("sab_receipt_line_status", "!=", "na")],
            "context": {"create": False, "edit": False, "delete": False},
        }


class PurchaseOrderLineReceiptOverview(models.Model):
    _inherit = "purchase.order.line"

    sab_receipt_order_recovery_needed = fields.Boolean(
        related="order_id.sab_receipt_recovery_needed", readonly=True,
    )
    sab_receipt_line_recovery_needed = fields.Boolean(
        string="Fehlende offene Bewegungsmenge", compute="_compute_sab_receipt_line_recovery_needed",
        search="_search_sab_receipt_line_recovery_needed",
    )

    @api.depends("sab_receipt_line_status", "sab_receipt_open_stock_qty",
                 "product_uom_id", "product_uom_id.factor", "product_uom_id.rounding",
                 "product_id.uom_id", "product_id.uom_id.factor", "product_id.uom_id.rounding",
                 "move_ids", "move_ids.state", "move_ids.product_uom_qty",
                 "move_ids.product_uom.factor", "move_ids.product_uom.rounding",
                 "move_ids.product_uom", "move_ids.product_id",
                 "move_ids.origin_returned_move_id", "move_ids.location_id.usage")
    def _compute_sab_receipt_line_recovery_needed(self):
        for line in self:
            line.sab_receipt_line_recovery_needed = _receipt_line_needs_recovery(line)

    @api.model
    def _search_sab_receipt_line_recovery_needed(self, operator, value):
        if operator in ('=', '!=') and isinstance(value, bool):
            selected = {value}
        elif operator in ('in', 'not in') and isinstance(value, (list, tuple)) and all(
                isinstance(item, bool) for item in value):
            selected = set(value)
        else:
            return NotImplemented
        if operator in ('!=', 'not in'):
            selected = {False, True} - selected
        if not selected:
            return [('id', 'in', [])]
        if selected == {False, True}:
            return []
        # The same live, non-stored receipt-gap evidence as the displayed flag.
        # Restrict the expensive calculation to visible open purchase lines.
        candidates = self.search([('sab_receipt_line_status', 'in', ('open', 'partial'))])
        ids = candidates.filtered('sab_receipt_line_recovery_needed').ids
        return [('id', 'in' if True in selected else 'not in', ids)]

    # Keep the older purchase-unit quantity for compatibility. The visible
    # overview uses the three consistent stock-unit quantities below.
    sab_receipt_open_qty = fields.Float(string="Offen (Bestelleinheit)", digits="Product Unit", compute="_compute_sab_receipt_overview", store=True)
    sab_receipt_ordered_stock_qty = fields.Float(string="Bestellt", digits="Product Unit", compute="_compute_sab_receipt_overview", store=True)
    sab_receipt_received_stock_qty = fields.Float(string="Bereits erhalten (netto)", digits="Product Unit", compute="_compute_sab_receipt_overview", store=True)
    sab_receipt_open_stock_qty = fields.Float(string="Offene Menge", digits="Product Unit", compute="_compute_sab_receipt_overview", store=True)
    sab_receipt_overview_uom_id = fields.Many2one(related="product_id.uom_id", string="Lagereinheit", readonly=True)
    sab_receipt_quantity_issue = fields.Char(string="Mengenprüfung", compute="_compute_sab_receipt_overview", store=True)
    sab_receipt_line_status = fields.Selection([
        ("na", "Nicht relevant"), ("open", "Offen"), ("partial", "Teilgeliefert"),
        ("full", "Vollständig"), ("over", "Überliefert"), ("issue", "Mengen prüfen"),
    ], string="Lieferstatus", compute="_compute_sab_receipt_overview", store=True)

    @api.depends("order_id.sab_is_suite_order", "order_id.state", "display_type", "product_id.type",
                 "product_id.uom_id", "product_id.uom_id.factor", "product_id.uom_id.rounding",
                 "product_uom_id", "product_uom_id.factor", "product_uom_id.rounding",
                 "product_qty", "qty_received", "qty_received_method",
                 "move_ids", "move_ids.state", "move_ids.quantity", "move_ids.product_id",
                 "move_ids.product_uom", "move_ids.product_uom.factor", "move_ids.product_uom.rounding",
                 "move_ids.to_refund", "move_ids.origin_returned_move_id",
                 "move_ids.location_id.usage", "move_ids.location_dest_id.usage")
    def _compute_sab_receipt_overview(self):
        for line in self:
            line.sab_receipt_open_qty = 0.0
            line.sab_receipt_ordered_stock_qty = 0.0
            line.sab_receipt_received_stock_qty = 0.0
            line.sab_receipt_open_stock_qty = 0.0
            line.sab_receipt_quantity_issue = False
            line.sab_receipt_line_status = "na"
            if (not line.order_id.sab_is_suite_order or line.order_id.state != "purchase"
                    or line.display_type or line.product_id.type != "consu"):
                continue
            try:
                uom, ordered, received, remainder, state = _receipt_overview_values(line)
                purchase_remainder = uom._compute_quantity(remainder, line.product_uom_id, round=False)
            except ValidationError as error:
                line.sab_receipt_line_status = "issue"
                line.sab_receipt_quantity_issue = str(error)
                continue
            line.sab_receipt_ordered_stock_qty = ordered
            line.sab_receipt_received_stock_qty = received
            line.sab_receipt_open_stock_qty = remainder
            line.sab_receipt_open_qty = float(purchase_remainder)
            line.sab_receipt_line_status = state

    def _sab_check_receipt_overview_action(self):
        self.ensure_one()
        self.check_access("read")
        order = self.order_id
        order.check_access("read")
        order._sab_check_purchase_action_user()
        if (not order.sab_is_suite_order or order.state != "purchase"
                or order.company_id != self.env.company or self.display_type
                or self.product_id.type != "consu" or not self.product_uom_id):
            raise ValidationError("Nur offene Materialpositionen bestätigter SAB-P-Bestellungen der aktiven Firma sind zulässig.")
        _uom, _ordered, _received, _remaining, state = _receipt_overview_values(self)
        if state not in ("open", "partial"):
            raise ValidationError("Nur offene Materialpositionen bestätigter SAB-P-Bestellungen der aktiven Firma sind zulässig.")
        return order

    def _sab_receipt_overview_picking_action(self, pickings):
        if not pickings:
            raise ValidationError("Kein offener Lieferanteneingang für diese Position. Bitte Bestellung und Lagerwege prüfen; falls kein Eingang mehr offen ist, Restwareneingang wiederherstellen.")
        pickings.check_access("read")
        pickings.check_access("write")
        action = {
            "type": "ir.actions.act_window",
            "name": "Wareneingang buchen",
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "views": [(self.env.ref("sab_project.view_sab_standard_receipt_list").id, "list"), (False, "form")],
            "domain": [("id", "in", pickings.ids)],
            "context": {"create": False, "delete": False, "edit": True},
            "target": "current",
        }
        if len(pickings) == 1:
            action.update(view_mode="form", views=[(False, "form")], res_id=pickings.id)
        return action

    def action_sab_open_receipt_from_overview(self):
        order = self._sab_check_receipt_overview_action()
        moves = self.move_ids.filtered(
            lambda move: move.state not in ("done", "cancel")
            and move.purchase_line_id == self and move.product_id == self.product_id
            and move.company_id == order.company_id and not move.origin_returned_move_id
            and move.picking_id and move.picking_id.company_id == order.company_id
            and move.picking_id.state not in ("done", "cancel")
            and move.picking_id.picking_type_id.code == "incoming"
            and move.picking_id.sab_is_suite_receipt and not move.picking_id.return_id
            and move.location_id.usage == "supplier"
        )
        return self._sab_receipt_overview_picking_action(moves.picking_id)

    def action_sab_recover_receipt_from_overview(self):
        order = self._sab_check_receipt_overview_action()
        # Reuse the existing locked, explicit recovery; never book here.
        with self.env.cr.savepoint():
            action = order.action_sab_recover_receipt()
            return self._sab_receipt_overview_picking_action(
                self.env["stock.picking"].browse(action["res_id"])
            )
