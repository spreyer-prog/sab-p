from markupsafe import Markup
from odoo import api, fields, models, _

from .sab_material_matrix import render_matrix
from .sab_material_matrix_costs import render_cabinet_costs
from .sab_material_matrix_article_costs import render_article_cabinet_costs
from .sab_material_matrix_procurement import collect_procurement_details
from odoo.exceptions import AccessError, ValidationError

from .sab_material_matrix_export import matrix_workbook


def _check_matrix_export_access(record):
    record.ensure_one()
    if not record.env.user.has_group("base.group_user"):
        raise AccessError(_("Der Materialexport ist nur für interne Benutzer verfügbar."))
    record.check_access("read")


def _matrix_export_bytes(markup, currency):
    try:
        return matrix_workbook(markup, currency, require_article_detail=True)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


class SaleOrderSabBomNavigation(models.Model):
    _inherit = "sale.order"

    def action_view_sab_boms(self):
        self.ensure_one()
        boms = self.sab_bom_ids
        if not boms:
            raise ValidationError(
                _("Für diesen Auftrag wurden noch keine SAB-P Stücklisten erzeugt.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("SAB-P Stücklisten – %s") % (self.sab_offer_reference or self.name),
            "res_model": "sab.project.bom",
            "view_mode": "list,form",
            "views": boms._sab_technical_views() if self.sab_bom_cabinet_first else [(False, "list"), (False, "form")],
            "domain": [("id", "in", boms.ids)],
            "context": {"create": False, "search_default_overview": 1} if self.sab_bom_cabinet_first else {"create": False},
            "search_view_id": (self.env.ref("sab_project.view_sab_technical_queue_search").id, "search")
                              if self.sab_bom_cabinet_first else False,
            "target": "current",
        }

    sab_matrix_cabinet_ids = fields.Many2many(
        "sab.project.bom", relation="sab_sale_matrix_cabinet_rel",
        compute="_compute_sab_matrix_boms", compute_sudo=False)
    sab_matrix_package_ids = fields.Many2many(
        "sab.project.bom", relation="sab_sale_matrix_package_rel",
        compute="_compute_sab_matrix_boms", compute_sudo=False)
    sab_material_matrix_html = fields.Html(
        string="Materialmatrix", compute="_compute_sab_material_matrix",
        compute_sudo=False, sanitize=True)

    @api.depends("sab_bom_ids", "sab_bom_ids.bom_scope", "sab_bom_ids.state",
                 "sab_bom_ids.sab_cabinet_first")
    def _compute_sab_matrix_boms(self):
        for order in self:
            boms = order.sab_bom_ids.filtered(
                lambda b: b.sab_cabinet_first and b.state != "cancel")
            order.sab_matrix_cabinet_ids = boms.filtered(lambda b: b.bom_scope == "cabinet")
            order.sab_matrix_package_ids = boms.filtered(lambda b: b.bom_scope == "procurement")

    @api.depends("state", "sab_project_id", "company_id", "sab_bom_cabinet_first",
                 "sab_calculation_line_ids.line_type", "sab_bom_ids.cabinet_line_id",
                 "sab_bom_ids.project_id", "sab_bom_ids.order_id",
                 "sab_bom_ids", "sab_bom_ids.bom_scope", "sab_bom_ids.state",
                 "sab_bom_ids.sab_cabinet_first", "sab_bom_ids.cabinet_line_id.description",
                 "sab_bom_ids.name", "sab_bom_ids.line_ids",
                 "sab_bom_ids.line_ids.quantity",
                 "sab_bom_ids.line_ids.unit_purchase_price",
                 "sab_bom_ids.line_ids.odoo_product_id",
                 "sab_bom_ids.line_ids.product_id", "sab_bom_ids.line_ids.product_id.odoo_product_id",
                 "sab_bom_ids.line_ids.unit",
                 "sab_bom_ids.line_ids.optional",
                 "sab_bom_ids.line_ids.note",
                 "sab_bom_ids.line_ids.sab_lv_position",
                 "sab_bom_ids.line_ids.sab_bmk",
                 "sab_bom_ids.line_ids.source_cabinet_line_id.sab_bmk",
                 "sab_bom_ids.line_ids.sab_material_removed",
                 "sab_bom_ids.sab_material_baseline",
                 "sab_bom_ids.sab_material_baseline_known",
                 "sab_bom_ids.sab_material_release_rows",
                 "sab_bom_ids.sab_material_release_rows_known",
                 "sab_bom_ids.sab_handover_package_id",
                 "sab_bom_ids.line_ids.odoo_product_id.default_code",
                 "sab_bom_ids.line_ids.odoo_product_id.product_tmpl_id.sab_purchase_signal",
                 "sab_bom_ids.line_ids.odoo_product_id.product_tmpl_id.sab_purchase_max_quantity",
                 "sab_bom_ids.line_ids.odoo_product_id.product_tmpl_id.uom_id.name",
                 "sab_bom_ids.line_ids.product_id.odoo_product_id.product_tmpl_id.sab_purchase_signal",
                 "sab_bom_ids.line_ids.product_id.odoo_product_id.product_tmpl_id.sab_purchase_max_quantity",
                 "sab_bom_ids.line_ids.product_id.odoo_product_id.product_tmpl_id.uom_id.name",
                 "sab_bom_ids.line_ids.odoo_product_id.sab_manufacturer_article_number",
                 "sab_bom_ids.line_ids.product_id.manufacturer_article_number",
                 "sab_bom_ids.line_ids.product_id.odoo_product_id.default_code",
                 "sab_bom_ids.line_ids.product_id.odoo_product_id.sab_manufacturer_article_number",
                 "sab_bom_ids.line_ids.supplier_product_id.supplier_id.name",
                 "sab_bom_ids.line_ids.source_cabinet_line_id",
                 "sab_bom_ids.purchase_release_state",
                 "sab_bom_ids.sab_material_group_ids",
                 "sab_bom_ids.sab_material_group_ids.active",
                 "sab_bom_ids.sab_material_group_ids.material_key",
                 "sab_bom_ids.sab_material_group_ids.line_ids",
                 "sab_bom_ids.purchase_requirement_ids",
                 "sab_bom_ids.purchase_requirement_ids.state",
                 "sab_bom_ids.purchase_requirement_ids.quantity",
                 "sab_bom_ids.purchase_requirement_ids.shortage_quantity",
                 "sab_bom_ids.purchase_requirement_ids.sab_native_quantity_issue",
                 "sab_bom_ids.purchase_requirement_ids.supplier_id.name",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id",
                 "sab_bom_ids.purchase_requirement_ids.unit",
                 "sab_bom_ids.purchase_requirement_ids.odoo_product_id",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.sab_purchase_requirement_id",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.display_type",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.product_id",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.product_uom_id",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.product_uom_id.factor",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.product_uom_id.relative_uom_id",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.product_id.uom_id",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.product_id.uom_id.factor",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.product_id.uom_id.relative_uom_id",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.date_planned",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.order_id.name",
                 "sab_bom_ids.purchase_requirement_ids.odoo_purchase_line_id.order_id.state",
                 "sab_bom_ids.purchase_requirement_ids.purchase_order_line_id",
                 "sab_bom_ids.purchase_requirement_ids.purchase_order_line_id.expected_delivery_date",
                 "sab_bom_ids.purchase_requirement_ids.purchase_order_line_id.order_id.name",
                 "sab_bom_ids.purchase_requirement_ids.purchase_order_line_id.order_id.state")
    @api.depends_context('uid', 'company')
    def _compute_sab_material_matrix(self):
        for order in self:
            cabinets = order.sab_matrix_cabinet_ids.sorted("id")
            if not cabinets:
                order.sab_material_matrix_html = False
                continue
            try:
                order._sab_check_order_matrix_scope()
            except ValidationError as exc:
                order.sab_material_matrix_html = Markup('<p class="text-warning">%s</p>') % str(exc)
                continue
            cabinets.check_access("read")
            cabinets.line_ids.check_access("read")
            columns = [(b.id, b.cabinet_line_id.description or b.name) for b in cabinets]
            rows = [r for b in cabinets for r in b._sab_material_rows()]
            offer = ([r for b in cabinets for r in (b.sab_material_baseline or [])]
                     if all(cabinets.mapped("sab_material_baseline_known")) else None)
            tech = ([r for b in cabinets for r in (b.sab_material_release_rows or [])]
                    if all(cabinets.mapped("sab_material_release_rows_known")) else None)
            try:
                try:
                    procurement = collect_procurement_details(
                        cabinets.line_ids, order.sab_matrix_package_ids.line_ids, cabinet_view=True)
                except AccessError:
                    procurement = {}
                try:
                    groups = order._sab_matrix_purchase_groups()
                    purchase_keys = set(groups.mapped("material_key"))
                    purchase_scopes = {(cid, group.material_key) for group in groups
                                       for cid in group.line_ids.source_cabinet_bom_id.ids}
                except AccessError:
                    purchase_keys = purchase_scopes = set()
                engineering_allowed = (order.state in ('sale', 'done') and (
                    self.env.is_superuser() or self.env.user.has_group('base.group_system')
                    or self.env.user.has_group('project.group_project_manager')))
                editable_cabinet_ids = (cabinets.filtered(
                    lambda b: b.state == 'draft' and not b.sab_handover_package_id).ids
                    if engineering_allowed else ())
                handover_cabinet_ids = (cabinets.filtered(
                    lambda b: b.state == 'released' and not b.sab_handover_package_id).ids
                    if engineering_allowed else ())
                order.sab_material_matrix_html = render_matrix(
                    columns, rows, offer, tech, order.company_id.currency_id.name,
                    procurement=procurement, purchase_keys=purchase_keys, purchase_scopes=purchase_scopes,
                    edit_cabinets=editable_cabinet_ids)
                references = {
                    b.id: ((b.sab_material_baseline or []) if b.sab_material_baseline_known else None,
                           (b.sab_material_release_rows or []) if b.sab_material_release_rows_known else None)
                    for b in cabinets}
                order.sab_material_matrix_html += render_cabinet_costs(
                    columns, rows, offer, tech, references, order.company_id.currency_id.name,
                    review_cabinet_ids=editable_cabinet_ids,
                    handover_cabinet_ids=handover_cabinet_ids)
                order.sab_material_matrix_html += render_article_cabinet_costs(
                    columns, rows, offer, tech, references, order.company_id.currency_id.name)
            except ValueError as exc:
                order.sab_material_matrix_html = Markup('<p class="text-warning">%s</p>') % str(exc)

    def _sab_check_order_matrix_scope(self):
        self.ensure_one()
        self.check_access("read")
        if self.state in ('sale', 'done') and self.sab_bom_cabinet_first:
            _order_matrix_cabinets(self, self.sab_project_id, self.company_id)

    def _sab_check_matrix_export(self):
        _check_matrix_export_access(self)
        if not self.sab_matrix_cabinet_ids:
            raise ValidationError(_("Bitte zuerst die Einzelstücklisten des bestätigten Auftrags erzeugen."))
        self._sab_check_order_matrix_scope()

    def _sab_matrix_export_source(self):
        self._sab_check_matrix_export()
        return self.read(["sab_material_matrix_html"])[0]["sab_material_matrix_html"], self.company_id.currency_id.name

    def _sab_matrix_export_content(self):
        markup, currency = self._sab_matrix_export_source()
        return _matrix_export_bytes(markup, currency)

    def action_sab_print_material_matrix(self):
        self._sab_check_matrix_export()
        return {"type": "ir.actions.act_url",
                "url": "/sab/material-matrix/order/%s/print" % self.id,
                "target": "new"}

    def action_sab_export_material_matrix(self):
        self._sab_check_matrix_export()
        return {"type": "ir.actions.act_url",
                "url": "/sab/material-matrix/order/%s/xlsx" % self.id,
                "target": "download"}

    def action_sab_matrix_open_order(self):
        """Return to the normal order form, not the matrix of the same model/id."""
        self.ensure_one()
        if not self.env.user.has_group('base.group_user'):
            raise AccessError(_("Der Auftrag ist nur für interne Benutzer verfügbar."))
        self.check_access("read")
        return {
            "type": "ir.actions.act_window", "name": self.display_name,
            "res_model": "sale.order", "res_id": self.id, "view_mode": "form",
            "views": [(self.env.ref("sale.view_order_form").id, "form")],
            "target": "current", "context": {"create": False},
        }

    def action_open_sab_material_matrix(self):
        self.ensure_one()
        self.check_access("read")
        if not self.sab_matrix_cabinet_ids:
            raise ValidationError(_("Bitte zuerst die Einzelstücklisten des bestätigten Auftrags erzeugen."))
        self._sab_check_order_matrix_scope()
        return {
            "type": "ir.actions.act_window", "name": _("Materialmatrix – %s") % self.display_name,
            "res_model": "sale.order", "res_id": self.id, "view_mode": "form",
            "views": [(self.env.ref("sab_project.sab_sale_order_material_matrix_form").id, "form")],
            "target": "current", "context": {"create": False},
        }

    def _sab_matrix_purchase_project(self):
        self.ensure_one()
        self.check_access('read')
        if not self.sab_project_id:
            raise ValidationError(_('Der Auftrag besitzt kein SAB-P Projekt.'))
        return self.sab_project_id

    def action_sab_matrix_order_packages(self):
        return self._sab_matrix_purchase_project()._sab_matrix_packages_action(order=self)

    def action_sab_matrix_order_requirements(self):
        return self._sab_matrix_purchase_project()._sab_matrix_order_requirements_action(order=self)

    def action_sab_matrix_linked_orders(self):
        self.env['sab.purchase.requirement']._sab_check_standard_purchase_user()
        packages = self._sab_matrix_purchase_project()._sab_matrix_project_packages(order=self)
        orders = self.env['purchase.order']
        for package in packages:
            orders |= package._sab_visible_orders()
        orders = orders.filtered(lambda po: po.company_id == self.env.company)
        if not orders:
            raise ValidationError(_(
                'Für diesen Auftrag ist keine Bestellung sichtbar. Unter „Offene Bestellpositionen“ '
                'können Sie die Bestellung vorbereiten. Erst „Bestellen“ im Kostenvergleich erstellt Entwürfe.'))
        action = self.env['ir.actions.actions']._for_xml_id('sab_project.action_sab_order_dashboard')
        action.update(name=_('Bestellungen zu %s') % self.display_name,
                      domain=[('id', 'in', sorted(orders.ids)), ('company_id', '=', self.env.company.id),
                              ('sab_is_suite_order', '=', True)],
                      context={'create': False, 'sab_order_dashboard': True})
        return action


class SabMatrixOrderRequirements(models.Model):
    _inherit = 'sab.purchase.requirement'

    def _sab_matrix_sale(self):
        self._sab_check_standard_purchase_user()
        order_id = self.env.context.get('sab_matrix_sale_id')
        if type(order_id) is not int or order_id <= 0:
            raise ValidationError(_('Bitte die offenen Positionen direkt aus der Auftragsmatrix öffnen.'))
        order = self.env['sale.order'].browse(order_id).exists()
        if not order:
            raise ValidationError(_('Der Auftrag ist nicht mehr verfügbar.'))
        order.check_access('read')
        return order

    def action_sab_matrix_linked_orders(self):
        return self._sab_matrix_sale().action_sab_matrix_linked_orders()

    def action_sab_matrix_prepare_order(self):
        order = self._sab_matrix_sale()
        # Rebuild the permitted scope first. A list filter may only narrow it.
        lines = order._sab_matrix_purchase_project()._sab_matrix_open_requirements(order=order)
        if self:
            if self - lines:
                raise ValidationError(_('Die Auswahl gehört nicht mehr zu den offenen Positionen dieses Auftrags.'))
            lines = self
        elif self.env.context.get('active_domain'):
            lines = lines.filtered_domain(self.env.context['active_domain'])
            if not lines:
                raise ValidationError(_('Keine offenen Positionen für diesen Filter. Bitte die Liste aktualisieren.'))
        return lines.action_sab_review_order_costs()


class SabMaterialMatrixBomNavigation(models.Model):
    _inherit = "sab.project.bom"

    def _sab_check_matrix_export(self):
        _check_matrix_export_access(self)
        if not (self.bom_scope == "procurement" and self.sab_cabinet_first
                and self.state != "cancel" and self.source_cabinet_bom_ids):
            raise ValidationError(_("Der Export ist nur für aktive Gesamtstücklisten verfügbar."))

    def _sab_matrix_export_source(self):
        self._sab_check_matrix_export()
        return self.read(["sab_material_summary"])[0]["sab_material_summary"], self.sab_material_currency_id.name

    def _sab_matrix_export_content(self):
        markup, currency = self._sab_matrix_export_source()
        return _matrix_export_bytes(markup, currency)

    def action_sab_print_material_matrix(self):
        self._sab_check_matrix_export()
        return {"type": "ir.actions.act_url",
                "url": "/sab/material-matrix/package/%s/print" % self.id,
                "target": "new"}

    def action_sab_export_material_matrix(self):
        self._sab_check_matrix_export()
        return {"type": "ir.actions.act_url",
                "url": "/sab/material-matrix/package/%s/xlsx" % self.id,
                "target": "download"}

    def action_sab_matrix_open_bom(self):
        self.ensure_one()
        self.check_access("read")
        return {"type": "ir.actions.act_window", "name": self.display_name,
                "res_model": self._name, "res_id": self.id, "view_mode": "form",
                "views": [(self.env.ref("sab_project.view_sab_project_bom_form").id, "form")],
                "target": "current", "context": {"create": False}}


def _order_matrix_cabinets(order, project, company):
    order.check_access('read')
    lines = order.sab_calculation_line_ids
    lines.check_access('read')
    expected = set(lines.filtered(lambda line: line.line_type == 'cabinet').ids)
    cabinets = order.sab_matrix_cabinet_ids.sorted('id')
    cabinets.check_access('read')
    actual = [b.cabinet_line_id.id for b in cabinets]
    if (order.sab_project_id != project or order.company_id != company
            or not order.sab_bom_cabinet_first or not expected or len(actual) != len(expected)
            or set(actual) != expected or any(b.order_id != order or b.project_id != project for b in cabinets)):
        raise ValidationError(_("Nicht alle bestätigten Aufträge besitzen eindeutige aktive Einzelstücklisten: %s") % order.name)
    return cabinets


def _project_matrix_members(orders, project, company):
    """Reject incomplete cabinets and ambiguous confirmed revision chains."""
    roots = set()
    members = []
    for order in orders:
        current, seen = order, set()
        while current:
            current.check_access('read')
            if (current.id in seen or current.sab_project_id != project
                    or current.company_id != company or current.sab_purchase_ntg_review):
                raise ValidationError(_("Die Auftragsrevisionskette ist nicht eindeutig."))
            seen.add(current.id)
            root = current.id
            current = current.sab_revision_of_id
        if root in roots:
            raise ValidationError(_("Mehrere bestätigte Aufträge derselben Revisionskette: Abrechnungsgrundlage klären."))
        roots.add(root)
        cabinets = _order_matrix_cabinets(order, project, company)
        members.extend((order, b) for b in cabinets)
    return members


class SabMaterialMatrixProjectNavigation(models.Model):
    _inherit = "project.project"

    sab_project_matrix_order_ids = fields.Many2many(
        'sale.order', compute='_compute_sab_project_material_matrix', compute_sudo=False)
    sab_project_material_matrix_html = fields.Html(
        string='Projektmaterialmatrix', compute='_compute_sab_project_material_matrix',
        compute_sudo=False, sanitize=True)
    sab_project_matrix_problem = fields.Char(
        compute='_compute_sab_project_material_matrix', compute_sudo=False)

    def _sab_project_matrix_orders(self):
        _check_matrix_export_access(self)
        return self.env['sale.order'].search([
            ('sab_project_id', '=', self.id), ('company_id', '=', self.env.company.id),
            ('state', 'in', ('sale', 'done')), ('sab_purchase_ntg_review', '=', False)], order='id')

    def _sab_render_project_material_matrix(self, orders, *, interactive=False):
        self.ensure_one()
        if not orders:
            raise ValidationError(_("Keine sichtbaren bestätigten Aufträge der aktiven Firma."))
        members = _project_matrix_members(orders, self, self.env.company)
        cabinets = orders.mapped('sab_matrix_cabinet_ids')
        cabinets.line_ids.check_access('read')
        columns = [(b.id, '%s / %s' % (order.sab_offer_reference or order.name,
                    b.cabinet_line_id.description or b.name)) for order, b in members]
        rows = [r for _, b in members for r in b._sab_material_rows()]
        offer = ([r for _, b in members for r in (b.sab_material_baseline or [])]
                 if all(cabinets.mapped('sab_material_baseline_known')) else None)
        tech = ([r for _, b in members for r in (b.sab_material_release_rows or [])]
                if all(cabinets.mapped('sab_material_release_rows_known')) else None)
        references = {b.id: ((b.sab_material_baseline or []) if b.sab_material_baseline_known else None,
                             (b.sab_material_release_rows or []) if b.sab_material_release_rows_known else None)
                      for _, b in members}
        try:
            procurement = collect_procurement_details(
                cabinets.line_ids, orders.mapped('sab_matrix_package_ids').line_ids, cabinet_view=True)
        except AccessError:
            procurement = {}
        currency = self.env.company.currency_id.name
        editable, handover, purchase_scopes = [], [], set()
        if interactive:
            engineering_allowed = (self.env.is_superuser()
                or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('project.group_project_manager'))
            if engineering_allowed:
                editable = cabinets.filtered(lambda b: b.state == 'draft' and not b.sab_handover_package_id).ids
                handover = cabinets.filtered(lambda b: b.state == 'released' and not b.sab_handover_package_id).ids
            for order in orders:
                try:
                    groups = order._sab_matrix_purchase_groups()
                    purchase_scopes.update((cid, group.material_key) for group in groups
                        for cid in group.line_ids.source_cabinet_bom_id.ids)
                except AccessError:
                    continue
        add_actions = Markup('')
        if editable:
            add_actions = Markup('<div class="d-flex flex-wrap gap-2 mb-2 d-print-none">%s</div>') % Markup(' ').join(
                Markup('<a class="btn btn-outline-primary btn-sm" href="#sab-matrix/add/%s">%s – Material ergänzen</a>') % (cid, label)
                for cid, label in columns if cid in editable)
        try:
            return (add_actions + render_matrix(columns, rows, offer, tech, currency, procurement=procurement,
                                  edit_cabinets=editable, purchase_scopes=purchase_scopes,
                                  purchase_keys={key for _, key in purchase_scopes}, scoped_only=True)
                    + render_cabinet_costs(columns, rows, offer, tech, references, currency,
                                           review_cabinet_ids=editable, handover_cabinet_ids=handover)
                    + render_article_cabinet_costs(columns, rows, offer, tech, references, currency))
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    @api.depends('sab_sale_order_ids.state', 'sab_sale_order_ids.company_id',
                 'sab_sale_order_ids.sab_revision_of_id', 'sab_sale_order_ids.sab_purchase_ntg_review',
                 'sab_sale_order_ids.sab_matrix_cabinet_ids', 'sab_sale_order_ids.sab_material_matrix_html')
    @api.depends_context('uid', 'company')
    def _compute_sab_project_material_matrix(self):
        for project in self:
            project.sab_project_matrix_order_ids = False
            project.sab_project_material_matrix_html = False
            project.sab_project_matrix_problem = False
            try:
                orders = project._sab_project_matrix_orders()
                project.sab_project_matrix_order_ids = orders
                project.sab_project_material_matrix_html = project._sab_render_project_material_matrix(orders, interactive=True)
            except AccessError:
                project.sab_project_matrix_problem = _("Der Materialumfang ist mit diesen Rechten nicht vollständig lesbar.")
            except ValidationError as exc:
                project.sab_project_matrix_problem = str(exc)

    def action_open_sab_material_matrix(self):
        orders = self._sab_project_matrix_orders()
        if not orders:
            raise ValidationError(_("Keine sichtbaren bestätigten Aufträge der aktiven Firma."))
        if len(orders) == 1:
            try:
                _project_matrix_members(orders, self, self.env.company)
            except (AccessError, ValidationError):
                # Preserve the project warning instead of displaying a partial order total.
                pass
            else:
                return orders.action_open_sab_material_matrix()
        return {'type': 'ir.actions.act_window', 'name': _("Projektmaterialmatrix"),
                'res_model': 'project.project', 'res_id': self.id, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.sab_project_material_matrix_form').id, 'form')],
                'target': 'current', 'context': {'create': False}}

    def _sab_matrix_package_orders(self, order=None):
        if order is None:
            return self._sab_project_matrix_orders()
        _check_matrix_export_access(self)
        order.ensure_one()
        order.check_access('read')
        if (order.sab_project_id != self or order.company_id != self.env.company
                or order.state not in ('sale', 'done') or order.sab_purchase_ntg_review):
            raise ValidationError(_('Kein gültiger bestätigter Auftrag der aktiven Projektmatrix.'))
        return order

    def _sab_matrix_project_packages(self, order=None):
        """Resolve current project packages, including those awaiting purchase review."""
        self.ensure_one()
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sab_project.group_sab_purchasing')
                or self.env.user.has_group('sab_project.group_sab_purchase_approver')):
            raise AccessError(_('Die Einkaufspakete sind Einkauf und Bestellfreigabe vorbehalten.'))
        orders = self._sab_matrix_package_orders(order)
        members = _project_matrix_members(orders, self, self.env.company)
        cabinet_orders = {cabinet.id: order.id for order, cabinet in members}
        packages = orders.mapped('sab_matrix_package_ids').filtered(lambda b: b.state == 'released')
        packages.check_access('read')
        packages.mapped('source_cabinet_bom_ids').check_access('read')
        for package in packages:
            if (package.project_id != self or package.order_id not in orders
                    or not package.source_cabinet_bom_ids
                    or any(cabinet_orders.get(c.id) != package.order_id.id
                           or c.state != 'released' or c.sab_handover_package_id != package
                           for c in package.source_cabinet_bom_ids)):
                raise ValidationError(_('Einkaufspaket nicht eindeutig zugeordnet. Bitte Matrix neu laden.'))
        if not packages:
            raise ValidationError(_('Noch keine freigegebenen Einzelstücklisten an den Einkauf übergeben.'))
        return packages

    def action_sab_matrix_project_packages(self):
        return self._sab_matrix_packages_action()

    def _sab_matrix_packages_action(self, order=None):
        packages = self._sab_matrix_project_packages(order)
        return {'type': 'ir.actions.act_window',
                'name': _('Auftrag: Einkaufspakete und Freigabe') if order is not None else _('Projekt: Einkaufspakete und Freigabe'),
                'res_model': 'sab.project.bom', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.sab_project_matrix_package_list').id, 'list')],
                'domain': [('id', 'in', sorted(packages.ids))], 'target': 'current',
                'context': {'create': False}}

    def action_sab_matrix_project_order_requirements(self):
        return self._sab_matrix_order_requirements_action()

    def _sab_matrix_open_requirements(self, order=None):
        """Select individual released requirements, without creating any order."""
        self.ensure_one()
        Requirement = self.env['sab.purchase.requirement']
        Requirement._sab_check_standard_purchase_user()
        packages = self._sab_matrix_project_packages(order).filtered(
            lambda b: b.purchase_release_state == 'released')
        requirements = packages.mapped('purchase_requirement_ids').exists()
        requirements.check_access('read')
        requirements._sab_check_bom_source()
        if any(r.project_id != self or r.bom_id not in packages
               or r.order_id != r.bom_id.order_id for r in requirements):
            raise ValidationError(_('Materialanforderung nicht eindeutig zugeordnet. Bitte Matrix neu laden.'))
        requirements = requirements.filtered(
            lambda r: r.state == 'open' and not r.optional and not r.bom_line_id.sab_material_removed
            and r.quantity_to_order > 0
            and (not r.odoo_purchase_line_id or r.odoo_purchase_order_id.state == 'cancel')
            and (not r.purchase_order_line_id or r.purchase_order_id.state == 'cancel'))
        if not requirements:
            raise ValidationError(_('Keine offenen Bestellpositionen in den für Einkauf freigegebenen Paketen.'))
        return requirements

    def _sab_matrix_order_requirements_action(self, order=None):
        requirements = self._sab_matrix_open_requirements(order)
        context = {'create': False, 'sab_matrix_sale_id': False}
        domain = [('project_id', '=', self.id), ('id', 'in', sorted(requirements.ids))]
        if order is not None:
            domain.insert(1, ('order_id', '=', order.id))
            context['sab_matrix_sale_id'] = order.id
        return {'type': 'ir.actions.act_window',
                'name': _('Auftrag: Offene Bestellpositionen') if order is not None else _('Projekt: Offene Bestellpositionen'),
                'res_model': 'sab.purchase.requirement', 'view_mode': 'list,form',
                'views': [(self.env.ref('sab_project.sab_project_matrix_order_requirement_list').id, 'list'),
                          (self.env.ref('sab_project.view_sab_purchase_requirement_form').id, 'form')],
                'domain': domain,
                'target': 'current', 'context': context}

    def _sab_matrix_scoped_order(self, cabinet_id):
        self.ensure_one()
        if type(cabinet_id) is not int or cabinet_id <= 0:
            raise ValidationError(_('Bitte einen eindeutigen Verteiler auswählen.'))
        members = _project_matrix_members(self._sab_project_matrix_orders(), self, self.env.company)
        orders = [order for order, cabinet in members if cabinet.id == cabinet_id]
        if len(orders) != 1:
            raise ValidationError(_('Verteiler gehört nicht zur aktuellen Projektmaterialmatrix. Bitte neu laden.'))
        return orders[0]

    def action_sab_matrix_add_for_cabinet(self, cabinet_id):
        """Open the existing technical editor for the explicitly selected cabinet."""
        order = self._sab_matrix_scoped_order(cabinet_id)
        cabinet = order._sab_matrix_editable_cabinets().filtered(
            lambda b: b.id == cabinet_id and b.order_id == order)
        if len(cabinet) != 1:
            raise ValidationError(_('Dieser Verteiler ist nicht mehr technisch bearbeitbar. Bitte Matrix neu laden.'))
        action = order._sab_matrix_technical_action(cabinet)
        action['context']['default_bom_id'] = cabinet.id
        return action

    def action_sab_matrix_cell(self, kind, cabinet_id, key):
        if kind in ('purchase', 'supplier', 'purchase-details'):
            if type(cabinet_id) is not int or cabinet_id != 0 or not isinstance(key, str) or not key:
                raise ValidationError(_('Ungültige projektweite Artikelauswahl.'))
            groups = self._sab_matrix_project_purchase_groups(key)
            if kind == 'purchase-details':
                return groups.action_open_requirement_details()
            if len(groups) == 1:
                return (groups.action_assign_suppliers() if kind == 'supplier'
                        else groups.action_edit_allocations())
            # Multiple packages require explicit row selection for a supplier
            # assignment or an edit; never change all packages by implication.
            return self._sab_matrix_project_purchase_list(groups)
        if kind not in ('technical', 'technical-replace', 'technical-remove',
                        'technical-quantity', 'purchase-cabinet', 'supplier-cabinet'):
            raise ValidationError(_('Projektmatrix: Bitte eine einzelne Verteilerzuordnung auswählen.'))
        return self._sab_matrix_scoped_order(cabinet_id).action_sab_matrix_cell(kind, cabinet_id, key)

    def action_sab_matrix_review(self, cabinet_id):
        return self._sab_matrix_scoped_order(cabinet_id).action_sab_matrix_review(cabinet_id)

    def action_sab_matrix_handover(self, cabinet_id):
        return self._sab_matrix_scoped_order(cabinet_id).action_sab_matrix_handover(cabinet_id)

    def _sab_matrix_export_source(self):
        markup = self._sab_render_project_material_matrix(self._sab_project_matrix_orders())
        return markup, self.env.company.currency_id.name

    def _sab_matrix_export_content(self):
        markup, currency = self._sab_matrix_export_source()
        return _matrix_export_bytes(markup, currency)

    def action_sab_print_material_matrix(self):
        self._sab_matrix_export_source()
        return {'type': 'ir.actions.act_url', 'url': '/sab/material-matrix/project/%s/print' % self.id,
                'target': 'new'}

    def action_sab_export_material_matrix(self):
        self._sab_render_project_material_matrix(self._sab_project_matrix_orders())
        return {'type': 'ir.actions.act_url', 'url': '/sab/material-matrix/project/%s/xlsx' % self.id,
                'target': 'download'}
