from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class SabCommissionSelect(models.TransientModel):
    _name = "sab.commission.select"
    _description = "SAB-P Projekte und Verteiler zum Kommissionieren auswählen"

    project_ids = fields.Many2many(
        "project.project", "sab_commission_select_project_rel", string="Projekte",
    )
    cabinet_ids = fields.Many2many(
        "sab.project.bom", "sab_commission_select_cabinet_rel", string="Verteiler",
    )
    available_project_ids = fields.Many2many("project.project", compute="_compute_scope")
    available_cabinet_ids = fields.Many2many("sab.project.bom", compute="_compute_scope")
    project_count = fields.Integer(string="Anzahl Projekte", compute="_compute_scope")
    cabinet_count = fields.Integer(string="Anzahl Verteiler", compute="_compute_scope")
    line_count = fields.Integer(string="Offene Positionen", compute="_compute_scope")

    def _project_lines(self, lines):
        if self.project_ids:
            return lines.filtered(lambda row: row.project_id in self.project_ids)
        return lines

    def _cabinet_lines(self, lines):
        if self.cabinet_ids:
            return lines.filtered(lambda row: row.source_cabinet_bom_id in self.cabinet_ids)
        return lines

    @api.depends_context("company", "uid")
    @api.depends("project_ids", "cabinet_ids")
    def _compute_scope(self):
        lines = self.env["sab.purchase.requirement"]._sab_open_commission_lines()
        for wizard in self:
            wizard.available_project_ids = lines.project_id
            project_lines = wizard._project_lines(lines)
            wizard.available_cabinet_ids = project_lines.source_cabinet_bom_id
            selection = wizard._cabinet_lines(project_lines)
            wizard.project_count = len(selection.project_id)
            wizard.cabinet_count = len(selection.source_cabinet_bom_id)
            wizard.line_count = len(selection)

    @api.onchange("project_ids")
    def _onchange_projects(self):
        if self.project_ids and self.cabinet_ids:
            self.cabinet_ids = self.cabinet_ids.filtered(
                lambda cabinet: cabinet.project_id in self.project_ids
            )

    def action_prepare_selection(self):
        self.ensure_one()
        self.check_access("read")
        if not self.project_ids and not self.cabinet_ids:
            raise ValidationError(_("Bitte mindestens ein Projekt oder einen Verteiler auswählen."))
        lines = self.env["sab.purchase.requirement"]._sab_open_commission_lines()
        project_lines = self._project_lines(lines)
        if (self.project_ids - lines.project_id
                or self.cabinet_ids - project_lines.source_cabinet_bom_id):
            raise ValidationError(_("Die Auswahl ist nicht mehr aktuell. Bitte die Liste neu öffnen."))
        return self._cabinet_lines(project_lines).action_sab_prepare_commission_batch()

    def action_prepare_all(self):
        self.ensure_one()
        self.check_access("read")
        if self.project_ids or self.cabinet_ids:
            raise ValidationError(_("Bitte für die Gesamtauswahl zuerst beide Filter leeren."))
        lines = self.env["sab.purchase.requirement"]._sab_open_commission_lines()
        if not lines:
            raise ValidationError(_("Es gibt keine offenen Positionen mehr."))
        return lines.action_sab_prepare_commission_batch()
