"""One scheduling source per real cabinet. An NTG revision follows its source order."""
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


PLANNERS = "project.group_project_manager"
SOURCE = [("open", "Offen"), ("project", "Voraussichtlich"), ("customer", "Mit Kunde abgestimmt")]


def _origin_for_date(fixed, expected):
    return "customer" if fixed else "project" if expected else "open"


class ProductionOrder(models.Model):
    _inherit = "sab.production.order"

    sab_schedule_origin = fields.Selection(SOURCE, string="Terminart", compute="_compute_sab_schedule_origin",
                                           groups=PLANNERS)

    @api.depends("delivery_date", "sab_cabinet_delivery_date")
    def _compute_sab_schedule_origin(self):
        for job in self:
            job.sab_schedule_origin = _origin_for_date(job.sab_cabinet_delivery_date, job.delivery_date)

    def action_sab_fix_project_date(self):
        """A date editor does not write when the customer accepts the suggested day."""
        self.ensure_one()
        self.check_access("write")
        self._sab_lock_dispatch_step_parent()
        self.invalidate_recordset(["delivery_date", "sab_cabinet_delivery_date"])
        if (self.sab_cabinet_delivery_date or not self.delivery_date
                or self.env.context.get("sab_shown_date") != fields.Date.to_string(self.delivery_date)):
            raise ValidationError(_("Der Liefertermin ist nicht mehr aktuell. Bitte die Liste neu öffnen."))
        # Use the same authorization and dispatch checks as a typed date.
        return self.write({"sab_cabinet_delivery_date": self.delivery_date})


class CabinetSchedule(models.Model):
    _inherit = "sab.offer.calculation.line"

    sab_schedule_bom_ids = fields.One2many("sab.project.bom", "cabinet_line_id", groups=PLANNERS, copy=False,
                                             string="Verteilerstücklisten", readonly=True)
    sab_schedule_job_id = fields.Many2one("sab.production.order", string="Zugeordnete Fertigung",
                                          groups=PLANNERS, compute="_compute_sab_schedule_job")
    sab_schedule_date = fields.Date(string="Liefertermin", groups=PLANNERS, compute="_compute_sab_schedule_date")
    sab_schedule_origin = fields.Selection(SOURCE, string="Terminart", groups=PLANNERS,
                                           compute="_compute_sab_schedule_date")
    sab_schedule_step = fields.Char(string="Fertigungsschritt", groups=PLANNERS, compute="_compute_sab_schedule_status")
    sab_schedule_progress = fields.Float(string="Fertigung", groups=PLANNERS, compute="_compute_sab_schedule_status")
    sab_schedule_stock = fields.Char(string="Material verfügbar", groups=PLANNERS, compute="_compute_sab_schedule_status")
    sab_schedule_complete = fields.Boolean(string="Material vollständig", groups=PLANNERS,
                                            compute="_compute_sab_schedule_status")

    @api.depends_context("uid", "company")
    @api.depends("line_type", "order_id.company_id", "order_id.sab_project_id",
                 "sab_schedule_bom_ids.bom_scope", "sab_schedule_bom_ids.order_id",
                 "sab_schedule_bom_ids.production_order_ids.state",
                 "sab_schedule_bom_ids.production_order_ids.project_id")
    def _compute_sab_schedule_job(self):
        jobs = self.env["sab.production.order"].search([
            ("bom_id.cabinet_line_id", "in", self.ids), ("bom_id.bom_scope", "=", "cabinet"),
            ("order_id.company_id", "=", self.env.company.id), ("state", "!=", "cancel"),
        ]).grouped(lambda job: job.bom_id.cabinet_line_id.id)
        for line in self:
            job = jobs.get(line._origin.id)
            line.sab_schedule_job_id = job if (
                job and len(job) == 1 and line.line_type == "cabinet"
                and job.order_id == line.order_id._origin and job.project_id == line.order_id.sab_project_id
            ) else False

    @api.depends_context("uid", "company")
    @api.depends("sab_schedule_job_id", "sab_schedule_bom_ids.production_order_ids.delivery_date",
                 "sab_schedule_bom_ids.production_order_ids.sab_cabinet_delivery_date",
                 "order_id.sab_project_id.sab_delivery_date")
    def _compute_sab_schedule_date(self):
        for line in self:
            job = line.sab_schedule_job_id
            expected = line.order_id.sab_project_id.sab_delivery_date
            line.sab_schedule_date = job.delivery_date or expected
            line.sab_schedule_origin = _origin_for_date(job.sab_cabinet_delivery_date, expected)

    @api.depends_context("uid", "company", "lang")
    @api.depends("sab_schedule_job_id", "sab_schedule_bom_ids.production_order_ids.sab_current_step_label",
                 "sab_schedule_bom_ids.production_order_ids.progress_percent",
                 "sab_schedule_bom_ids.production_order_ids.sab_material_availability_percent",
                 "sab_schedule_bom_ids.production_order_ids.sab_material_availability_label")
    def _compute_sab_schedule_status(self):
        for line in self:
            job = line.sab_schedule_job_id
            line.sab_schedule_step = job.sab_current_step_label or _("Kein Fertigungsauftrag")
            line.sab_schedule_progress = job.progress_percent or 0
            line.sab_schedule_stock = job.sab_material_availability_label or _("Offen")
            line.sab_schedule_complete = bool(job and job.sab_material_availability_percent >= 100)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    sab_has_split_delivery = fields.Boolean(string="Verschiedene Liefertermine", groups=PLANNERS,
                                            compute="_compute_sab_delivery_schedule")
    sab_schedule_cabinet_ids = fields.Many2many(
        "sab.offer.calculation.line", string="Liefertermine je Verteiler", groups=PLANNERS,
        compute="_compute_sab_delivery_schedule")

    @api.depends_context("uid", "company")
    @api.depends("company_id", "sab_project_id", "sab_purchase_ntg_review", "sab_revision_of_id.company_id",
                 "sab_revision_of_id.sab_project_id", "sab_calculation_line_ids.line_type",
                 "sab_calculation_line_ids.sab_schedule_date", "sab_revision_of_id.sab_calculation_line_ids.line_type",
                 "sab_revision_of_id.sab_calculation_line_ids.sab_schedule_date")
    def _compute_sab_delivery_schedule(self):
        for order in self:
            source = order.sab_revision_of_id if order.sab_purchase_ntg_review else order
            cabinets = self.env["sab.offer.calculation.line"]
            if (source and source.company_id == order.company_id == self.env.company
                    and order.sab_project_id and source.sab_project_id == order.sab_project_id):
                cabinets = source.sab_calculation_line_ids.filtered(lambda line: line.line_type == "cabinet")
            order.sab_schedule_cabinet_ids = cabinets
            order.sab_has_split_delivery = len(cabinets) > 1 and len(set(cabinets.mapped("sab_schedule_date"))) > 1


class ProjectSchedule(models.Model):
    _inherit = "project.project"

    sab_schedule_cabinet_ids = fields.Many2many(
        "sab.offer.calculation.line", string="Verteiler und Liefertermine", groups=PLANNERS,
        compute="_compute_sab_project_schedule")
    sab_schedule_has_jobs = fields.Boolean(string="Fertigungsaufträge vorhanden", groups=PLANNERS,
                                           compute="_compute_sab_project_schedule")

    @api.depends_context("uid", "company")
    @api.depends("company_id", "sab_sale_order_ids.state", "sab_sale_order_ids.company_id",
                 "sab_sale_order_ids.sab_purchase_ntg_review", "sab_sale_order_ids.sab_calculation_line_ids.line_type",
                 "sab_sale_order_ids.sab_calculation_line_ids.sab_schedule_job_id")
    def _compute_sab_project_schedule(self):
        for project in self:
            # Show only awarded scopes once contracted. Earlier drafts and
            # internal amendments repeat the same physical cabinets.
            orders = project.sab_sale_order_ids._filtered_access("read").filtered(
                lambda order: order.company_id == self.env.company and order.state != "cancel"
                and not order.sab_purchase_ntg_review)
            confirmed = orders.filtered(lambda order: order.state in ("sale", "done"))
            scope = confirmed or orders.sorted(key=lambda order: order._origin.id or 0, reverse=True)[:1]
            cabinets = scope.sab_calculation_line_ids.filtered(lambda line: line.line_type == "cabinet")
            project.sab_schedule_cabinet_ids = cabinets
            project.sab_schedule_has_jobs = bool(cabinets.sab_schedule_job_id)
