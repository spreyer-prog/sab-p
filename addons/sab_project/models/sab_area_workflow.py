"""One handover boundary for planning, procurement, and goods receipt."""
from math import isfinite

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_odoo_purchase_project_status import (
    _readable_native_purchase_order, _verified_native_requirement_quantities,
)


def _worklist_scope_issue_ids(expected, actual):
    """One active purchasing requirement must cover each active mandatory BOM line."""
    source = dict(expected)
    demand = {}
    for line_id, quantity in actual:
        demand.setdefault(line_id, []).append(quantity)
    issues = set(source) ^ set(demand)
    for line_id in set(source) & set(demand):
        quantity = source[line_id]
        amounts = demand[line_id]
        if (len(amounts) != 1 or not isfinite(quantity) or quantity <= 0
                or not isfinite(amounts[0]) or amounts[0] <= 0
                or abs(quantity - amounts[0]) > 0.000500001):
            issues.add(line_id)
    return issues


class MaterialHandover(models.Model):
    _inherit = 'sab.project.bom'

    # The reverse relation also covers packages created by the original wizard.
    sab_source_package_ids = fields.Many2many(
        'sab.project.bom', 'sab_procurement_package_cabinet_rel',
        'cabinet_bom_id', 'package_bom_id', readonly=True, copy=False,
        string='Zugehörige Beschaffungspakete')
    sab_handed_over = fields.Boolean(
        string='An Einkauf übergeben', compute='_compute_sab_handed_over',
        store=True, index=True, copy=False)
    sab_buy_scope_issue_count = fields.Integer(
        string='Stücklisten-/Bedarfsabweichungen',
        compute='_compute_sab_buy_scope_issue_count', store=True, copy=False)
    sab_worklist_issue_line_ids = fields.Many2many(
        'sab.project.bom.line', 'sab_worklist_issue_bom_line_rel', 'bom_id', 'line_id',
        string='Betroffene Stücklistenpositionen', compute='_compute_sab_worklist_issue_records',
        groups='sab_project.group_sab_purchasing,sab_project.group_sab_purchase_approver,base.group_system')
    sab_worklist_issue_requirement_ids = fields.Many2many(
        'sab.purchase.requirement', 'sab_worklist_issue_bom_req_rel', 'bom_id', 'requirement_id',
        string='Betroffene Einkaufsbedarfe', compute='_compute_sab_worklist_issue_records',
        groups='sab_project.group_sab_purchasing,sab_project.group_sab_purchase_approver,base.group_system')
    sab_buy_done = fields.Boolean(
        string='Einkaufsbedarf gedeckt', compute='_compute_sab_buy_done', store=True, copy=False)
    sab_order_overview = fields.Char(
        string='Bestellnummer und Status', compute='_compute_sab_order_overview')
    sab_has_orders = fields.Boolean(compute='_compute_sab_order_overview')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._sab_guard_area_fields(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._sab_guard_area_fields(vals)
        return super().write(vals)

    @api.model
    def _sab_guard_area_fields(self, vals):
        if {'sab_handed_over', 'sab_source_package_ids', 'sab_buy_done', 'sab_buy_scope_issue_count'} & vals.keys():
            raise AccessError(_('Der Übergabestand wird aus den freigegebenen Stücklisten ermittelt.'))

    @api.depends('bom_scope', 'state', 'purchase_release_state',
                 'sab_source_package_ids.bom_scope', 'sab_source_package_ids.state',
                 'sab_source_package_ids.purchase_release_state')
    def _compute_sab_handed_over(self):
        for bom in self:
            sources = bom.sab_source_package_ids if bom.bom_scope == 'cabinet' else bom
            bom.sab_handed_over = any(
                p.state == 'released' and p.bom_scope in ('total', 'procurement')
                and p.purchase_release_state == 'released' for p in sources)

    def _sab_worklist_sources(self):
        self.ensure_one()
        self.line_ids.check_access('read')
        self.purchase_requirement_ids.check_access('read')
        source = self.line_ids.filtered(lambda line: not line.optional and not line.sab_material_removed)
        demands = self.purchase_requirement_ids.filtered(lambda req: not req.optional and req.state != 'cancel')
        return source, demands

    def _sab_worklist_scope_issue_ids(self):
        self.ensure_one()
        if (self.bom_scope != 'procurement' or self.state != 'released'
                or self.purchase_release_state != 'released'):
            return set()
        source, demands = self._sab_worklist_sources()
        return _worklist_scope_issue_ids(
            [(line.id, line.quantity) for line in source],
            [(req.bom_line_id.id, req.quantity) for req in demands])

    @api.depends_context('uid', 'company')
    @api.depends('bom_scope', 'state', 'purchase_release_state', 'line_ids.quantity',
                 'line_ids.optional', 'line_ids.sab_material_removed',
                 'purchase_requirement_ids.bom_line_id', 'purchase_requirement_ids.quantity',
                 'purchase_requirement_ids.optional', 'purchase_requirement_ids.state')
    def _compute_sab_worklist_issue_records(self):
        for bom in self:
            ids = bom._sab_worklist_scope_issue_ids()
            bom.sab_worklist_issue_line_ids = bom.line_ids.filtered(lambda line: line.id in ids)
            bom.sab_worklist_issue_requirement_ids = bom.purchase_requirement_ids.filtered(
                lambda req: req.bom_line_id.id in ids)


    @api.depends('bom_scope', 'state', 'purchase_release_state', 'line_ids.quantity',
                 'line_ids.optional', 'line_ids.sab_material_removed',
                 'purchase_requirement_ids.bom_line_id', 'purchase_requirement_ids.quantity',
                 'purchase_requirement_ids.optional', 'purchase_requirement_ids.state')
    def _compute_sab_buy_scope_issue_count(self):
        for bom in self:
            bom.sab_buy_scope_issue_count = len(bom._sab_worklist_scope_issue_ids())

    @staticmethod
    def _sab_demand_covered(req):
        if req.shortage_quantity <= 1e-9:
            return True
        order = req.odoo_purchase_order_id
        if order:
            if (order.state != 'purchase' or order.sab_order_dispatch_state != 'sent'
                    or not order.sab_order_sent_at):
                return False
            try:
                ordered, received = _verified_native_requirement_quantities(
                    req, req.odoo_purchase_line_id, round_quantity=False)
            except ValidationError:
                return False
            return ordered - received + 1e-9 >= req.shortage_quantity
        return (req.purchase_order_id.state in ('sent', 'partial')
                and req.purchase_order_line_id.quantity_remaining + 1e-9 >= req.shortage_quantity)

    @api.depends('sab_handed_over', 'sab_buy_scope_issue_count', 'purchase_requirement_ids.state',
                 'purchase_requirement_ids.quantity', 'purchase_requirement_ids.optional',
                 'purchase_requirement_ids.stock_movement_ids.quantity',
                 'purchase_requirement_ids.stock_movement_ids.movement_type',
                 'purchase_requirement_ids.purchase_order_line_id.quantity_remaining',
                 'purchase_requirement_ids.purchase_order_id.state',
                 'purchase_requirement_ids.odoo_purchase_order_id.state',
                 'purchase_requirement_ids.odoo_purchase_order_id.sab_order_sent_at',
                 'purchase_requirement_ids.odoo_purchase_order_id.sab_order_dispatch_state',
                 'purchase_requirement_ids.odoo_purchase_line_id.product_qty',
                 'purchase_requirement_ids.odoo_purchase_line_id.qty_received')
    def _compute_sab_buy_done(self):
        for bom in self:
            demands = bom.purchase_requirement_ids.filtered(lambda r: not r.optional and r.state != 'cancel')
            bom.sab_buy_done = bool(bom.sab_handed_over and not bom.sab_buy_scope_issue_count and demands and all(
                self._sab_demand_covered(r) for r in demands))

    def _sab_visible_orders(self):
        self.ensure_one()
        self.check_access('read')
        result = self.env['purchase.order']
        if self.bom_scope == 'procurement' and self.sab_handed_over:
            for req in self.purchase_requirement_ids.filtered(lambda r: r.state != 'cancel'):
                order = _readable_native_purchase_order(req.odoo_purchase_line_id)
                if order and order.sab_is_suite_order:
                    result |= order
        return result

    @api.depends_context('uid', 'company')
    @api.depends('sab_handed_over', 'purchase_requirement_ids.state',
                 'purchase_requirement_ids.odoo_purchase_order_id.sab_dashboard_order_status',
                 'purchase_requirement_ids.odoo_purchase_order_id.name')
    def _compute_sab_order_overview(self):
        for bom in self:
            orders = bom._sab_visible_orders()
            bom.sab_has_orders = bool(orders)
            bom.sab_order_overview = ', '.join(
                '%s · %s' % (o.name, o.sab_dashboard_order_status) for o in orders
            ) or (_('Durch Bestand gedeckt') if bom.sab_buy_done else _('Keine Bestellung verknüpft'))

    def action_sab_open_linked_orders(self, order_id=None):
        orders = self._sab_visible_orders()
        if not orders:
            raise ValidationError(_('Keine einsehbare Bestellung verknüpft.'))
        action = self.env['ir.actions.actions']._for_xml_id('sab_project.action_sab_order_dashboard')
        action.update(domain=[('id', 'in', orders.ids)], context={'create': False, 'sab_order_dashboard': True})
        if order_id is not None:
            if type(order_id) is not int or order_id not in orders.ids:
                raise ValidationError(_('Die Bestellung gehört nicht zu dieser einsehbaren Gesamtstückliste.'))
            action.update(domain=[('id', '=', order_id)], view_id=False,
                          views=[(False, 'form')], view_mode='form', res_id=order_id, target='current')
        return action

    def _sab_worklist_uncovered(self):
        self.ensure_one()
        self.check_access('read')
        if (self.bom_scope != 'procurement' or self.state != 'released'
                or self.purchase_release_state != 'released'
                or self._sab_purchase_workflow_order().company_id not in self.env.companies):
            raise ValidationError(_('Bitte eine freigegebene Gesamtstückliste auswählen.'))
        source, demands = self._sab_worklist_sources()
        issues = _worklist_scope_issue_ids(
            [(line.id, line.quantity) for line in source],
            [(req.bom_line_id.id, req.quantity) for req in demands])
        return demands, demands.filtered(
            lambda req: req.bom_line_id.id not in issues and not self._sab_demand_covered(req))

    def action_sab_open_uncovered_worklist(self):
        self.ensure_one()
        self.env['purchase.order']._sab_check_procurement_worklist_access()
        _demands, uncovered = self._sab_worklist_uncovered()
        # Do not call the general workspace opener: for cabinet-first packages
        # it returns the grouped material view, not a requirement list. This
        # review must neither acknowledge handover nor regenerate reservations.
        action = self._sab_procurement_requirements_action()
        if action.get('res_model') != 'sab.purchase.requirement':
            raise ValidationError(_('Der Einkaufsarbeitsbereich ist nicht eindeutig.'))
        action['domain'] = [*action['domain'], ('id', 'in', uncovered.ids)]
        action['context'] = dict(action.get('context', {}))
        action['context'].pop('search_default_open', None)
        action['name'] = _('Ungedeckter Einkaufsbedarf – %s') % self.procurement_reference
        action['views'] = [(self.env.ref('sab_project.view_sab_purchase_requirement_list').id, 'list'),
                           (self.env.ref('sab_project.view_sab_purchase_requirement_form').id, 'form')]
        return action

    def action_sab_review_worklist_scope(self):
        self.ensure_one()
        self.env['purchase.order']._sab_check_procurement_worklist_access()
        self.check_access('read')
        if (self.bom_scope != 'procurement' or self.state != 'released'
                or self.purchase_release_state != 'released'
                or self._sab_purchase_workflow_order().company_id not in self.env.companies):
            raise ValidationError(_('Bitte eine freigegebene Gesamtstückliste auswählen.'))
        if not self._sab_worklist_scope_issue_ids():
            raise ValidationError(_('Die Stücklistenzuordnung ist inzwischen vollständig. Bitte aktualisieren.'))
        return {'type': 'ir.actions.act_window', 'name': _('Stückliste / Einkaufsbedarf prüfen'),
                'res_model': 'sab.project.bom', 'view_mode': 'form', 'res_id': self.id,
                'views': [(self.env.ref('sab_project.view_sab_worklist_scope_review').id, 'form')],
                'target': 'current', 'context': {'create': False, 'edit': False, 'delete': False}}


class ReceiptAfterDispatch(models.Model):
    _inherit = 'purchase.order'

    def _sab_check_receipt_access(self):
        self.check_access('read')
        for order in self.filtered('sab_is_suite_order'):
            if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                    or self.env.user.has_group('sab_project.group_sab_warehouse')):
                raise AccessError(_('Wareneingänge werden im Lager bearbeitet.'))
            if (order.state != 'purchase' or order.sab_order_dispatch_state != 'sent'
                    or not order.sab_order_sent_at):
                raise ValidationError(_('Der Wareneingang benötigt einen bestätigten Bestellversand.'))

    def _sab_receipt_entry_data(self):
        self._sab_check_receipt_access()
        return super()._sab_receipt_entry_data()

    def action_view_picking(self):
        self._sab_check_receipt_access()
        return super().action_view_picking()

    def action_sab_recover_receipt(self):
        self._sab_check_receipt_access()
        return super().action_sab_recover_receipt()


class ReceiptLineAfterDispatch(models.Model):
    _inherit = 'purchase.order.line'

    def action_sab_open_receipt_from_overview(self):
        self.check_access('read')
        self.order_id._sab_check_receipt_access()
        return super().action_sab_open_receipt_from_overview()
