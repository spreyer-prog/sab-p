"""Read-only wall display with separate, explicitly authorized supervisor actions."""
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_cabinet_delivery import (
    _cabinet_history_totals, _cabinet_selection_display,
    _has_unlinked_customer_delivery,
)
from .sab_production_dispatch import dispatch_quantity, dispatch_state


class WallboardVisibility(models.Model):
    """Keep display choices separate from locked jobs, including unplanned cabinets."""
    _name = 'sab.production.wallboard.visibility'
    _description = 'Sichtbarkeit im Fertigungsmonitor'
    _rec_name = 'cabinet_id'

    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    cabinet_id = fields.Many2one('sab.offer.calculation.line', required=True, index=True, ondelete='cascade')
    hidden = fields.Boolean(required=True)
    _unique_cabinet = models.Constraint(
        'UNIQUE(company_id, cabinet_id)', 'Die Anzeige wurde zwischenzeitlich geändert. Bitte aktualisieren.')


class ProductionWallboard(models.Model):
    _inherit = 'sab.production.order'

    @api.model
    def _sab_wallboard_manager(self):
        user = self.env.user
        return user.has_group('base.group_user') and (
            user.has_group('base.group_system') or user.has_group('project.group_project_manager')
            or user.has_group('sab_project.group_sab_wallboard_manager'))

    @api.model
    def sab_wallboard_snapshot(self, hidden=False):
        """Only managers may query hidden rows or see controls for individual jobs."""
        manage = self._sab_wallboard_manager()
        if type(hidden) is not bool or not (manage or (not hidden and self.env.user.has_group('base.group_user')
                and self.env.user.has_group('sab_project.group_sab_production_wallboard'))):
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
            # A single cabinet can be due before the project. Let SQL find
            # those orders without loading the entire production backlog.
            '|', '|', ('sab_project_id.sab_delivery_date', '=', False),
                      ('sab_project_id.sab_delivery_date', '<=', until),
                 ('sab_bom_ids', 'any', [
                     ('bom_scope', '=', 'cabinet'),
                     ('production_order_ids', 'any', [
                         ('state', '!=', 'cancel'), ('delivery_date', '<=', until),
                     ]),
                 ]),
        ])
        Production = env['sab.production.order']
        Move = env['stock.move']
        jobs = Production.search([('order_id', 'in', orders.ids),
                                  ('bom_id.bom_scope', '=', 'cabinet')])
        hidden_ids = set(env['sab.production.wallboard.visibility'].search([
            ('company_id', '=', company.id), ('hidden', '=', True),
            ('cabinet_id.order_id', 'in', orders.ids),
        ]).cabinet_id.ids)
        # Determine production rights in the caller's own environment, never
        # in the elevated read-only projection used for the wall display.
        writable = set(self.browse(jobs.ids)._filtered_access('read')._filtered_access('write').ids) if manage else set()
        controls = {}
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
            unlinked = (order.id in bad_orders or
                        _has_unlinked_customer_delivery(env, order))
            for cabinet in order.sab_calculation_line_ids.filtered(
                    lambda line: line.line_type == 'cabinet'):
                if (cabinet.id in hidden_ids) != hidden:
                    continue
                candidates = by_cabinet[cabinet.id]
                active = [job for job in candidates if job.state != 'cancel']
                review = len(active) > 1 or any(
                    by_job[job.id] for job in candidates if job.state == 'cancel')
                job = active[0] if len(active) == 1 else None
                # Unplanned or ambiguous cabinets keep the project's deadline.
                deadline = job.delivery_date if job else project.sab_delivery_date
                if deadline and deadline > until:
                    continue
                reserved = delivered = available = products = 0
                release = 'unstarted'
                if job:
                    release = dispatch_state(job)
                    # A released cabinet belongs to dispatch, even before a
                    # delivery draft exists. Keep its job in by_cabinet so it
                    # can never reappear as an unplanned cabinet.
                    if release == 'released':
                        continue
                    moves = Move.browse(by_job[job.id])
                    reserved, delivered, available, invalid = _cabinet_history_totals(job, moves, 0)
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
                if manage:
                    can_finish = (not hidden and not uncertain and job and job.id in writable
                                  and job.state in ('planned', 'in_progress'))
                    controls[str(cabinet.id)] = dict(project_id=project.id, finish_id=job.id if can_finish else False)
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
                'until': fields.Date.to_string(until), 'rows': rows, 'can_manage': manage, 'controls': controls}

    @api.model
    def sab_wallboard_set_hidden(self, cabinet_ids, hidden, confirmed=False):
        """Only update exact current rows, never future cabinets of a selected project."""
        if not self._sab_wallboard_manager():
            raise AccessError(_('Keine Berechtigung zum Ändern der Monitoranzeige.'))
        if (confirmed is not True or type(hidden) is not bool or not isinstance(cabinet_ids, list)
                or not cabinet_ids or any(type(key) is not int or key <= 0 for key in cabinet_ids)
                or len(cabinet_ids) != len(set(cabinet_ids))):
            raise ValidationError(_('Bitte Verteiler auswählen und die Änderung bestätigen.'))
        available = self.sab_wallboard_snapshot(hidden=not hidden)['controls']
        if any(str(key) not in available for key in cabinet_ids):
            raise ValidationError(_('Die Auswahl ist nicht mehr aktuell. Bitte den Monitor aktualisieren.'))
        company = self.env.company
        Visibility = self.env['sab.production.wallboard.visibility'].with_context(
            {}, allowed_company_ids=[company.id]).sudo()
        existing = Visibility.search([('company_id', '=', company.id), ('cabinet_id', 'in', cabinet_ids)])
        existing.write({'hidden': hidden})
        missing = set(cabinet_ids) - set(existing.cabinet_id.ids)
        if missing:
            Visibility.create([dict(company_id=company.id, cabinet_id=key, hidden=hidden) for key in sorted(missing)])
        return True

    @api.model
    def sab_wallboard_finish(self, cabinet_id, job_id, confirmed=False):
        if not self._sab_wallboard_manager():
            raise AccessError(_('Keine Berechtigung zur Fertigmeldung.'))
        if (confirmed is not True or type(cabinet_id) is not int or type(job_id) is not int or job_id <= 0
                or self.sab_wallboard_snapshot()['controls'].get(str(cabinet_id), {}).get('finish_id') != job_id):
            raise ValidationError(_('Bitte einen aktuellen, bearbeitbaren Fertigungsauftrag bestätigen.'))
        # Runs all regular ACL, step, timestamp and state checks without sudo.
        return self.browse(job_id).action_mark_done()
