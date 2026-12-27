"""Review one cabinet's open demand and hand it to the existing warehouse workflow."""
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_comparison import _table
from .sab_commission_batch import _check_warehouse


class ProductionDispatchMaterial(models.Model):
    _inherit = 'sab.production.order'

    sab_dispatch_material_html = fields.Html(
        string='Offenes Material', compute='_compute_dispatch_material', compute_sudo=False,
        groups='project.group_project_manager')
    sab_dispatch_can_prepare_batch = fields.Boolean(
        compute='_compute_dispatch_material', compute_sudo=False, groups='project.group_project_manager')

    def _sab_check_dispatch_material(self):
        self.ensure_one()
        _check_warehouse(self.env)
        self._sab_check_dispatch_navigation()
        self._sab_check_dispatch_booking()

    def action_sab_dispatch_material(self):
        self._sab_check_dispatch_material()
        return {'type': 'ir.actions.act_window', 'name': _('Material für diesen Verteiler'),
                'res_model': self._name, 'res_id': self.id, 'target': 'new', 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_dispatch_material_form').id, 'form')],
                'context': {'create': False, 'edit': False, 'delete': False}}

    def _sab_dispatch_material_scope(self):
        self._sab_check_dispatch_material()
        try:
            data = self._sab_production_cost_review()
        except (ValueError, OverflowError) as error:
            raise ValidationError(_('Bitte die Materialmengen und Buchungen prüfen.')) from error
        pending = self.env['sab.purchase.requirement'].browse(data['pending_ids'])
        pending._sab_check_bom_source()
        if any(r.source_cabinet_bom_id != self.bom_id or r.order_id != self.order_id
               or r.project_id != self.project_id or r.bom_id.bom_scope != 'procurement'
               or r.optional or r.state == 'cancel' or r.bom_line_id.sab_material_removed
               or (r.source_cabinet_line_id and r.source_cabinet_line_id.bom_id != self.bom_id)
               for r in pending):
            raise ValidationError(_('Die Materialzuordnung zum Verteiler ist nicht eindeutig.'))

        problem = False
        if data['review'] or data['coverage'] or not data['required']:
            problem = _('Bitte Stückliste, Einkaufsbedarf und bisherige Entnahmen abgleichen.')
        elif any(b.state != 'released' or b.purchase_release_state != 'released' for b in pending.bom_id):
            problem = _('Bitte zuerst die Gesamtstückliste und den Einkauf freigeben.')
        elif any(b.sab_prepick_state in ('open', 'review') for b in pending.bom_id):
            problem = _('Bitte zuerst die Vorkommissionierung und offene Bestandsprüfungen abschließen.')
        elif any(not r.odoo_product_id or r.sab_commission_pending_qty <= 1e-9 for r in pending):
            problem = _('Bitte Artikel und offene Entnahmemengen prüfen.')
        elif not pending:
            problem = _('Für diesen Verteiler ist kein Material mehr zu kommissionieren.')

        free = pending.filtered(lambda r: not r.sab_commission_batch_id)
        batches = pending.sab_commission_batch_id
        batches.check_access('read')
        mixed = self.env['sab.commission.batch']
        for batch in batches:
            if batch.company_id != self.env.company or batch.state not in ('draft', 'printed'):
                raise ValidationError(_('Die Kommissionierliste ist nicht mehr aktuell. Bitte neu laden.'))
            # Compare every saved row, including rows outside this cabinet. A
            # partially visible list must never be treated as a single-UV list.
            lines = batch.sudo().line_ids.with_env(self.env)
            lines.check_access('read')
            linked = pending.filtered(lambda r: r.sab_commission_batch_id == batch)
            if (len(lines) != len(linked) or lines.requirement_id != linked
                    or any(line.cabinet_id != self.bom_id or line.project_id != self.project_id for line in lines)):
                mixed |= batch
        pure = batches - mixed
        if not problem and not free and len(pure) != 1:
            problem = _('Bitte die angegebenen Listen unter Lager → Kommissionierung → Kommissionierlisten bearbeiten.')
        # Check the whole remainder, including plan-zero positions. A shortage
        # still permits partial picking. Invalid units or sources require review.
        warning = False
        if pending:
            try:
                warning, _affected = pending._sab_commission_availability(
                    {r.id: r.sab_commission_pending_qty for r in pending})
            except ValidationError as error:
                warning = str(error)
                problem = problem or _('Bitte vor der Entnahme Artikel, Einheit und Lager prüfen.')
        return pending, free, pure, mixed, problem, warning

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('sab_dispatch_state', 'project_id.active', 'bom_id.sab_source_package_ids.purchase_release_state',
                 'bom_id.sab_source_package_ids.sab_prepick_state',
                 'bom_id.sab_source_package_ids.purchase_requirement_ids.sab_commission_batch_id',
                 'bom_id.sab_source_package_ids.purchase_requirement_ids.sab_commission_pending_qty',
                 'bom_id.sab_source_package_ids.purchase_requirement_ids.sab_commission_ready_qty')
    def _compute_dispatch_material(self):
        for job in self:
            job.sab_dispatch_can_prepare_batch = False
            try:
                pending, free, pure, mixed, problem, warning = job._sab_dispatch_material_scope()
                html = Markup('')
                if pending:
                    units = dict(pending._fields['unit']._description_selection(job.env))
                    rows = [((r.odoo_product_id or r.product_id).display_name or r.name,
                             units.get(r.unit, r.unit), _quantity(r.sab_commission_pending_qty),
                             _quantity(r.sab_commission_ready_qty), r.sab_commission_batch_id.name or '–')
                            for r in pending.sorted('sequence')]
                    html += _table([_('Artikel'), _('Einheit'), _('Offen'), _('Reserviert'), _('Liste')], rows)
                    if warning:
                        html += Markup('<div class="alert alert-warning">%s</div>') % Markup('<br/>').join(
                            warning.splitlines())
                if mixed:
                    html += Markup('<p class="text-warning">%s</p>') % _(
                        'Sammellisten mit weiteren Positionen bitte separat unter Lager → Kommissionierung → '
                        'Kommissionierlisten bearbeiten. Betroffene Listen: %s', ', '.join(mixed.mapped('name')))
                if problem:
                    html += Markup('<p>%s</p>') % problem
                elif free:
                    html += Markup('<p>%s</p>') % _(
                        'Nur offene Positionen ohne Liste werden übernommen. Erst nach dem Druck die tatsächlichen '
                        'Entnahmen prüfen und buchen. Restmengen bleiben offen.')
                else:
                    html += Markup('<p>%s</p>') % _('Die vorhandene Liste %s wird wieder geöffnet.', pure.name)
                job.sab_dispatch_material_html = html
                job.sab_dispatch_can_prepare_batch = not problem
            except AccessError:
                job.sab_dispatch_material_html = _('Für diese Materialprüfung fehlen Berechtigungen.')
            except ValidationError as error:
                job.sab_dispatch_material_html = Markup('<p class="text-danger">%s</p>') % str(error)

    def action_sab_dispatch_prepare_batch(self):
        self._sab_check_dispatch_material()
        with self.env.cr.savepoint():
            self._sab_lock_dispatch_booking()
            _pending, free, pure, _mixed, problem, _warning = self._sab_dispatch_material_scope()
            if problem:
                raise ValidationError(problem)
            if free:
                return free.action_sab_prepare_commission_batch()
            pure.ensure_one()._lock({'draft', 'printed'})
            return {'type': 'ir.actions.act_window', 'name': _('Kommissionierliste'),
                    'res_model': pure._name, 'res_id': pure.id, 'view_mode': 'form', 'target': 'current',
                    'views': [(self.env.ref('sab_project.view_sab_commission_batch_form').id, 'form')],
                    'context': {'create': False, 'edit': True}}


def _quantity(value):
    return format(value, '.3f').rstrip('0').rstrip('.').replace('.', ',')
