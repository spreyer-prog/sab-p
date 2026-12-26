"""Optional pre-picking. A missing reservation is held until an explicit recount."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_control import _purchaser
from .sab_minimum_stock_transaction_gate import acquire_company_product_gates
from .sab_stock_ledger_gate import acquire_stock_ledger_gates


_STATES = [("none", "Nicht angefordert"), ("open", "Im Lager"), ("review", "Bestand klären"),
           ("done", "Abgeschlossen")]
_ACTIVE = ("open", "review")
_ROW = {"sab_prepick_line_state", "sab_prepick_target", "sab_prepick_qty",
        "sab_prepick_hold_id", "sab_prepick_user_id", "sab_prepick_at"}


def _warehouse(env):
    if not (env.is_superuser() or env.user.has_group("base.group_system")
            or env.user.has_group("sab_project.group_sab_warehouse")):
        raise AccessError(env._("Die Rückmeldung der Vorkommissionierung ist dem Lager vorbehalten."))


class PrepickPackage(models.Model):
    _inherit = "sab.project.bom"

    sab_prepick_state = fields.Selection(_STATES, string="Vorkommissionierung", default="none",
                                         copy=False, readonly=True, index=True)

    def _sab_released_bom_allowed_fields(self):
        return super()._sab_released_bom_allowed_fields() | {"sab_prepick_state"}

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**v, "sab_prepick_state": "none"} for v in vals_list])

    def write(self, vals):
        if "sab_prepick_state" in vals:
            raise AccessError(_("Status der Vorkommissionierung nur über die Lageraufgabe ändern."))
        return super().write(vals)

    def _sab_prepick_set(self, state):
        return super().write({"sab_prepick_state": state})

    def _sab_require_prepick_closed(self):
        self.invalidate_recordset(["sab_prepick_state"])
        if any(b.sab_prepick_state in _ACTIVE for b in self):
            raise ValidationError(_("Bitte zuerst die Vorkommissionierung und offene Bestandsprüfungen abschließen."))

    def _sab_commission_requirements(self, selected=None):
        self._sab_lock_commissioning_packages()
        self._sab_require_prepick_closed()
        return super()._sab_commission_requirements(selected)

    def action_sab_start_prepick(self):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access("write")
        with self.env.cr.savepoint():
            requirements = self.purchase_requirement_ids
            requirements._sab_lock_material_ordering()
            self.invalidate_recordset()
            if (self.bom_scope != "procurement" or self.state != "released"
                    or self.purchase_release_state != "released" or self.sab_prepick_state in (*_ACTIVE, "done")
                    or self.order_id.sudo().company_id != self.env.company
                    or not requirements or requirements != self.purchase_requirement_ids):
                raise ValidationError(_("Bitte ein aktuell freigegebenes, noch nicht vorkommissioniertes Paket wählen."))
            rows = requirements.filtered(lambda r: not r.optional and r.state != "cancel"
                                         and not r.bom_line_id.sab_material_removed)
            if any(r.state != "open" or r.odoo_purchase_line_id or r.purchase_order_line_id for r in rows):
                raise ValidationError(_("Vorkommissionierung ist nur vor der ersten Bestellung möglich."))
            rows._sab_prepick_lock_stock()
            rows._reserve_available_stock()
            ready = rows.filtered(lambda r: r.sab_commission_ready_qty > 1e-9)
            if not ready:
                raise ValidationError(_("Kein reservierbarer Bestand. Die direkte Bestellung bleibt möglich."))
            for line in ready:
                line._sab_prepick_update({"sab_prepick_line_state": "open",
                                          "sab_prepick_target": line.sab_commission_ready_qty,
                                          "sab_prepick_qty": line.sab_commission_ready_qty})
            self._sab_prepick_set("open")
            self.message_post(body=_("Vorkommissionierung im Lager angefordert. Bestellung bis zur Rückmeldung gesperrt."))
        return {"type": "ir.actions.client", "tag": "reload"}


class PrepickRequirement(models.Model):
    _inherit = "sab.purchase.requirement"

    sab_prepick_line_state = fields.Selection(_STATES, string="Lageraufgabe", default="none",
                                              copy=False, readonly=True, index=True)
    sab_prepick_target = fields.Float(string="Zur Entnahme reserviert", digits=(16, 3), readonly=True, copy=False)
    sab_prepick_qty = fields.Float(string="Tatsächlich entnommen", digits=(16, 3), copy=False)
    sab_prepick_hold_id = fields.Many2one("sab.stock.movement", readonly=True, copy=False, ondelete="restrict")
    sab_prepick_missing = fields.Float(related="sab_prepick_hold_id.quantity", string="Bestand ungeklärt")
    sab_prepick_user_id = fields.Many2one("res.users", string="Gezählt von", readonly=True, copy=False)
    sab_prepick_at = fields.Datetime(string="Gezählt am", readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        clean = dict.fromkeys(_ROW, False)
        clean["sab_prepick_line_state"] = "none"
        return super().create([{**vals, **clean} for vals in vals_list])

    def write(self, vals):
        if _ROW.intersection(vals):
            if set(vals) != {"sab_prepick_qty"}:
                raise AccessError(_("Die Vorkommissionierung wird über die Lageraufgabe geführt."))
            _warehouse(self.env)
            self.ensure_one()
            self._sab_prepick_lock("open")
            self._sab_prepick_validate_qty(vals["sab_prepick_qty"])
        if {"quantity", "bom_id", "bom_line_id", "unit", "odoo_product_id", "product_id",
                "state", "optional", "odoo_purchase_line_id", "purchase_order_line_id"}.intersection(vals):
            self.bom_id._sab_require_prepick_closed()
        return super().write(vals)

    def unlink(self):
        self.bom_id._sab_require_prepick_closed()
        return super().unlink()

    def _sab_prepick_update(self, values):
        if not set(values) <= _ROW:
            raise AccessError(_("Ungültige Lagerdaten."))
        return super().write(values)

    def _sab_lock_material_ordering(self):
        result = super()._sab_lock_material_ordering()
        # Shared boundary for all review selections, stale reviews and direct RFQ creation.
        self.bom_id._sab_require_prepick_closed()
        return result

    def _sab_prepick_lock_stock(self):
        products = self.odoo_product_id.ids
        if products:
            acquire_company_product_gates(self.env.cr, [(self.env.company.id, pid) for pid in products])
            acquire_stock_ledger_gates(self.env.cr, [("native", pid) for pid in products])
        self.invalidate_recordset()

    def _sab_prepick_lock(self, expected):
        self.ensure_one()
        _warehouse(self.env)
        self.check_access("write")
        package = self.bom_id
        package._sab_lock_commissioning_packages()
        self.env.cr.execute("SELECT id FROM sab_purchase_requirement WHERE id = %s FOR UPDATE", [self.id])
        self._sab_prepick_lock_stock()
        self._sab_check_bom_source()
        if (self.bom_id != package or package.sab_prepick_state not in _ACTIVE
                or self.sab_prepick_line_state != expected or self.state != "open" or self.optional
                or self.bom_line_id.sab_material_removed or self.odoo_purchase_line_id or self.purchase_order_line_id):
            raise ValidationError(_("Lageraufgabe nicht mehr aktuell. Bitte neu laden."))
        return package

    def _sab_prepick_validate_qty(self, qty):
        unit = self._sab_check_stock_uoms(self.odoo_product_id.uom_id)
        if (type(qty) not in (int, float) or not isfinite(qty) or qty < 0
                or qty > self.sab_prepick_target + 1e-9 or abs(unit.round(qty) - qty) > 1e-9
                or (self.unit == "pcs" and qty != int(qty))):
            raise ValidationError(_("Bitte die gefundene Menge zwischen null und der reservierten Menge eintragen."))

    def _sab_prepick_move(self, kind, amount, linked, note):
        if kind == "release" and not linked:
            if abs(self._sab_prepick_hold_qty() - amount) > 1e-9:
                raise ValidationError(_("Die gesperrte Menge muss vollständig geklärt sein."))
            # Only the locked reconciliation may clear this hold. The caller's
            # savepoint restores it if either inventory posting fails.
            self._sab_prepick_update({"sab_prepick_hold_id": False})
        vals = dict(self._movement_product_values(), quantity=amount, movement_type=kind, unit=self.unit,
                    project_id=self.project_id.id if kind != "issue" else False,
                    source_cabinet_bom_id=self.source_cabinet_bom_id.id if kind != "issue" else False,
                    purchase_requirement_id=self.id if linked else False,
                    note="%s · %s · #%s" % (self.bom_id.procurement_reference, note, self.id))
        return self.env["sab.stock.movement"].with_context({}).create(vals)

    def _sab_prepick_refresh(self):
        package = self.bom_id
        rows = package.purchase_requirement_ids
        rows.invalidate_recordset()
        states = rows.mapped("sab_prepick_line_state")
        state = "review" if "review" in states else "open" if "open" in states else "done"
        package._sab_prepick_set(state)
        if state == "done":
            rows.filtered(lambda r: r.sab_prepick_line_state == "done")._sab_prepare_order_quantities(force=True)
            package.message_post(body=_("Vorkommissionierung abgeschlossen. Bestellmengen für den Restbedarf aktualisiert."))
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_sab_prepick_report(self):
        with self.env.cr.savepoint():
            package = self._sab_prepick_lock("open")
            self._sab_prepick_validate_qty(self.sab_prepick_qty)
            actual = self.sab_prepick_qty
            if (abs(self.project_reserved_quantity - self.sab_prepick_target) > 1e-9
                    or abs(self.sab_commission_ready_qty - self.sab_prepick_target) > 1e-9):
                raise ValidationError(_("Die Reservierung hat sich geändert. Bitte den Lagerbestand prüfen."))
            gap = self.sab_prepick_target - actual
            hold = False
            if gap > 1e-9:
                # The discrepancy leaves the requirement but never becomes free stock.
                self._sab_prepick_move("release", gap, True, _("Fehlmenge laut Lager"))
                hold = self._sab_prepick_move("reserve", gap, False, _("Bestand gesperrt bis Nachzählung"))
            if actual:
                if not package.picking_user_id:
                    package.write({"picking_user_id": self.env.uid})
                before = self.commissioned_quantity
                self.invalidate_recordset()
                if abs(self.sab_commission_ready_qty - actual) > 1e-9:
                    raise ValidationError(_("Reservierung und Rückmeldung weichen voneinander ab."))
                active = package.purchase_requirement_ids.filtered(
                    lambda r: r.state != "cancel" and not r.optional and not r.bom_line_id.sab_material_removed)
                package._sab_post_reserved_lines(active, self)
                self.invalidate_recordset()
                if abs(self.commissioned_quantity - before - actual) > 1e-9:
                    raise ValidationError(_("Die bestätigte Entnahme wurde nicht vollständig gebucht."))
            self._sab_prepick_update({"sab_prepick_line_state": "review" if hold else "done",
                                      "sab_prepick_hold_id": hold.id if hold else False,
                                      "sab_prepick_user_id": self.env.uid, "sab_prepick_at": fields.Datetime.now()})
            return self._sab_prepick_refresh()

    def action_sab_prepick_reconcile(self):
        """Reflect an independently counted Odoo inventory loss. Never book a fictitious UV issue."""
        with self.env.cr.savepoint():
            self._sab_prepick_lock("review")
            if not (self.env.is_superuser() or self.env.user.has_group("base.group_system")
                    or self.env.user.has_group("stock.group_stock_manager")):
                raise AccessError(_("Bitte die Bestandsdifferenz durch die Lagerleitung bestätigen lassen."))
            self._sab_prepick_resolve(False)
            return self._sab_prepick_refresh()

    def action_sab_prepick_found(self):
        with self.env.cr.savepoint():
            self._sab_prepick_lock("review")
            self._sab_prepick_resolve(True)
            return self._sab_prepick_refresh()

    def action_sab_prepick_count(self):
        self._sab_prepick_lock("review")
        self._sab_prepick_hold_qty()
        template = self.odoo_product_id.product_tmpl_id
        return template.with_context(
            {}, allowed_company_ids=[self.env.company.id], default_sab_prepick_requirement_id=self.id,
        ).action_sab_warehouse_count()

    def _sab_prepick_hold_qty(self):
        hold = self.sab_prepick_hold_id
        if (not hold or hold.quantity <= 0 or self.project_reserved_quantity > 1e-9
                or hold.odoo_product_id != self.odoo_product_id or hold.unit != self.unit
                or abs(hold.quantity - (self.sab_prepick_target - self.sab_prepick_qty)) > 1e-9):
            raise ValidationError(_("Die gesperrte Menge ist nicht mehr eindeutig zugeordnet."))
        return hold.quantity

    def _sab_prepick_resolve(self, found):
        qty = self._sab_prepick_hold_qty()
        product = self.odoo_product_id
        unit = self._sab_check_stock_uoms(product.uom_id)
        # The SAB-P ledger is global. Never infer a loss from another company's bin.
        owned = self.env["stock.quant"].sudo().with_context(active_test=False).search([
            ("product_id", "=", product.id), ("owner_id", "=", False),
            ("location_id.usage", "=", "internal"), ("quantity", "!=", 0),
        ])
        if (any(q.company_id != self.env.company or q.quantity < 0 for q in owned)
                or any(row.unit != self.unit for row in product.product_tmpl_id.sab_stock_movement_ids)):
            raise ValidationError(_("Lagerbestände und Einheiten müssen eindeutig zugeordnet sein."))
        native = sum(owned.mapped("quantity"))
        physical = product.uom_id._compute_quantity(native, unit, round=False)
        journal = self._product_stock_totals()[0]
        if not isfinite(physical) or not isfinite(journal):
            raise ValidationError(_("Bestand ist nicht eindeutig bewertbar."))
        if found:
            if physical + 1e-9 < journal:
                raise ValidationError(_("Odoo weist noch eine Differenz aus. Bitte die Inventur prüfen."))
        elif abs(journal - physical - qty) > 1e-9:
            raise ValidationError(_("Die Fehlmenge ist noch nicht durch den Odoo-Bestand belegt. Zuerst Inventur prüfen."))
        self._sab_prepick_move("release", qty, False, _("Nachzählung abgeschlossen"))
        if found:
            self._sab_prepick_move("reserve", qty, True, _("Wiedergefunden, erneut entnehmen"))
            self._sab_prepick_update({"sab_prepick_line_state": "open", "sab_prepick_hold_id": False,
                                      "sab_prepick_target": qty, "sab_prepick_qty": qty})
        else:
            self._sab_prepick_move("issue", qty, False, _("Inventurdifferenz ohne Projektverbrauch"))
            self._sab_prepick_update({"sab_prepick_line_state": "done", "sab_prepick_hold_id": False})


class PrepickStockMovement(models.Model):
    _inherit = "sab.stock.movement"

    def _sab_prepare_stock_movement_values(self, incoming, identity=None):
        vals = super()._sab_prepare_stock_movement_values(incoming, identity)
        if (vals.get("movement_type") != "release" or vals.get("purchase_requirement_id")
                or not vals.get("odoo_product_id") or not vals.get("project_id")):
            return vals
        # Existing validation limits an unbound release to its project/UV.
        # Keep the portion awaiting a recount inaccessible even for manual journal entries.
        scope = [(key, "=", vals.get(key) or False) for key in
                 ("odoo_product_id", "project_id", "source_cabinet_bom_id", "unit")]
        holds = self.env["sab.purchase.requirement"].sudo().search(
            [("sab_prepick_hold_id." + key, op, value) for key, op, value in scope]
        ).sab_prepick_hold_id
        if holds:
            rows = self.search(scope + [("purchase_requirement_id", "=", False),
                                        ("movement_type", "in", ["reserve", "release"])])
            balance = sum(r.quantity if r.movement_type == "reserve" else -r.quantity for r in rows)
            if balance - vals["quantity"] + 1e-9 < sum(holds.mapped("quantity")):
                raise ValidationError(_("Reservierte Fehlmenge zuerst über die Vorkommissionierung nachzählen."))
        return vals


class PrepickCount(models.TransientModel):
    _inherit = "sab.warehouse.count"

    sab_prepick_requirement_id = fields.Many2one("sab.purchase.requirement", readonly=True,
                                                 string="Vorkommissionierung", ondelete="cascade")

    def _apply_count(self):
        line = self.sab_prepick_requirement_id
        if not line:
            return super()._apply_count()
        # action_apply wraps the journal release, both inventory bookings and status
        # in one savepoint. Never release a reservation for an unrelated count.
        line._sab_prepick_lock("review")
        qty = line._sab_prepick_hold_qty()
        if (self.product_id != line.odoo_product_id
                or line._sab_check_stock_uoms(self.product_id.uom_id) != self.product_id.uom_id
                or abs(self.expected - self.counted - qty) > 1e-9):
            raise ValidationError(_("Die Zähldifferenz muss genau der gesperrten Fehlmenge entsprechen. "
                                    "Bei vollständigem Bestand bitte „Wiedergefunden“ wählen."))
        line._sab_prepick_move("release", qty, False, _("Nachzählung im Lager"))
        result = super()._apply_count()
        line._sab_prepick_update({"sab_prepick_line_state": "done", "sab_prepick_hold_id": False})
        line._sab_prepick_refresh()
        return result
