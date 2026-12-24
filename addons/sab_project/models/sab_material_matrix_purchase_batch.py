"""Project purchasing bulk edits: reuse the existing audited package editor."""
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from .sab_bom_material_control import _purchaser, _window
from .sab_material_logic import material_key
from .sab_material_matrix_edit import _matrix_project_change_rows, _render_matrix_change_details
from .sab_material_matrix_costs import render_cabinet_costs
from .sab_sale_order_bom_navigation import _project_matrix_members


def _assert_nonempty_after_removal(selected, projected, members):
    affected = {row['cabinet_id'] for row in selected}
    remaining = {row['cabinet_id'] for row in projected if not row['removed']}
    empty = ['%s / %s' % (order.sab_offer_reference or order.name,
                         cabinet.cabinet_line_id.description or cabinet.name)
             for order, cabinet in members if cabinet.id in affected - remaining]
    if empty:
        raise ValidationError(_('Die letzte Materialposition kann nicht entfernt werden: %s. '
                                'Bitte zuerst verbleibendes Material ergänzen.') % ', '.join(empty))


class ProjectPurchaseGroup(models.Model):
    _inherit = 'sab.bom.material.group'

    def _sab_batch_scope(self):
        _purchaser(self.env)
        self.check_access('read')
        if len(self) < 2 or len(self.bom_id) != len(self) or len(set(self.mapped('material_key'))) != 1:
            raise ValidationError(_('Bitte denselben Artikel in mindestens zwei unterschiedlichen Einkaufspaketen markieren.'))
        project = self.bom_id.project_id
        if len(project) != 1 or any(b.project_id != project for b in self.bom_id):
            raise ValidationError(_('Die Einkaufspakete müssen zum selben Projekt gehören.'))
        project.check_access('read')
        key = self[0].material_key
        if self - project._sab_matrix_project_purchase_groups(key):
            raise ValidationError(_('Die Einkaufsauswahl ist nicht mehr aktuell. Bitte Matrix neu laden.'))
        orders = project._sab_project_matrix_orders()
        members = _project_matrix_members(orders, project, self.env.company)
        for group in self:
            group.bom_id.check_access('write')
            group.line_ids.check_access('read')
            group.bom_id._sab_check_changeable_material(group.line_ids)
        return project, orders, members

    def _sab_batch_snapshot(self):
        project, orders, members = self._sab_batch_scope()
        lines = self.line_ids
        sources = lines.mapped('source_cabinet_line_id')
        sources.check_access('read')
        if (not sources or len(sources) != len(lines)
                or any(not line.source_cabinet_line_id
                       or line.source_cabinet_line_id.bom_id != line.source_cabinet_bom_id
                       for line in lines)
                or set(sources.bom_id.ids) - {cabinet.id for _, cabinet in members}):
            raise ValidationError(_('Die Ursprungszuordnung der Einkaufsauswahl ist unvollständig.'))
        rows = [line._sab_material_row() for line in sources.sorted('id')]
        if any(row['removed'] or row['quantity'] <= 0 or material_key(row) != self[0].material_key for row in rows):
            raise ValidationError(_('Die ausgewählten Einzelstücklisten stimmen nicht mit dem Artikel überein.'))
        Editor = self.env['sab.bom.material.edit']
        fingerprints = {str(group.id): Editor.new({'group_id': group.id})._current_fingerprint()
                        for group in self}
        return project, orders, members, {'orders': sorted(orders.ids), 'groups': sorted(self.ids),
                                          'rows': rows, 'fingerprints': fingerprints}

    def action_sab_matrix_purchase_batch(self):
        project, orders, members, snapshot = self._sab_batch_snapshot()
        wizard = self.env['sab.matrix.purchase.batch']._open(project, self, snapshot)
        return _window(wizard._name, wizard, _('Projektmaterial im Einkauf gemeinsam ändern'),
                       'sab_project.sab_matrix_purchase_batch_form')


class ProjectPurchaseBatch(models.TransientModel):
    _name = 'sab.matrix.purchase.batch'
    _description = 'Projektweite Einkaufs-Sammeländerung'

    project_id = fields.Many2one('project.project', required=True, readonly=True, ondelete='cascade')
    group_ids = fields.Many2many('sab.bom.material.group', readonly=True)
    snapshot = fields.Json(readonly=True)
    operation = fields.Selection([('quantity', 'Menge je Zuordnung ändern'),
                                  ('replace', 'Artikel austauschen'), ('remove', 'Artikel entfernen')],
                                 required=True, default='quantity')
    new_quantity = fields.Float(string='Neue Menge JE ausgewählter Zuordnung', digits=(16, 3))
    product_id = fields.Many2one('product.product', string='Ersatzartikel')
    unit_purchase_price = fields.Float(string='Neuer Netto-EK je Einheit', digits=(16, 4))
    reason = fields.Text(string='Änderungsgrund')
    confirm_allocation = fields.Boolean(string='Alle aufgeführten Schrank-/LV-Zuordnungen und Kosten geprüft')
    applied = fields.Boolean(readonly=True)
    preview_valid = fields.Boolean(compute='_compute_preview', compute_sudo=False)
    cost_preview = fields.Html(string='Projekt-EK-Vorschau', compute='_compute_preview',
                               compute_sudo=False, sanitize=True)

    @api.model
    def _open(self, project, groups, snapshot):
        _purchaser(self.env)
        return super(ProjectPurchaseBatch, self).create({
            'project_id': project.id, 'group_ids': [Command.set(groups.ids)], 'snapshot': snapshot,
            'operation': 'quantity', 'new_quantity': 0.0, 'product_id': False,
            'unit_purchase_price': 0.0, 'reason': False, 'confirm_allocation': False, 'applied': False,
        })

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Die Auswahl wird ausschließlich aus der Projektmaterialmatrix geöffnet.'))

    def write(self, vals):
        _purchaser(self.env)
        if set(vals) - {'operation', 'new_quantity', 'product_id', 'unit_purchase_price', 'reason', 'confirm_allocation'} or any(self.mapped('applied')):
            raise ValidationError(_('Die ursprüngliche Einkaufsauswahl darf nicht verändert werden.'))
        return super().write(vals)

    def _validated_preview(self):
        self.ensure_one()
        source = self._origin
        source.check_access('read')
        project, orders, members, snapshot = source.group_ids._sab_batch_snapshot()
        if project != source.project_id or snapshot != source.snapshot:
            raise ValidationError(_('Material oder Projektumfang wurde geändert. Bitte Matrix neu laden.'))
        if self.operation == 'replace':
            product = self.product_id
            old_ids = {row['odoo_product_id'] for row in snapshot['rows']}
            old = self.env['product.product'].browse(list(old_ids)).exists() if False not in old_ids else self.env['product.product']
            product.check_access('read')
            old.check_access('read')
            if (not product or len(old) != 1 or product == old or not product.active
                    or product.type == 'service' or product.sab_is_montage_time
                    or (product.company_id and product.company_id != self.env.company)
                    or product.uom_id != old.uom_id):
                raise ValidationError(_('Bitte einen anderen zulässigen Materialartikel mit gleicher Einheit wählen.'))
        for order, cabinet in members:
            cabinet.line_ids.check_access('read')
        rows = [row for order, cabinet in members for row in cabinet._sab_material_rows()]
        projected = _matrix_project_change_rows(rows, snapshot['rows'], self.operation,
                                                self.new_quantity, self.unit_purchase_price, self.product_id.id,
                                                self.product_id.display_name if self.product_id else None)
        if self.operation == 'remove':
            _assert_nonempty_after_removal(snapshot['rows'], projected, members)
        columns, refs = [], {}
        for order, cabinet in members:
            columns.append((cabinet.id, '%s / %s' % (order.sab_offer_reference or order.name,
                                                     cabinet.cabinet_line_id.description or cabinet.name)))
            refs[cabinet.id] = tuple(values if known else None for known, values in (
                cabinet._sab_material_baseline_rows(), cabinet._sab_material_technical_rows()))
        def combined(index):
            if all(pair[index] is not None for pair in refs.values()):
                return [row for pair in refs.values() for row in pair[index]]
            return None
        currency = self.env.company.currency_id.name
        return (Markup('<h4>%s</h4>') % _('Projekt vor Änderung')
                + render_cabinet_costs(columns, rows, combined(0), combined(1), refs, currency)
                + Markup('<h4>%s</h4>') % _('Projekt nach Änderung')
                + render_cabinet_costs(columns, projected, combined(0), combined(1), refs, currency)
                + _render_matrix_change_details(columns, projected, snapshot['rows'], refs, currency))

    @api.depends('operation', 'new_quantity', 'product_id', 'unit_purchase_price', 'snapshot', 'applied')
    def _compute_preview(self):
        for wizard in self:
            wizard.preview_valid = False
            wizard.cost_preview = False
            if not wizard._origin.id or wizard.applied:
                continue
            try:
                wizard.cost_preview = wizard._validated_preview()
                wizard.preview_valid = True
            except AccessError:
                wizard.cost_preview = Markup('<p class="text-warning">%s</p>') % _('Die Einkaufsauswahl ist nicht vollständig lesbar.')
            except (ValueError, ValidationError) as error:
                wizard.cost_preview = Markup('<p class="text-warning">%s</p>') % str(error)

    @api.onchange('product_id')
    def _onchange_product(self):
        for wizard in self:
            wizard.unit_purchase_price = wizard.product_id.with_company(self.env.company).standard_price if wizard.product_id else 0.0

    def action_apply(self):
        self.ensure_one()
        _purchaser(self.env)
        self.check_access('write')
        with self.env.cr.savepoint():
            self.env.cr.execute('SELECT id FROM sab_matrix_purchase_batch WHERE id = %s FOR UPDATE', [self.id])
            self.invalidate_recordset()
            if self.applied or not (self.reason or '').strip() or not self.confirm_allocation:
                raise ValidationError(_('Änderungsgrund, ausdrückliche Prüfung und ein offener Dialog sind erforderlich.'))
            groups = self.group_ids
            groups._sab_batch_scope()
            packages = groups.bom_id.sorted(lambda b: (b.order_id.id, b.id))
            for package in packages:
                package._sab_purchase_workflow_order()._sab_lock_bom_order()
            for package in packages:
                package._sab_lock_material_edit()
            try:
                self._validated_preview()
            except ValueError as error:
                raise ValidationError(str(error)) from error
            Editor = self.env['sab.bom.material.edit']
            editors = []
            for group in groups.sorted(lambda g: (g.bom_id.order_id.id, g.bom_id.id)):
                editor = Editor.create({'group_id': group.id, 'reason': self.reason.strip()})
                if editor.expected_fingerprint != self.snapshot['fingerprints'][str(group.id)]:
                    raise ValidationError(_('Material wurde inzwischen geändert. Bitte Matrix neu laden.'))
                if self.operation == 'quantity':
                    values = {'quantity': self.new_quantity}
                elif self.operation == 'replace':
                    values = {'odoo_product_id': self.product_id.id, 'unit_purchase_price': self.unit_purchase_price,
                              'supplier_product_id': False}
                elif self.operation == 'remove':
                    values = {'remove': True}
                else:
                    raise ValidationError(_('Unbekannte Materialaktion.'))
                editor.line_ids.write(values)
                editor.write({'confirm_allocation': True})
                editors.append(editor)
            for editor in editors:
                editor.action_apply()
            super(ProjectPurchaseBatch, self).write({'applied': True})
        return {'type': 'ir.actions.client', 'tag': 'reload'}
