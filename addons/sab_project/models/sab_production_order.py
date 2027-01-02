from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable
from .sab_production_dispatch import (APPROVAL_FIELDS, dispatch_quantity, dispatch_scope, dispatch_state, lock_dispatch_rows,
                                      step_parent_mutation_allowed, dispatch_step_problem)


DEFAULT_PRODUCTION_STEPS = [
    (10, "Mechanische Fertigung", "sab_project.sab_work_area_mechanical_fabrication"),
    (20, "Mechanischer Aufbau", "sab_project.sab_work_area_mechanical_assembly"),
    (30, "Bestückung Geräte", "sab_project.sab_work_area_device_assembly"),
    (40, "Bestückung Klemmen", "sab_project.sab_work_area_terminal_assembly"),
    (50, "Vorbereitung Verdrahtung", "sab_project.sab_work_area_wiring_preparation"),
    (60, "Elektrische Fertigung", "sab_project.sab_work_area_electrical"),
    (70, "Prüfung", "sab_project.sab_work_area_testing"),
    (80, "Endkontrolle", "sab_project.sab_work_area_final_inspection"),
]
DELIVERY_DATE_FIELDS = frozenset({"delivery_date", "sab_cabinet_delivery_date"})


class SabProductionOrder(models.Model):
    _name = "sab.production.order"
    _description = "SAB-P Fertigungsauftrag"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(string="Fertigungsauftrag", required=True, readonly=True, copy=False, tracking=True)
    bom_id = fields.Many2one(comodel_name="sab.project.bom", string="Stückliste", required=True, ondelete="restrict", index=True, tracking=True)
    order_id = fields.Many2one(related="bom_id.order_id", string="Kundenauftrag", store=True, readonly=True)
    project_id = fields.Many2one(related="bom_id.project_id", string="Projekt", store=True, readonly=True)
    state = fields.Selection(selection=[("planned", "Geplant"), ("in_progress", "In Fertigung"), ("done", "Fertig"), ("cancel", "Storniert")], string="Status", required=True, default="planned", tracking=True, index=True)
    responsible_user_id = fields.Many2one(comodel_name="res.users", string="Verantwortlich", default=lambda self: self.env.user, tracking=True)
    planned_start = fields.Datetime(string="Geplanter Start", tracking=True)
    started_at = fields.Datetime(string="Tatsächlicher Start", readonly=True, tracking=True)
    finished_at = fields.Datetime(string="Fertiggestellt am", readonly=True, tracking=True)
    sab_cabinet_delivery_date = fields.Date(
        string="Fester Kundentermin", copy=False, tracking=True,
        help="Gilt nur für diesen Verteiler. Ohne Festlegung folgt der Termin der Projektplanung.",
    )
    delivery_date = fields.Date(
        string="Liefertermin", compute="_compute_delivery_date", inverse="_inverse_delivery_date",
        store=True, index=True, copy=False,
        help="Zum Zurücksetzen auf den voraussichtlichen Projekttermin das Datum löschen.",
    )
    sab_can_edit_delivery_date = fields.Boolean(compute="_compute_sab_can_edit_delivery_date")
    step_ids = fields.One2many(comodel_name="sab.production.step", inverse_name="production_order_id", string="Fertigungsschritte", copy=True)
    progress_percent = fields.Float(string="Fortschritt (%)", compute="_compute_progress", store=True)
    note = fields.Html(string="Fertigungshinweise")


    sab_dispatch_approved_at = fields.Datetime(string="Auslieferungsfreigabe am", readonly=True, copy=False, groups="project.group_project_manager")
    sab_dispatch_approved_by_id = fields.Many2one("res.users", string="Auslieferungsfreigabe durch", readonly=True, copy=False, ondelete="restrict", groups="project.group_project_manager")
    sab_dispatch_approved_scope = fields.Json(string="Freigabeumfang", readonly=True, copy=False, groups="project.group_project_manager")
    sab_dispatch_draft_generation = fields.Integer(string="Lieferentwurf-Generation", readonly=True, copy=False, default=0, groups="project.group_project_manager")
    sab_dispatch_approved_quantity = fields.Integer(string="Freigegebene Schrankmenge", compute="_compute_sab_dispatch_approved_identity", groups="project.group_project_manager")
    sab_dispatch_approved_cabinet_name = fields.Char(string="Freigegebener Verteiler", compute="_compute_sab_dispatch_approved_identity", groups="project.group_project_manager")
    sab_dispatch_state = fields.Selection([
        ("blocked", "Nicht freigabefähig"), ("ready", "Freigabe ausstehend"),
        ("released", "Auslieferungsfreigabe erteilt"),
        ("review", "Freigabeumfang prüfen"),
    ], string="Auslieferungsfreigabe", compute="_compute_sab_dispatch_state", search="_search_sab_dispatch_state", groups="project.group_project_manager")

    sab_dispatch_cabinet_name = fields.Char(string="Verteiler", compute="_compute_sab_dispatch_identity", groups="project.group_project_manager")
    sab_dispatch_ordered_quantity = fields.Float(string="Beauftragte Schrankmenge", compute="_compute_sab_dispatch_identity", groups="project.group_project_manager")

    @api.depends("sab_cabinet_delivery_date", "project_id.sab_delivery_date")
    def _compute_delivery_date(self):
        for production in self:
            production.delivery_date = production.sab_cabinet_delivery_date or production.project_id.sab_delivery_date

    def _inverse_delivery_date(self):
        for production in self:
            production.sab_cabinet_delivery_date = production.delivery_date
            # The ORM protects the effective field from recomputation during its inverse.
            if not production.delivery_date:
                production.delivery_date = production.project_id.sab_delivery_date

    @api.depends_context("uid", "company")
    @api.depends("state", "sab_dispatch_draft_generation", "project_id.active", "project_id.company_id",
                 "order_id.company_id", "order_id.state", "order_id.sab_project_id", "order_id.sab_purchase_ntg_review",
                 "bom_id.state", "bom_id.bom_scope", "bom_id.cabinet_line_id.line_type", "bom_id.cabinet_line_id.order_id")
    def _compute_sab_can_edit_delivery_date(self):
        allowed = self._sab_editable_delivery_ids()
        for production in self:
            production.sab_can_edit_delivery_date = production.id in allowed

    def _sab_editable_delivery_ids(self, *, enforce=False):
        # Only read the scope and dispatch evidence elevated. Planning does not require stock access.
        if not self:
            return set()
        if not self.env.su and not self.env.user.has_group("project.group_project_manager"):
            if enforce:
                raise AccessError(_("Nur die Projektleitung darf Kundentermine von Verteilern ändern."))
            return set()
        company = self.env.company
        writable = self._filtered_access("read")._filtered_access("write")
        allowed = writable.sudo().filtered(lambda p:
            p.order_id.company_id == company and (not p.project_id.company_id or p.project_id.company_id == company))
        if enforce and len(allowed) != len(self):
            raise AccessError(_("Sie dürfen nur Liefertermine für berechtigte Fertigungsaufträge der aktiven Firma ändern."))
        eligible = allowed.filtered(lambda p:
            p.state != "cancel" and p.project_id.active and p.order_id.sab_project_id == p.project_id
            and p.order_id.state in ("sale", "done") and not p.order_id.sab_purchase_ntg_review
            and p.bom_id.state == "released" and p.bom_id.bom_scope == "cabinet"
            and p.bom_id.cabinet_line_id.line_type == "cabinet" and p.bom_id.cabinet_line_id.order_id == p.order_id)
        if enforce and len(eligible) != len(self):
            raise ValidationError(_("Liefertermine können nur für freigegebene Verteiler in aktiven Projekten mit gültigem Kundenauftrag geändert werden."))
        if not eligible:
            return set()
        dispatched = self.env["stock.move"].sudo().search([
            ("sab_dispatch_production_id", "in", eligible.ids), ("state", "!=", "cancel"),
        ]).sab_dispatch_production_id
        if enforce and dispatched:
            raise ValidationError(_("Für den Verteiler besteht bereits ein Lieferschein oder Lieferscheinentwurf. Der Liefertermin ist gesperrt."))
        return set(eligible.ids) - set(dispatched.ids)

    @api.depends("bom_id.bom_scope", "bom_id.cabinet_line_id.description", "bom_id.cabinet_line_id.quantity")
    def _compute_sab_dispatch_identity(self):
        for production in self:
            bom = production.bom_id
            cabinet = bom.cabinet_line_id if bom.bom_scope == "cabinet" else False
            production.sab_dispatch_cabinet_name = cabinet.description if cabinet else False
            production.sab_dispatch_ordered_quantity = cabinet.quantity if cabinet else 0.0

    @api.depends("sab_dispatch_approved_scope")
    def _compute_sab_dispatch_approved_identity(self):
        for production in self:
            snapshot = production.sab_dispatch_approved_scope
            snapshot = snapshot if isinstance(snapshot, dict) else {}
            production.sab_dispatch_approved_quantity = dispatch_quantity(snapshot.get("quantity"))
            production.sab_dispatch_approved_cabinet_name = snapshot.get("cabinet_name") or False

    def _sab_lock_dispatch_step_parent(self):
        self.check_access("read")
        self.flush_recordset(["state"])
        try:
            with self.env.cr.savepoint(flush=False):
                lock_dispatch_rows(self.env.cr, "sab_production_order", self.ids)
        except LockNotAvailable as exc:
            raise ValidationError(_("Fertigungsauftrag wird gleichzeitig bearbeitet. Bitte erneut öffnen.")) from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        self.invalidate_recordset(["state"], flush=False)
        self.check_access("read")

    @api.depends("state", "finished_at", "step_ids.state", "step_ids.finished_at",
                 "bom_id.state", "bom_id.bom_scope", "bom_id.cabinet_line_id.line_type",
                 "bom_id.cabinet_line_id.order_id", "bom_id.cabinet_line_id.quantity",
                 "bom_id.cabinet_line_id.description", "bom_id.cabinet_line_id.odoo_product_id",
                 "bom_id.order_id", "bom_id.project_id",
                 "order_id.state", "order_id.company_id", "order_id.sab_project_id",
                 "order_id.sab_purchase_ntg_review", "project_id.company_id",
                 "sab_dispatch_approved_at", "sab_dispatch_approved_by_id", "sab_dispatch_approved_scope")
    @api.depends_context("company", "uid")
    def _compute_sab_dispatch_state(self):
        # A production lead may see the job without access to sales. In that
        # case expose only whether its existing approval is still valid, just
        # like the wallboard. Never grant approval or expose the source order.
        readable = self._filtered_access("read")
        allowed = set(readable.ids)
        orders = set(readable.order_id._filtered_access("read").ids)
        company = self.env.company
        for production in self:
            status = "blocked"
            if production.id in allowed:
                if production.order_id.id in orders:
                    status = dispatch_state(production)
                elif production.sab_dispatch_approved_at:
                    evidence = production.with_context({}, allowed_company_ids=company.ids).sudo()
                    if evidence.order_id.company_id == company and dispatch_state(evidence) == "released":
                        status = "released"
            production.sab_dispatch_state = status

    @api.model
    def _search_sab_dispatch_state(self, operator, value):
        """Use the same current cabinet and approval evidence as the status badge."""
        if operator not in ("in", "not in", "=", "!="):
            return NotImplemented
        states = {"blocked", "ready", "review", "released"}
        wanted = states.intersection(value if operator in ("in", "not in") else [value])
        if operator in ("not in", "!="):
            wanted = states - wanted
        # A non-completed production is always blocked. Search the smaller
        # positive set and invert the result for the default production list.
        inverse = "blocked" in wanted
        positive = states - wanted if inverse else wanted
        if not positive:
            return [] if inverse else [("id", "in", [])]
        # Filter readable jobs first. A join on sale.order would silently
        # omit approvals when record rules deny reading that order.
        domain = [("state", "=", "done"), ("finished_at", "!=", False)]
        if "ready" not in positive:
            domain.append(("sab_dispatch_approved_at", "!=", False))
        elif positive == {"ready"}:
            domain.append(("sab_dispatch_approved_at", "=", False))
        candidates = self.search(domain, order="id")
        ids = candidates.filtered(lambda job: job.sab_dispatch_state in positive).ids
        return [("id", "not in" if inverse else "in", ids)]

    def _sab_register_delivery_draft_generation(self):
        """Private row-version write for concurrent draft allocation; never change approval evidence."""
        if not (self.env.user.has_group("project.group_project_manager")
                and self.env.user.has_group("stock.group_stock_user")):
            raise AccessError(_("Projektleitung und Lagerberechtigung sind erforderlich."))
        self.check_access("write")
        self.flush_recordset(["sab_dispatch_draft_generation"])
        lock_dispatch_rows(self.env.cr, "sab_production_order", self.ids)
        self.invalidate_recordset(["sab_dispatch_draft_generation"], flush=False)
        for record in self:
            if dispatch_state(record) != "released":
                raise ValidationError(_("Auslieferungsfreigabe nicht mehr gültig."))
            super(SabProductionOrder, record).write({
                "sab_dispatch_draft_generation": record.sab_dispatch_draft_generation + 1,
            })

    def action_sab_release_for_dispatch(self):
        """Explicit decision on one finished cabinet; never book or send a delivery."""
        self.ensure_one()
        if not self.env.user.has_group("project.group_project_manager"):
            raise AccessError(_("Nur die Projektleitung darf die Auslieferung freigeben."))
        self.check_access("write")
        env = self.env
        env.flush_all()
        try:
            with env.cr.savepoint(flush=False):
                lock_dispatch_rows(env.cr, "sab_production_order", self.ids)
                env.invalidate_all(flush=False)
                self.check_access("write")
                bom, order, project = self.bom_id, self.order_id, self.project_id
                cabinet, steps = bom.cabinet_line_id, self.step_ids
                scope = (("sale_order", order), ("project_project", project),
                         ("sab_project_bom", bom), ("sab_offer_calculation_line", cabinet),
                         ("sab_production_step", steps))
                for table, records in scope:
                    records.check_access("read")
                    lock_dispatch_rows(env.cr, table, records.ids)
                env.invalidate_all(flush=False)
                self.check_access("write")
                if (self.bom_id != bom or self.order_id != order or self.project_id != project
                        or self.bom_id.cabinet_line_id != cabinet or self.step_ids != steps):
                    raise ValidationError(_("Zuordnung wurde zwischenzeitlich geändert. Bitte neu öffnen."))
                for _table, records in scope:
                    records.check_access("read")
                status = dispatch_state(self)
                if status == "released":
                    return True
                if status == "review":
                    raise ValidationError(_("Der dokumentierte Freigabeumfang fehlt oder stimmt nicht mehr mit dem aktuellen Verteiler überein. Die frühere Freigabe bleibt unverändert; eine gesonderte Prüfung ist erforderlich."))
                if status != "ready":
                    raise ValidationError(_("Nur fertiggestellte Verteiler mit abgeschlossenen Fertigungsschritten, freigegebener Stückliste und verbindlichem Kundenauftrag der aktiven Firma können zur Auslieferung freigegeben werden."))
                # Bypass only this class's approval-field write guard, not ORM rights.
                return super(SabProductionOrder, self).write({
                    "sab_dispatch_approved_at": fields.Datetime.now(),
                    "sab_dispatch_approved_by_id": env.user.id,
                    "sab_dispatch_approved_scope": dispatch_scope(self),
                })
        except LockNotAvailable as exc:
            raise ValidationError(_("Auslieferungsfreigabe wird gleichzeitig bearbeitet. Bitte erneut öffnen.")) from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def unlink(self):
        self.check_access("unlink")
        if any(record.sab_dispatch_approved_at or record.sab_dispatch_approved_by_id for record in self):
            raise ValidationError(_("Eine dokumentierte Auslieferungsfreigabe darf nicht gelöscht werden."))
        return super().unlink()

    _bom_unique = models.Constraint("UNIQUE(bom_id)", "Für diese Stückliste existiert bereits ein Fertigungsauftrag.")

    @api.depends("step_ids.state", "state")
    def _compute_progress(self):
        for record in self:
            if record.state == "done":
                record.progress_percent = 100.0
                continue
            steps = record.step_ids.filtered(lambda step: step.state != "skipped")
            record.progress_percent = len(steps.filtered(lambda step: step.state == "done")) * 100.0 / len(steps) if steps else 0.0

    @api.model
    def _sab_default_step_areas(self):
        # The compact setup retains all eight operations, including final inspection.
        # Only the three corresponding active departments may receive them.
        areas = {seq: self.env.ref(xmlid, raise_if_not_found=False)
                 for seq, _name, xmlid in DEFAULT_PRODUCTION_STEPS}
        compact = {20: 10, 30: 10, 40: 10, 50: 60, 80: 70}
        if (all(areas.values())
                and {seq for seq, area in areas.items() if not area.active} == set(compact)):
            for seq, department in compact.items():
                areas[seq] = areas[department]
        for seq, name, _xmlid in DEFAULT_PRODUCTION_STEPS:
            if not areas[seq] or not areas[seq].active:
                raise ValidationError(_(
                    "Für den Arbeitsschritt „%s“ fehlt ein aktiver Arbeitsbereich. "
                    "Bitte die Arbeitsbereiche der Fertigung prüfen."
                ) % name)
        return areas

    @api.model_create_multi
    def create(self, vals_list):
        if (any(APPROVAL_FIELDS.intersection(vals) for vals in vals_list)
                or any("default_" + name in self.env.context for name in APPROVAL_FIELDS)):
            raise ValidationError(_("Auslieferungsfreigaben werden ausschließlich über die Freigabeaktion erteilt."))
        prepared = []
        areas = None
        for incoming in vals_list:
            vals = dict(incoming)
            bom_id = vals.get("bom_id")
            if bom_id:
                bom = self.env["sab.project.bom"].browse(bom_id).exists()
                if not bom:
                    raise ValidationError(_("Die ausgewählte Stückliste existiert nicht."))
                if bom.state != "released":
                    raise ValidationError(_("Ein Fertigungsauftrag darf nur aus einer freigegebenen Stückliste erstellt werden."))
            if not vals.get("step_ids"):
                areas = areas or self._sab_default_step_areas()
                vals["step_ids"] = [
                    (0, 0, {"sequence": seq, "name": name, "work_area_id": areas[seq].id})
                    for seq, name, _xmlid in DEFAULT_PRODUCTION_STEPS
                ]
            prepared.append(vals)
        productions = super().create(prepared)
        productions.filtered("sab_cabinet_delivery_date")._sab_editable_delivery_ids(enforce=True)
        return productions

    def action_start(self):
        for record in self:
            if record.state == "planned":
                if record.bom_id.state != "released":
                    raise ValidationError(_("Die Fertigung kann nur mit einer freigegebenen Stückliste gestartet werden."))
                record.write({"state": "in_progress", "started_at": record.started_at or fields.Datetime.now()})
        return True

    sab_completion_hint = fields.Char(string="Abschlussprüfung", compute="_compute_sab_completion_hint",
                                      groups="project.group_project_manager")

    def _sab_completion_problem_message(self):
        self.ensure_one()
        problem = dispatch_step_problem(self.step_ids)
        return {
            "empty": _("Keine Fertigungsschritte vorhanden."),
            "open": _("Noch offene Fertigungsschritte vorhanden."),
            "skipped": _("Alle Schritte sind entfallen. Mindestens einen tatsächlichen Fertigungsschritt wieder öffnen und fertigmelden."),
            "timestamp": _("Bei mindestens einem Schritt fehlt der Abschlusszeitpunkt. Vor Abschluss prüfen."),
        }.get(problem, False)

    @api.depends("state", "bom_id.bom_scope", "step_ids.state", "step_ids.finished_at")
    def _compute_sab_completion_hint(self):
        for record in self:
            record.sab_completion_hint = False
            if record.state in ("planned", "in_progress") and record.bom_id.bom_scope == "cabinet":
                record.sab_completion_hint = record._sab_completion_problem_message() or _("Fertigungsschritte abgeschlossen.")

    def action_mark_done(self):
        self.check_access("write")
        self._sab_lock_dispatch_step_parent()
        self.invalidate_recordset(["step_ids"])
        self.step_ids.invalidate_recordset(["state", "finished_at"])
        for record in self:
            if record.state == "done":
                continue
            if record.state == "cancel":
                raise ValidationError(_("Ein stornierter Fertigungsauftrag kann nicht abgeschlossen werden."))
            if record.step_ids.filtered(lambda step: step.state not in ("done", "skipped")):
                raise ValidationError(_("Der Fertigungsauftrag kann erst abgeschlossen werden, wenn alle Fertigungsschritte erledigt oder übersprungen sind."))
            if record.bom_id.bom_scope == "cabinet":
                problem = record._sab_completion_problem_message()
                if problem:
                    raise ValidationError(problem)
            record.write({"state": "done", "started_at": record.started_at or fields.Datetime.now(), "finished_at": fields.Datetime.now()})
        return True

    def write(self, vals):
        if DELIVERY_DATE_FIELDS.intersection(vals):
            if {"state", "bom_id", "order_id", "project_id"}.intersection(vals):
                raise ValidationError(_("Änderungen an Status oder Zuordnung getrennt vom Liefertermin speichern."))
            self.check_access("write")
            self._sab_lock_dispatch_step_parent()
            self._sab_editable_delivery_ids(enforce=True)
        if vals.get("state") == "done":
            # The step guard locks this parent for every step mutation.
            self.check_access("write")
            self._sab_lock_dispatch_step_parent()
            self.invalidate_recordset(["step_ids"])
            self.step_ids.invalidate_recordset(["state", "finished_at"])
            cabinets = self.filtered(lambda rec: rec.bom_id.bom_scope == "cabinet")
            if "bom_id" in vals or "step_ids" in vals:
                raise ValidationError(_("Fertigungszuordnung und Schritte vor dem Abschluss separat speichern."))
            for record in cabinets:
                if record.state == "cancel":
                    raise ValidationError(_("Ein stornierter Fertigungsauftrag kann nicht abgeschlossen werden."))
                problem = record._sab_completion_problem_message()
                if problem:
                    raise ValidationError(problem)
                if not vals.get("finished_at"):
                    raise ValidationError(_("Bitte die Aktion Fertigungsauftrag abschließen verwenden."))
        if APPROVAL_FIELDS.intersection(vals):
            raise ValidationError(_("Auslieferungsfreigaben werden ausschließlich über die Freigabeaktion erteilt."))
        if any(record.state == "done" for record in self) and set(vals) - {"responsible_user_id", "note"} - DELIVERY_DATE_FIELDS:
            raise ValidationError(_("Ein abgeschlossener Fertigungsauftrag ist gesperrt."))
        return super().write(vals)


class SabProductionStep(models.Model):
    _name = "sab.production.step"
    _description = "SAB-P Fertigungsschritt"
    _order = "sequence, id"

    production_order_id = fields.Many2one(comodel_name="sab.production.order", string="Fertigungsauftrag", required=True, ondelete="cascade", index=True)
    project_id = fields.Many2one(related="production_order_id.project_id", string="Projekt", store=True, readonly=True)
    delivery_date = fields.Date(related="production_order_id.delivery_date", string="Liefertermin", readonly=True)
    production_state = fields.Selection(related="production_order_id.state", string="Fertigungsstatus", readonly=True)
    sequence = fields.Integer(string="Reihenfolge", default=10, index=True)
    name = fields.Char(string="Abteilung / Tätigkeit", required=True)
    work_area_id = fields.Many2one(comodel_name="sab.work.area", string="Arbeitsbereich", ondelete="restrict", index=True)
    state = fields.Selection(selection=[("pending", "Offen"), ("in_progress", "In Arbeit"), ("paused", "Pausiert"), ("done", "Fertig"), ("skipped", "Entfällt")], string="Status", required=True, default="pending", index=True)
    responsible_employee_id = fields.Many2one(comodel_name="sab.employee.profile", string="Mitarbeiter", ondelete="restrict", index=True, domain="[('active', '=', True), ('mobile_access', '=', True), ('user_id', '!=', False), ('work_area_ids', 'in', work_area_id)]")
    responsible_user_id = fields.Many2one(comodel_name="res.users", string="Technischer Benutzer", index=True, readonly=True)
    started_at = fields.Datetime(string="Begonnen am", readonly=True)
    paused_at = fields.Datetime(string="Pausiert am", readonly=True)
    finished_at = fields.Datetime(string="Fertig am", readonly=True)
    checked_by_id = fields.Many2one(comodel_name="res.users", string="Geprüft von")
    note = fields.Char(string="Bemerkung")

    @api.constrains("responsible_employee_id", "work_area_id")
    def _check_employee_qualification(self):
        if self.env.context.get("sab_legacy_migration"):
            return
        for record in self:
            employee = record.responsible_employee_id.sudo()
            if not employee:
                continue
            if not employee.active or not employee.mobile_access or not employee.user_id or not employee.user_id.active:
                raise ValidationError(_("Der ausgewählte Mitarbeiter besitzt keinen aktiven SAB-P Mitarbeiterzugang."))
            if record.work_area_id and record.work_area_id not in employee.work_area_ids:
                raise ValidationError(_("Der Mitarbeiter %s ist nicht für den Arbeitsbereich %s freigegeben.") % (employee.name, record.work_area_id.name))

    @api.model
    def _legacy_work_area_by_name(self, name):
        normalized = (name or "").strip().lower()
        for _sequence, default_name, xmlid in DEFAULT_PRODUCTION_STEPS:
            if normalized == default_name.lower():
                return self.env.ref(xmlid, raise_if_not_found=False)
        return self.env["sab.work.area"]

    def action_migrate_legacy_assignment(self):
        """Upgrade helper: enrich old steps without changing historical assignment."""
        for record in self.sudo():
            values = {}
            if not record.work_area_id:
                area = self._legacy_work_area_by_name(record.name)
                if area:
                    values["work_area_id"] = area.id
            if record.responsible_user_id and not record.responsible_employee_id:
                profile = self.env["sab.employee.profile"].sudo().search([("user_id", "=", record.responsible_user_id.id)], limit=1)
                if profile:
                    values["responsible_employee_id"] = profile.id
            if values:
                record.with_context(sab_legacy_migration=True).write(values)
        return True

    @api.onchange("responsible_employee_id")
    def _onchange_responsible_employee_id(self):
        for record in self:
            employee = record.responsible_employee_id.sudo()
            record.responsible_user_id = employee.user_id if employee else False

    @api.onchange("work_area_id")
    def _onchange_work_area_id(self):
        for record in self:
            employee = record.responsible_employee_id.sudo()
            if employee and record.work_area_id not in employee.work_area_ids:
                record.responsible_employee_id = False
                record.responsible_user_id = False

    def _sab_guard_dispatch_step_mutation(self, operation, parents, field_names=()):
        source = self.mapped("production_order_id")
        if self:
            self.flush_recordset(["production_order_id"])
        (source | parents)._sab_lock_dispatch_step_parent()
        if self:
            try:
                with self.env.cr.savepoint(flush=False):
                    lock_dispatch_rows(self.env.cr, "sab_production_step", self.ids)
            except LockNotAvailable as exc:
                raise ValidationError(_("Fertigungsschritt wird gleichzeitig bearbeitet. Bitte erneut öffnen.")) from exc
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            self.invalidate_recordset(["production_order_id"], flush=False)
            if self.mapped("production_order_id") != source:
                raise ValidationError(_("Fertigungszuordnung wurde zwischenzeitlich geändert. Bitte erneut öffnen."))
        legacy = self.env.su and bool(self.env.context.get("sab_legacy_migration"))
        if not step_parent_mutation_allowed(source | parents, operation, field_names, legacy):
            raise ValidationError(_("Fertigungsschritte eines abgeschlossenen oder stornierten Fertigungsauftrags sind gesperrt."))

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        parent_model = self.env["sab.production.order"]
        parent_ids = []
        default_parent = self.default_get(["production_order_id"]).get("production_order_id") if any("production_order_id" not in vals for vals in vals_list) else False
        for incoming in vals_list:
            vals = dict(incoming)
            vals.setdefault("production_order_id", default_parent)
            if not vals["production_order_id"]:
                raise ValidationError(_("Ein Fertigungsschritt benötigt einen Fertigungsauftrag."))
            parent_ids.append(vals["production_order_id"])
            employee_id = vals.get("responsible_employee_id")
            if employee_id:
                employee = self.env["sab.employee.profile"].sudo().browse(employee_id).exists()
                vals["responsible_user_id"] = employee.user_id.id if employee and employee.user_id else False
            prepared.append(vals)
        self._sab_guard_dispatch_step_mutation("create", parent_model.browse(parent_ids))
        return super().create(prepared)

    def _ensure_editable(self):
        for record in self:
            if record.production_order_id.state in ("done", "cancel"):
                raise ValidationError(_("Ein abgeschlossener oder stornierter Fertigungsauftrag ist gesperrt."))
            if record.production_order_id.bom_id.state != "released":
                raise ValidationError(_("Fertigungsschritte benötigen eine freigegebene Stückliste."))

    def _employee_for_user(self, user):
        return self.env["sab.employee.profile"].sudo().search([("user_id", "=", user.id), ("active", "=", True), ("mobile_access", "=", True)], limit=1)

    def _ensure_user_can_work(self):
        if self.env.user.has_group("project.group_project_manager"):
            return
        employee = self._employee_for_user(self.env.user)
        if not employee:
            raise ValidationError(_("Für Ihren Benutzer ist kein aktiver SAB-P Mitarbeiter mit App-Zugriff hinterlegt."))
        for record in self:
            if record.work_area_id and record.work_area_id not in employee.work_area_ids:
                raise ValidationError(_("Sie sind für den Arbeitsbereich %s nicht freigegeben.") % record.work_area_id.name)
            if record.responsible_user_id and record.responsible_user_id != self.env.user:
                raise ValidationError(_("Dieser Arbeitsschritt ist einem anderen Mitarbeiter zugewiesen."))

    def _claim_for_current_employee(self):
        employee = self._employee_for_user(self.env.user)
        if employee:
            for record in self:
                if not record.responsible_employee_id:
                    record.write({"responsible_employee_id": employee.id})
            return
        if self.env.user.has_group("project.group_project_manager"):
            for record in self:
                if not record.responsible_user_id:
                    record.with_context(sab_legacy_migration=True).write({"responsible_user_id": self.env.user.id})
            return
        raise ValidationError(_("Für Ihren Benutzer ist kein aktiver SAB-P Mitarbeiter mit App-Zugriff hinterlegt."))

    def _start_parent_order_if_needed(self):
        """Start the parent order after step-level permission checks have succeeded.

        Employees intentionally have read-only ACLs on production orders. The
        narrow sudo write here only performs the state/timestamp transition that
        is an unavoidable consequence of starting or finishing the first step.
        """
        for record in self:
            production = record.production_order_id
            if production.state != "planned":
                continue
            if production.bom_id.state != "released":
                raise ValidationError(_("Die Fertigung kann nur mit einer freigegebenen Stückliste gestartet werden."))
            production.sudo().write({
                "state": "in_progress",
                "started_at": production.started_at or fields.Datetime.now(),
            })
        return True

    def action_claim(self):
        self._ensure_editable(); self._ensure_user_can_work()
        for record in self:
            if record.state not in ("pending", "in_progress", "paused"):
                raise ValidationError(_("Nur offene, laufende oder pausierte Arbeitsschritte können übernommen werden."))
        self._claim_for_current_employee(); return True

    def action_start(self):
        self._ensure_editable(); self._ensure_user_can_work(); self._claim_for_current_employee()
        for record in self:
            if record.state not in ("pending", "paused"):
                raise ValidationError(_("Nur offene oder pausierte Arbeitsschritte können gestartet werden."))
            record.write({"state": "in_progress", "started_at": record.started_at or fields.Datetime.now(), "paused_at": False})
            record._start_parent_order_if_needed()
        return True

    def action_pause(self):
        self._ensure_editable(); self._ensure_user_can_work()
        for record in self:
            if record.state != "in_progress":
                raise ValidationError(_("Nur laufende Arbeitsschritte können pausiert werden."))
            record.write({"state": "paused", "paused_at": fields.Datetime.now()})
        return True

    def action_open_time_entry(self):
        self.ensure_one(); self._ensure_editable(); self._ensure_user_can_work(); self._claim_for_current_employee()
        view = self.env.ref("sab_project.view_sab_employee_time_entry_form")
        return {"type": "ir.actions.act_window", "name": _("Arbeitszeit erfassen"), "res_model": "sab.time.entry", "views": [(view.id, "form")], "target": "current", "context": {"default_production_step_id": self.id, "default_project_id": self.project_id.id, "default_user_id": self.env.user.id, "default_name": self.name}}

    def action_open_feedback(self):
        self.ensure_one(); self._ensure_editable(); self._ensure_user_can_work(); self._claim_for_current_employee()
        view = self.env.ref("sab_project.view_sab_employee_feedback_form")
        return {"type": "ir.actions.act_window", "name": _("Rückmeldung erfassen"), "res_model": "sab.employee.feedback", "views": [(view.id, "form")], "target": "current", "context": {"default_production_step_id": self.id, "default_user_id": self.env.user.id, "default_name": self.name}}

    def action_done(self):
        self._ensure_editable(); self._ensure_user_can_work(); self._claim_for_current_employee()
        for record in self:
            if record.state not in ("pending", "in_progress", "paused"):
                raise ValidationError(_("Nur offene, laufende oder pausierte Arbeitsschritte können fertiggemeldet werden."))
            record.write({"state": "done", "started_at": record.started_at or fields.Datetime.now(), "paused_at": False, "finished_at": fields.Datetime.now()})
            record._start_parent_order_if_needed()
        return True

    def action_skip(self):
        self._ensure_editable(); self._ensure_user_can_work()
        for record in self:
            record.write({"state": "skipped", "paused_at": False, "finished_at": fields.Datetime.now()})
        return True

    def action_sab_reopen_skipped(self):
        self.ensure_one()
        if not self.env.user.has_group("project.group_project_manager"):
            raise AccessError(_("Nur die Projektleitung darf entfallene Schritte wieder öffnen."))
        self.check_access("write")
        self._sab_guard_dispatch_step_mutation("write", self.env["sab.production.order"],
                                               ("state", "finished_at", "paused_at"))
        self.invalidate_recordset(["state", "finished_at", "paused_at"])
        self._ensure_editable()
        if self.state != "skipped":
            raise ValidationError(_("Nur ein entfallener Fertigungsschritt kann hier wieder geöffnet werden."))
        prior = self.finished_at
        self.write({"state": "pending", "finished_at": False, "paused_at": False})
        self.production_order_id.message_post(
            body=_("Entfallener Fertigungsschritt wieder geöffnet: %(step)s (bisheriger Abschluss: %(date)s).",
                   step=self.name, date=str(prior or "–")), subtype_xmlid="mail.mt_note")
        return True

    def write(self, vals):
        self.check_access("write")
        parents = self.env["sab.production.order"]
        if "production_order_id" in vals:
            if not vals["production_order_id"]:
                raise ValidationError(_("Ein Fertigungsschritt benötigt einen Fertigungsauftrag."))
            parents = parents.browse(vals["production_order_id"])
        self._sab_guard_dispatch_step_mutation("write", parents, vals)
        vals = dict(vals)
        if "responsible_employee_id" in vals:
            employee = self.env["sab.employee.profile"].sudo().browse(vals.get("responsible_employee_id")).exists() if vals.get("responsible_employee_id") else False
            vals["responsible_user_id"] = employee.user_id.id if employee and employee.user_id else False
        return super().write(vals)

    def unlink(self):
        self.check_access("unlink")
        self._sab_guard_dispatch_step_mutation("unlink", self.env["sab.production.order"])
        return super().unlink()
