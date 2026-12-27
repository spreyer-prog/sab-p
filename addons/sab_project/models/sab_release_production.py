"""Plan one job per technically approved cabinet. Planning does not start work."""

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable

from .sab_bom_material_control import _engineer
from .sab_production_dispatch import lock_dispatch_rows
from .sab_sale_order_bom_navigation import _order_matrix_cabinets


class ProductionFromRelease(models.Model):
    _inherit = 'sab.production.order'

    sab_planned_from_release = fields.Boolean(
        string='Bei technischer Freigabe eingeplant', readonly=True, copy=False, default=False)

    @api.model_create_multi
    def create(self, vals_list):
        if ('default_sab_planned_from_release' in self.env.context
                or any('sab_planned_from_release' in vals for vals in vals_list)):
            raise AccessError(_('Die Herkunft des Fertigungsauftrags wird durch die technische Freigabe festgelegt.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'sab_planned_from_release' in vals or ('bom_id' in vals and any(
                job.sab_planned_from_release and vals['bom_id'] != job.bom_id.id for job in self)):
            raise AccessError(_('Die Zuordnung eines automatisch eingeplanten Fertigungsauftrags ist geschützt.'))
        return super().write(vals)

    @api.model
    def _sab_plan_cabinet_jobs(self, cabinets):
        """Under order and BOM locks. Never revive cancellations or create a package job."""
        _engineer(self.env)
        if not cabinets:
            return self.browse()
        cabinets.check_access('write')
        order = cabinets.order_id
        order.ensure_one()
        order._sab_lock_bom_order()
        cabinets._sab_lock_technical_boms()
        cabinets.invalidate_recordset(['production_order_ids', 'sab_technical_released_at',
                                       'sab_technical_released_by_id', 'state'])
        order.invalidate_recordset(['state', 'sab_matrix_cabinet_ids', 'sab_bom_ids'])
        if (order.company_id != self.env.company or order.state not in ('sale', 'done')
                or order.sab_purchase_ntg_review or not order.sab_project_id
                or cabinets - _order_matrix_cabinets(order, order.sab_project_id, self.env.company)
                or any(b.state != 'released' or not b.sab_technical_released_at
                       or not b.sab_technical_released_by_id for b in cabinets)):
            raise ValidationError(_('Nur technisch freigegebene Verteiler des bestätigten Hauptauftrags sind zulässig.'))
        existing = self.sudo().search([('bom_id', 'in', cabinets.ids)]).with_env(self.env)
        existing.check_access('read')
        missing = cabinets - existing.bom_id
        if not missing:
            return existing
        missing._sab_assert_material_ready()
        missing._sab_check_technical_content()
        # Use the normal production creation path (ACL, eight steps, uniqueness).
        # Only this private method may supply the read-only origin flag.
        jobs = self.with_context({}, allowed_company_ids=order.company_id.ids, lang=self.env.lang,
                                 mail_create_nosubscribe=True, mail_create_nolog=True)
        reference = order.sab_offer_reference or order.name
        created = super(ProductionFromRelease, jobs).create([{
            'name': 'FA %s / %s' % (reference, bom.cabinet_line_id.description or bom.name),
            'bom_id': bom.id, 'state': 'planned', 'sab_planned_from_release': True,
        } for bom in missing.sorted('id')])
        return existing | created.with_env(self.env)


class CabinetProductionScope(models.Model):
    _inherit = 'sab.project.bom'

    def _sab_production_blocked_bom_ids(self, *, lock=False):
        """Return only blocking BOM ids. Purchasing has no access to personnel or job details."""
        if not self:
            return set()
        env = self.with_context({}, allowed_company_ids=[self.env.company.id], active_test=False).sudo().env
        jobs = env['sab.production.order'].search([('bom_id', 'in', self.ids)])
        if not jobs:
            return set()
        if lock:
            jobs._sab_lock_dispatch_step_parent()
            jobs.invalidate_recordset()
            steps = jobs.step_ids
            steps.flush_recordset()
            try:
                with env.cr.savepoint(flush=False):
                    lock_dispatch_rows(env.cr, 'sab_production_step', steps.ids)
            except (LockNotAvailable, ValueError) as exc:
                raise ValidationError(_('Die Fertigung bearbeitet diesen Verteiler. Bitte neu öffnen.')) from exc
            steps.invalidate_recordset()
        planned = jobs.filtered(lambda job:
            job.sab_planned_from_release and job.state == 'planned'
            and not (job.started_at or job.finished_at or job.sab_dispatch_approved_at
                     or job.sab_dispatch_approved_scope or job.sab_dispatch_draft_generation)
            and job.step_ids and all(step.state == 'pending' and not (
                step.started_at or step.paused_at or step.finished_at) for step in job.step_ids))
        blocked = jobs - planned
        if planned:
            for model in ('sab.time.entry', 'sab.production.document'):
                blocked |= env[model].search([('production_order_id', 'in', planned.ids)]).production_order_id
            blocked |= env['sab.employee.feedback'].search([
                ('production_step_id', 'in', planned.step_ids.ids)]).production_step_id.production_order_id
        return set(blocked.bom_id.ids)


class SaleOrderProductionRecovery(models.Model):
    _inherit = 'sale.order'

    sab_missing_production = fields.Boolean(compute='_compute_sab_missing_production',
        compute_sudo=False, groups='project.group_project_manager')

    @api.depends_context('uid', 'company')
    @api.depends('state', 'company_id', 'sab_purchase_ntg_review', 'sab_bom_cabinet_first',
                 'sab_bom_ids.state', 'sab_bom_ids.production_order_ids', 'sab_bom_ids.sab_technical_released_at')
    def _compute_sab_missing_production(self):
        for order in self:
            order.sab_missing_production = bool(
                order.state in ('sale', 'done') and not order.sab_purchase_ntg_review
                and order.company_id == self.env.company and order.sab_bom_cabinet_first
                and any(b.state == 'released' and b.sab_technical_released_at and not b.production_order_ids
                        for b in order.sab_matrix_cabinet_ids))

    def action_sab_plan_missing_production(self):
        self.ensure_one()
        self.check_access('read')
        _engineer(self.env)
        with self.env.cr.savepoint():
            self._sab_lock_bom_order()
            if (self.company_id != self.env.company or self.sab_purchase_ntg_review
                    or self.state not in ('sale', 'done') or not self.sab_project_id):
                raise ValidationError(_('Bitte den bestätigten Hauptauftrag der aktiven Firma öffnen.'))
            cabinets = _order_matrix_cabinets(self, self.sab_project_id, self.env.company).filtered(
                lambda b: b.state == 'released')
            if not cabinets:
                raise ValidationError(_('Noch keine Einzelstückliste technisch freigegeben.'))
            jobs = self.env['sab.production.order']._sab_plan_cabinet_jobs(cabinets)
        return {'type': 'ir.actions.act_window', 'name': _('Fertigungsaufträge – %s') % self.name,
                'res_model': 'sab.production.order', 'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')], 'target': 'current',
                'domain': [('id', 'in', jobs.ids)],
                'context': {'create': False, 'search_default_open_production': 1}}
