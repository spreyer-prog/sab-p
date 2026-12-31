from collections import defaultdict
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from .sab_direct_receipt_assignment import check_direct_receipt_assignment, grouped_receipt_gaps
from .sab_stock_booking_boundary import completed_move_ids, newly_completed_moves
from .sab_receipt_cost import project_receipt_net_cost


class SabStockMovementOdooBridge(models.Model):
    _inherit = "sab.stock.movement"

    odoo_stock_move_id = fields.Many2one(
        "stock.move",
        string="Odoo-Lagerbewegung",
        readonly=True,
        copy=False,
        ondelete="restrict",
        index=True,
    )
    odoo_bridge_event = fields.Selection(
        [
            ("receipt", "Odoo-Wareneingang gespiegelt"),
            ("return_release", "Reservierung für Rücksendung freigegeben"),
            ("return_issue", "Lieferantenrücksendung gespiegelt"),
            ("commission_release", "Reservierung zur Kommissionierung freigegeben"),
            ("commission_issue", "Kommissionierung gespiegelt"),
        ],
        string="Odoo-Brückenereignis",
        readonly=True,
        copy=False,
        index=True,
    )

    _odoo_bridge_event_unique = models.Constraint(
        "UNIQUE(odoo_stock_move_id, odoo_bridge_event, purchase_requirement_id)",
        "Diese Odoo-Lagerbewegung wurde für den Einkaufsbedarf bereits übernommen.",
    )

    sab_receipt_allocation_known = fields.Boolean(
        string="Wareneingangszuordnung nachgewiesen", readonly=True, copy=False,
    )
    sab_receipt_project_quantity = fields.Float(
        string="Projektmenge aus diesem Wareneingang", digits=(16, 3),
        readonly=True, copy=False,
    )

    sab_receipt_currency_id = fields.Many2one(
        'res.currency', string='Buchungswährung Wareneingang', readonly=True,
        copy=False, ondelete='restrict',
    )

    @api.model_create_multi
    def create(self, vals_list):
        protected = {"sab_receipt_allocation_known", "sab_receipt_project_quantity", "sab_receipt_currency_id"}
        if (any(protected.intersection(vals) for vals in vals_list)
                or any("default_" + name in self.env.context for name in protected)):
            raise ValidationError(_("Die Wareneingangszuordnung wird ausschließlich bei der Buchung ermittelt."))
        return super().create(vals_list)

    def _sab_set_receipt_allocation(self, quantity):
        """Record the project share once on the newly posted receipt event."""
        self.ensure_one()
        if (self.odoo_bridge_event != "receipt" or self.movement_type != "receipt"
                or not self.odoo_stock_move_id or self.odoo_stock_move_id.state != "done"
                or self.sab_receipt_allocation_known):
            raise ValidationError(_("Die Zuordnung darf nur beim neuen Wareneingang festgeschrieben werden."))
        if not math.isfinite(quantity) or quantity < 0 or quantity > self.quantity + 1e-9:
            raise ValidationError(_("Ungültige Projektmenge des Wareneingangs."))
        currency = self.odoo_stock_move_id.company_id.currency_id
        if not currency:
            raise ValidationError(_("Buchungswährung des Wareneingangs fehlt."))
        return super().write({
            "sab_receipt_allocation_known": True,
            "sab_receipt_project_quantity": min(quantity, self.quantity),
            "sab_receipt_currency_id": currency.id,
        })

    def write(self, vals):
        if {"odoo_stock_move_id", "odoo_bridge_event", "sab_receipt_allocation_known",
                "sab_receipt_project_quantity", "sab_receipt_currency_id"}.intersection(vals):
            raise ValidationError(
                "Die technische Verbindung zu einer Odoo-Lagerbewegung darf "
                "nach der Buchung nicht verändert werden."
            )
        return super().write(vals)


class StockMoveSabAssignmentBridge(models.Model):
    _inherit = "stock.move"

    # Diese Felder waren im ersten Brückenschritt reine Related-Felder. Als
    # normale, gespeicherte Felder können sie auch auf internen
    # Kommissionierbewegungen ohne purchase_line_id geführt werden.
    sab_purchase_requirement_id = fields.Many2one(
        "sab.purchase.requirement",
        string="SAB-P Materialposition",
        readonly=True,
        copy=False,
        ondelete="set null",
        index=True,
    )
    sab_project_id = fields.Many2one(
        "project.project",
        string="SAB-P Projekt",
        readonly=True,
        copy=False,
        ondelete="set null",
        index=True,
    )
    sab_procurement_bom_id = fields.Many2one(
        "sab.project.bom",
        string="Materialanforderung",
        readonly=True,
        copy=False,
        ondelete="set null",
        index=True,
    )
    sab_source_cabinet_bom_id = fields.Many2one(
        "sab.project.bom",
        string="Verteiler / Schaltschrank",
        readonly=True,
        copy=False,
        ondelete="set null",
        index=True,
    )

    def _sab_check_direct_purchase_assignment(self):
        from .sab_native_purchase_material_validation import _check_current_purchase_links
        _check_current_purchase_links(self.mapped('purchase_line_id'))
        for move in self:
            try:
                check_direct_receipt_assignment(move)
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            if move.sab_purchase_requirement_id:
                move.sab_purchase_requirement_id._sab_check_bom_source()

    def write(self, vals):
        # Two equal-sized allocations could otherwise trade places without
        # affecting either their totals or the membership check at booking.
        # Backorders are created with their source. Returns are assigned by
        # the return wizard and checked separately against the booked origin.
        keys = vals.keys() & {
            'purchase_line_id', 'origin_returned_move_id', 'sab_purchase_requirement_id',
            'sab_project_id', 'sab_procurement_bom_id', 'sab_source_cabinet_bom_id',
        }
        if keys:
            for move in self:
                if (not move.origin_returned_move_id and move.purchase_line_id.sab_material_allocation_grouped
                        and any(move[key].id != (vals[key] or False) for key in keys)):
                    raise ValidationError("Die Herkunft einer gebündelten Wareneingangsbewegung darf nicht geändert werden.")
        return super().write(vals)

    @api.model
    def _prepare_merge_moves_distinct_fields(self):
        """Native move merging must never discard a SAB-P material allocation."""
        distinct = list(super()._prepare_merge_moves_distinct_fields())
        for name in ("sab_purchase_requirement_id", "sab_project_id",
                     "sab_procurement_bom_id", "sab_source_cabinet_bom_id"):
            if name not in distinct:
                distinct.append(name)
        return distinct

    def _prepare_move_split_vals(self, qty):
        """Preserve the exact allocation on native backorders and splits."""
        values = super()._prepare_move_split_vals(qty)
        for name in ("sab_purchase_requirement_id", "sab_project_id",
                     "sab_procurement_bom_id", "sab_source_cabinet_bom_id"):
            if self[name]:
                values[name] = self[name].id
        return values

    def init(self):
        """Never infer or rewrite existing move allocations during registry load."""
        # New moves get their allocation from the preparation/split hooks.
        # Legacy gaps must be diagnosed and resolved explicitly, not backfilled
        # from a purchase line that may no longer represent the original move.
        return None



class PurchaseOrderLineSabStockAssignment(models.Model):
    _inherit = "purchase.order.line"

    def _sab_grouped_receipt_gaps(self):
        self.ensure_one()
        self._sab_check_current_material_identity()
        moves = self.move_ids
        moves.check_access('read')
        # Hidden moves must never turn into newly requested stock. Only the
        # identity comparison is elevated, never the material or warehouse data.
        complete_count = self.env['stock.move'].with_context(active_test=False).sudo().search_count([
            ('purchase_line_id', '=', self.id),
        ])
        if len(moves) != complete_count:
            raise ValidationError("Lagerhistorie der Sammelposition ist nicht vollständig sichtbar.")
        try:
            return grouped_receipt_gaps(self)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def _sab_split_grouped_receipt_values(self, values):
        """One native movement per open source, keeping purchase_stock's route and price."""
        self.ensure_one()
        if not self.sab_material_allocation_grouped:
            return values
        gaps = self._sab_grouped_receipt_gaps()
        if not values and not gaps:
            return []
        order = self.order_id
        unit = self.product_id.uom_id
        if (len(values) != 1 or not gaps or values[0].get('move_dest_ids')
                or values[0]['product_uom'] != unit.id
                or values[0]['purchase_line_id'] != self.id
                or values[0]['product_id'] != self.product_id.id
                or values[0]['company_id'] != order.company_id.id
                or values[0]['location_id'] != order.partner_id.property_stock_supplier.id
                or values[0]['location_dest_id'] != order.picking_type_id.warehouse_id.lot_stock_id.id
                or not math.isfinite(values[0]['product_uom_qty'])
                or unit.compare(math.fsum(qty for _req, qty in gaps), values[0]['product_uom_qty'])):
            raise ValidationError("Restmenge oder Lagerweg der Sammelposition ist nicht eindeutig.")
        return [dict(values[0], product_uom_qty=quantity,
                     sab_purchase_requirement_id=requirement.id or False,
                     sab_project_id=requirement.project_id.id or False,
                     sab_procurement_bom_id=requirement.bom_id.id or False,
                     sab_source_cabinet_bom_id=requirement.source_cabinet_bom_id.id or False)
                for requirement, quantity in gaps]

    def _prepare_stock_moves(self, picking):
        values = super()._prepare_stock_moves(picking)
        return self._sab_split_grouped_receipt_values(values)

    def _prepare_stock_move_vals(
        self,
        picking,
        price_unit,
        product_uom_qty,
        product_uom,
    ):
        requirement = self._sab_requirement_for_new_stock_move()
        values = super()._prepare_stock_move_vals(
            picking,
            price_unit,
            product_uom_qty,
            product_uom,
        )
        if requirement:
            values.update(
                {
                    "sab_purchase_requirement_id": requirement.id,
                    "sab_project_id": requirement.project_id.id or False,
                    "sab_procurement_bom_id": requirement.bom_id.id or False,
                    "sab_source_cabinet_bom_id": (
                        requirement.source_cabinet_bom_id.id or False
                    ),
                }
            )
        return values


class StockPickingSabCommissioningBridge(models.Model):
    _inherit = "stock.picking"

    sab_is_suite_commissioning = fields.Boolean(
        string="SAB-P Kommissionierung",
        default=False,
        copy=False,
        index=True,
    )
    sab_procurement_bom_id = fields.Many2one(
        "sab.project.bom",
        string="SAB-P Materialanforderung",
        copy=False,
        ondelete="set null",
        index=True,
    )
    sab_picking_user_id = fields.Many2one(
        "res.users",
        string="Kommissioniert durch",
        copy=False,
        ondelete="set null",
        index=True,
    )

    def _sab_move_quantity_in_requirement_uom(self, move, requirement):
        if move.product_id != requirement.odoo_product_id:
            raise ValidationError(
                "Das Produkt der Lagerbewegung stimmt nicht mit der "
                "SAB-P-Materialposition %s überein." % requirement.name
            )
        target_uom = requirement._sab_check_stock_uoms(
            move.product_uom, move.product_id.uom_id,
        )
        return move.product_uom._compute_quantity(
            move.quantity,
            target_uom,
            rounding_method="HALF-UP",
        )

    def _sab_create_bridge_movement(
        self,
        *,
        move,
        requirement=False,
        event,
        movement_type,
        quantity,
        unit_cost=None,
        note,
    ):
        Movement = self.env["sab.stock.movement"].sudo()
        domain = [
            ("odoo_stock_move_id", "=", move.id),
            ("odoo_bridge_event", "=", event),
        ]
        if requirement:
            domain.append(("purchase_requirement_id", "=", requirement.id))
        if Movement.search_count(domain):
            return Movement.search(domain, limit=1)

        values = {
            "product_id": (
                requirement.product_id.id
                if requirement and requirement.product_id
                else False
            ),
            "odoo_product_id": move.product_id.id,
            "movement_type": movement_type,
            "quantity": quantity,
            "unit": requirement.unit if requirement else "pcs",
            "project_id": (
                requirement.project_id.id
                if requirement and requirement.project_id
                else move.sab_project_id.id or False
            ),
            "purchase_requirement_id": requirement.id if requirement else False,
            "odoo_stock_move_id": move.id,
            "odoo_bridge_event": event,
            "note": note,
        }
        if unit_cost is not None:
            values["unit_cost"] = unit_cost
        return Movement.create(values)

    def _sab_bridge_done_purchase_move(self, move):
        requirement = move.sab_purchase_requirement_id
        if not requirement or move.quantity <= 0:
            return
        quantity = self._sab_move_quantity_in_requirement_uom(
            move,
            requirement,
        )
        if quantity <= 0:
            return

        is_supplier_return = (
            move.location_dest_id.usage == "supplier"
            or move._is_purchase_return()
        )
        if is_supplier_return:
            requirement.invalidate_recordset(
                ["project_reserved_quantity", "commissioned_quantity"]
            )
            release_quantity = min(
                quantity,
                max(requirement.project_reserved_quantity or 0.0, 0.0),
            )
            if release_quantity > 0:
                self._sab_create_bridge_movement(
                    move=move,
                    requirement=requirement,
                    event="return_release",
                    movement_type="release",
                    quantity=release_quantity,
                    note=(
                        "Projektreservierung wegen Lieferantenrücksendung "
                        f"freigegeben: {move.reference or move.picking_id.name}"
                    ),
                )
            # Die Rücksendung reduziert den Gesamtbestand, darf aber nicht als
            # Fertigungs-Kommissionierung dieser Materialposition zählen.
            self._sab_create_bridge_movement(
                move=move,
                requirement=False,
                event="return_issue",
                movement_type="issue",
                quantity=quantity,
                note=(
                    "Lieferantenrücksendung aus Odoo: "
                    f"{move.reference or move.picking_id.name}"
                ),
            )
            requirement.invalidate_recordset()
            return

        if move.location_dest_id.usage in ("internal", "transit"):
            # Only a genuinely new receipt may establish allocation evidence.
            # Re-entering a historical bridge event must not reserve again.
            existing = self.env["sab.stock.movement"].sudo().search_count([
                ("odoo_stock_move_id", "=", move.id),
                ("odoo_bridge_event", "=", "receipt"),
                ("purchase_requirement_id", "=", requirement.id),
            ])
            if existing:
                return
            net_unit_cost = project_receipt_net_cost(move, requirement)
            receipt = self._sab_create_bridge_movement(
                move=move,
                requirement=requirement,
                event="receipt",
                movement_type="receipt",
                quantity=quantity,
                unit_cost=net_unit_cost,
                note=(
                    "Odoo-Wareneingang: "
                    f"{move.reference or move.picking_id.name}"
                ),
            )
            requirement.invalidate_recordset()
            reserved_before = requirement.project_reserved_quantity or 0.0
            requirement._reserve_available_stock()
            requirement.invalidate_recordset()
            # Reservation may also consume older free stock. At most the
            # quantity of this receipt belongs on this receipt's assignment.
            project_quantity = min(
                quantity,
                max((requirement.project_reserved_quantity or 0.0) - reserved_before, 0.0),
            )
            receipt._sab_set_receipt_allocation(project_quantity)

    def _sab_bridge_done_commission_move(self, move):
        requirement = move.sab_purchase_requirement_id
        if not requirement or move.quantity <= 0:
            return
        quantity = self._sab_move_quantity_in_requirement_uom(
            move,
            requirement,
        )
        if quantity <= 0:
            return

        # A completed commission is represented by exactly one release/issue
        # pair. Re-entering the bridge must not require the reservation that
        # the completed release already consumed. Never repair half a pair.
        events = self.env["sab.stock.movement"].sudo().search([
            ("odoo_stock_move_id", "=", move.id),
            ("odoo_bridge_event", "in", ["commission_release", "commission_issue"]),
        ])
        if events:
            releases = events.filtered(lambda row: row.odoo_bridge_event == "commission_release")
            issues = events.filtered(lambda row: row.odoo_bridge_event == "commission_issue")
            tolerance = 0.000500001  # ledger quantity precision: three decimals
            if (len(releases) != 1 or len(issues) != 1
                    or releases.movement_type != "release" or issues.movement_type != "issue"
                    or any(row.purchase_requirement_id != requirement
                           or row.odoo_product_id != move.product_id
                           or row.project_id != requirement.project_id
                           or row.unit != requirement.unit
                           or not math.isfinite(row.quantity)
                           or abs(row.quantity - quantity) > tolerance for row in events)):
                raise ValidationError(_("Die bisherige Kommissionierungszuordnung ist nicht eindeutig. Bitte die Lagerhistorie prüfen."))
            return

        requirement.invalidate_recordset(
            ["project_reserved_quantity", "commissioned_quantity"]
        )
        release_quantity = min(
            quantity,
            max(requirement.project_reserved_quantity or 0.0, 0.0),
        )
        if release_quantity + 1e-9 < quantity:
            raise ValidationError(
                "Die Odoo-Kommissionierung überschreitet die für das Projekt "
                "reservierte Materialmenge."
            )

        self._sab_create_bridge_movement(
            move=move,
            requirement=requirement,
            event="commission_release",
            movement_type="release",
            quantity=quantity,
            note=(
                "Reservierung zur Odoo-Kommissionierung freigegeben: "
                f"{move.reference or move.picking_id.name}"
            ),
        )
        self._sab_create_bridge_movement(
            move=move,
            requirement=requirement,
            event="commission_issue",
            movement_type="issue",
            quantity=quantity,
            note=(
                "Odoo-Kommissionierung für "
                f"{requirement.source_cabinet_bom_id.name or requirement.project_id.display_name}"
            ),
        )

    def _action_done(self):
        # Cooperate with replenishment and project receipt/return allocation before booking stock.
        # The fence is per company/product, including all warehouses. Acquire
        # all keys together; never commit or swallow serialization failures.
        from .sab_minimum_stock_plan import Scope
        from .sab_minimum_stock_transaction_gate import acquire_transaction_gates

        scopes = []
        previously_done = completed_move_ids(self.move_ids)
        for picking in self:
            warehouse = picking.picking_type_id.warehouse_id
            for move in picking.move_ids.filtered(lambda move: move.state not in ("done", "cancel")):
                product = move.product_id
                if (picking.sab_is_suite_receipt and picking.picking_type_id.code == "incoming"
                        and not picking.return_id and not move.origin_returned_move_id
                        and move.location_id.usage == "supplier"):
                    move._sab_check_direct_purchase_assignment()
                    if (move.sab_purchase_requirement_id and move.quantity > 0
                            and move.location_dest_id.usage in ("internal", "transit")):
                        project_receipt_net_cost(move, move.sab_purchase_requirement_id)
                free_line = picking._sab_free_stock_purchase_line(move)
                if free_line:
                    picking._sab_validate_free_stock_move(move, free_line)
                    stock_warehouse = free_line.order_id.picking_type_id.warehouse_id
                    scopes.append(Scope(move.company_id.id, stock_warehouse.id,
                                        product.id, product.uom_id.id))
                elif warehouse and (move.sab_purchase_requirement_id
                             or product.product_tmpl_id.sab_minimum_stock_quantity > 0):
                    scopes.append(Scope(move.company_id.id, warehouse.id,
                                        product.id, product.uom_id.id))
        if scopes:
            acquire_transaction_gates(self.env.cr, scopes)
        for picking in self:
            if (not picking.sab_is_suite_receipt or picking.picking_type_id.code != 'incoming'
                    or picking.return_id):
                continue
            pending = picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            for line in pending.purchase_line_id.filtered('sab_material_allocation_grouped'):
                if line._sab_grouped_receipt_gaps():
                    raise ValidationError("Offene Teilmengen der Sammelposition fehlen. Bitte Restwareneingang wiederherstellen.")
                active = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
                if len(active) > 1 and any(m.product_uom.compare(m.quantity, m.product_uom_qty) > 0
                                           for m in active):
                    raise ValidationError("Mehrmenge nicht zwischen verschiedenen Materialzuordnungen verschieben.")
        result = super()._action_done()
        for picking in self:
            # Check newly booked direct receipts again before ledger mirroring.
            # Do not validate/rewrite historical moves or apply this single-
            # requirement rule to supplier returns or internal transfers.
            if (picking.sab_is_suite_receipt and picking.picking_type_id.code == "incoming"
                    and not picking.return_id):
                newly_completed_moves(picking.move_ids, previously_done).filtered(
                    lambda move: not move.origin_returned_move_id and move.location_id.usage == "supplier"
                )._sab_check_direct_purchase_assignment()
            done_moves = newly_completed_moves(picking.move_ids, previously_done).filtered(
                lambda move: move.sab_purchase_requirement_id
            )
            if picking.sab_is_suite_commissioning:
                for move in done_moves:
                    picking._sab_bridge_done_commission_move(move)
            elif picking.sab_is_suite_receipt:
                for move in done_moves.sorted("id"):
                    picking._sab_bridge_done_purchase_move(move)

        for picking in self:
            for move in newly_completed_moves(picking.move_ids, previously_done).filtered(
                    lambda row: row.quantity > 0).sorted("id"):
                free_line = picking._sab_free_stock_purchase_line(move)
                if free_line:
                    picking._sab_mirror_free_stock_move(move, free_line)

        requirements = newly_completed_moves(self.move_ids, previously_done).mapped("sab_purchase_requirement_id")
        if requirements:
            requirements.invalidate_recordset()
            from .sab_odoo_purchase_project_status import _native_requirement_receipt_status
            for requirement in requirements:
                purchase_line = requirement.odoo_purchase_line_id
                if (purchase_line and purchase_line.order_id.state != "cancel"
                        and requirement.state != "cancel"):
                    status = _native_requirement_receipt_status(requirement, purchase_line)
                    next_state = "received" if status == "received" else "ordered"
                    if requirement.state != next_state:
                        requirement.state = next_state
        return result


class SabPurchaseRequirementOdooStockFinal(models.Model):
    _inherit = "sab.purchase.requirement"

    @api.depends(
        "quantity",
        "state",
        "stock_movement_ids.movement_type",
        "stock_movement_ids.quantity",
        "purchase_order_line_id.quantity_ordered",
        "purchase_order_line_id.quantity_received",
        "purchase_order_line_id.quantity_remaining",
        "purchase_order_line_id.order_id.state",
        "purchase_order_id.state",
        "odoo_purchase_line_id.order_id.state",
        "odoo_purchase_line_id.order_id.sab_order_dispatch_state",
        "odoo_purchase_line_id.order_id.sab_order_sent_at",
        "odoo_purchase_line_id.product_qty",
        "odoo_purchase_line_id.qty_received",
        "odoo_purchase_line_id.qty_invoiced",
        "unit",
        "odoo_product_id",
        "odoo_purchase_line_id.product_id",
        "odoo_purchase_line_id.sab_purchase_requirement_id",
        "odoo_purchase_line_id.display_type",
        "odoo_purchase_line_id.product_uom_id.factor",
        "odoo_purchase_line_id.qty_received_method",
        "odoo_purchase_line_id.move_ids.state",
        "odoo_purchase_line_id.move_ids.quantity",
        "odoo_purchase_line_id.move_ids.product_uom",
        "odoo_purchase_line_id.move_ids.product_uom.factor",
        "odoo_purchase_line_id.move_ids.to_refund",
        "odoo_purchase_line_id.move_ids.origin_returned_move_id",
        "odoo_purchase_line_id.move_ids.location_id.usage",
        "odoo_purchase_line_id.move_ids.location_dest_id.usage",
    )
    def _compute_procurement_quantities(self):
        # Der endgültige Stand basiert auch im Übergang ausschließlich auf
        # tatsächlich gespiegelten Lagerbuchungen. Ein Wareneingang darf nicht
        # nur rechnerisch als Reservierung erscheinen, weil die anschließende
        # Kommissionierung sonst keine passende Freigabebuchung hätte.
        super()._compute_procurement_quantities()
        for requirement in self:
            on_hand, reserved_total, available = (
                requirement._product_stock_totals()
            )
            movements = requirement.stock_movement_ids
            own_reserved = max(
                sum(
                    movements.filtered(
                        lambda movement: movement.movement_type == "reserve"
                    ).mapped("quantity")
                )
                - sum(
                    movements.filtered(
                        lambda movement: movement.movement_type == "release"
                    ).mapped("quantity")
                ),
                0.0,
            )
            commissioned = max(
                sum(
                    movements.filtered(
                        lambda movement: movement.movement_type == "issue"
                    ).mapped("quantity")
                ),
                0.0,
            )
            required = max(requirement.quantity or 0.0, 0.0)
            shortage = max(required - own_reserved - commissioned, 0.0)

            requirement.warehouse_on_hand = on_hand
            requirement.warehouse_reserved = reserved_total
            requirement.warehouse_available = available
            requirement.project_reserved_quantity = own_reserved
            requirement.commissioned_quantity = commissioned
            requirement.shortage_quantity = shortage
            requirement.suggested_order_quantity = shortage

            standard_line = requirement.odoo_purchase_line_id
            standard_state = (
                standard_line.order_id.state if standard_line else False
            )
            if requirement.state == "cancel" or standard_state == "cancel":
                status = "cancel"
            elif commissioned >= required - 1e-9 and required > 0:
                status = "commissioned"
            elif standard_line and standard_state == "purchase":
                from .sab_odoo_purchase_project_status import _native_requirement_display_receipt_status
                status = _native_requirement_display_receipt_status(requirement, standard_line)
                order = standard_line.order_id
                if status == "ordered" and order.sab_is_suite_order and (
                        order.sab_order_dispatch_state != "sent" or not order.sab_order_sent_at):
                    status = "approved"
            elif standard_line and standard_state in ("draft", "sent"):
                status = "proposal"
            elif standard_line and standard_state == "to approve":
                status = "approval"
            elif shortage <= 1e-9:
                status = "in_stock"
            elif commissioned > 1e-9:
                status = "partial_commissioned"
            elif own_reserved > 1e-9:
                status = "partial"
            else:
                status = "missing"
            requirement.stock_status = status


class SabProjectBomOdooCommissioning(models.Model):
    _inherit = "sab.project.bom"

    odoo_commissioning_picking_ids = fields.One2many(
        "stock.picking",
        "sab_procurement_bom_id",
        string="Odoo-Kommissionierungen",
        readonly=True,
    )
    odoo_commissioning_picking_count = fields.Integer(
        string="Anzahl Odoo-Kommissionierungen",
        compute="_compute_odoo_commissioning_picking_count",
    )

    @api.depends("odoo_commissioning_picking_ids.state")
    def _compute_odoo_commissioning_picking_count(self):
        for package in self:
            package.odoo_commissioning_picking_count = len(
                package.odoo_commissioning_picking_ids.filtered(
                    lambda picking: picking.state != "cancel"
                )
            )

    def _sab_check_standard_commissioning_user(self):
        self.ensure_one()
        allowed = (
            self.env.is_superuser()
            or self.env.user == self.picking_user_id
            or self.env.user.has_group("sab_project.group_sab_warehouse")
            or self.env.user.has_group("sab_project.group_sab_purchasing")
            or self.env.user.has_group("project.group_project_manager")
        )
        if not allowed:
            raise AccessError(
                "Die Kommissionierung darf nur durch den zugewiesenen Mitarbeiter, "
                "Lager, Einkauf oder Projektleitung gebucht werden."
            )
        return True

    def action_complete_picking(self):
        self.ensure_one()
        if self.bom_scope != "procurement":
            return super().action_complete_picking()
        self._sab_check_standard_commissioning_user()
        if not self.picking_user_id:
            raise ValidationError(
                "Die Kommissionierung muss vor der Buchung einem Mitarbeiter "
                "zugewiesen werden."
            )

        requirements = self.purchase_requirement_ids.filtered(
            lambda requirement: requirement.state != "cancel"
            and not requirement.optional
        )
        requirements.invalidate_recordset()
        quantities = {}
        for requirement in requirements:
            open_quantity = max(
                (requirement.quantity or 0.0)
                - (requirement.commissioned_quantity or 0.0),
                0.0,
            )
            quantity = min(
                max(requirement.project_reserved_quantity or 0.0, 0.0),
                open_quantity,
            )
            if quantity > 1e-9:
                if not requirement.odoo_product_id:
                    raise ValidationError(
                        f"Für {requirement.name} fehlt das Odoo-Produkt."
                    )
                quantities[requirement] = quantity

        if not quantities:
            raise ValidationError(
                "Für dieses Beschaffungspaket ist aktuell keine reservierte "
                "Lagerware zu kommissionieren."
            )

        grouped = defaultdict(dict)
        Warehouse = self.env["stock.warehouse"].sudo()
        for requirement, quantity in quantities.items():
            warehouse = requirement.odoo_purchase_order_id.picking_type_id.warehouse_id
            if not warehouse:
                warehouse = Warehouse.search(
                    [("company_id", "=", self.env.company.id)],
                    limit=1,
                )
            if not warehouse:
                raise ValidationError(
                    "Für die Firma ist kein Odoo-Lager eingerichtet."
                )
            grouped[warehouse][requirement] = quantity

        destination = self.env.ref("stock.stock_location_production")
        created_pickings = self.env["stock.picking"]
        for warehouse, warehouse_quantities in grouped.items():
            picking_type = self.env["stock.picking.type"].search(
                [
                    ("code", "=", "internal"),
                    ("warehouse_id", "=", warehouse.id),
                ],
                limit=1,
            )
            if not picking_type:
                raise ValidationError(
                    f"Für das Lager {warehouse.display_name} fehlt eine interne "
                    "Vorgangsart zur Kommissionierung."
                )

            picking = self.env["stock.picking"].create(
                {
                    "picking_type_id": picking_type.id,
                    "location_id": warehouse.lot_stock_id.id,
                    "location_dest_id": destination.id,
                    "origin": self.procurement_reference or self.name,
                    "sab_is_suite_commissioning": True,
                    "sab_procurement_bom_id": self.id,
                    "sab_picking_user_id": self.picking_user_id.id,
                }
            )
            created_pickings |= picking

            moves = self.env["stock.move"]
            for requirement, quantity in warehouse_quantities.items():
                product = requirement.odoo_product_id
                source_uom = requirement._sab_check_stock_uoms(product.uom_id)
                move_quantity = source_uom._compute_quantity(
                    quantity,
                    product.uom_id,
                    rounding_method="HALF-UP",
                )
                move = self.env["stock.move"].create(
                    {
                        "name": (
                            requirement.source_cabinet_bom_id.name
                            or requirement.name
                        ),
                        "product_id": product.id,
                        "product_uom_qty": move_quantity,
                        "product_uom": product.uom_id.id,
                        "location_id": warehouse.lot_stock_id.id,
                        "location_dest_id": destination.id,
                        "picking_id": picking.id,
                        "company_id": self.env.company.id,
                        "sab_purchase_requirement_id": requirement.id,
                        "sab_project_id": requirement.project_id.id or False,
                        "sab_procurement_bom_id": self.id,
                        "sab_source_cabinet_bom_id": (
                            requirement.source_cabinet_bom_id.id or False
                        ),
                    }
                )
                moves |= move

            moves._action_confirm()._action_assign()
            for move in moves:
                if move.product_uom.compare(
                    move.quantity,
                    move.product_uom_qty,
                ) < 0:
                    # Die vorherige SAB-P-Reservierung ist fachlich bereits
                    # erfolgt. Für nicht als storable markierte Altprodukte kann
                    # Odoo keine Quant-Reservierung anzeigen; die bestätigte
                    # Kommissioniermenge wird deshalb explizit gesetzt.
                    move.quantity = move.product_uom_qty
                move.picked = True
            result = picking.with_context(skip_backorder=True).button_validate()
            if result is not True and isinstance(result, dict):
                raise ValidationError(
                    "Die Odoo-Kommissionierung konnte nicht ohne zusätzlichen "
                    "Dialog abgeschlossen werden. Bitte den Vorgang im geöffneten "
                    "Warenausgang prüfen."
                )

        requirements.invalidate_recordset()
        all_done = all(
            (requirement.commissioned_quantity or 0.0)
            >= (requirement.quantity or 0.0) - 1e-9
            for requirement in requirements
        )
        self.write(
            {
                "picking_state": "done" if all_done else "partial",
                "picking_completed_at": fields.Datetime.now(),
                "picking_completed_by_id": self.env.user.id,
            }
        )
        model_id = self.env["ir.model"]._get_id(self._name)
        activities = self.env["mail.activity"].search(
            [
                ("res_model_id", "=", model_id),
                ("res_id", "=", self.id),
                ("summary", "=", "Material kommissionieren"),
            ]
        )
        if activities:
            activities.sudo().unlink()

        return {
            "type": "ir.actions.act_window",
            "name": _("Odoo-Kommissionierungen – %s")
            % (self.procurement_reference or self.name),
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [("id", "in", created_pickings.ids)],
            "context": {"create": False},
            "target": "current",
        }

    def action_view_odoo_commissioning_pickings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Odoo-Kommissionierungen – %s")
            % (self.procurement_reference or self.name),
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [
                ("sab_procurement_bom_id", "=", self.id),
                ("sab_is_suite_commissioning", "=", True),
            ],
            "context": {"create": False},
            "target": "current",
        }
