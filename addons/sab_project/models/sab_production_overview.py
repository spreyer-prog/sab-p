"""Read-only cabinet progress for the project manager's offer overview."""
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_procurement_progress import procurement_progress_percent
from .sab_production_cost_review import _material_coverage_differences


def _material_key(line):
    product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
    return product._name, product.id, line.unit


def _cabinet_sources_complete(job, source, requirements):
    """Every mandatory source must have exactly one verified demand of its own."""
    job.order_id.check_access('read')
    source.check_access('read')
    requirements.check_access('read')
    expected = {line.id: line for line in source}
    seen = set()
    for requirement in requirements:
        if not job.order_id._sab_cabinet_requirement_matches_source(job.bom_id, requirement):
            return False
        origin = requirement.bom_line_id.source_cabinet_line_id
        if origin.id not in expected or origin.id in seen:
            return False
        original = expected[origin.id]
        if (_material_key(requirement.bom_line_id) != _material_key(original)
                or not isfinite(requirement.quantity) or not isfinite(original.quantity)
                or abs(requirement.quantity - original.quantity) > 0.000500001):
            return False
        seen.add(origin.id)
    return seen == set(expected)


def _cabinet_progress(source, requirements):
    """Only show a percentage when all mandatory cabinet material is covered by demand."""
    if _material_coverage_differences(
            [(_material_key(line), line.quantity) for line in source],
            [(_material_key(req.bom_line_id), req.quantity) for req in requirements]):
        return None
    total = available = 0.0
    ratios = []
    all_priced = True
    for requirement in requirements:
        # Use the same physical journal as the purchasing dashboard. Reading
        # the prefetched movements avoids a global stock query per article and
        # does not require the project manager to have purchase order rights.
        reserved = issued = 0.0
        movements = requirement.sudo().stock_movement_ids.with_env(requirement.env)
        movements.check_access('read')
        for move in movements:
            if move.movement_type == 'reserve':
                reserved += move.quantity
            elif move.movement_type == 'release':
                reserved -= move.quantity
            elif move.movement_type == 'issue' and move.odoo_bridge_event != 'return_issue':
                issued += move.quantity
        if not all(map(isfinite, (reserved, issued, requirement.unit_purchase_price))):
            return None
        ratio = min(1.0, (max(0.0, reserved) + max(0.0, issued)) / requirement.quantity)
        value = requirement.quantity * max(0.0, requirement.unit_purchase_price)
        ratios.append(ratio)
        all_priced = all_priced and value > 0.0
        total += value
        available += value * ratio
    return procurement_progress_percent(total, available, ratios, all_priced)


class ProductionOverview(models.Model):
    _inherit = 'sab.production.order'

    sab_current_step_label = fields.Char(
        string='Fertigungsschritt', compute='_compute_sab_current_step_label',
        compute_sudo=False, groups='project.group_project_manager')
    sab_material_availability_percent = fields.Float(
        string='Material verfügbar (%)', compute='_compute_sab_material_availability',
        digits=(16, 2), compute_sudo=False, groups='project.group_project_manager')
    sab_material_availability_known = fields.Boolean(
        string='Materialstand bekannt', compute='_compute_sab_material_availability',
        compute_sudo=False, groups='project.group_project_manager')
    sab_material_availability_label = fields.Char(
        string='Material verfügbar', compute='_compute_sab_material_availability',
        compute_sudo=False, groups='project.group_project_manager')

    @api.depends_context('uid', 'lang')
    @api.depends('state', 'step_ids.sequence', 'step_ids.name', 'step_ids.state')
    def _compute_sab_current_step_label(self):
        for job in self:
            if job.state in ('cancel', 'done'):
                job.sab_current_step_label = _('Storniert') if job.state == 'cancel' else _('Fertig')
                continue
            steps = job.step_ids.sorted(lambda step: (step.sequence, step.id))
            working = steps.filtered(lambda step: step.state == 'in_progress')
            paused = steps.filtered(lambda step: step.state == 'paused')
            pending = steps.filtered(lambda step: step.state == 'pending')
            if working:
                label = working[0].name
                if len(working) > 1:
                    label += ' (+%s)' % (len(working) - 1)
            elif paused:
                label = _('Pausiert · %s') % paused[0].name
            elif pending:
                label = _('Geplant · %s') % pending[0].name
            elif steps.filtered(lambda step: step.state == 'done'):
                label = _('Fertigmeldung offen')
            else:
                label = _('Keine Fertigungsschritte')
            job.sab_current_step_label = label

    @api.depends_context('uid', 'company', 'lang')
    @api.depends(
        'order_id', 'project_id', 'bom_id.bom_scope', 'bom_id.line_ids.quantity', 'bom_id.line_ids.optional',
        'bom_id.line_ids.product_id',
        'bom_id.line_ids.sab_material_removed', 'bom_id.line_ids.unit',
        'bom_id.line_ids.odoo_product_id', 'bom_id.line_ids.product_id.odoo_product_id',
        'bom_id.sab_source_package_ids.state', 'bom_id.sab_source_package_ids.bom_scope',
        'bom_id.sab_source_package_ids.purchase_release_state',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.source_cabinet_bom_id',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.order_id',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.project_id',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.bom_line_id.source_cabinet_line_id',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.bom_line_id.product_id',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.state',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.quantity',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.optional',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.unit_purchase_price',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.bom_line_id.unit',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.bom_line_id.odoo_product_id',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.bom_line_id.product_id.odoo_product_id',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.bom_line_id.sab_material_removed',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.stock_movement_ids.movement_type',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.stock_movement_ids.quantity',
        'bom_id.sab_source_package_ids.purchase_requirement_ids.stock_movement_ids.odoo_bridge_event',
    )
    def _compute_sab_material_availability(self):
        # Discover the complete related set, but read it only with the caller's rights.
        packages = self.bom_id.sudo().sab_source_package_ids.filtered(
            lambda bom: bom.bom_scope == 'procurement' and bom.state == 'released'
            and bom.purchase_release_state == 'released')
        grouped = packages.purchase_requirement_ids.filtered(
            lambda req: not req.optional and req.state != 'cancel'
            and not req.bom_line_id.sab_material_removed).grouped('source_cabinet_bom_id')
        by_cabinet = {cabinet.id: rows for cabinet, rows in grouped.items()}
        for job in self:
            bom = job.bom_id
            percent = None
            label = _('Materialbedarf prüfen')
            try:
                bom.check_access('read')
                own_packages = (bom.sudo().sab_source_package_ids & packages).with_env(self.env)
                own_packages.check_access('read')
                requirements = by_cabinet.get(bom.id)
                if bom.bom_scope != 'cabinet':
                    label = _('Kein Verteilerbezug')
                elif not own_packages:
                    label = _('Einkaufsfreigabe offen')
                elif not requirements:
                    label = _('Kein Materialbedarf erfasst')
                else:
                    requirements = requirements.with_env(self.env)
                    requirements.check_access('read')
                    source = bom.sudo().line_ids.with_env(self.env)
                    source.check_access('read')
                    source = source.filtered(lambda line: not line.optional and not line.sab_material_removed)
                    if (all(req.order_id == job.order_id and req.project_id == job.project_id
                            and req.bom_id in own_packages and req.bom_id == req.bom_line_id.bom_id
                            for req in requirements)
                            and _cabinet_sources_complete(job, source, requirements)):
                        percent = _cabinet_progress(source, requirements)
            except AccessError:
                label = _('Materialstand nicht einsehbar')
            except (ValidationError, ValueError, OverflowError):
                pass  # Invalid quantities, missing product identity or source mismatch.
            job.sab_material_availability_known = percent is not None
            job.sab_material_availability_percent = percent or 0.0
            job.sab_material_availability_label = (
                ('%.2f' % percent).rstrip('0').rstrip('.').replace('.', ',') + ' %'
                if percent is not None else label)
