from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .project_customer_portal import portal_customer_release_matches


CUSTOMER_MILESTONES = [
    ("order_received", "Auftrag eingegangen"),
    ("planning", "Planung"),
    ("procurement", "Materialbeschaffung"),
    ("mechanical", "Mechanische Fertigung"),
    ("wiring", "Verdrahtung"),
    ("testing", "Prüfung"),
    ("ready", "Fertig / versandbereit"),
    ("delivered", "Ausgeliefert"),
]


def portal_completed_cabinet_scope(expected, boms, jobs):
    """Require one released cabinet BOM and one completed job for every contract cabinet."""
    expected = list(expected)
    boms = list(boms)
    jobs = list(jobs)
    if not expected or any(not cabinet for _, cabinet in expected):
        return False
    if len(set(expected)) != len(expected):
        return False
    if len(boms) != len(expected) or {(order, cabinet) for _, order, cabinet, _ in boms} != set(expected):
        return False
    if any(state != 'released' for _, _, _, state in boms):
        return False
    if len(jobs) != len(boms) or {bom for bom, _, _ in jobs} != {bom for bom, _, _, _ in boms}:
        return False
    return all(state == 'done' and finished for _, state, finished in jobs)


PORTAL_WORK_AREA_PHASE = {
    'mechanical_fabrication': 'mechanical',
    'mechanical_assembly': 'mechanical',
    'device_assembly': 'mechanical',
    'terminal_assembly': 'mechanical',
    'wiring_preparation': 'wiring',
    'electrical': 'wiring',
    'testing': 'testing',
    'final_inspection': 'testing',
}
PORTAL_LEGACY_STEP_PHASE = {
    'mechanische fertigung': 'mechanical',
    'mechanischer aufbau': 'mechanical',
    'bestückung geräte': 'mechanical',
    'bestückung klemmen': 'mechanical',
    'vorbereitung verdrahtung': 'wiring',
    'elektrische fertigung': 'wiring',
    'elektrische verdrahtung': 'wiring',
    'prüfung': 'testing',
    'endkontrolle': 'testing',
}


def portal_open_production_phase(state, steps):
    """Earliest unresolved production phase, using work-area identity rather than captions."""
    steps = list(steps)
    if state not in (None, 'planned', 'in_progress', 'done'):
        return None
    if state in (None, 'planned') and not any(
            step_state in ('in_progress', 'paused', 'done') for _, _, step_state in steps):
        return 'procurement'
    phases = ('mechanical', 'wiring', 'testing')
    pending = []
    for code, name, step_state in steps:
        if step_state in ('done', 'skipped'):
            continue
        if step_state not in ('pending', 'in_progress', 'paused'):
            return None
        phase = (PORTAL_WORK_AREA_PHASE.get(code) if code else
                 PORTAL_LEGACY_STEP_PHASE.get((name or '').strip().lower()))
        if phase is None:
            return None
        pending.append(phase)
    if pending:
        return min(pending, key=phases.index)
    return 'testing' if steps else None


def portal_partial_cabinet_scope(expected, boms, jobs):
    """Return the earliest documented phase and cabinet counts, or None on ambiguity."""
    expected = list(expected)
    if not expected or any(not cabinet for _, cabinet in expected) or len(set(expected)) != len(expected):
        return None
    keys = set(expected)
    by_cabinet = {}
    bom_ids = set()
    for bom_id, order_id, cabinet_id, state in boms:
        key = (order_id, cabinet_id)
        if key not in keys or key in by_cabinet or bom_id in bom_ids:
            return None
        by_cabinet[key] = (bom_id, state)
        bom_ids.add(bom_id)
    by_bom = {}
    for bom_id, state, finished, steps in jobs:
        if bom_id not in bom_ids or bom_id in by_bom:
            return None
        by_bom[bom_id] = (state, finished, steps)
    phases = ('planning', 'procurement', 'mechanical', 'wiring', 'testing')
    stages = []
    released = 0
    completed = 0
    for key in expected:
        bom_id, bom_state = by_cabinet.get(key, (None, None))
        if bom_state != 'released':
            stages.append('planning')
            continue
        released += 1
        state, finished, steps = by_bom.get(bom_id, (None, False, ()))
        if state == 'done' and finished:
            completed += 1
            stages.append('testing')
        else:
            phase = portal_open_production_phase(state, steps)
            if phase is None:
                return None
            stages.append(phase)
    return min(stages, key=phases.index), len(expected), released, completed


def portal_status_review_state(released, current, suggested, milestone):
    """Classify the last explicit release against the currently readable internal state."""
    if not released:
        return 'unpublished'
    if not current:
        return 'customer_changed'
    if not suggested:
        return 'unverifiable'
    return 'matches' if suggested == milestone else 'changed'


class SabCustomerProjectStatus(models.Model):
    _name = "sab.customer.project.status"
    _description = "SAB-P Kundenprojektstatus"
    _order = "project_id, id"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    project_id = fields.Many2one(comodel_name="project.project", string="Projekt", required=True, ondelete="cascade", index=True, tracking=True)
    partner_id = fields.Many2one(related="project_id.partner_id", string="Kunde", store=True, readonly=True, index=True)
    milestone = fields.Selection(selection=CUSTOMER_MILESTONES, string="Kundenstatus", required=True, default="order_received", tracking=True, index=True)
    suggested_milestone = fields.Selection(selection=CUSTOMER_MILESTONES, string="Vorschlag aus internem Stand", compute="_compute_suggested_milestone")
    suggested_milestone_reason = fields.Char(string="Nachweis / Hinweis zum Vorschlag", compute="_compute_suggested_milestone")
    progress_percent = fields.Integer(string="Fortschritt (%)", compute="_compute_progress", store=True)
    released = fields.Boolean(string="Für Kunden freigegeben", default=False, tracking=True, help="Nur freigegebene Statusstände dürfen im Kundenportal angezeigt werden.")
    released_at = fields.Datetime(string="Freigegeben am", readonly=True)
    released_by_id = fields.Many2one(comodel_name="res.users", string="Freigegeben von", readonly=True)
    portal_release_partner_id = fields.Many2one("res.partner", string="Freigabe erteilt für", readonly=True, copy=False, index=True)
    portal_release_current = fields.Boolean(string="Aktuell im Kundenportal", compute="_compute_portal_release_current")
    portal_status_review = fields.Selection([
        ('unpublished', 'Nicht veröffentlicht'),
        ('customer_changed', 'Kundenbezug prüfen'),
        ('unverifiable', 'Interner Nachweis offen'),
        ('changed', 'Statusabweichung prüfen'),
        ('matches', 'Status stimmt überein'),
    ], string="Kundenstatus-Abgleich", compute="_compute_portal_status_review")
    note_customer = fields.Text(string="Hinweis für Kunden")
    note_internal = fields.Text(string="Interner Hinweis")

    _project_unique = models.Constraint("UNIQUE(project_id)", "Für dieses Projekt existiert bereits ein Kundenstatus.")

    def _check_release_permission(self):
        if not self.env.user.has_group("sab_project.group_sab_customer_release"):
            raise AccessError(_("Sie haben keine Berechtigung für Kundenportal-Freigaben."))

    def is_portal_visible_to(self, partner):
        """Return True only for an explicitly released status of the same commercial customer."""
        self.ensure_one()
        return portal_customer_release_matches(self, partner, self.released)

    @api.depends("released", "project_id.partner_id.commercial_partner_id", "portal_release_partner_id")
    def _compute_portal_release_current(self):
        for record in self:
            record.portal_release_current = record.is_portal_visible_to(record.project_id.partner_id)

    @api.depends_context('uid', 'company')
    @api.depends('released', 'portal_release_current', 'suggested_milestone', 'milestone')
    def _compute_portal_status_review(self):
        for record in self:
            record.portal_status_review = portal_status_review_state(
                record.released, record.portal_release_current,
                record.suggested_milestone, record.milestone,
            )

    @api.depends("milestone")
    def _compute_progress(self):
        order = [key for key, _label in CUSTOMER_MILESTONES]
        maximum = max(len(order) - 1, 1)
        for record in self:
            try:
                position = order.index(record.milestone)
            except ValueError:
                position = 0
            record.progress_percent = round(position * 100 / maximum)

    @api.depends_context('uid', 'company')
    @api.depends(
        'project_id.sab_sale_order_ids.state',
        'project_id.sab_sale_order_ids.sab_purchase_ntg_review',
        'project_id.sab_sale_order_ids.sab_calculation_line_ids.line_type',
        'project_id.sab_sale_order_ids.sab_calculation_line_ids.quantity',
        'project_id.sab_sale_order_ids.sab_bom_ids.state',
        'project_id.sab_sale_order_ids.sab_bom_ids.bom_scope',
        'project_id.sab_sale_order_ids.sab_bom_ids.cabinet_line_id',
        'project_id.sab_sale_order_ids.sab_bom_ids.production_order_ids.state',
        'project_id.sab_sale_order_ids.sab_bom_ids.production_order_ids.finished_at',
        'project_id.sab_sale_order_ids.sab_bom_ids.production_order_ids.sab_dispatch_approved_at',
        'project_id.sab_sale_order_ids.sab_bom_ids.production_order_ids.step_ids.state',
        'project_id.sab_sale_order_ids.sab_bom_ids.production_order_ids.step_ids.name',
        'project_id.sab_sale_order_ids.sab_bom_ids.production_order_ids.step_ids.work_area_id.code',
    )
    def _compute_suggested_milestone(self):
        for record in self:
            try:
                milestone, reason = record._sab_customer_milestone_suggestion()
            except AccessError:
                milestone, reason = False, _('Interner Stand nicht vollständig einsehbar. Bitte manuell prüfen.')
            record.suggested_milestone = milestone
            record.suggested_milestone_reason = reason

    def _sab_customer_milestone_suggestion(self):
        self.ensure_one()
        # Enumerate the complete scope, then enforce the existing user read rights.
        self.project_id.check_access('read')
        orders = self.project_id.sudo().sab_sale_order_ids.filtered(
            lambda order: order.state in ('sale', 'done') and not order.sab_purchase_ntg_review
        ).with_env(self.env)
        orders.check_access('read')
        if not orders:
            return 'order_received', _('Kein bestätigter Hauptauftrag vorhanden.')
        if any(order.company_id != self.env.company for order in orders):
            return False, _('Auftragsumfang der aktiven Firma nicht eindeutig.')
        calc = orders.sudo().mapped('sab_calculation_line_ids').with_env(self.env)
        calc.check_access('read')
        cabinets = calc.filtered(lambda line: line.line_type == 'cabinet')
        expected = [(line.order_id.id, line.id) for line in cabinets]
        expected += [(order.id, 0) for order in orders if order not in cabinets.order_id]
        boms = orders.sudo().mapped('sab_bom_ids').with_env(self.env)
        boms.check_access('read')
        if not boms:
            return 'planning', _('Noch keine Stücklisten vorhanden.')
        productions = boms.sudo().mapped('production_order_ids').with_env(self.env)
        productions.check_access('read')
        active = productions.filtered(lambda job: job.state != 'cancel')
        cabinet_boms = boms.filtered(lambda bom: bom.bom_scope == 'cabinet')
        cabinet_jobs = active.filtered(lambda job: job.bom_id in cabinet_boms)
        complete = portal_completed_cabinet_scope(
            expected,
            [(bom.id, bom.order_id.id, bom.cabinet_line_id.id, bom.state) for bom in cabinet_boms],
            [(job.bom_id.id, job.state, job.finished_at) for job in cabinet_jobs],
        )
        if complete:
            if not self.env.user.has_group('project.group_project_manager'):
                return False, _('Alle Verteiler gefertigt; Versandfreigaben sind nicht einsehbar.')
            if any(job.sab_dispatch_state != 'released' for job in cabinet_jobs):
                return False, _('Alle Verteiler gefertigt; mindestens eine gültige Versandfreigabe fehlt.')
            if self.env.user.has_group('stock.group_stock_user'):
                # Reuse the native full-delivery gate, including net returns and open movements.
                from .sab_ntg_delivery import _order_delivery_problem
                if all(not _order_delivery_problem(order) for order in orders):
                    return 'delivered', _('Vollständige Netto-Auslieferung aller beauftragten Verteiler nachgewiesen.')
            return 'ready', _('Alle beauftragten Verteiler gefertigt und zur Auslieferung freigegeben; vollständige Lieferung noch nicht nachgewiesen.')
        # A project-wide proposal must reflect the earliest unfinished cabinet,
        # not the most advanced step of an unrelated or already finished job.
        steps = cabinet_jobs.sudo().mapped('step_ids').with_env(self.env)
        steps.check_access('read')
        steps.sudo().mapped('work_area_id').with_env(self.env).check_access('read')
        partial = portal_partial_cabinet_scope(
            expected,
            [(bom.id, bom.order_id.id, bom.cabinet_line_id.id, bom.state) for bom in cabinet_boms],
            [(job.bom_id.id, job.state, job.finished_at,
              [(step.work_area_id.code, step.name, step.state) for step in job.step_ids])
             for job in cabinet_jobs],
        )
        if partial is None:
            return False, _('Verteiler-/Fertigungszuordnung oder Arbeitsphase nicht eindeutig. Bitte manuell prüfen.')
        phase, total, released, finished = partial
        return phase, _(
            'Fertigung: %s/%s Verteiler fertig; Technik: %s/%s freigegeben. '
            'Vorschlag nach dem frühesten noch offenen Verteiler.'
        ) % (finished, total, released, total)

    def action_apply_suggestion(self):
        self.check_access('write')
        # Preflight the complete selection before any status or release is changed.
        self._compute_suggested_milestone()
        if any(not record.suggested_milestone for record in self):
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {
                    'title': _('Kundenstatus nicht geändert'),
                    'message': _('Der interne Stand ist nicht eindeutig nachgewiesen. Bitte prüfen Sie den Hinweis zum Vorschlag.'),
                    'type': 'warning', 'sticky': True,
                },
            }
        for record in self:
            if record.suggested_milestone != record.milestone:
                record.write({'milestone': record.suggested_milestone, 'released': False})
        return True

    def action_refresh_internal_status(self):
        self.check_access('read')
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_release(self):
        self._check_release_permission()
        for record in self:
            if not record.project_id.partner_id:
                raise ValidationError(_("Vor der Kundenfreigabe muss dem Projekt ein Kunde zugeordnet sein."))
            record.write({"released": True, "released_at": fields.Datetime.now(), "released_by_id": self.env.user.id})
        return True

    def action_withdraw(self):
        self._check_release_permission()
        self.write({"released": False})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for incoming in vals_list:
            vals = dict(incoming)
            if vals.get("released"):
                raise ValidationError(_("Bitte den Kundenstatus zuerst speichern und anschließend ausdrücklich freigeben."))
            vals.update(released=False, released_at=False, released_by_id=False)
            vals["portal_release_partner_id"] = False
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        vals = dict(vals)
        if "portal_release_partner_id" in vals:
            raise AccessError(_("Der freigegebene Kundenbezug wird ausschließlich durch die Kundenfreigabe gesetzt."))
        if {"project_id", "milestone", "note_customer"}.intersection(vals):
            if vals.get("released"):
                raise ValidationError(_("Bitte die Änderung zuerst speichern und den Kundenstatus anschließend erneut freigeben."))
            vals["released"] = False
        if vals.get("released"):
            self._check_release_permission()
            if any(not record.project_id.partner_id for record in self):
                raise ValidationError(_("Vor der Kundenfreigabe muss dem Projekt ein Kunde zugeordnet sein."))
            vals.update(released_at=fields.Datetime.now(), released_by_id=self.env.user.id)
        if vals.get("released"):
            # Each record may belong to a different customer in a bulk release.
            with self.env.cr.savepoint():
                for record in self:
                    super(SabCustomerProjectStatus, record).write(dict(
                        vals, portal_release_partner_id=record.project_id.partner_id.commercial_partner_id.id))
            return True
        return super().write(vals)
