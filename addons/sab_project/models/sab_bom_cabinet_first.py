"""Cabinet-first technical review and explicit, selected procurement handover.

The new UI entry point opts an order into this workflow. Historical BOMs are
not migrated, deleted or regenerated; the legacy API remains available only
for orders that have not entered the new flow. No quote prices are written.
"""
import math
from contextvars import ContextVar

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

_FLOW_WRITE = ContextVar('sab_cabinet_first_internal_write', default=False)
_FLOW_RELEASE = ContextVar('sab_cabinet_first_release', default=False)
_META = {'sab_cabinet_first', 'sab_technical_released_at',
         'sab_technical_released_by_id', 'sab_handover_package_id'}


def _positive(value):
    return math.isfinite(value) and value > 0


class SaleOrderCabinetFirst(models.Model):
    _inherit = 'sale.order'

    sab_bom_cabinet_first = fields.Boolean(
        string='Einzelstücklisten vor Einkaufszusammenfassung', readonly=True,
        copy=False, default=False,
        help='Wird durch Einzelstücklisten erzeugen aktiviert; Altstücklisten bleiben erhalten.')

    def write(self, vals):
        if 'sab_bom_cabinet_first' in vals and not _FLOW_WRITE.get():
            raise ValidationError(_('Der Stücklistenablauf wird durch die Stücklistenerzeugung festgelegt.'))
        if vals.get('sab_bom_cabinet_first') is False and self.filtered('sab_bom_cabinet_first'):
            raise ValidationError(_('Der Einzelstücklistenablauf darf nicht zurückgesetzt werden.'))
        return super().write(vals)

    def _sab_lock_bom_order(self):
        # Engineering rights do not imply permission to reprice a sale order.
        self.check_access('read')
        ids = tuple(sorted(self.ids))
        if ids:
            self.env.cr.execute('SELECT id FROM sale_order WHERE id IN %s ORDER BY id FOR UPDATE', [ids])

    def _sab_activate_cabinet_first(self):
        self._sab_lock_bom_order()
        token = _FLOW_WRITE.set(True)
        try:
            self.filtered(lambda o: not o.sab_bom_cabinet_first).write({'sab_bom_cabinet_first': True})
        finally:
            _FLOW_WRITE.reset(token)

    def action_generate_sab_bom(self):
        self.ensure_one()
        if self.sab_bom_cabinet_first:
            return self.action_generate_sab_cabinet_boms()
        # Compatibility for historical API integrations; the UI uses the new
        # action below. Once opted in, this path can no longer regenerate a total.
        return super().action_generate_sab_bom()

    def action_generate_sab_cabinet_boms(self):
        self.ensure_one()
        if self.state not in ('sale', 'done') or not self.sab_project_id:
            raise ValidationError(_('Einzelstücklisten benötigen einen bestätigten Projektauftrag.'))
        if self.sab_calculation_source != 'schematic':
            raise ValidationError(_('Einzelstücklisten entstehen ausschließlich aus einem Schaltplan-Angebot.'))
        self._sab_lock_bom_order()
        self._sab_validate_schematic_lv_basis()
        self.sab_calculation_line_ids._normalize_section_membership()
        self._sab_validate_switchboard_structure()
        cabinets = self.sab_calculation_line_ids.filtered(lambda r: r.line_type == 'cabinet')
        if not cabinets:
            raise ValidationError(_('Bitte mindestens einen abgegrenzten Schaltschrank anlegen.'))
        Bom = self.env['sab.project.bom']
        with self.env.cr.savepoint():
            self._sab_activate_cabinet_first()
            result = Bom.browse()
            for cabinet in cabinets.sorted(key=lambda r: (r.sequence, r.id)):
                existing = Bom.search([('order_id', '=', self.id), ('bom_scope', '=', 'cabinet'),
                                       ('cabinet_line_id', '=', cabinet.id)])
                if len(existing) > 1:
                    raise ValidationError(_('Mehrere Einzelstücklisten für denselben Schrank gefunden. Bitte den Altbestand prüfen.'))
                if existing:
                    # Never overwrite a technical edit, even in draft and even
                    # when the list is temporarily empty during engineering.
                    result |= existing
                    continue
                lines = self.sab_calculation_line_ids.filtered(
                    lambda r: r.line_type == 'item' and r.parent_cabinet_id == cabinet)
                commands = self._sab_bom_values_for_lines(lines)
                if not commands:
                    raise ValidationError(_('Schrank %s enthält keine Materialpositionen.') % cabinet.description)
                token = _FLOW_WRITE.set(True)
                try:
                    result |= Bom.create({
                        'name': 'STL %s / %s' % (self.sab_offer_reference or self.name, cabinet.description),
                        'order_id': self.id, 'project_id': self.sab_project_id.id,
                        'bom_scope': 'cabinet', 'cabinet_line_id': cabinet.id,
                        'sab_cabinet_first': True, 'line_ids': commands,
                    })
                finally:
                    _FLOW_WRITE.reset(token)
        # New engineering drafts open directly in the editable quantity grid.
        # Historical documents and users without engineering rights keep the list.
        if (result and all(result.mapped('sab_cabinet_first'))
                and (self.env.is_superuser() or self.env.user.has_group('project.group_project_manager')
                     or self.env.user.has_group('base.group_system'))):
            return result.action_sab_open_technical_matrix()
        return {'type': 'ir.actions.act_window', 'name': _('Einzelstücklisten'),
                'res_model': 'sab.project.bom', 'view_mode': 'list,form',
                'domain': [('id', 'in', result.ids)], 'target': 'current'}

    def _sab_prepare_or_update_bom(self, scope, cabinet=False, line_commands=None):
        if self.sab_bom_cabinet_first:
            if scope == 'total':
                raise ValidationError(_('Die Gesamtstückliste wird aus ausgewählten freigegebenen Einzelstücklisten erstellt.'))
            if scope == 'cabinet' and cabinet:
                old = self.env['sab.project.bom'].search([
                    ('order_id', '=', self.id), ('bom_scope', '=', 'cabinet'),
                    ('cabinet_line_id', '=', cabinet.id)], limit=1)
                if old:
                    return old
        return super()._sab_prepare_or_update_bom(scope, cabinet, line_commands)

    def action_open_procurement_package_wizard(self):
        self.ensure_one()
        self.check_access('read')
        if (not self.sab_bom_cabinet_first and self.sab_bom_ids
                or self.state not in ('sale', 'done')
                or self.sab_calculation_source != 'schematic'):
            # Keep existing historical BOMs on their original route. Opening
            # the selector must never activate or migrate an order's workflow.
            return super().action_open_procurement_package_wizard()
        action = self.env['sab.project.bom']._sab_selection_action(self)  # role check
        cabinets = self.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet')
        if not cabinets:
            raise ValidationError(_(
                'Für diesen Auftrag wurden noch keine Einzelstücklisten erzeugt. '
                'Bitte zuerst „Einzelstücklisten erzeugen / öffnen“ verwenden. '
                'In der Matrix „Änderungen und Kosten prüfen“ wählen, Verteiler markieren '
                'und mit „Auswahl technisch freigeben“ bestätigen.'
            ))
        available = cabinets.filtered(
            lambda b: b.state == 'released' and not b.sab_handover_package_id)
        if not available:
            drafts = cabinets.filtered(
                lambda b: b.state == 'draft' and not b.sab_handover_package_id)
            if drafts:
                names = ', '.join(drafts.sorted('id')[:5].mapped('name'))
                if len(drafts) > 5:
                    names += ' …'
                raise ValidationError(_(
                    'Noch keine Einzelstückliste ist für die Zusammenfassung freigegeben. '
                    'In technischer Bearbeitung: %s.\n\n'
                    'In der Matrix „Änderungen und Kosten prüfen“ wählen und die Auswahl technisch freigeben. '
                    'In der Einzelansicht steht „Technik abschließen und freigeben“ zur Verfügung.'
                ) % names)
            raise ValidationError(_(
                'Alle vorhandenen Einzelstücklisten sind bereits in einer Gesamtstückliste enthalten. '
                'Bitte über „Stücklisten öffnen“ die bestehende Gesamtstückliste öffnen. '
                'Eine erneute Zusammenfassung derselben Schränke ist nicht zulässig.'
            ))
        return action


class BomCabinetFirst(models.Model):
    _inherit = 'sab.project.bom'

    sab_cabinet_first = fields.Boolean(readonly=True, copy=False, default=False)
    sab_technical_released_at = fields.Datetime(string='Technisch freigegeben am', readonly=True, copy=False)
    sab_technical_released_by_id = fields.Many2one('res.users', string='Technisch freigegeben von', readonly=True, copy=False)
    sab_handover_package_id = fields.Many2one('sab.project.bom', string='Enthalten in Gesamtstückliste',
                                              readonly=True, copy=False, ondelete='restrict', index=True)
    sab_engineering_status = fields.Selection([
        ('editing', 'In technischer Bearbeitung'), ('ready', 'Technisch freigegeben'),
        ('combined', 'Übergabe an Einkauf offen'), ('handed_over', 'An Einkauf übergeben'),
        ('legacy', 'Altbestand / bisheriger Ablauf')], compute='_compute_engineering_status',
        string='Bearbeitungsstand')
    sab_material_summary = fields.Html(string='Material gesamt', compute='_compute_material_summary',
                                       compute_sudo=False, sanitize=True)

    @api.depends('bom_scope', 'state', 'order_id.sab_bom_cabinet_first', 'sab_cabinet_first',
                 'purchase_release_state', 'sab_handover_package_id',
                 'sab_handover_package_id.purchase_release_state')
    def _compute_engineering_status(self):
        for bom in self:
            if bom.bom_scope == 'cabinet':
                package = bom.sab_handover_package_id
                bom.sab_engineering_status = ('handed_over' if package.purchase_release_state == 'released'
                    else 'combined' if package else 'ready' if bom.state == 'released' else 'editing')
            elif bom.bom_scope == 'procurement':
                bom.sab_engineering_status = 'handed_over' if bom.purchase_release_state == 'released' else 'combined'
            else:
                bom.sab_engineering_status = 'legacy'

    @api.depends('bom_scope', 'sab_cabinet_first', 'line_ids', 'line_ids.product_id',
                 'line_ids.product_id.odoo_product_id', 'line_ids.odoo_product_id', 'line_ids.quantity',
                 'line_ids.unit', 'line_ids.optional', 'line_ids.sab_material_removed',
                 'line_ids.unit_purchase_price', 'line_ids.sab_lv_position', 'line_ids.note',
                 'line_ids.sab_bmk', 'line_ids.source_cabinet_line_id.sab_bmk',
                 'line_ids.source_cabinet_bom_id', 'source_cabinet_bom_ids',
                 'source_cabinet_bom_ids.name', 'source_cabinet_bom_ids.cabinet_line_id.description',
                 'source_cabinet_bom_ids.sab_material_baseline', 'source_cabinet_bom_ids.sab_material_baseline_known',
                 'source_cabinet_bom_ids.sab_material_release_rows', 'source_cabinet_bom_ids.sab_material_release_rows_known',
                 'line_ids.odoo_product_id.default_code',
                 'line_ids.odoo_product_id.product_tmpl_id.sab_purchase_signal',
                 'line_ids.odoo_product_id.product_tmpl_id.sab_purchase_max_quantity',
                 'line_ids.odoo_product_id.product_tmpl_id.uom_id.name',
                 'line_ids.product_id.odoo_product_id.product_tmpl_id.sab_purchase_signal',
                 'line_ids.product_id.odoo_product_id.product_tmpl_id.sab_purchase_max_quantity',
                 'line_ids.product_id.odoo_product_id.product_tmpl_id.uom_id.name',
                 'line_ids.odoo_product_id.sab_manufacturer_article_number',
                 'line_ids.product_id.manufacturer_article_number',
                 'line_ids.product_id.odoo_product_id.default_code',
                 'line_ids.product_id.odoo_product_id.sab_manufacturer_article_number',
                 'line_ids.supplier_product_id.supplier_id.name',
                 'line_ids.source_cabinet_line_id',
                 'purchase_release_state',
                 'purchase_requirement_ids',
                 'purchase_requirement_ids.state',
                 'purchase_requirement_ids.quantity',
                 'purchase_requirement_ids.shortage_quantity',
                 'purchase_requirement_ids.sab_native_quantity_issue',
                 'purchase_requirement_ids.supplier_id.name',
                 'purchase_requirement_ids.odoo_purchase_line_id',
                 'purchase_requirement_ids.unit',
                 'purchase_requirement_ids.odoo_product_id',
                 'purchase_requirement_ids.odoo_purchase_line_id.sab_purchase_requirement_id',
                 'purchase_requirement_ids.odoo_purchase_line_id.display_type',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_id',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_uom_id',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_uom_id.factor',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_uom_id.relative_uom_id',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_id.uom_id',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_id.uom_id.factor',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_id.uom_id.relative_uom_id',
                 'purchase_requirement_ids.odoo_purchase_line_id.date_planned',
                 'purchase_requirement_ids.odoo_purchase_line_id.order_id.name',
                 'purchase_requirement_ids.odoo_purchase_line_id.order_id.state',
                 'purchase_requirement_ids.purchase_order_line_id',
                 'purchase_requirement_ids.purchase_order_line_id.expected_delivery_date',
                 'purchase_requirement_ids.purchase_order_line_id.order_id.name',
                 'purchase_requirement_ids.purchase_order_line_id.order_id.state')
    @api.depends_context('uid', 'company')
    def _compute_material_summary(self):
        from .sab_material_matrix import render_matrix
        from .sab_material_matrix_costs import render_cabinet_costs
        from .sab_material_matrix_article_costs import render_article_cabinet_costs
        from .sab_material_matrix_procurement import collect_procurement_details
        for bom in self:
            if not (bom.bom_scope == 'procurement' and bom.sab_cabinet_first):
                buckets = {}
                for line in bom.line_ids:
                    product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
                    key = (product._name, product.id, line.unit, line.optional)
                    if key not in buckets:
                        buckets[key] = [product.display_name, line.unit, line.optional, 0.0]
                    buckets[key][3] += line.quantity
                rows = [Markup('<tr><td>%s</td><td>%s</td><td>%s</td><td class="text-end">%s</td></tr>') %
                        (label, unit, _('Optional') if optional else '', '%g' % qty)
                        for label, unit, optional, qty in buckets.values()]
                bom.sab_material_summary = (Markup('<table class="table table-sm"><thead><tr><th>Produkt</th>'
                    '<th>Einheit</th><th>Optional</th><th>Menge gesamt</th></tr></thead><tbody>')
                    + Markup('').join(rows) + Markup('</tbody></table>')) if rows else False
                continue
            cabinets = bom.source_cabinet_bom_ids.sorted('id')
            cabinets.check_access('read')
            bom.line_ids.check_access('read')
            columns = [(b.id, b.cabinet_line_id.description or b.name) for b in cabinets]
            offer_known, offer = bom._sab_material_baseline_rows()
            tech_known, tech = bom._sab_material_technical_rows()
            try:
                rows = bom._sab_material_rows()
                offer = offer if offer_known else None
                tech = tech if tech_known else None
                procurement = collect_procurement_details(bom.line_ids, bom.line_ids)
                bom.sab_material_summary = render_matrix(
                    columns, rows, offer, tech, bom.sab_material_currency_id.name,
                    procurement=procurement,
                    purchase_edit=bom.state == 'released' and (
                        self.env.is_superuser() or self.env.user.has_group('base.group_system')
                        or self.env.user.has_group('sab_project.group_sab_purchasing')))
                references = {
                    b.id: ((b.sab_material_baseline or []) if b.sab_material_baseline_known else None,
                           (b.sab_material_release_rows or []) if b.sab_material_release_rows_known else None)
                    for b in cabinets}
                bom.sab_material_summary += render_cabinet_costs(
                    columns, rows, offer, tech, references, bom.sab_material_currency_id.name)
                bom.sab_material_summary += render_article_cabinet_costs(
                    columns, rows, offer, tech, references, bom.sab_material_currency_id.name)
            except ValueError as exc:
                bom.sab_material_summary = Markup('<p class="text-warning">%s</p>') % str(exc)

    def _sab_lock_technical_boms(self):
        managed = self.filtered(lambda b: b.sab_cabinet_first
            or b._sab_purchase_workflow_order().sab_bom_cabinet_first)
        if managed:
            managed.check_access('write')
            for bom in managed.sorted(lambda b: (b.order_id.id, b.id)):
                bom._sab_purchase_workflow_order()._sab_lock_bom_order()
            self.env.cr.execute('SELECT id FROM sab_project_bom WHERE id IN %s ORDER BY id FOR UPDATE',
                                [tuple(sorted(managed.ids))])
            managed.invalidate_recordset(['state', 'sab_handover_package_id'])
        return True

    def _sab_internal_write(self, values):
        token = _FLOW_WRITE.set(True)
        try:
            return self.write(values)
        finally:
            _FLOW_WRITE.reset(token)

    def _sab_released_bom_allowed_fields(self):
        return super()._sab_released_bom_allowed_fields() | _META

    def _sab_check_technical_content(self):
        for bom in self:
            if not bom.line_ids:
                raise ValidationError(_('Eine leere Einzelstückliste kann nicht freigegeben werden.'))
            for row in bom.line_ids:
                if not _positive(row.quantity):
                    raise ValidationError(_('Vor Freigabe müssen alle Mengen endlich und größer als null sein.'))
                if not (row.product_id or row.odoo_product_id):
                    raise ValidationError(_('Jede Stücklistenposition benötigt ein Produkt.'))

    @api.model_create_multi
    def create(self, vals_list):
        if not _FLOW_WRITE.get() and any(_META.intersection(v) for v in vals_list):
            raise ValidationError(_('Technische Freigabedaten werden nur durch den Stücklistenablauf gesetzt.'))
        if not _FLOW_RELEASE.get():
            for vals in vals_list:
                order = self.env['sale.order'].browse(vals.get('order_id')).exists()
                if order.sab_bom_cabinet_first and vals.get('state') == 'released':
                    raise ValidationError(_('Bitte die Stückliste über den technischen Freigabeknopf freigeben.'))
        return super().create(vals_list)

    def write(self, vals):
        if _META.intersection(vals) and not _FLOW_WRITE.get():
            raise ValidationError(_('Freigabe- und Übergabedaten dürfen nicht manuell geändert werden.'))
        if vals.get('state') == 'released':
            pending = self.filtered(lambda b: b.order_id.sab_bom_cabinet_first and b.state != 'released')
            if pending and not _FLOW_RELEASE.get():
                raise ValidationError(_('Bitte die Stückliste über den technischen Freigabeknopf freigeben.'))
            self.filtered(lambda b: b.bom_scope == 'cabinet' and b.order_id.sab_bom_cabinet_first)._sab_check_technical_content()
            # In the new workflow, even a historic total is not a shortcut for
            # silently approving cabinet lists that nobody has checked.
            for total in self.filtered(lambda b: b.bom_scope == 'total' and b.order_id.sab_bom_cabinet_first):
                if total.order_id.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet' and b.state != 'released'):
                    raise ValidationError(_('Bitte jede Einzelstückliste separat technisch freigeben.'))
        if {'bom_scope', 'cabinet_line_id', 'order_id', 'project_id'}.intersection(vals):
            for bom in self.filtered(lambda b: b.sab_cabinet_first or b.order_id.sab_bom_cabinet_first):
                for key in ('cabinet_line_id', 'order_id', 'project_id'):
                    if key in vals and (vals[key] or False) != (bom[key].id or False):
                        raise ValidationError(_('Eine technische Einzelstückliste darf nicht einem anderen Schrank zugeordnet werden.'))
                if 'bom_scope' in vals and vals['bom_scope'] != bom.bom_scope:
                    raise ValidationError(_('Die Stücklistenart darf in diesem Ablauf nicht geändert werden.'))
        return super().write(vals)

    def action_release(self):
        self.check_access('write')
        self.mapped('order_id')._sab_lock_bom_order()
        self._sab_lock_technical_boms()
        # Pre-validate the whole batch before any release can run.
        cabinets = self.filtered(lambda b: b.bom_scope == 'cabinet' and b.state != 'released')
        cabinets.filtered(lambda b: b.order_id.sab_bom_cabinet_first)._sab_check_technical_content()
        for total in self.filtered(lambda b: b.bom_scope == 'total' and b.order_id.sab_bom_cabinet_first):
            if total.order_id.sab_bom_ids.filtered(lambda b: b.bom_scope == 'cabinet' and b.state != 'released'):
                raise ValidationError(_('Eine Gesamtfreigabe ersetzt nicht die technische Einzelprüfung.'))
        token = _FLOW_RELEASE.set(True)
        try:
            result = super().action_release()
        finally:
            _FLOW_RELEASE.reset(token)
        if cabinets:
            cabinets._sab_internal_write({'sab_technical_released_at': fields.Datetime.now(),
                                           'sab_technical_released_by_id': self.env.user.id})
            for bom in cabinets:
                bom.message_post(body=_('Einzelstückliste technisch geprüft und zur Bestellung freigegeben.'))
        return result

    def action_combine_released_cabinets(self):
        if not self:
            raise ValidationError(_('Bitte die freigegebenen Einzelstücklisten markieren.'))
        orders = self.mapped('order_id')
        if len(orders) != 1:
            raise ValidationError(_('Bitte nur Einzelstücklisten desselben Auftrags auswählen.'))
        self._sab_validate_selection(orders)
        return self._sab_selection_action(orders, selected=self)

    @api.model
    def _sab_selection_action(self, order, selected=None):
        if not (self.env.is_superuser() or self.env.user.has_group('project.group_project_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Nur Projektleitung oder Administration darf die Einkaufszusammenfassung erstellen.'))
        return {'type': 'ir.actions.act_window', 'name': _('Freigegebene Einzelstücklisten zusammenfassen'),
                'res_model': 'sab.procurement.package.wizard', 'view_mode': 'form', 'target': 'new',
                'context': {'default_order_id': order.id, 'default_sab_cabinet_first': True,
                            'default_cabinet_bom_ids': [Command.set(selected.ids if selected else [])]}}

    def _sab_validate_selection(self, order):
        self.check_access('read')
        if not self:
            raise ValidationError(_('Bitte mindestens eine freigegebene Einzelstückliste auswählen.'))
        if self.filtered(lambda b: b.bom_scope != 'cabinet' or b.state != 'released'
                         or b.order_id != order or b.project_id != order.sab_project_id):
            raise ValidationError(_('Nur technisch freigegebene Einzelstücklisten desselben Auftrags sind zulässig.'))
        self._sab_check_technical_content()
        existing = self.env['sab.project.bom'].search([
            ('bom_scope', '=', 'procurement'), ('source_cabinet_bom_ids', 'in', self.ids)])
        if existing or self.filtered('sab_handover_package_id'):
            raise ValidationError(_('Mindestens ein ausgewählter Schrank ist bereits in einer Gesamtstückliste enthalten. Keine doppelte Bestellung.'))

    def action_open_procurement_package_from_bom(self):
        self.ensure_one()
        if self.bom_scope == 'cabinet':
            return self.action_combine_released_cabinets()
        if self.order_id.sab_bom_cabinet_first and self.bom_scope == 'total':
            return self._sab_selection_action(self.order_id)
        return super().action_open_procurement_package_from_bom()

    def _sab_push_to_procurement_workspace(self):
        # The old release chain pushes every procurement package immediately.
        # New summaries wait for explicit handover; old packages stay unchanged.
        eligible = self.filtered(lambda b: not b.sab_cabinet_first
                                 or b.purchase_release_state == 'released')
        if not eligible:
            return True
        return super(BomCabinetFirst, eligible)._sab_push_to_procurement_workspace()

    def action_open_procurement_workspace(self):
        self.ensure_one()
        if self.sab_cabinet_first and self.purchase_release_state != 'released':
            raise ValidationError(_('Bitte die Gesamtstückliste zuerst ausdrücklich an den Einkauf freigeben.'))
        return super().action_open_procurement_workspace()

    def _sab_purchase_workflow_order(self):
        """Internal access to the linked order for the purchase workflow only."""
        self.ensure_one()
        (self._origin or self).check_access('read')
        order = self.order_id
        if self.env.is_superuser():
            return order
        if not (self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sab_project.group_sab_purchase_approver')
                or self.env.user.has_group('sab_project.group_sab_purchasing')):
            return order
        company_ids = self.env.companies.ids
        order = order.sudo()
        if order.company_id.id not in company_ids:
            raise AccessError(_('Der Auftrag gehört nicht zu einem aktiven Unternehmen.'))
        return order

    def action_release_for_purchase(self):
        self.ensure_one()
        if self.bom_scope == 'total' and self._sab_purchase_workflow_order().sab_bom_cabinet_first:
            raise ValidationError(_('Bitte zuerst ausgewählte freigegebene Einzelstücklisten zu einer Gesamtstückliste für den Einkauf zusammenfassen.'))
        if self.sab_cabinet_first and self.bom_scope == 'procurement':
            if self.source_cabinet_bom_ids.filtered(lambda b: b.state != 'released'):
                raise ValidationError(_('Alle enthaltenen Einzelstücklisten müssen technisch freigegeben sein.'))
        return super().action_release_for_purchase()

    def action_generate_purchase_requirements(self):
        if self.filtered(lambda b: b.bom_scope == 'total' and b._sab_purchase_workflow_order().sab_bom_cabinet_first):
            raise ValidationError(_('Einkaufsbedarf entsteht in diesem Ablauf nur aus der ausgewählten Einkaufs-Gesamtstückliste.'))
        return super().action_generate_purchase_requirements()


class CabinetFirstPackageWizard(models.TransientModel):
    _inherit = 'sab.procurement.package.wizard'

    sab_cabinet_first = fields.Boolean(default=False, readonly=True)

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        order = self.env['sale.order'].browse(result.get('order_id')).exists()
        if self.env.context.get('default_sab_cabinet_first') or order.sab_bom_cabinet_first:
            result.update(sab_cabinet_first=True, require_individual_cabinet_release=True)
            # Respect explicit marked rows; never silently add other green lists.
            result['cabinet_bom_ids'] = self.env.context.get('default_cabinet_bom_ids', [Command.clear()])
        return result

    def action_create_procurement_package(self):
        self.ensure_one()
        if not (self.sab_cabinet_first or self.order_id.sab_bom_cabinet_first):
            return super().action_create_procurement_package()
        order = self.order_id
        self.env['sab.project.bom']._sab_selection_action(order)  # role check
        if order.state not in ('sale', 'done') or order.sab_calculation_source != 'schematic':
            raise ValidationError(_('Die Einkaufszusammenfassung benötigt einen bestätigten Schaltplan-Auftrag.'))
        cabinets = self.cabinet_bom_ids.sorted('id')
        order._sab_lock_bom_order()
        cabinets.check_access('write')
        if cabinets:
            self.env.cr.execute('SELECT id FROM sab_project_bom WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(cabinets.ids)])
            cabinets.invalidate_recordset(['state', 'sab_handover_package_id'])
        cabinets._sab_validate_selection(order)
        with self.env.cr.savepoint():
            order._sab_activate_cabinet_first()
            reference = self.env['ir.sequence'].next_by_code('sab.procurement.request')
            if not reference:
                raise ValidationError(_('Die Materialanforderungsnummer konnte nicht erzeugt werden.'))
            values = []
            for cabinet in cabinets:
                for line in cabinet.line_ids.filtered(lambda l: not l.sab_material_removed).sorted(key=lambda r: (r.sequence, r.id)):
                    values.append(Command.create({
                        'sequence': (len(values) + 1) * 10,
                        'product_id': line.product_id.id or False,
                        'odoo_product_id': line.odoo_product_id.id or False,
                        'quantity': line.quantity, 'unit': line.unit, 'optional': line.optional,
                        'supplier_product_id': line.supplier_product_id.id or False,
                        'unit_purchase_price': line.unit_purchase_price, 'note': line.note,
                        'source_cabinet_bom_id': cabinet.id, 'source_cabinet_line_id': line.id,
                    }))
            token = _FLOW_WRITE.set(True)
            try:
                package = self.env['sab.project.bom'].create({
                    'name': '%s / GESAMT – %s' % (reference, ', '.join(cabinets.mapped('name'))),
                    'procurement_reference': reference, 'order_id': order.id,
                    'project_id': order.sab_project_id.id, 'bom_scope': 'procurement',
                    'sab_cabinet_first': True, 'source_cabinet_bom_ids': [Command.set(cabinets.ids)],
                    'note': self.note,
                })
                # Persist the source-cabinet M2M before creating any O2M rows.
                # A nested create may validate rows before the M2M is present.
                # Keep the existing source constraint; both operations remain
                # inside this savepoint, so a failed row rolls back the header.
                package.write({'line_ids': values})
                # Source-row update also provides concurrency conflict detection
                # under repeatable-read; no two sessions can claim one cabinet.
                cabinets.write({'sab_handover_package_id': package.id})
            finally:
                _FLOW_WRITE.reset(token)
            package.action_release()
        return {'type': 'ir.actions.act_window', 'name': _('Gesamtstückliste für Einkauf'),
                'res_model': 'sab.project.bom', 'res_id': package.id,
                'views': [(self.env.ref('sab_project.view_sab_technical_bom_form').id, 'form')],
                'view_mode': 'form', 'target': 'current'}


class TechnicalBomLine(models.Model):
    _inherit = 'sab.project.bom.line'

    def _sab_technical_supplier_values(self, values):
        """Use a selected supplier's price without replacing explicit costs.

        Product identity comes from the pending change first, then the current
        line. A shared native product is the authoritative identity when it is
        present; a legacy supplier link cannot excuse a different native part.
        """
        vals = dict(values)
        if not vals.get('supplier_product_id'):
            return vals
        supplier = self.env['sab.supplier.product'].browse(vals['supplier_product_id']).exists()
        native = (self.env['product.product'].browse(vals.get('odoo_product_id')).exists()
                  if 'odoo_product_id' in vals else self.odoo_product_id)
        legacy = (self.env['sab.product'].browse(vals.get('product_id')).exists()
                  if 'product_id' in vals else self.product_id)
        native = native or legacy.odoo_product_id
        supplier_native = supplier.odoo_product_id or supplier.product_id.odoo_product_id
        matches = bool(supplier and (
            supplier_native == native if native else legacy and supplier.product_id == legacy))
        if not matches:
            raise ValidationError(_('Der Lieferantenartikel gehört nicht zum ausgewählten Materialprodukt.'))
        vals.setdefault('unit_purchase_price', supplier.net_purchase_price)
        return vals

    def _sab_new_product_values(self, values, bom=None):
        """Keep native/legacy identities consistent when engineering swaps parts."""
        vals = dict(values)
        default_price = None
        if vals.get('product_id'):
            product = self.env['sab.product'].browse(vals['product_id']).exists()
            vals['odoo_product_id'] = product.odoo_product_id.id or False
            default_price = product.calculated_purchase_price
            vals.setdefault('supplier_product_id', False)
        elif vals.get('odoo_product_id'):
            product = self.env['product.product'].browse(vals['odoo_product_id']).exists()
            vals['product_id'] = False
            effective_bom = bom or self.bom_id
            company = effective_bom._sab_purchase_workflow_order().company_id if effective_bom else False
            default_price = product.with_company(company).standard_price if company else product.standard_price
            vals.setdefault('supplier_product_id', False)
        # A supplied material/supplier pair takes its net supplier EK before a
        # catalog fallback. Explicit offer snapshot, zero and negotiated prices
        # are preserved because neither step overwrites an existing price key.
        vals = self._sab_technical_supplier_values(vals)
        if default_price is not None:
            vals.setdefault('unit_purchase_price', default_price)
        return vals

    @api.onchange('product_id')
    def _onchange_technical_legacy_product(self):
        if (self.bom_id.bom_scope == 'cabinet' and self.bom_id.state == 'draft'
                and self.bom_id.order_id.sab_bom_cabinet_first and self.product_id):
            self.update(self._sab_new_product_values({'product_id': self.product_id.id}))

    @api.onchange('odoo_product_id')
    def _onchange_technical_native_product(self):
        if (self.bom_id.bom_scope == 'cabinet' and self.bom_id.state == 'draft'
                and self.bom_id.order_id.sab_bom_cabinet_first
                and self.odoo_product_id and self.product_id.odoo_product_id != self.odoo_product_id):
            self.update(self._sab_new_product_values({'odoo_product_id': self.odoo_product_id.id}))

    @api.onchange('supplier_product_id')
    def _onchange_technical_supplier(self):
        for line in self:
            bom = line.bom_id
            if (bom.bom_scope == 'cabinet' and bom.state == 'draft'
                    and bom.order_id.sab_bom_cabinet_first and line.supplier_product_id):
                line.update(line._sab_technical_supplier_values({
                    'supplier_product_id': line.supplier_product_id.id}))

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        self.env['sab.project.bom'].browse([v['bom_id'] for v in vals_list if v.get('bom_id')])._sab_lock_technical_boms()
        for vals in vals_list:
            bom = self.env['sab.project.bom'].browse(vals.get('bom_id')).exists()
            if bom.bom_scope == 'cabinet' and bom.state == 'draft' and bom.order_id.sab_bom_cabinet_first:
                vals = self._sab_new_product_values(vals, bom=bom)
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        target = self.env['sab.project.bom'].browse(vals.get('bom_id')).exists() if 'bom_id' in vals else self.env['sab.project.bom']
        (self.mapped('bom_id') | target)._sab_lock_technical_boms()
        if target.state == 'released':
            raise ValidationError(_('Positionen dürfen nicht in eine freigegebene Stückliste verschoben werden.'))
        if {'product_id', 'odoo_product_id', 'supplier_product_id'}.intersection(vals):
            for line in self:
                current = dict(vals)
                bom = target or line.bom_id
                if bom.bom_scope == 'cabinet' and bom.state == 'draft' and bom.order_id.sab_bom_cabinet_first:
                    old_sab, old_native = line.product_id.id, line.odoo_product_id.id
                    if ('odoo_product_id' in vals and vals['odoo_product_id'] != old_native
                            and not vals.get('product_id')):
                        current['product_id'] = False
                    if ('product_id' in current and current['product_id'] != old_sab
                            or 'odoo_product_id' in current and current['odoo_product_id'] != old_native):
                        current = line._sab_new_product_values(current, bom=bom)
                    if ('supplier_product_id' in vals
                            and vals['supplier_product_id'] != line.supplier_product_id.id):
                        current = line._sab_technical_supplier_values(current)
                super(TechnicalBomLine, line).write(current)
            return True
        return super().write(vals)

    def unlink(self):
        self.mapped('bom_id')._sab_lock_technical_boms()
        return super().unlink()
