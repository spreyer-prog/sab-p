"""Saved warehouse pick lists. Printing never moves stock."""
from math import isfinite

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


def _check_warehouse(env):
    if not (env.is_superuser() or env.user.has_group("base.group_system")
            or env.user.has_group("sab_project.group_sab_warehouse")):
        raise AccessError(_("Nur das Lager darf Kommissionierlisten bearbeiten."))


class CommissionRequirement(models.Model):
    _inherit = "sab.purchase.requirement"

    sab_commission_batch_id = fields.Many2one(
        "sab.commission.batch", string="Aktuelle Kommissionierliste", copy=False, index=True,
        readonly=True, ondelete="restrict")
    sab_commission_progress = fields.Selection(
        [("open", "Unbearbeitet"), ("partial", "Teilentnahme"), ("done", "Erledigt")],
        string="Entnahme", compute="_compute_commission_progress", store=True, index=True)

    @api.depends("quantity", "stock_movement_ids.movement_type", "stock_movement_ids.quantity")
    def _compute_commission_progress(self):
        # Same issue ledger as commissioned_quantity. Keep the queue searchable
        # without computing purchase costs or live stock for every project.
        for req in self:
            issued = sum(m.quantity for m in req.stock_movement_ids if m.movement_type == "issue")
            req.sab_commission_progress = (
                "done" if issued >= req.quantity - 1e-9 else "partial" if issued > 0 else "open")

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([{**v, "sab_commission_batch_id": False} for v in vals_list])

    def write(self, vals):
        if {"sab_commission_batch_id", "sab_commission_progress"} & vals.keys():
            raise AccessError(_("Die Auswahl und der Entnahmestatus werden im Lager ermittelt."))
        return super().write(vals)

    def _set_commission_batch(self, batch):
        return super().write({"sab_commission_batch_id": batch.id if batch else False})

    @api.model
    def _sab_open_commission_lines(self):
        _check_warehouse(self.env)
        return self.search([
            ("bom_id.bom_scope", "=", "procurement"), ("bom_id.state", "=", "released"),
            ("bom_id.purchase_release_state", "=", "released"),
            ("bom_id.sab_prepick_state", "not in", ["open", "review"]),
            ("order_id.company_id", "=", self.env.company.id), ("project_id", "!=", False),
            ("state", "!=", "cancel"), ("optional", "=", False),
            ("bom_line_id.sab_material_removed", "=", False),
            ("sab_commission_progress", "!=", "done"), ("sab_commission_batch_id", "=", False),
        ], order="project_id,source_cabinet_bom_id,sequence,id")

    def action_sab_prepare_commission_batch(self):
        _check_warehouse(self.env)
        if not self or self.exists() != self:
            raise ValidationError(_("Bitte aktuelle offene Positionen auswählen."))
        self.check_access("write")
        with self.env.cr.savepoint():
            self.bom_id._sab_locked_commission_lines(self)
            if any(not r.project_id or r.sab_commission_batch_id or r.sab_commission_pending_qty <= 1e-9
                   for r in self):
                raise ValidationError(_("Eine Position ist bereits bearbeitet oder auf einer anderen Liste. "
                                        "Bitte neu laden und die offenen Positionen auswählen."))
            for req in self:
                cabinet = req.source_cabinet_bom_id
                if cabinet and (cabinet.project_id != req.project_id or cabinet.order_id != req.order_id):
                    raise ValidationError(_("Die Verteilerzuordnung von %s passt nicht zum Projekt.") % req.name)
            batch = self.env["sab.commission.batch"].with_context({},
                allowed_company_ids=[self.env.company.id], lang=self.env.lang)._from_requirements(self)
            self._set_commission_batch(batch)
            return {"type": "ir.actions.act_window", "name": _("Kommissionierliste"),
                    "res_model": batch._name, "res_id": batch.id, "view_mode": "form",
                    "views": [(False, "form")], "target": "current",
                    "context": {"create": False, "edit": True}}


class CommissionBatch(models.Model):
    _name = "sab.commission.batch"
    _description = "SAB-P Kommissionierliste"
    _order = "id desc"

    name = fields.Char(string="Liste", required=True, readonly=True, index=True)
    company_id = fields.Many2one("res.company", string="Firma", required=True, readonly=True, index=True)
    state = fields.Selection([("draft", "Vorbereitet"), ("printed", "Druck angefordert"),
                              ("done", "Gebucht"), ("cancel", "Verworfen")],
                             default="draft", required=True, readonly=True, index=True, string="Status")
    line_ids = fields.One2many("sab.commission.batch.line", "batch_id", string="Entnahmen")
    project_ids = fields.Many2many("project.project", compute="_compute_scope", string="Projekte")
    cabinet_count = fields.Integer(compute="_compute_scope", string="Verteiler")
    line_count = fields.Integer(compute="_compute_scope", string="Positionen")
    has_plan = fields.Boolean(compute="_compute_scope")
    booked_by_id = fields.Many2one("res.users", string="Gebucht von", readonly=True)
    booked_at = fields.Datetime(string="Gebucht am", readonly=True)
    picking_ids = fields.Many2many("stock.picking", string="Lagerbelege", readonly=True)

    availability_warning = fields.Text(string="Fehlmengen am Lagerplatz", compute="_compute_availability_warning")
    shortage_requirement_ids = fields.Many2many(
        "sab.purchase.requirement", compute="_compute_availability_warning", string="Positionen mit Fehlbestand")

    @api.depends_context("company", "lang", "uid")
    @api.depends("state", "line_ids.actual_qty", "line_ids.requirement_id")
    def _compute_availability_warning(self):
        for batch in self:
            batch.availability_warning = False
            batch.shortage_requirement_ids = False
            if batch.state in ("draft", "printed") and batch.company_id == self.env.company:
                actual = {line.requirement_id.id: line.actual_qty for line in batch.line_ids}
                try:
                    warning, affected = batch.line_ids.requirement_id._sab_commission_availability(actual)
                    batch.availability_warning = warning
                    batch.shortage_requirement_ids = affected
                except ValidationError as error:
                    # A stale unit or location must not prevent reopening or discarding a list.
                    batch.availability_warning = str(error)

    @api.depends("line_ids.project_id", "line_ids.cabinet_id", "line_ids.planned_qty")
    def _compute_scope(self):
        for batch in self:
            batch.project_ids = batch.line_ids.project_id
            batch.cabinet_count = len(batch.line_ids.cabinet_id)
            batch.line_count = len(batch.line_ids)
            batch.has_plan = any(line.planned_qty > 0 for line in batch.line_ids)

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_("Bitte die Kommissionierliste aus offenen Positionen erstellen."))

    @api.model
    def _from_requirements(self, reqs):
        batch = super().create({"name": self.env["ir.sequence"].next_by_code("sab.commission.batch"),
                                "company_id": self.env.company.id})
        self.env["sab.commission.batch.line"]._snapshot(batch, reqs)
        return batch

    def _lock(self, states):
        self.ensure_one()
        _check_warehouse(self.env)
        self.check_access("write")
        self.env.cr.execute("SELECT id FROM sab_commission_batch WHERE id=%s FOR UPDATE", [self.id])
        self.invalidate_recordset()
        if self.company_id != self.env.company:
            raise AccessError(_("Bitte die Kommissionierliste in der zugehörigen Firma öffnen."))
        if self.state not in states:
            raise ValidationError(_("Bitte die Liste zuerst drucken. Gebuchte und verworfene Listen "
                                    "können nicht erneut bearbeitet werden."))

    def write(self, vals):
        # The editable one2many may only update actual quantities of its own rows.
        if set(vals) != {"line_ids"}:
            raise AccessError(_("Die Liste wird über die Lageraktionen bearbeitet."))
        self._lock({"printed"})
        ids = set(self.line_ids.ids)
        if any(cmd[0] != Command.UPDATE or cmd[1] not in ids or set(cmd[2]) != {"actual_qty"}
               for cmd in vals["line_ids"]):
            raise AccessError(_("Nur die tatsächlich entnommenen Mengen dieser Liste sind änderbar."))
        return super().write(vals)

    def action_print(self):
        self._lock({"draft", "printed"})
        if self.state == "draft":
            super().write({"state": "printed"})
        return self.env.ref("sab_project.action_report_sab_commission_batch").report_action(self, config=False)

    def action_cancel(self):
        with self.env.cr.savepoint():
            self._lock({"draft", "printed"})
            self.line_ids.requirement_id.filtered(lambda req: req.sab_commission_batch_id == self
                                                   )._set_commission_batch(False)
            super().write({"state": "cancel"})
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_book(self):
        with self.env.cr.savepoint():
            self._lock({"printed"})
            # Also lock rows edited individually on a different workstation.
            self.env.cr.execute("SELECT id FROM sab_commission_batch_line WHERE batch_id=%s ORDER BY id FOR UPDATE",
                                [self.id])
            self.line_ids.invalidate_recordset()
            reqs = self.line_ids.requirement_id
            if not reqs or len(reqs) != len(self.line_ids):
                raise ValidationError(_("Eine Materialposition fehlt. Bitte die Liste verwerfen und neu erstellen."))
            pickings = reqs.bom_id._sab_post_commission_selection(reqs, batch=self)
            reqs._set_commission_batch(False)
            super().write({"state": "done", "booked_by_id": self.env.uid, "booked_at": fields.Datetime.now(),
                           "picking_ids": [Command.set(pickings.ids)]})
            return self.action_pickings()

    def action_pickings(self):
        self.ensure_one()
        self.check_access("read")
        action = self.env["ir.actions.actions"]._for_xml_id("sab_project.action_sab_standard_commissionings")
        action.update(name=_("Gebuchte Kommissionierungen · %s") % self.name,
                      domain=[("id", "in", self.picking_ids.ids)], context={"create": False})
        return action


class CommissionBatchLine(models.Model):
    _name = "sab.commission.batch.line"
    _description = "SAB-P Entnahme nach Projekt und Verteiler"
    _order = "project_id,cabinet_id,id"

    batch_id = fields.Many2one("sab.commission.batch", required=True, readonly=True, ondelete="cascade", index=True)
    requirement_id = fields.Many2one("sab.purchase.requirement", string="Bedarf", readonly=True, ondelete="set null")
    project_id = fields.Many2one("project.project", string="Projekt", readonly=True, required=True, ondelete="restrict")
    cabinet_id = fields.Many2one("sab.project.bom", string="Verteiler", readonly=True)
    product_id = fields.Many2one("product.product", string="Artikel", readonly=True)
    unit = fields.Selection(lambda self: self.env["sab.purchase.requirement"]._fields["unit"]._description_selection(
        self.env), string="Einheit", readonly=True)
    pending_qty = fields.Float(string="Offen", digits=(16, 3), readonly=True)
    planned_qty = fields.Float(string="Plan", digits=(16, 3), readonly=True)
    actual_qty = fields.Float(string="Ist", digits=(16, 3))
    remaining_qty = fields.Float(string="Rest", digits=(16, 3), compute="_compute_remaining")

    @api.depends("pending_qty", "actual_qty")
    def _compute_remaining(self):
        for line in self:
            line.remaining_qty = max(line.pending_qty - line.actual_qty, 0.0)

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_("Die Positionen werden aus der Lagerauswahl erzeugt."))

    @api.model
    def _snapshot(self, batch, reqs):
        return super().create([{
            "batch_id": batch.id, "requirement_id": r.id, "project_id": r.project_id.id,
            "cabinet_id": r.source_cabinet_bom_id.id, "product_id": r.odoo_product_id.id,
            "unit": r.unit, "pending_qty": r.sab_commission_pending_qty,
            "planned_qty": r.sab_commission_ready_qty, "actual_qty": r.sab_commission_ready_qty,
        } for r in reqs.sorted(lambda r: (r.project_id.id, r.source_cabinet_bom_id.id, r.sequence, r.id))])

    def _check_qty(self, qty):
        self.ensure_one()
        if (type(qty) not in (int, float) or not isfinite(qty) or qty < 0 or qty > self.planned_qty + 1e-9
                or (self.unit == "pcs" and qty != int(qty)) or abs(round(qty, 3) - qty) > 1e-9):
            raise ValidationError(_("Die Ist-Menge muss zwischen 0 und der vorgesehenen Entnahme liegen. "
                                    "Stück nur ganzzahlig eingeben."))

    def write(self, vals):
        self.check_access("write")
        if set(vals) != {"actual_qty"}:
            raise AccessError(_("Nur die Ist-Menge darf geändert werden."))
        for batch in self.batch_id.sorted("id"):
            batch._lock({"printed"})
        for line in self:
            line._check_qty(vals["actual_qty"])
        return super().write(vals)

    def _booking_quantities(self, batch):
        result = {}
        for line in self:
            req = line.requirement_id
            qty = line.actual_qty
            line._check_qty(qty)
            if (req.sab_commission_batch_id != batch or req.project_id != line.project_id
                    or req.source_cabinet_bom_id != line.cabinet_id or req.odoo_product_id != line.product_id
                    or req.unit != line.unit or abs(req.sab_commission_pending_qty - line.pending_qty) > 1e-9
                    or qty > req.sab_commission_ready_qty + 1e-9):
                raise ValidationError(_("Die Zuordnung oder Reservierung für %s hat sich geändert. "
                                        "Bitte Mengen prüfen oder die Liste neu erstellen.") % req.name)
            if qty > 0:
                unit = req._sab_check_stock_uoms(req.odoo_product_id.uom_id)
                if abs(unit.round(qty) - qty) > 1e-9:
                    raise ValidationError(_("Ist-Menge für %s passt nicht zur Mengeneinheit.") % req.name)
                result[req.id] = qty
        if not result:
            raise ValidationError(_("Keine Entnahme eingetragen. Ohne Entnahme bitte die Liste verwerfen."))
        return result
