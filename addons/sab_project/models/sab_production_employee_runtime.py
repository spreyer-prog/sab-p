from odoo import fields, models, _
from odoo.exceptions import AccessError, ValidationError


class SabProductionStepEmployeeRuntime(models.Model):
    _inherit = "sab.production.step"

    def _start_parent_order_from_employee_step(self):
        """Start the parent order through this controlled workflow only.

        SAB-P employees intentionally have read-only ACLs on production orders.
        Starting a permitted production step must nevertheless move its parent
        order from planned to in-progress.  The sudo is limited to that exact
        system transition so employees do not receive general write access to
        production orders.
        """
        for record in self:
            order = record.production_order_id
            if order.state != "planned":
                continue
            if order.bom_id.state != "released":
                raise ValidationError(_("Die Fertigung kann nur mit einer freigegebenen Stückliste gestartet werden."))
            order.sudo().write({
                "state": "in_progress",
                "started_at": order.started_at or fields.Datetime.now(),
            })

    def action_start(self):
        self._ensure_editable()
        self._ensure_user_can_work()
        self._claim_for_current_employee()
        for record in self:
            if record.state not in ("pending", "paused"):
                raise ValidationError(_("Nur offene oder pausierte Arbeitsschritte können gestartet werden."))
            record.write({
                "state": "in_progress",
                "started_at": record.started_at or fields.Datetime.now(),
                "paused_at": False,
            })
            record._start_parent_order_from_employee_step()
        return True

    def action_done(self):
        self._ensure_editable()
        self._ensure_user_can_work()
        self._claim_for_current_employee()
        for record in self:
            if record.state not in ("pending", "in_progress", "paused"):
                raise ValidationError(_("Nur offene, laufende oder pausierte Arbeitsschritte können fertiggemeldet werden."))
            record.write({
                "state": "done",
                "started_at": record.started_at or fields.Datetime.now(),
                "paused_at": False,
                "finished_at": fields.Datetime.now(),
            })
            record._start_parent_order_from_employee_step()
        return True

    def _sab_check_completed_employee_step(self):
        self.ensure_one()
        self.check_access("read")
        if self.responsible_user_id != self.env.user:
            raise AccessError(_("Nur eigene abgeschlossene Arbeitsschritte sind hier zulässig."))
        self._ensure_user_can_work()
        self.project_id.check_access("read")
        if (self.state != "done" or not self.finished_at
                or self.production_order_id.state not in ("in_progress", "done")
                or self.production_order_id.bom_id.state != "released"):
            raise ValidationError(_("Dieser Arbeitsschritt ist nicht für die nachträgliche Zeiterfassung verfügbar."))

    def _sab_employee_activity_type(self):
        self.ensure_one()
        return {
            "mechanical_fabrication": "mechanical",
            "mechanical_assembly": "mechanical",
            "device_assembly": "mechanical",
            "terminal_assembly": "mechanical",
            "wiring_preparation": "wiring",
            "electrical": "wiring",
            "testing": "testing",
            "final_inspection": "testing",
            "service": "service",
        }.get(self.work_area_id.code, "other")

    def action_open_time_entry(self):
        self.ensure_one()
        self.check_access("read")
        if self.state != "done":
            action = super().action_open_time_entry()
            action["context"]["default_activity_type"] = self._sab_employee_activity_type()
            return action
        # Open a blank draft, never change the closed step or book time automatically.
        self._sab_check_completed_employee_step()
        view = self.env.ref("sab_project.view_sab_employee_time_entry_form")
        work_date = fields.Datetime.context_timestamp(self, self.finished_at).date()
        return {"type": "ir.actions.act_window", "name": _("Arbeitszeit nachtragen"),
                "res_model": "sab.time.entry", "views": [(view.id, "form")],
                "target": "current", "context": {
                    "default_production_step_id": self.id, "default_project_id": self.project_id.id,
                    "default_user_id": self.env.user.id, "default_name": self.name,
                    "default_activity_type": self._sab_employee_activity_type(),
                    "default_work_date": fields.Date.to_string(work_date)}}

    def action_open_my_completed_step_times(self):
        self._sab_check_completed_employee_step()
        return {"type": "ir.actions.act_window", "name": _("Meine Zeiten zu diesem Arbeitsschritt"),
                "res_model": "sab.time.entry", "view_mode": "list,form", "views": [
                    (self.env.ref("sab_project.view_sab_employee_time_entry_list").id, "list"),
                    (self.env.ref("sab_project.view_sab_employee_time_entry_form").id, "form")],
                "domain": [("production_step_id", "=", self.id), ("user_id", "=", self.env.user.id)],
                "target": "current", "context": {"create": False}}
