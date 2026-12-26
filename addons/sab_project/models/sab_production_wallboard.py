"""Read-only production wall display; no stock or production mutations."""
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError

from .sab_cabinet_delivery import (
    _cabinet_history_totals, _cabinet_selection_display,
    _has_unlinked_customer_delivery,
)
from .sab_production_dispatch import dispatch_quantity, dispatch_state


class ProductionWallboard(models.Model):
    _inherit = 'sab.production.order'

    @api.model
    def sab_wallboard_snapshot(self):
        """Fixed, minimal projection for an explicitly authorized internal display."""
        user = self.env.user
        if not (user.has_group('base.group_user') and (
                user.has_group('base.group_system') or
                user.has_group('sab_project.group_sab_production_wallboard'))):
            raise AccessError(_('Keine Berechtigung für den Fertigungsmonitor.'))
        # Resolve the company BEFORE elevation. No caller-supplied domain, ids,
        # fields, or company arguments. The role grants this projection only.
        company = self.env.company
        today = fields.Date.context_today(self)
        until = today + timedelta(days=30)
        env = self.with_context({}, allowed_company_ids=[company.id]).sudo().env
        orders = env['sale.order'].search([
            ('company_id', '=', company.id), ('state', 'in', ('sale', 'done')),
            ('sab_purchase_ntg_review', '=', False),
            ('sab_project_id.active', '=', True),
            '|', ('sab_project_id.company_id', '=', False),
                 ('sab_project_id.company_id', '=', company.id),
            '|', ('sab_project_id.sab_delivery_date', '=', False),
                 ('sab_project_id.sab_delivery_date', '<=', until),
        ])
        Production = env['sab.production.order']
        Move = env['stock.move']
        jobs = Production.search([('order_id', 'in', orders.ids),
                                  ('bom_id.bom_scope', '=', 'cabinet')])
        by_cabinet = defaultdict(list)
        bad_orders = set()
        for job in jobs:
            cabinet = job.bom_id.cabinet_line_id
            if (not cabinet or cabinet.line_type != 'cabinet' or
                    cabinet.order_id != job.order_id or
                    job.project_id != job.order_id.sab_project_id):
                bad_orders.add(job.order_id.id)
            else:
                by_cabinet[cabinet.id].append(job)
        by_job = defaultdict(list)
        for move in Move.search([('sab_dispatch_production_id', 'in', jobs.ids)]):
            by_job[move.sab_dispatch_production_id.id].append(move.id)
        rows = []
        for order in orders:
            project = order.sab_project_id
            deadline = project.sab_delivery_date
            unlinked = (order.id in bad_orders or
                        _has_unlinked_customer_delivery(env, order))
            for cabinet in order.sab_calculation_line_ids.filtered(
                    lambda line: line.line_type == 'cabinet'):
                candidates = by_cabinet[cabinet.id]
                active = [job for job in candidates if job.state != 'cancel']
                review = len(active) > 1 or any(
                    by_job[job.id] for job in candidates if job.state == 'cancel')
                job = active[0] if len(active) == 1 else None
                reserved = delivered = available = products = 0
                release = 'unstarted'
                if job:
                    release = dispatch_state(job)
                    approved = job.sab_dispatch_approved_quantity if release == 'released' else 0
                    moves = Move.browse(by_job[job.id])
                    reserved, delivered, available, invalid = _cabinet_history_totals(job, moves, approved)
                    review = review or invalid
                    products = len(moves.filtered(lambda move: move.state != 'cancel').product_id)
                finished = bool(job and job.state == 'done' and job.finished_at)
                display = _cabinet_selection_display(cabinet.quantity, release, finished,
                    reserved, delivered, available, review, unlinked, products)
                count = dispatch_quantity(cabinet.quantity)
                uncertain = display['review']
                if not uncertain and count == delivered:
                    continue
                status = display['delivery_status']
                if not job and not uncertain:
                    status = _('Fertigungsauftrag fehlt')
                rows.append({
                    'key': cabinet.id,
                    'project': project.sab_project_reference or '',
                    'name': project.name or '',
                    'order': order.sab_offer_reference or order.name or '',
                    'cabinet': cabinet.description or '',
                    'deadline': fields.Date.to_string(deadline) if deadline else '',
                    'due': 'late' if deadline and deadline < today else
                           'today' if deadline == today else 'planned' if deadline else 'missing',
                    'production': {'planned': _('Geplant'), 'in_progress': _('In Fertigung'),
                                   'done': _('Fertig')}.get(job.state, '') if job else _('Nicht angelegt'),
                    'progress': round(job.progress_percent) if job else 0,
                    'ordered': count or None,
                    'delivered': None if uncertain else delivered,
                    'bound': None if uncertain else reserved,
                    'open': None if uncertain else count - delivered,
                    'status': status,
                    'review': uncertain,
                })
        rows.sort(key=lambda row: (not bool(row['deadline']), row['deadline'],
                                   row['project'], row['order'], row['cabinet'], row['key']))
        return {'company': company.name, 'today': fields.Date.to_string(today),
                'until': fields.Date.to_string(until), 'rows': rows}
