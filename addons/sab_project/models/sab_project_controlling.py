from math import isfinite

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


def _contract_basis(project):
    """Current confirmed net contract, plus only matching approved NTG deltas.

    Resolve the complete scope, then check it under the caller's own rights.
    A quotation, copied revision, down payment or currency mismatch must not
    silently inflate the project contribution margin.
    """
    try:
        project.check_access('read')
        company = project.company_id or project.env.company
        currency = company.currency_id
        if not currency or company != project.env.company:
            return 0.0, 'review'
        orders = project.sudo().sab_sale_order_ids.with_env(project.env)
        orders.check_access('read')
        # Shared native projects can have no company. Never combine contracts
        # from different companies in one project total.
        if not project.company_id and any(order.company_id != company for order in orders):
            return 0.0, 'review'
        originals = orders.filtered(lambda order: not order.sab_purchase_ntg_review
                                    and order.state in ('sale', 'done'))
        reviews = orders.filtered('sab_purchase_ntg_review')
        linked = orders.filtered(lambda order: not order.sab_purchase_ntg_review).sudo().mapped('sab_purchase_ntg_review_ids')
        if set(linked.ids) != set(reviews.ids):
            return 0.0, 'review'
        if not originals:
            return (0.0, 'review') if reviews else (0.0, 'no_order')
        if any(order.company_id != company or order.currency_id != currency
               or order.sab_project_id != project for order in originals | reviews):
            return 0.0, 'review'
        total = 0.0
        pending = False
        for order in originals:
            # Two confirmed members of a normal revision chain may contain
            # the same contractual positions; do not guess which supersedes.
            seen = {order.id}
            ancestor = order.sab_revision_of_id
            while ancestor:
                if ancestor not in orders or ancestor.id in seen or ancestor in originals:
                    return 0.0, 'review'
                seen.add(ancestor.id)
                ancestor = ancestor.sab_revision_of_id
            rows = order.sudo().order_line.with_env(project.env)
            rows.check_access('read')
            base = sum(row.price_subtotal for row in rows if not row.display_type and not row.is_downpayment)
            approved = order.sab_purchase_ntg_documented_current_net
            if (not all(isfinite(value) and value >= 0 for value in (base, approved))
                    or order.sab_purchase_ntg_stale_count):
                return 0.0, 'review'
            pending = pending or bool(order.sab_purchase_ntg_open_count)
            total += currency.round(base + approved + order._sab_trip_extra_net())
        # A revision attached to an unconfirmed origin cannot contribute.
        if any(review.sab_revision_of_id not in originals for review in reviews):
            return 0.0, 'review'
        if not isfinite(total):
            return 0.0, 'review'
        return currency.round(total), 'open' if pending else 'confirmed'
    except (AccessError, ValidationError):
        return 0.0, 'review'


def _contract_hours(project, status):
    """Use confirmed base hours and only documented additive NTG minutes."""
    if status not in ('confirmed', 'open'):
        return None
    try:
        orders = project.sudo().sab_sale_order_ids.with_env(project.env)
        orders.check_access('read')
        originals = orders.filtered(lambda order: not order.sab_purchase_ntg_review
                                    and order.state in ('sale', 'done'))
        if not originals:
            return None
        hours = 0.0
        for order in originals:
            base = order.sab_calculated_hours
            if not isfinite(base) or base < 0:
                return None
            hours += base
        for review in orders.filtered('sab_purchase_ntg_review'):
            if review.sab_purchase_ntg_overview_status != 'documented':
                continue
            snapshot = review.sab_purchase_ntg_approved_snapshot
            if review.sab_revision_of_id not in originals or not isinstance(snapshot, dict):
                return None
            rows = snapshot.get('lines')
            if not isinstance(rows, list) or not rows:
                return None
            for row in rows:
                minutes, quantity = row['minutes_per_unit'], row['quantity']
                if not isfinite(minutes) or minutes < 0 or not isfinite(quantity) or quantity <= 0:
                    return None
                hours += minutes * quantity / 60.0
        return hours if isfinite(hours) else None
    except (AccessError, ValidationError, KeyError, TypeError, ValueError, OverflowError):
        return None


def _booked_cost_sources(project, status):
    """Return the complete readable source records and the exact valued totals."""
    if not project or not isinstance(project.id, int) or not project.id:
        return None
    try:
        project.check_access('read')
        if project.company_id and project.company_id != project.env.company:
            return None
        if not project.company_id and status not in ('confirmed', 'open'):
            return None
        entries = project.env['sab.time.entry'].sudo().search([
            ('project_id', '=', project.id), ('state', '=', 'confirmed')]).with_env(project.env)
        issues = project.env['sab.stock.movement'].sudo().search([
            ('project_id', '=', project.id), ('movement_type', '=', 'issue')]).with_env(project.env)
        entries.check_access('read')
        issues.check_access('read')
        issues = issues.filtered(lambda row: row.odoo_bridge_event != 'return_issue')
        quantities = entries.mapped('hours')
        labor = entries.mapped('cost_total')
        material = issues.mapped('total_value')
        if not all(isfinite(value) and value >= 0 for value in quantities + labor + material):
            return None
        totals = (sum(quantities), sum(labor), sum(material))
        return (totals, entries, issues) if all(isfinite(value) for value in totals) else None
    except (AccessError, ValidationError):
        return None


def _booked_costs(project, status):
    sources = _booked_cost_sources(project, status)
    return sources[0] if sources is not None else None


_BILLING_GROUPS = 'account.group_account_invoice,base.group_system'
_BILLING_MOVE_PATHS = ('order_line.invoice_lines.move_id', 'sab_purchase_ntg_final_move_ids',
    'sab_purchase_ntg_review_ids.sab_purchase_ntg_separate_move_ids',
    'sab_purchase_ntg_review_ids.order_line.invoice_lines.move_id')
_BILLING_MOVE_FIELDS = ('state', 'move_type', 'payment_state', 'company_id', 'currency_id',
    'partner_id.commercial_partner_id', 'amount_untaxed', 'invoice_line_ids',
    'invoice_line_ids.display_type', 'invoice_line_ids.price_subtotal', 'invoice_line_ids.sale_line_ids',
    'invoice_line_ids.sale_line_ids.order_id', 'invoice_line_ids.sale_line_ids.sab_calculation_source_line_id')
_BILLING_DEPENDS = tuple('project_id.sab_sale_order_ids.' + path + suffix + field
    for path in _BILLING_MOVE_PATHS for suffix in ('.', '.reversal_move_ids.') for field in _BILLING_MOVE_FIELDS)


def _project_billing_history(project, status):
    """Sum uniquely linked posted net documents, never receivables or draft revenue."""
    from .sab_purchase_ntg_final_draft import _ntg_history_net

    if status not in ('confirmed', 'open') or not project:
        return None
    try:
        project.check_access('read')
        env = project.env
        if not (env.is_superuser() or env.user.has_group('account.group_account_invoice')
                or env.user.has_group('base.group_system')):
            return None
        orders = project.sudo().sab_sale_order_ids.with_env(env)
        orders.check_access('read')
        originals = orders.filtered(lambda order: not order.sab_purchase_ntg_review
                                    and order.state in ('sale', 'done'))
        if not originals:
            return None
        all_moves = env['account.move'].browse()
        total = 0.0
        for origin in originals:
            if origin.sab_purchase_ntg_review_ids:
                _origin, scope, moves = origin._sab_ntg_billing_history_scope()
                if _origin != origin or any(order not in orders for order in scope):
                    return None
            else:
                scope = origin
                full = origin.sudo()
                moves = full.invoice_ids | full.order_line.invoice_lines.move_id
                frontier = moves
                while frontier:
                    related = (frontier.sab_purchase_ntg_correction_ids | env['account.move'].sudo().search([
                        ('reversed_entry_id', 'in', frontier.ids)])) - moves
                    moves |= related
                    frontier = related
                moves = moves.with_env(env)
            moves.check_access('read')
            if any(move.company_id != origin.company_id or move.move_type not in ('out_invoice', 'out_refund')
                   for move in moves) or set(all_moves.ids).intersection(moves.ids):
                return None
            rows = moves.sudo().invoice_line_ids.with_env(env)
            rows.check_access('read')
            rows.sudo().sale_line_ids.with_env(env).check_access('read')
            total += _ntg_history_net(origin, scope, moves)
            trips, extra, _pending = origin._sab_trip_history()
            if trips & (moves | all_moves):
                return None
            total += extra
            all_moves |= moves | trips
        if not isfinite(total):
            return None
        return env.company.currency_id.round(total), all_moves.filtered(lambda move: move.state == 'posted')
    except (AccessError, ValidationError):
        return None


def _allocated_service_cost(distribution, account_id, balance):
    """Company-currency journal balance allocated to the exact project account."""
    if not isinstance(distribution, dict) or not isfinite(balance):
        return None
    share = 0.0
    for key, percentage in distribution.items():
        if not isinstance(key, str):
            return None
        ids = key.split(',')
        if (not all(part.isascii() and part.isdecimal() for part in ids)
                or len(set(ids)) != len(ids)
                or isinstance(percentage, bool) or not isinstance(percentage, (int, float))
                or not isfinite(percentage) or percentage < 0 or percentage > 100):
            return None
        if str(account_id) in ids:
            share += percentage
    if not 0 < share <= 100.000001:
        return None
    result = balance * min(share, 100.0) / 100.0
    return result if isfinite(result) else None


def _project_external_service_costs(project, status):
    """Read posted, analytically allocated vendor service expenses only."""
    if not project or status not in ('confirmed', 'open'):
        return None
    try:
        project.check_access('read')
        env = project.env
        if not (env.is_superuser() or env.user.has_group('account.group_account_invoice')
                or env.user.has_group('base.group_system')):
            return None
        company = env.company
        account = project.account_id
        if (project.company_id and project.company_id != company) or not account:
            return None
        account.check_access('read')
        if account.company_id and account.company_id != company:
            return None
        # An analytic account shared by two projects is not an allocation key.
        if env['project.project'].sudo().with_context(active_test=False).search_count([
                ('account_id', '=', account.id), ('id', '!=', project.id)]):
            return None
        rows = env['account.move.line'].sudo().with_context(account_report_analytic_groupby=False).search([
            ('company_id', '=', company.id), ('parent_state', '=', 'posted'),
            ('move_id.move_type', 'in', ('in_invoice', 'in_refund')),
            ('display_type', '=', 'product'), ('product_id.type', '=', 'service'),
            ('account_id.account_type', 'in', ('expense', 'expense_direct_cost', 'expense_other')),
            ('analytic_distribution', 'in', [account.id]),
        ]).with_env(env)
        rows.check_access('read')
        moves = rows.sudo().move_id.with_env(env)
        moves.check_access('read')
        rows.sudo().product_id.with_env(env).check_access('read')
        rows.sudo().account_id.with_env(env).check_access('read')
        # Never add a service invoice to an existing issue-cost position for
        # the same product. The overlap requires an explicit reconciliation.
        issues = env['sab.stock.movement'].sudo().search([
            ('project_id', '=', project.id), ('movement_type', '=', 'issue')])
        issued_products = issues.mapped('odoo_product_id') | issues.mapped('product_id.odoo_product_id')
        if set(issued_products.ids).intersection(rows.mapped('product_id').ids):
            return None
        total = 0.0
        for row in rows:
            amount = _allocated_service_cost(row.analytic_distribution, account.id, row.balance)
            if amount is None:
                return None
            total += amount
        if not isfinite(total):
            return None
        return company.currency_id.round(total), rows
    except (AccessError, ValidationError, TypeError, ValueError, OverflowError):
        return None


def _project_posted_expenses(project, status):
    """Independent posted analytic expense-account view, not additive cost."""
    if not project or status not in ('confirmed', 'open'):
        return None
    try:
        project.check_access('read')
        env = project.env
        if not (env.is_superuser() or env.user.has_group('account.group_account_invoice')
                or env.user.has_group('base.group_system')):
            return None
        company = env.company
        account = project.account_id
        if (project.company_id and project.company_id != company) or not account:
            return None
        account.check_access('read')
        if account.company_id and account.company_id != company:
            return None
        if env['project.project'].sudo().with_context(active_test=False).search_count([
                ('account_id', '=', account.id), ('id', '!=', project.id)]):
            return None
        rows = env['account.move.line'].sudo().with_context(account_report_analytic_groupby=False).search([
            ('company_id', '=', company.id), ('parent_state', '=', 'posted'),
            ('account_id.account_type', 'in', ('expense', 'expense_direct_cost', 'expense_other')),
            ('analytic_distribution', 'in', [account.id]),
        ]).with_env(env)
        rows.check_access('read')
        rows.sudo().move_id.with_env(env).check_access('read')
        rows.sudo().account_id.with_env(env).check_access('read')
        total = 0.0
        for row in rows:
            amount = _allocated_service_cost(row.analytic_distribution, account.id, row.balance)
            if amount is None:
                return None
            total += amount
        if not isfinite(total):
            return None
        return company.currency_id.round(total), rows
    except (AccessError, ValidationError, TypeError, ValueError, OverflowError):
        return None


class SabProjectControlling(models.Model):
    _name = "sab.project.controlling"
    _description = "SAB-P Projektnachkalkulation"
    _rec_name = "project_id"

    project_id = fields.Many2one(comodel_name="project.project", string="Projekt", required=True, ondelete="cascade", index=True)
    currency_id = fields.Many2one("res.currency", string="Währung", compute="_compute_currency_id", readonly=True)
    calculated_hours = fields.Float(string="Beauftragte Sollstunden", compute="_compute_values",
        help="Bestätigte Kalkulationsstunden plus dokumentierte zusätzliche NTG-Minuten; keine kopierten Angebotsstunden.")
    hours_basis_available = fields.Boolean(string="Sollstundenbasis verfügbar", compute="_compute_values")
    actual_cost_basis_status = fields.Selection([
        ("booked", "Gebuchte Zeit- und Lagerjournalwerte"), ("review", "Ist-Daten nicht eindeutig oder nicht vollständig lesbar")],
        string="Ist-Datenbasis", compute="_compute_values")
    actual_hours = fields.Float(string="Gebuchte Ist-Stunden", compute="_compute_values")
    hours_variance = fields.Float(string="Abweichung Stunden", compute="_compute_values")
    hours_variance_percent = fields.Float(string="Abweichung Stunden (%)", compute="_compute_values")
    actual_labor_cost = fields.Monetary(string="Lohnkosten lt. Zeitbuchung", currency_field="currency_id", compute="_compute_values")
    material_issue_cost = fields.Monetary(
        string="Materialentnahmen",
        currency_field="currency_id",
        compute="_compute_values",
        help="Historischer Bewegungswert der projektbezogenen Lagerentnahmen ohne Lieferantenretouren; keine vollständige Finanzbuchhaltung.",
    )
    offer_amount = fields.Monetary(string="Verbindlicher Auftragswert netto", currency_field="currency_id", compute="_compute_values",
        help="Bestätigte Vertragspositionen ohne Abschläge plus eindeutig dokumentierte Nachträge; kein Rechnungs- oder Zahlungssaldo.")
    contract_basis_status = fields.Selection([
        ("confirmed", "Bestätigte Vertragsbasis"), ("open", "Bestätigte Basis – Nachträge offen"),
        ("no_order", "Noch kein bestätigter Auftrag"), ("review", "Vertragsbasis nicht eindeutig / nicht lesbar")],
        string="Vertragsstand", compute="_compute_values")
    actual_direct_cost = fields.Monetary(string="Gebuchte Direktkosten", currency_field="currency_id", compute="_compute_values")
    contribution_margin = fields.Monetary(string="Teil-Deckungsbeitrag Zeit / Material", currency_field="currency_id", compute="_compute_values")
    contribution_margin_percent = fields.Float(string="Teil-Deckungsbeitrag Zeit / Material (%)", compute="_compute_values")
    result_status = fields.Selection(
        selection=[("positive", "Positiv"), ("warning", "Kritisch"), ("negative", "Negativ")],
        string="Ergebnisstatus",
        compute="_compute_values",
    )

    billing_history_status = fields.Selection([
        ('available', 'Verknüpfte Buchungsbelege eindeutig'),
        ('review', 'Belege oder Vertragsbasis prüfen')], string='Abrechnungsdatenbasis',
        compute='_compute_billing_history', compute_sudo=False, groups=_BILLING_GROUPS)
    billed_net = fields.Monetary(string='Gebucht netto (Rechnungen abzgl. Gutschriften)', currency_field='currency_id',
        compute='_compute_billing_history', compute_sudo=False, groups=_BILLING_GROUPS)
    billing_delta = fields.Monetary(string='Rechnerische Netto-Differenz zum Auftragswert', currency_field='currency_id',
        compute='_compute_billing_history', compute_sudo=False, groups=_BILLING_GROUPS,
        help='Verbindlicher Netto-Auftragswert minus verknüpfte gebuchte Nettorechnungen einschließlich Abschlägen und Gutschriften. '
             'Kein Zahlungssaldo, keine Schlussrechnungsfreigabe. Nicht verknüpfte Belege sind nicht enthalten.')

    @api.depends('contract_basis_status', 'offer_amount', 'project_id.sab_sale_order_ids.invoice_ids',
        'project_id.sab_sale_order_ids.sab_trip_slip_ids.sab_trip_bill_ids.state',
        'project_id.sab_sale_order_ids.sab_trip_slip_ids.sab_trip_bill_ids.reversal_move_ids.state',
        'project_id.sab_sale_order_ids.partner_invoice_id.commercial_partner_id', *_BILLING_DEPENDS)
    @api.depends_context('uid', 'company')
    def _compute_billing_history(self):
        for record in self:
            result = _project_billing_history(record.project_id, record.contract_basis_status)
            record.billing_history_status = 'available' if result is not None else 'review'
            record.billed_net = result[0] if result is not None else 0.0
            record.billing_delta = (record.currency_id.round(record.offer_amount - result[0])
                                    if result is not None else 0.0)

    def action_open_billing_history(self):
        self.ensure_one()
        self.check_access('read')
        result = _project_billing_history(self.project_id, self.contract_basis_status)
        if result is None:
            raise AccessError('Die Abrechnungshistorie ist nicht eindeutig lesbar oder die Vertragsbasis ist ungeklärt.')
        return {'type': 'ir.actions.act_window', 'name': 'Projekt – gebuchte Kundenrechnungen und Gutschriften',
                'res_model': 'account.move', 'view_mode': 'list,form', 'target': 'current',
                'views': [(self.env.ref('sab_project.view_account_move_sab_ntg_billing_history_list').id, 'list'), (False, 'form')],
                'domain': [('id', 'in', result[1].ids)],
                'context': {'create': False, 'edit': False, 'delete': False}}


    external_service_status = fields.Selection([
        ('available', 'Zugeordnete gebuchte Fremdleistungen'),
        ('review', 'Kostenstellenzuordnung oder Leserechte prüfen')],
        string='Fremdleistungsdatenbasis', compute='_compute_external_services',
        compute_sudo=False, groups=_BILLING_GROUPS)
    external_service_cost = fields.Monetary(string='Gebuchte Fremdleistungen (Sachkonto)',
        currency_field='currency_id', compute='_compute_external_services',
        compute_sudo=False, groups=_BILLING_GROUPS)
    external_service_result = fields.Monetary(string='Teil-Deckungsbeitrag inkl. Fremdleistungen',
        currency_field='currency_id', compute='_compute_external_services',
        compute_sudo=False, groups=_BILLING_GROUPS)
    external_service_result_available = fields.Boolean(compute='_compute_external_services',
        compute_sudo=False, groups=_BILLING_GROUPS)

    @api.depends('project_id.account_id', 'project_id.account_id.company_id',
        'contract_basis_status', 'actual_cost_basis_status', 'contribution_margin',
        'project_id.sab_controlling_movement_ids.odoo_product_id')
    @api.depends_context('uid', 'company')
    def _compute_external_services(self):
        for record in self:
            result = _project_external_service_costs(record.project_id, record.contract_basis_status)
            available = result is not None and record.actual_cost_basis_status == 'booked'
            record.external_service_status = 'available' if result is not None else 'review'
            record.external_service_cost = result[0] if result is not None else 0.0
            record.external_service_result_available = available
            record.external_service_result = (record.currency_id.round(record.contribution_margin - result[0])
                                              if available else 0.0)

    def action_open_external_service_lines(self):
        self.ensure_one()
        self.check_access('read')
        result = _project_external_service_costs(self.project_id, self.contract_basis_status)
        if result is None:
            raise AccessError('Die Fremdleistungsbelege sind nicht eindeutig zuordenbar oder lesbar.')
        return {'type': 'ir.actions.act_window', 'name': 'Projekt – gebuchte Fremdleistungspositionen',
                'res_model': 'account.move.line', 'view_mode': 'list,form', 'target': 'current',
                'domain': [('id', 'in', result[1].ids)],
                'context': {'create': False, 'edit': False, 'delete': False}}

    accounting_expense_status = fields.Selection([
        ('available', 'Gebuchte zugeordnete Sachkontenwerte'),
        ('review', 'Kostenstellenzuordnung oder Leserechte prüfen')],
        string='FiBu-Datenbasis', compute='_compute_accounting_expenses',
        compute_sudo=False, groups=_BILLING_GROUPS)
    accounting_expense_total = fields.Monetary(string='FiBu: zugeordnete gebuchte Aufwendungen',
        currency_field='currency_id', compute='_compute_accounting_expenses',
        compute_sudo=False, groups=_BILLING_GROUPS)
    accounting_expense_delta_available = fields.Boolean(compute='_compute_accounting_expenses',
        compute_sudo=False, groups=_BILLING_GROUPS)
    accounting_expense_delta = fields.Monetary(string='FiBu minus Zeit/Material/Fremdleistungen',
        currency_field='currency_id', compute='_compute_accounting_expenses',
        compute_sudo=False, groups=_BILLING_GROUPS,
        help='Rechnerische Abweichung zweier verschiedener Bewertungsgrundlagen; keine zusätzlichen Projektkosten.')

    @api.depends('project_id.account_id', 'project_id.account_id.company_id',
        'contract_basis_status', 'actual_direct_cost', 'external_service_cost', 'external_service_result_available')
    @api.depends_context('uid', 'company')
    def _compute_accounting_expenses(self):
        for record in self:
            result = _project_posted_expenses(record.project_id, record.contract_basis_status)
            available = result is not None and record.external_service_result_available
            record.accounting_expense_status = 'available' if result is not None else 'review'
            record.accounting_expense_total = result[0] if result is not None else 0.0
            record.accounting_expense_delta_available = available
            record.accounting_expense_delta = (record.currency_id.round(
                result[0] - record.actual_direct_cost - record.external_service_cost) if available else 0.0)

    def action_open_accounting_expense_lines(self):
        self.ensure_one()
        self.check_access('read')
        result = _project_posted_expenses(self.project_id, self.contract_basis_status)
        if result is None:
            raise AccessError('Die FiBu-Aufwendungen sind nicht eindeutig zuordenbar oder lesbar.')
        return {'type': 'ir.actions.act_window', 'name': 'Projekt – gebuchte zugeordnete Aufwandspositionen',
                'res_model': 'account.move.line', 'view_mode': 'list,form', 'target': 'current',
                'domain': [('id', 'in', result[1].ids)],
                'context': {'create': False, 'edit': False, 'delete': False}}

    def _action_open_booked_cost_source(self, source):
        self.ensure_one()
        self.check_access('read')
        if not (self.env.is_superuser() or self.env.user.has_group('project.group_project_manager')):
            raise AccessError('Die gebuchten Kostenquellen sind nur für Projektmanager verfügbar.')
        sources = _booked_cost_sources(self.project_id, self.contract_basis_status)
        if sources is None:
            raise AccessError('Die Ist-Kostenbasis ist nicht eindeutig oder nicht vollständig lesbar.')
        if source == 'time':
            rows = sources[1]
            name = 'Projekt – gebuchte Zeitkosten'
            view = 'sab_project.view_sab_time_entry_list'
        elif source == 'material':
            rows = sources[2]
            name = 'Projekt – bewertete Materialentnahmen'
            view = 'sab_project.view_sab_project_controlling_stock_sources_list'
        else:
            raise ValidationError('Unbekannte Ist-Kostenquelle.')
        return {'type': 'ir.actions.act_window', 'name': name,
                'res_model': rows._name, 'view_mode': 'list,form', 'target': 'current',
                'views': [(self.env.ref(view).id, 'list'), (False, 'form')],
                'domain': [('id', 'in', rows.ids)],
                'context': {'create': False, 'edit': False, 'delete': False}}

    def action_open_booked_time(self):
        return self._action_open_booked_cost_source('time')

    def action_open_booked_material(self):
        return self._action_open_booked_cost_source('material')


    _project_unique = models.Constraint("UNIQUE(project_id)", "Für dieses Projekt existiert bereits eine Nachkalkulation.")

    @api.depends("project_id.company_id", "project_id.company_id.currency_id")
    @api.depends_context("company")
    def _compute_currency_id(self):
        for record in self:
            record.currency_id = (record.project_id.company_id or record.env.company).currency_id

    @api.depends("project_id", "project_id.company_id", "project_id.company_id.currency_id", "project_id.sab_calculated_hours",
        "project_id.sab_sale_order_ids.state", "project_id.sab_sale_order_ids.company_id",
        "project_id.sab_sale_order_ids.currency_id", "project_id.sab_sale_order_ids.sab_revision_of_id",
        "project_id.sab_sale_order_ids.sab_purchase_ntg_review", "project_id.sab_sale_order_ids.sab_purchase_ntg_review_ids",
        "project_id.sab_sale_order_ids.sab_purchase_ntg_documented_current_net",
        "project_id.sab_sale_order_ids.sab_purchase_ntg_open_count", "project_id.sab_sale_order_ids.sab_purchase_ntg_stale_count",
        "project_id.sab_sale_order_ids.order_line.price_subtotal", "project_id.sab_sale_order_ids.order_line.display_type",
        "project_id.sab_sale_order_ids.order_line.is_downpayment",
        "project_id.sab_sale_order_ids.sab_trip_slip_ids.sab_trip_number",
        "project_id.sab_sale_order_ids.sab_calculated_hours",
        "project_id.sab_sale_order_ids.sab_purchase_ntg_overview_status",
        "project_id.sab_sale_order_ids.sab_purchase_ntg_approved_snapshot",
        "project_id.sab_controlling_time_ids.state", "project_id.sab_controlling_time_ids.hours",
        "project_id.sab_controlling_time_ids.cost_total", "project_id.sab_controlling_movement_ids.total_value",
        "project_id.sab_controlling_movement_ids.movement_type", "project_id.sab_controlling_movement_ids.odoo_bridge_event")
    @api.depends_context('uid', 'company')
    def _compute_values(self):
        for record in self:
            project = record.project_id
            if not project:
                record.hours_basis_available = False
                record.actual_cost_basis_status = "review"
                record.calculated_hours = 0.0
                record.actual_hours = 0.0
                record.hours_variance = 0.0
                record.hours_variance_percent = 0.0
                record.actual_labor_cost = 0.0
                record.material_issue_cost = 0.0
                record.offer_amount = 0.0
                record.contract_basis_status = "no_order"
                record.actual_direct_cost = 0.0
                record.contribution_margin = 0.0
                record.contribution_margin_percent = 0.0
                record.result_status = "warning"
                continue

            offer_amount, basis_status = _contract_basis(project)
            planned = _contract_hours(project, basis_status)
            booked = _booked_costs(project, basis_status)
            calculated_hours = planned if planned is not None else 0.0
            actual_hours, labor_cost, issue_cost = booked if booked is not None else (0.0, 0.0, 0.0)
            direct_cost = labor_cost + issue_cost
            available = basis_status in ("confirmed", "open") and booked is not None
            contribution = offer_amount - direct_cost if available else 0.0
            contribution_percent = (contribution / offer_amount * 100.0) if available and offer_amount else 0.0
            variance_available = planned is not None and booked is not None

            record.hours_basis_available = planned is not None
            record.actual_cost_basis_status = "booked" if booked is not None else "review"
            record.calculated_hours = calculated_hours
            record.actual_hours = actual_hours
            record.hours_variance = actual_hours - calculated_hours if variance_available else 0.0
            record.hours_variance_percent = ((actual_hours - calculated_hours) / calculated_hours * 100.0
                                             if variance_available and calculated_hours else 0.0)
            record.actual_labor_cost = labor_cost
            record.material_issue_cost = issue_cost
            record.offer_amount = offer_amount
            record.contract_basis_status = basis_status
            record.actual_direct_cost = direct_cost
            record.contribution_margin = contribution
            record.contribution_margin_percent = contribution_percent
            record.result_status = ("warning" if basis_status != "confirmed" or booked is None or planned is None else
                                    "negative" if contribution < 0 else ("warning" if contribution_percent < 10.0 else "positive"))


class SabProjectControllingSources(models.Model):
    _inherit = "project.project"

    sab_controlling_time_ids = fields.One2many("sab.time.entry", "project_id",
        groups="project.group_project_manager", readonly=True)
    sab_controlling_movement_ids = fields.One2many("sab.stock.movement", "project_id",
        groups="project.group_project_manager", readonly=True)

    def action_open_sab_controlling(self):
        """Open the exact project cost record without creating one implicitly."""
        self.ensure_one()
        if not isinstance(self.id, int) or self.id <= 0 or not self.exists():
            raise ValidationError('Bitte zuerst das Projekt speichern.')
        if not (self.env.is_superuser() or self.env.user.has_group('project.group_project_manager')):
            raise AccessError('Die Nachkalkulation ist hier nur für Projektmanager verfügbar.')
        self.check_access('read')
        if self.company_id and self.company_id != self.env.company:
            raise AccessError('Bitte zuerst in die Firma des Projekts wechseln.')
        controlling = self.env['sab.project.controlling'].search([('project_id', '=', self.id)], limit=1)
        context = {'default_project_id': self.id, 'delete': False, 'duplicate': False}
        action = {'type': 'ir.actions.act_window', 'name': 'Projekt-Nachkalkulation',
                  'res_model': 'sab.project.controlling', 'view_mode': 'form', 'target': 'current',
                  'views': [(self.env.ref('sab_project.view_sab_project_controlling_form').id, 'form')],
                  'domain': [('project_id', '=', self.id)], 'context': context}
        if controlling:
            controlling.check_access('read')
            action['res_id'] = controlling.id
            context.update({'create': False, 'edit': False})
        return action
