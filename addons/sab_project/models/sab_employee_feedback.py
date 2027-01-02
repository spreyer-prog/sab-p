from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .project_customer_portal import portal_customer_release_matches


class SabEmployeeFeedback(models.Model):
    _name = "sab.employee.feedback"
    _description = "SAB-P Mitarbeiter-Rückmeldung"
    _order = "create_date desc, id desc"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Rückmeldung", required=True, tracking=True)
    production_step_id = fields.Many2one(comodel_name="sab.production.step", string="Fertigungsschritt", required=True, ondelete="cascade", index=True, tracking=True)
    project_id = fields.Many2one(related="production_step_id.project_id", string="Projekt", store=True, readonly=True)
    user_id = fields.Many2one(comodel_name="res.users", string="Mitarbeiter", required=True, default=lambda self: self.env.user, readonly=True, index=True)
    feedback_type = fields.Selection(selection=[("note", "Hinweis"), ("photo", "Foto / Dokumentation"), ("problem", "Problem / Mangel"), ("material", "Materialbedarf")], string="Art", required=True, default="note", index=True, tracking=True)
    description = fields.Text(string="Beschreibung", required=True)
    photo = fields.Binary(string="Foto", attachment=True); photo_filename = fields.Char(string="Dateiname")
    material_product_id = fields.Many2one(comodel_name="sab.product", string="Benötigtes Material", ondelete="restrict")
    material_quantity = fields.Float(string="Menge", digits=(16, 3), default=1.0)
    material_unit = fields.Selection(selection=[("pcs", "Stück"), ("m", "Meter"), ("kg", "kg"), ("flat", "Pauschal")], string="Einheit", default="pcs")
    state = fields.Selection(selection=[("open", "Offen"), ("processed", "Bearbeitet")], string="Status", required=True, default="open", tracking=True, index=True)
    processed_by_id = fields.Many2one(comodel_name="res.users", string="Bearbeitet von", readonly=True); processed_at = fields.Datetime(string="Bearbeitet am", readonly=True)
    customer_visible = fields.Boolean(string="Für Kundenportal freigegeben", default=False, copy=False, tracking=True)
    portal_release_partner_id = fields.Many2one("res.partner", string="Freigabe erteilt für", readonly=True, copy=False, index=True)
    portal_release_current = fields.Boolean(string="Aktuell im Kundenportal", compute="_compute_portal_release_current")
    customer_caption = fields.Char(string="Bildtext für Kunden"); customer_released_at = fields.Datetime(string="Kundenfreigabe am", readonly=True); customer_released_by_id = fields.Many2one(comodel_name="res.users", string="Kundenfreigabe von", readonly=True)

    def _check_customer_release_permission(self):
        if not self.env.user.has_group("sab_project.group_sab_customer_release"): raise AccessError(_("Sie haben keine Berechtigung für Kundenportal-Freigaben."))

    def is_portal_visible_to(self, partner):
        self.ensure_one()
        return portal_customer_release_matches(
            self, partner, self.feedback_type == "photo" and self.state == "processed" and self.customer_visible)

    @api.depends("customer_visible", "state", "feedback_type", "project_id.partner_id.commercial_partner_id", "portal_release_partner_id")
    def _compute_portal_release_current(self):
        for record in self:
            record.portal_release_current = record.is_portal_visible_to(record.project_id.partner_id)

    @api.constrains("feedback_type", "photo", "material_product_id", "material_quantity")
    def _check_feedback_content(self):
        for record in self:
            if record.feedback_type == "photo" and not record.photo: raise ValidationError(_("Bei einer Foto-Rückmeldung muss ein Foto hochgeladen werden."))
            if record.feedback_type == "material":
                if not record.material_product_id: raise ValidationError(_("Bei Materialbedarf muss ein Produkt ausgewählt werden."))
                if record.material_quantity <= 0: raise ValidationError(_("Die Materialmenge muss größer 0 sein."))

    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.user.has_group("project.group_project_manager")
        prepared = []
        for incoming in vals_list:
            vals = dict(incoming)
            if vals.get("customer_visible"):
                raise ValidationError(_("Bitte das Foto zuerst speichern und anschließend ausdrücklich für den Kunden freigeben."))
            vals.update(customer_visible=False, customer_released_at=False, customer_released_by_id=False)
            vals["portal_release_partner_id"] = False
            if not is_manager:
                if vals.get("state") == "processed":
                    raise AccessError(_("Nur die Projektleitung darf Mitarbeiter-Rückmeldungen als bearbeitet markieren."))
                vals.update(state="open", processed_by_id=False, processed_at=False)
            prepared.append(vals)
            step = self.env["sab.production.step"].browse(vals.get("production_step_id")).exists()
            if not step: raise ValidationError(_("Eine Rückmeldung benötigt einen gültigen Fertigungsschritt."))
            if not is_manager and vals.get("user_id") and vals["user_id"] != self.env.user.id:
                raise AccessError(_("Mitarbeiter dürfen Rückmeldungen nur für sich selbst erfassen."))
            if not is_manager and step.responsible_user_id and step.responsible_user_id != self.env.user:
                raise ValidationError(_("Rückmeldungen dürfen nur zur eigenen Arbeit erfasst werden."))
            if not is_manager: vals["user_id"] = self.env.user.id
            else: vals.setdefault("user_id", self.env.user.id)
        return super().create(prepared)

    def action_mark_processed(self):
        if not self.env.user.has_group("project.group_project_manager"):
            raise AccessError(_("Nur die Projektleitung darf Mitarbeiter-Rückmeldungen als bearbeitet markieren."))
        for record in self: record.write({"state": "processed", "processed_by_id": self.env.user.id, "processed_at": fields.Datetime.now()})
        return True

    def action_release_to_customer(self):
        self._check_customer_release_permission()
        for record in self:
            if record.feedback_type != "photo" or not record.photo: raise ValidationError(_("Nur Rückmeldungen mit Foto dürfen als Kundenfoto freigegeben werden."))
            if record.state != "processed": raise ValidationError(_("Das Foto muss vor der Kundenfreigabe intern bearbeitet/freigegeben sein."))
            if not record.project_id.partner_id: raise ValidationError(_("Dem Projekt muss ein Kunde zugeordnet sein."))
            record.write({"customer_visible": True, "customer_released_at": fields.Datetime.now(), "customer_released_by_id": self.env.user.id})
        return True

    def action_withdraw_customer_release(self): self._check_customer_release_permission(); self.write({"customer_visible": False}); return True

    def write(self, vals):
        vals = dict(vals)
        if "portal_release_partner_id" in vals:
            raise AccessError(_("Der freigegebene Kundenbezug wird ausschließlich durch die Kundenfreigabe gesetzt."))
        is_manager = self.env.user.has_group("project.group_project_manager")
        if not is_manager and vals.get("user_id") and vals["user_id"] != self.env.user.id:
            raise AccessError(_("Mitarbeiter dürfen Rückmeldungen nicht auf andere Benutzer übertragen."))
        if vals.get("state") == "processed" and not is_manager:
            raise AccessError(_("Nur die Projektleitung darf Mitarbeiter-Rückmeldungen als bearbeitet markieren."))
        photo_content = {"production_step_id", "feedback_type", "photo", "photo_filename"}
        if photo_content.intersection(vals) or {"customer_caption", "state"}.intersection(vals):
            if vals.get("customer_visible"):
                raise ValidationError(_("Bitte die Änderung zuerst speichern und anschließend erneut für den Kunden freigeben."))
            vals["customer_visible"] = False
        if photo_content.intersection(vals) and (vals.get("feedback_type") == "photo" or any(record.feedback_type == "photo" for record in self)):
            vals.update(state="open", processed_by_id=False, processed_at=False)
        if vals.get("customer_visible"):
            self._check_customer_release_permission()
            for record in self:
                if record.feedback_type != "photo" or not record.photo or record.state != "processed" or not record.project_id.partner_id:
                    raise ValidationError(_("Nur intern bearbeitete Foto-Rückmeldungen mit zugeordnetem Kunden dürfen im Kundenportal sichtbar sein."))
            vals.update(customer_released_at=fields.Datetime.now(), customer_released_by_id=self.env.user.id)
        if vals.get("customer_visible"):
            # Each record may belong to a different customer in a bulk release.
            with self.env.cr.savepoint():
                for record in self:
                    super(SabEmployeeFeedback, record).write(dict(
                        vals, portal_release_partner_id=record.project_id.partner_id.commercial_partner_id.id))
            return True
        return super().write(vals)
