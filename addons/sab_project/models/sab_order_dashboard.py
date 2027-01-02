"""Operational order status based on SAB-P's existing stock-unit checks."""
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import SQL


def _dashboard_usage_key(usages):
    """Classify actual material positions, not header/project links."""
    usages = set(usages)
    if not usages:
        return "empty"
    if not usages <= {"project", "projects", "stock", "mixed"}:
        return "review"
    project = bool(usages & {"project", "projects", "mixed"})
    stock = bool(usages & {"stock", "mixed"})
    return "mixed" if project and stock else "project" if project else "stock"


def _worklist_order(sort):
    return {
        'newest': 'purchase_released_at desc,id desc',
        'oldest': 'purchase_released_at asc,id asc',
        'reference': 'procurement_reference asc,id asc',
    }.get(sort if isinstance(sort, str) else '', 'purchase_released_at desc,id desc')


class PurchaseOrderDashboard(models.Model):
    _inherit = "purchase.order"

    def _order_field_to_sql(self, alias, field_name, direction, nulls, query):
        if field_name != "sab_project_ids":
            return super()._order_field_to_sql(alias, field_name, direction, nulls, query)
        relation = self._fields[field_name]
        self._check_field_access(relation, "read")
        # Sort by all visible project references, never by a stored sudo snapshot.
        projects = self.env["project.project"].with_context(active_test=False)
        try:
            visible_query = projects._search([
                "|", ("company_id", "=", False), ("company_id", "in", self.env.companies.ids),
            ])
            project_id = projects._field_to_sql(projects._table, "id", visible_query)
            reference = projects._field_to_sql(projects._table, "sab_project_reference", visible_query)
            visible = visible_query.select(
                SQL("%s AS project_id", project_id),
                SQL("NULLIF(%s, '') AS project_key", reference),
            )
        except AccessError:
            key = SQL("(SELECT NULL::text[])")
        else:
            key = SQL(
                "(SELECT array_agg(DISTINCT visible.project_key ORDER BY visible.project_key) "
                "FROM %s AS links JOIN (%s) AS visible ON visible.project_id = %s "
                "WHERE %s = %s AND visible.project_key IS NOT NULL)",
                SQL.identifier(relation.relation, to_flush=relation), visible,
                SQL.identifier("links", relation.column2),
                SQL.identifier("links", relation.column1), SQL.identifier(alias, "id"),
            )
        query._order_groupby.append(key)
        return SQL("%s %s %s", key, direction, nulls if nulls.code else SQL("NULLS LAST"))

    sab_dashboard_closed = fields.Boolean(
        string="Erledigt", compute="_compute_sab_order_dashboard", store=True,
    )
    sab_dashboard_open_lines = fields.Integer(
        string="Offene Positionen", compute="_compute_sab_order_dashboard", store=True,
    )
    sab_dashboard_full_lines = fields.Integer(
        string="Vollständig gelieferte Positionen", compute="_compute_sab_order_dashboard", store=True,
        help="Anzahl exakt vollständig erhaltener nativer Bestellpositionen; keine Addition unterschiedlicher Einheiten.",
    )
    sab_dashboard_material_count = fields.Integer(
        string="Artikelpositionen", compute="_compute_sab_dashboard_usage", store=True,
    )
    sab_dashboard_usage_code = fields.Selection([
        ("empty", "Noch keine Artikel"),
        ("project", "Projektmaterial"),
        ("stock", "Freier Lagerbedarf"),
        ("mixed", "Projekt und freier Lagerbedarf"),
        ("review", "Verwendung prüfen"),
    ], string="Materialverwendung", compute="_compute_sab_dashboard_usage",
        store=True, index=True, readonly=True, copy=False)
    sab_dashboard_partial = fields.Boolean(
        string="Teillieferung erfolgt", compute="_compute_sab_order_dashboard", store=True,
    )
    sab_dashboard_status_code = fields.Selection([
        ("cancelled", "Storniert"),
        ("draft", "Entwurf"),
        ("inquiry", "Anfrage – keine Bestellung"),
        ("approval", "Freigabe offen"),
        ("quantity_issue", "Liefermengen prüfen"),
        ("completed", "Vollständig geliefert"),
        ("partial", "Teillieferung erfolgt"),
        ("pending", "Versand ausstehend"),
        ("failed", "Versand fehlgeschlagen"),
        ("ordered", "Bestellt, noch nicht geliefert"),
        ("approved", "Freigegeben – Versand nicht bestätigt"),
    ], string="Bestell- und Lieferstatus", compute="_compute_sab_dashboard_status_code",
        store=True, index=True, readonly=True, copy=False)
    sab_dashboard_order_status = fields.Char(
        string="Bestellstatus im Detail", compute="_compute_sab_dashboard_order_status",
    )
    sab_dashboard_material_refs = fields.Char(
        string="MA-Nr.", compute="_compute_sab_dashboard_material_refs",
    )

    sab_dashboard_vendor_label = fields.Char(
        string="Lieferant", compute="_compute_sab_dashboard_vendor_label",
        store=True, compute_sudo=False, readonly=True, copy=False,
    )

    @api.depends("sab_is_suite_order", "sab_supplier_id.name",
                 "sab_supplier_id.supplier_number", "partner_id.name")
    def _compute_sab_dashboard_vendor_label(self):
        for order in self:
            if not order.sab_is_suite_order:
                order.sab_dashboard_vendor_label = False
                continue
            supplier = order.sab_supplier_id
            order.sab_dashboard_vendor_label = (
                ' · '.join(filter(None, (supplier.name, supplier.supplier_number)))
                if supplier else order.partner_id.name
            )

    @api.depends("sab_is_suite_order", "sab_supplier_id", "sab_project_ids", "sab_procurement_bom_ids",
                 "order_line.product_id", "order_line.display_type", "order_line.sab_purchase_requirement_id",
                 "order_line.sab_free_stock_article_id", "order_line.sab_material_allocation_grouped",
                 "order_line.product_qty", "order_line.product_uom_id", "order_line.sab_material_usage_state")
    def _compute_sab_dashboard_usage(self):
        for order in self:
            if not order.sab_is_suite_order:
                order.sab_dashboard_material_count = 0
                order.sab_dashboard_usage_code = False
                continue
            lines = order.order_line.filtered(lambda line: not line.display_type and line.product_id)
            order.sab_dashboard_material_count = len(lines)
            try:
                order.sab_dashboard_usage_code = _dashboard_usage_key(lines.mapped("sab_material_usage_state"))
            except ValidationError:
                # A malformed grouped allocation is a review case, never a guess.
                order.sab_dashboard_usage_code = "review"

    @api.depends("state", "sab_is_suite_order", "receipt_status", "sab_receipt_has_open_qty",
                 "sab_receipt_has_quantity_issue", "order_line.sab_receipt_line_status")
    def _compute_sab_order_dashboard(self):
        for order in self:
            confirmed = order.sab_is_suite_order and order.state == "purchase"
            statuses = order.order_line.mapped("sab_receipt_line_status") if confirmed else []
            remaining = sum(s in ("open", "partial") for s in statuses)
            order.sab_dashboard_open_lines = remaining
            order.sab_dashboard_full_lines = sum(s == "full" for s in statuses)
            order.sab_dashboard_partial = bool(
                remaining and any(s in ("partial", "full", "over") for s in statuses)
            )
            # A cancelled backorder can make Odoo report 'full' with stock still missing.
            order.sab_dashboard_closed = order.state == "cancel" or (
                confirmed and order.receipt_status == "full" and not remaining
                and not order.sab_receipt_has_open_qty and not order.sab_receipt_has_quantity_issue
                and "issue" not in statuses
            )

    def _sab_dashboard_status_key(self):
        self.ensure_one()
        if self.state == "cancel":
            return "cancelled"
        if self.state == "draft":
            return "draft"
        if self.state == "sent":
            return "inquiry"
        if self.state != "purchase":
            return "approval"
        if self.sab_receipt_has_quantity_issue:
            return "quantity_issue"
        if self.sab_dashboard_closed:
            return "completed"
        if self.sab_dashboard_partial:
            return "partial"
        if self.sab_order_dispatch_state == "pending":
            return "pending"
        if self.sab_order_dispatch_state == "failed":
            return "failed"
        if self.sab_order_dispatch_state == "sent" and self.sab_order_sent_at:
            return "ordered"
        return "approved"

    def _sab_dashboard_status(self):
        self.ensure_one()
        return dict(self._fields["sab_dashboard_status_code"]._description_selection(self.env))[
            self._sab_dashboard_status_key()
        ]

    @api.depends("state", "sab_order_sent_at", "sab_order_dispatch_state",
                 "sab_receipt_has_quantity_issue", "sab_dashboard_partial", "sab_dashboard_closed")
    def _compute_sab_dashboard_status_code(self):
        for order in self:
            order.sab_dashboard_status_code = order._sab_dashboard_status_key()

    @api.depends("state", "sab_order_sent_at", "sab_order_dispatch_state",
                 "sab_receipt_has_quantity_issue", "sab_dashboard_partial", "sab_dashboard_closed")
    @api.depends_context("lang")
    def _compute_sab_dashboard_order_status(self):
        for order in self:
            order.sab_dashboard_order_status = order._sab_dashboard_status()

    @api.depends("sab_procurement_bom_ids.procurement_reference",
                 "sab_procurement_bom_ids.state", "sab_procurement_bom_ids.purchase_release_state")
    @api.depends_context("uid")
    def _compute_sab_dashboard_material_refs(self):
        for order in self:
            packages = order.sab_procurement_bom_ids.filtered(
                lambda bom: bom.state == "released" and bom.purchase_release_state == "released"
            )
            order.sab_dashboard_material_refs = ", ".join(sorted(
                {bom.procurement_reference for bom in packages if bom.procurement_reference}
            )) or False

    def action_sab_dashboard_open_lines(self):
        action = self.action_sab_receipt_overview()
        action["domain"] = [*action["domain"], ("sab_receipt_line_status", "in", ("open", "partial"))]
        action["name"] = _("Offene Positionen – %s") % self.name
        return action

    @api.model
    def _sab_check_procurement_worklist_access(self):
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sab_project.group_sab_purchasing')
                or self.env.user.has_group('sab_project.group_sab_purchase_approver')):
            raise AccessError(_("Kein Zugriff auf den Einkaufsarbeitsvorrat."))
        self.check_access('read')

    @api.model
    def _sab_worklist_order_package_ids(self, query):
        """Find packages through readable, actually linked native order lines."""
        try:
            orders = self.search([('sab_is_suite_order', '=', True),
                                  ('company_id', 'in', self.env.companies.ids),
                                  ('name', 'ilike', query)])
            if not orders:
                return []
            lines = self.env['purchase.order.line'].search([('order_id', 'in', orders.ids)])
            if not lines:
                return []
            demands = self.env['sab.purchase.requirement'].search([
                ('state', '!=', 'cancel'), ('odoo_purchase_line_id', 'in', lines.ids),
                ('bom_id.sab_handed_over', '=', True),
            ])
            return demands.mapped('bom_id').ids
        except AccessError:
            return []

    @api.model
    def sab_procurement_worklist(self, offset=0, query='', sort='newest'):
        """Independent, read-only work queue above the native order list."""
        self._sab_check_procurement_worklist_access()
        packages = self.env['sab.project.bom']
        domain = [('state', '=', 'released'), ('bom_scope', '=', 'procurement'),
                  ('purchase_release_state', '=', 'released'),
                  ('order_id.company_id', 'in', self.env.companies.ids),
                  '|', ('sab_buy_done', '=', False), ('sab_buy_scope_issue_count', '>', 0)]
        query = query.strip()[:120] if isinstance(query, str) else ''
        if query:
            # Search only projects readable by this user. Do not let a package
            # search reveal a private project's reference or name.
            project_ids = []
            try:
                project_ids = self.env['project.project'].search([
                    '|', ('sab_project_reference', 'ilike', query), ('name', 'ilike', query),
                ]).ids
            except AccessError:
                pass
            order_package_ids = self._sab_worklist_order_package_ids(query)
            domain += ['|', '|', '|', ('procurement_reference', 'ilike', query),
                       ('name', 'ilike', query), ('project_id', 'in', project_ids),
                       ('id', 'in', order_package_ids)]
        page_size = 20
        total = packages.search_count(domain)
        offset = offset if type(offset) is int else 0
        offset = min(max(offset, 0), max(0, ((total - 1) // page_size) * page_size))
        rows = []
        for package in packages.search(domain, order=_worklist_order(sort),
                                       offset=offset, limit=page_size):
            row = package.read(['name', 'procurement_reference', 'purchase_released_at',
                                'sab_dashboard_project_reference', 'sab_dashboard_project_name',
                                'source_cabinet_count', 'procurement_acknowledged',
                                'sab_order_overview', 'sab_has_orders'])[0]
            # Disposition and physical availability are separate: an ordered
            # item may still be missing from the warehouse. Reuse the existing
            # access-checked demand scope and established progress fields.
            row.update(material_lines=None, available_percent=None, missing_percent=None,
                       picking_user=None, uncovered_lines=None, scope_issue_count=None)
            try:
                demands, uncovered = package._sab_worklist_uncovered()
                scope_issues = package._sab_worklist_scope_issue_ids()
                row['scope_issue_count'] = len(scope_issues)
                source = package.line_ids.filtered(lambda line: not line.optional and not line.sab_material_removed)
                row.update(material_lines=len(source), uncovered_lines=len(uncovered))
                if demands:
                    demands.check_access('read')
                    progress = package.read(['sab_material_available_percent',
                                             'sab_material_missing_percent', 'picking_user_id'])[0]
                    row['picking_user'] = progress['picking_user_id'][1] if progress['picking_user_id'] else None
                    if not scope_issues:
                        row.update(available_percent=progress['sab_material_available_percent'],
                                   missing_percent=progress['sab_material_missing_percent'])
            except (AccessError, ValidationError):
                # Never turn inaccessible evidence into a zero count/percentage.
                pass
            # IDs and status come from the same access-checked relation as the
            # existing group navigation; never resolve names as record IDs.
            row['linked_orders'] = [
                {'id': order.id, 'name': order.name, 'status': order.sab_dashboard_order_status}
                for order in sorted(package._sab_visible_orders(),
                                    key=lambda order: (order.name or '', order.id), reverse=True)]
            rows.append(row)
        return {'rows': rows, 'total': total, 'offset': offset, 'page_size': page_size}
