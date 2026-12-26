"""Explicit audited addition of a material article to selected cabinet drafts."""
import math
from decimal import Decimal
from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.fields import Command
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_control import _engineer, _window
from .sab_bom_material_technical_audit import _technical_edit
from .sab_material_matrix_costs import render_cabinet_costs
from .sab_sale_order_bom_navigation import _project_matrix_members

def _matrix_add_amounts(count, quantity, price):
    """Return the same material EK as the persisted BOM, not a quote price."""
    if (count < 1 or not math.isfinite(quantity) or quantity <= 0
            or not math.isfinite(price) or price <= 0):
        return False, 0.0, 0.0
    each = Decimal(str(quantity)) * Decimal(str(price))
    total = each * count
    if not math.isfinite(float(each)) or not math.isfinite(float(total)):
        return False, 0.0, 0.0
    return True, float(each), float(total)


def _matrix_add_product_allowed(product, company):
    return bool(product and company and product.active and product.type != 'service'
                and not product.sab_is_montage_time
                and (not product.company_id or product.company_id == company))


def _matrix_add_unit(env, product, company):
    if not _matrix_add_product_allowed(product, company):
        return None
    return next((name for name, xmlid in (
        ('pcs', 'uom.product_uom_unit'), ('m', 'uom.product_uom_meter'),
        ('kg', 'uom.product_uom_kgm')) if product.uom_id == env.ref(xmlid)), None)


def _matrix_add_suggested_price(env, product, company):
    """Company material cost is only a suggestion; never reuse another article's EK."""
    if not _matrix_add_unit(env, product, company):
        return 0.0
    price = product.with_company(company).standard_price
    return price if math.isfinite(price) and price > 0 else 0.0


def _matrix_add_projected_rows(rows, selected_ids, cabinet_ids, product_id, unit, quantity, price):
    """Project the actual addition without changing any saved allocation or reference."""
    selected = set(selected_ids)
    if (len(selected) != len(selected_ids) or not selected or not selected <= set(cabinet_ids)
            or not product_id or not unit or not _matrix_add_amounts(len(selected), quantity, price)[0]):
        raise ValueError('Keine eindeutige Materialergänzung für die Kostenvorschau.')
    if any(row.get('cabinet_id') in selected and not row.get('removed')
           and row.get('odoo_product_id') == product_id for row in rows):
        raise ValueError('Artikel bereits in mindestens einem ausgewählten Verteiler vorhanden.')
    return list(rows) + [dict(cabinet_id=cid, odoo_product_id=product_id,
        unit=unit, quantity=quantity, unit_purchase_price=price, optional=False, removed=False)
        for cid in sorted(selected)]


def _matrix_add_scope(order, project, company):
    """Resolve the current authorised cabinet membership, without broadening an order scope."""
    if bool(order) == bool(project) or not company:
        raise ValidationError(_('Bitte genau einen Auftrag oder ein Projekt auswählen.'))
    if order:
        order.ensure_one()
        if order.company_id != company:
            raise ValidationError(_('Das Auftragsunternehmen wurde geändert.'))
        orders = order
        cabinets = order.sab_matrix_cabinet_ids.sorted('id')
    else:
        project.ensure_one()
        if project.env.company != company:
            raise ValidationError(_('Bitte das ursprüngliche Unternehmen aktivieren.'))
        orders = project._sab_project_matrix_orders()
        if not orders:
            raise ValidationError(_('Keine sichtbaren bestätigten Aufträge der aktiven Firma.'))
        members = _project_matrix_members(orders, project, company)
        cabinets = project.env['sab.project.bom'].browse([b.id for _, b in members])
    cabinets.check_access('read')
    editable = cabinets.browse()
    for member in orders:
        editable |= member._sab_matrix_editable_cabinets()
    editable = (editable & cabinets).filtered('sab_material_baseline_known')
    return orders, cabinets, editable


def _matrix_add_company(wizard):
    # The order fallback preserves order-only onchanges and older transient
    # records. A project dialog must use its server-captured company.
    return wizard.scope_company_id or wizard.order_id.company_id or wizard._origin.scope_company_id


def _matrix_add_preview_scope(wizard):
    """Use durable cabinet identities for the readonly onchange projection."""
    source = wizard._origin
    requested = wizard.cabinet_ids
    selected = requested._origin
    if not source or not selected or len(selected) != len(requested):
        return None
    source.check_access('read')
    if (source.applied or wizard.order_id._origin != source.order_id
            or wizard.project_id._origin != source.project_id
            or selected - source.available_cabinet_ids):
        return None
    company = _matrix_add_company(source)
    try:
        orders, cabinets, editable = _matrix_add_scope(source.order_id, source.project_id, company)
    except (AccessError, ValidationError):
        return None
    if (source.project_id and sorted(orders.ids) != source.scope_order_ids
            or selected - editable):
        return None
    selected.check_access('read')
    if any((source.source_revisions or {}).get(str(b.id)) != b.sab_material_revision for b in selected):
        return None
    return company, cabinets, selected


class MatrixTechnicalAdd(models.TransientModel):
    _name = 'sab.matrix.technical.add'
    _description = 'Material mehreren technischen Verteilern hinzufügen'

    order_id = fields.Many2one('sale.order', readonly=True, ondelete='cascade')
    project_id = fields.Many2one('project.project', readonly=True, ondelete='cascade')
    scope_company_id = fields.Many2one('res.company', readonly=True, copy=False)
    scope_order_ids = fields.Json(readonly=True, copy=False)
    available_cabinet_ids = fields.Many2many('sab.project.bom', 'sab_matrix_add_available_rel',
        'wizard_id', 'bom_id', readonly=True, string='Bearbeitbare Verteiler')
    cabinet_ids = fields.Many2many('sab.project.bom', 'sab_matrix_add_selected_rel',
        'wizard_id', 'bom_id', string='Ausgewählte Verteiler')
    source_revisions = fields.Json(readonly=True)
    applied = fields.Boolean(readonly=True, copy=False)
    product_id = fields.Many2one('product.product', string='Materialartikel')
    material_uom_id = fields.Many2one(related='product_id.uom_id', string='Materialeinheit', readonly=True)
    material_add_allowed = fields.Boolean(compute='_compute_preview')
    quantity = fields.Float(string='Menge je Verteiler', digits=(16, 3), default=1.0, required=True)
    unit_purchase_price = fields.Float(string='Netto-EK je Einheit', digits=(16, 4), required=True)
    reason = fields.Char(string='Änderungsgrund')
    confirm_add = fields.Boolean(string='Menge und Netto-EK für jeden ausgewählten Verteiler bestätigen')
    preview_known = fields.Boolean(compute='_compute_preview')
    preview_each = fields.Float(string='Zusätzlicher Netto-EK je Verteiler', digits=(16, 4), compute='_compute_preview')
    preview_total = fields.Float(string='Zusätzlicher Netto-EK gesamt', digits=(16, 4), compute='_compute_preview')
    projected_cost_html = fields.Html(string='Kostenvorschau nach Ergänzung',
        compute='_compute_projected_costs', compute_sudo=False, sanitize=True)

    @api.depends('cabinet_ids', 'quantity', 'unit_purchase_price', 'order_id.company_id', 'scope_company_id',
                 'product_id', 'product_id.active', 'product_id.type', 'product_id.company_id',
                 'product_id.sab_is_montage_time', 'product_id.uom_id')
    def _compute_preview(self):
        for wizard in self:
            wizard.material_add_allowed = bool(_matrix_add_unit(
                wizard.env, wizard.product_id, _matrix_add_company(wizard)))
            wizard.preview_known, wizard.preview_each, wizard.preview_total = _matrix_add_amounts(
                len(wizard.cabinet_ids) if wizard.material_add_allowed else 0,
                wizard.quantity, wizard.unit_purchase_price)

    @api.depends('preview_known', 'applied', 'cabinet_ids', 'available_cabinet_ids',
                 'product_id', 'product_id.uom_id', 'quantity', 'unit_purchase_price',
                 'scope_company_id', 'project_id.sab_project_material_matrix_html',
                 'order_id.company_id.currency_id', 'order_id.state', 'order_id.sab_bom_ids',
                 'order_id.sab_bom_ids.state', 'order_id.sab_bom_ids.bom_scope',
                 'order_id.sab_bom_ids.sab_cabinet_first', 'order_id.sab_bom_ids.sab_handover_package_id',
                 'order_id.sab_bom_ids.name', 'order_id.sab_bom_ids.cabinet_line_id.description',
                 'order_id.sab_bom_ids.line_ids', 'order_id.sab_bom_ids.line_ids.quantity',
                 'order_id.sab_bom_ids.line_ids.unit_purchase_price', 'order_id.sab_bom_ids.line_ids.optional',
                 'order_id.sab_bom_ids.line_ids.odoo_product_id', 'order_id.sab_bom_ids.line_ids.product_id.odoo_product_id',
                 'order_id.sab_bom_ids.line_ids.sab_material_removed', 'order_id.sab_bom_ids.sab_material_baseline',
                 'order_id.sab_bom_ids.sab_material_baseline_known', 'order_id.sab_bom_ids.sab_material_release_rows',
                 'order_id.sab_bom_ids.sab_material_release_rows_known', 'order_id.sab_bom_ids.sab_material_revision')
    @api.depends_context('uid', 'company')
    def _compute_projected_costs(self):
        for wizard in self:
            wizard.projected_cost_html = False
            if not wizard.preview_known or wizard.applied:
                continue
            scope = _matrix_add_preview_scope(wizard)
            if scope is None:
                wizard.projected_cost_html = Markup('<p class="text-warning">%s</p>') % _(
                    'Verteilerauswahl nicht mehr aktuell. Bitte Matrix neu laden.')
                continue
            company, cabinets, selected = scope
            cabinets.check_access('read')
            cabinets.line_ids.check_access('read')
            product = wizard.product_id
            product.check_access('read')
            unit = _matrix_add_unit(wizard.env, product, company)
            rows = [r for cabinet in cabinets for r in cabinet._sab_material_rows()]
            try:
                projected = _matrix_add_projected_rows(rows, selected.ids, cabinets.ids,
                    product.id, unit, wizard.quantity, wizard.unit_purchase_price)
                columns = [(b.id, ('%s / %s' % (b.order_id.sab_offer_reference or b.order_id.name,
                            b.cabinet_line_id.description or b.name)) if wizard._origin.project_id
                            else b.cabinet_line_id.description or b.name) for b in cabinets]
                references = {
                    b.id: ((b.sab_material_baseline or []) if b.sab_material_baseline_known else None,
                           (b.sab_material_release_rows or []) if b.sab_material_release_rows_known else None)
                    for b in cabinets}
                offer = ([r for b in cabinets for r in (b.sab_material_baseline or [])]
                         if all(cabinets.mapped('sab_material_baseline_known')) else None)
                technical = ([r for b in cabinets for r in (b.sab_material_release_rows or [])]
                             if all(cabinets.mapped('sab_material_release_rows_known')) else None)
                wizard.projected_cost_html = render_cabinet_costs(columns, projected, offer, technical,
                    references, company.currency_id.name)
            except ValueError as error:
                wizard.projected_cost_html = Markup('<p class="text-warning">%s</p>') % str(error)

    @api.onchange('product_id')
    def _onchange_material_product(self):
        for wizard in self:
            wizard.unit_purchase_price = _matrix_add_suggested_price(
                wizard.env, wizard.product_id, _matrix_add_company(wizard))
            wizard.confirm_add = False

    @api.onchange('cabinet_ids', 'product_id', 'quantity', 'unit_purchase_price', 'reason')
    def _onchange_reset_confirmation(self):
        for wizard in self:
            wizard.confirm_add = False

    @api.model_create_multi
    def create(self, vals_list):
        _engineer(self.env)
        protected = {'available_cabinet_ids', 'source_revisions', 'applied', 'scope_company_id', 'scope_order_ids'}
        if any('default_' + key in self.env.context for key in protected):
            raise ValidationError(_('Der Ausgangsumfang wird serverseitig festgeschrieben.'))
        prepared = []
        for incoming in vals_list:
            order_id, project_id = incoming.get('order_id'), incoming.get('project_id')
            if protected.intersection(incoming) or bool(order_id) == bool(project_id):
                raise ValidationError(_('Bitte genau einen Auftrag oder ein Projekt als Ausgangsumfang angeben.'))
            order = self.env['sale.order'].browse(order_id or []).exists()
            project = self.env['project.project'].browse(project_id or []).exists()
            if (order_id and len(order) != 1) or (project_id and len(project) != 1):
                raise ValidationError(_('Der Ausgangsumfang ist nicht mehr verfügbar.'))
            company = order.company_id if order else self.env.company
            orders, _all_cabinets, cabinets = _matrix_add_scope(order, project, company)
            if not cabinets:
                raise ValidationError(_('Keine bearbeitbare Einzelstückliste mit Angebotsbasis vorhanden.'))
            prepared.append(dict(incoming, order_id=order.id or False, project_id=project.id or False,
                scope_company_id=company.id, scope_order_ids=sorted(orders.ids),
                available_cabinet_ids=[Command.set(cabinets.ids)],
                source_revisions={str(b.id): b.sab_material_revision for b in cabinets}, applied=False))
        return super().create(prepared)

    def write(self, vals):
        if {'order_id', 'project_id', 'scope_company_id', 'scope_order_ids', 'available_cabinet_ids', 'source_revisions', 'applied'}.intersection(vals):
            raise ValidationError(_('Der Ausgangsumfang darf nicht geändert werden.'))
        if self:
            self.check_access('write')
            self.env.cr.execute('SELECT id FROM sab_matrix_technical_add WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(sorted(self.ids))])
            self.invalidate_recordset(['applied', 'product_id', 'unit_purchase_price'])
        if self.filtered('applied'):
            raise ValidationError(_('Diese Materialergänzung wurde bereits ausgeführt.'))
        if self and 'product_id' in vals and 'unit_purchase_price' not in vals:
            # RPC writes must not retain the last article's reviewed price.
            # When the form omits an unchanged numeric suggestion, retain its
            # explicit confirmation only if the new suggestion is identical.
            self.ensure_one()
            product = self.env['product.product'].browse(vals['product_id']).exists()
            if product != self.product_id:
                price = _matrix_add_suggested_price(self.env, product, _matrix_add_company(self))
                vals = dict(vals, unit_purchase_price=price, confirm_add=bool(
                    vals.get('confirm_add') and price > 0 and price == self.unit_purchase_price))
        if ('confirm_add' not in vals and
                {'cabinet_ids', 'product_id', 'quantity', 'unit_purchase_price', 'reason'}.intersection(vals)):
            vals = dict(vals, confirm_add=False)
        return super().write(vals)

    def action_apply(self):
        self.ensure_one()
        _engineer(self.env)
        self.check_access('write')
        with self.env.cr.savepoint():
            self.env.cr.execute('SELECT id FROM sab_matrix_technical_add WHERE id = %s FOR UPDATE', [self.id])
            self.invalidate_recordset()
            if self.applied:
                raise ValidationError(_('Diese Materialergänzung wurde bereits ausgeführt.'))
            company = _matrix_add_company(self)
            orders, _all_cabinets, editable = _matrix_add_scope(self.order_id, self.project_id, company)
            if self.project_id and sorted(orders.ids) != self.scope_order_ids:
                raise ValidationError(_('Projektaufträge wurden zwischenzeitlich geändert. Bitte Matrix neu laden.'))
            # All orders are locked in ascending ID order before cabinet locks.
            orders._sab_lock_bom_order()
            orders.invalidate_recordset(['state', 'sab_matrix_cabinet_ids'])
            selected = self.cabinet_ids
            if not selected or selected - self.available_cabinet_ids or selected - editable:
                raise ValidationError(_('Bitte die betroffenen bearbeitbaren Verteiler ausdrücklich auswählen.'))
            selected._sab_lock_technical_boms()
            selected.invalidate_recordset(['state', 'sab_handover_package_id', 'sab_material_revision', 'sab_material_baseline_known', 'line_ids'])
            current_orders, _all_cabinets, editable = _matrix_add_scope(self.order_id, self.project_id, company)
            if (current_orders != orders or selected - editable
                    or any(not b.sab_material_baseline_known or
                           (self.source_revisions or {}).get(str(b.id)) != b.sab_material_revision for b in selected)):
                raise ValidationError(_('Verteiler wurden zwischenzeitlich geändert. Bitte Matrix neu laden.'))
            product = self.product_id.exists()
            if not product:
                raise ValidationError(_('Bitte einen Materialartikel auswählen.'))
            product.check_access('read')
            if not _matrix_add_product_allowed(product, company):
                raise ValidationError(_('Bitte einen aktiven Materialartikel dieses Unternehmens auswählen.'))
            unit = _matrix_add_unit(self.env, product, company)
            if not unit:
                raise ValidationError(_('Für diese Einheit bitte den Einzelpositionseditor verwenden.'))
            reason = (self.reason or '').strip()
            known, _each, _total = _matrix_add_amounts(len(selected), self.quantity, self.unit_purchase_price)
            if not known or not reason or not self.confirm_add:
                raise ValidationError(_('Bitte Menge, positiven geprüften Netto-EK, Grund und Bestätigung eingeben.'))
            lines = selected.line_ids
            lines.check_access('read')
            lines.invalidate_recordset()
            if lines.filtered(lambda row: not row.sab_material_removed and
                    (row.odoo_product_id or row.product_id.odoo_product_id) == product):
                raise ValidationError(_('Artikel bereits in mindestens einem ausgewählten Verteiler vorhanden. Bitte Menge bearbeiten oder Einzelposition ergänzen.'))
            with _technical_edit(self.env, selected, _('Technik: Material in mehreren Verteilern ergänzt') + ': ' + reason):
                self.env['sab.project.bom.line'].create([{
                    'bom_id': bom.id, 'odoo_product_id': product.id, 'product_id': False,
                    'quantity': self.quantity, 'unit': unit, 'optional': False,
                    'unit_purchase_price': self.unit_purchase_price, 'note': reason,
                } for bom in selected])
            super(MatrixTechnicalAdd, self).write({'applied': True})
        return {'type': 'ir.actions.act_window_close'}


class MatrixTechnicalAddOrder(models.Model):
    _inherit = 'sale.order'

    def action_sab_matrix_add_multiple(self):
        self.ensure_one()
        wizard = self.env['sab.matrix.technical.add'].create({
            'order_id': self.id, 'cabinet_ids': [Command.clear()], 'product_id': False,
            'quantity': 1.0, 'unit_purchase_price': 0.0, 'reason': False, 'confirm_add': False,
        })
        return _window(wizard._name, wizard, _('Material mehreren Verteilern hinzufügen'),
                       'sab_project.sab_matrix_technical_add_form')


class MatrixTechnicalAddProject(models.Model):
    _inherit = 'project.project'

    def action_sab_matrix_add_multiple(self):
        self.ensure_one()
        wizard = self.env['sab.matrix.technical.add'].create({
            'project_id': self.id, 'cabinet_ids': [Command.clear()], 'product_id': False,
            'quantity': 1.0, 'unit_purchase_price': 0.0, 'reason': False, 'confirm_add': False,
        })
        return _window(wizard._name, wizard, _('Material mehreren Projektverteilern hinzufügen'),
                       'sab_project.sab_matrix_technical_add_form')
