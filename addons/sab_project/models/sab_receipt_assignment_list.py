import math

from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_stock_booking_boundary import completed_move_ids, newly_completed_moves


def _receipt_journal_matches(row, receipts, unit):
    """Use only the booked mirror and its frozen allocation, not today's supplier price."""
    if not unit or len(receipts) != 1:
        return False
    receipt = receipts[0]
    if (receipt.movement_type != 'receipt' or receipt.odoo_bridge_event != 'receipt'
            or receipt.odoo_stock_move_id != row.stock_move_id
            or receipt.odoo_product_id != row.product_id
            or receipt.purchase_requirement_id != row.purchase_requirement_id
            or receipt.project_id != row.project_id or receipt.unit != unit
            or not receipt.sab_receipt_allocation_known):
        return False
    values = (receipt.quantity, receipt.sab_receipt_project_quantity,
              receipt.unit_cost, receipt.total_value, row.quantity_received,
              row.quantity_project, row.quantity_free_stock)
    if any(not math.isfinite(value) or value < 0 for value in values):
        return False
    tolerance = 0.000500001
    return (receipt.quantity > 0 and row.quantity_received > 0
            and abs(receipt.quantity - row.quantity_received) <= tolerance
            and abs(receipt.sab_receipt_project_quantity - row.quantity_project) <= tolerance
            and abs(receipt.quantity - receipt.sab_receipt_project_quantity
                    - row.quantity_free_stock) <= tolerance
            and receipt.sab_receipt_project_quantity <= receipt.quantity + tolerance
            and abs(receipt.total_value - receipt.quantity * receipt.unit_cost) <= 0.000050001)


def _stock_balance_scope_for_product(product, company):
    if not (company.env.user.has_group('account.group_account_manager')
            and company.env.user.has_group('stock.group_stock_manager')):
        raise AccessError(_('Lagerleitung und Buchhaltungsleitung sind für den firmenweiten Bestandsabgleich erforderlich.'))
    if company != company.env.company:
        raise AccessError(_('Für den Bestandsabgleich zuerst die Firma des Belegs aktivieren.'))
    company = company.with_context({}, allowed_company_ids=company.ids).with_company(company)
    company.check_access('read')
    for model in ('product.product', 'product.category', 'stock.move', 'stock.quant', 'account.move.line'):
        company.env[model].check_access('read')
    product = product.with_env(company.env)
    product.check_access('read')
    account = product._get_product_accounts()['stock_valuation']
    if not product.is_storable or not account:
        raise ValidationError(_('Kein natives Bestandsbewertungskonto für diesen Lagerartikel konfiguriert.'))
    account.check_access('read')
    configured = company.account_stock_valuation_id | company.env['product.category'].search_fetch(
        [('property_stock_valuation_account_id', '!=', False)],
        ['property_stock_valuation_account_id']).property_stock_valuation_account_id
    if account not in configured:
        raise ValidationError(_('Das Konto ist nicht als natives Bestandsbewertungskonto der Firma auflösbar.'))
    return product, company, account


def _stock_balance_values_for_scope(product, company, account):
    # Same native account grouping and date boundary as Odoo 19 stock closing.
    scope = {item: accounts for item, accounts in company._get_accounts_by_product().items()
             if accounts.get('valuation') == account}
    if product not in scope:
        raise ValidationError(_('Keine eindeutige native Bewertungsgrundlage für den Lagerartikel gefunden.'))
    as_of = company._get_company_today()
    stock = company.stock_value(scope, at_date=as_of).get(account)
    posted = company.stock_accounting_value(scope, at_date=as_of).get(account, 0.0)
    if stock is None or not all(math.isfinite(value) for value in (stock, posted)):
        raise ValidationError(_('Native Lagerbewertung oder gebuchter Kontensaldo nicht prüfbar.'))
    currency = company.currency_id
    stock, posted = currency.round(stock), currency.round(posted)
    return {'company_id': company.id, 'account_id': account.id,
            'currency_id': currency.id, 'as_of': as_of, 'product_count': len(scope),
            'stock_value': stock, 'accounting_value': posted,
            'difference': currency.round(stock - posted)}


class SabReceiptAssignmentList(models.Model):
    _name = "sab.receipt.assignment.list"
    _description = "Kommissionierungs- und Projektzuordnungsliste"
    _order = "generated_at desc, id desc"

    name = fields.Char(string="Bezeichnung", required=True, readonly=True)
    picking_id = fields.Many2one(
        "stock.picking",
        string="Wareneingang",
        required=True,
        readonly=True,
        ondelete="cascade",
        index=True,
    )
    partner_id = fields.Many2one(
        related="picking_id.partner_id",
        string="Lieferant",
        store=True,
        readonly=True,
    )
    purchase_order_ids = fields.Many2many(
        "purchase.order",
        string="Bestellungen",
        readonly=True,
    )
    generated_at = fields.Datetime(
        string="Erzeugt am",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    line_ids = fields.One2many(
        "sab.receipt.assignment.list.line",
        "assignment_list_id",
        string="Gelieferte Produkte",
        readonly=True,
    )
    printer_name = fields.Char(
        string="Zieldrucker",
        compute="_compute_printer_name",
    )

    _picking_unique = models.Constraint(
        "UNIQUE(picking_id)",
        "Für diesen Wareneingang existiert bereits eine Projektzuordnungsliste.",
    )

    def _compute_printer_name(self):
        parameters = self.env["ir.config_parameter"].sudo()
        configured = parameters.get_param("sab_project.receipt_assignment_printer")
        fallback = parameters.get_param(
            "sab_project.default_pdf_printer",
            "PDF-Drucker",
        )
        for assignment in self:
            assignment.printer_name = configured or fallback

    def action_print(self):
        self.ensure_one()
        return self.env.ref(
            "sab_project.action_report_sab_receipt_assignment_list"
        ).with_context(sab_printer_name=self.printer_name).report_action(self)


class SabReceiptAssignmentListLine(models.Model):
    _name = "sab.receipt.assignment.list.line"
    _description = "Position Projektzuordnungsliste"
    _order = "project_id, source_cabinet_bom_id, product_id, id"

    assignment_list_id = fields.Many2one(
        "sab.receipt.assignment.list",
        required=True,
        ondelete="cascade",
        index=True,
    )
    stock_move_id = fields.Many2one(
        "stock.move",
        string="Lagerbewegung",
        required=True,
        readonly=True,
        ondelete="restrict",
    )
    purchase_requirement_id = fields.Many2one(
        "sab.purchase.requirement",
        string="Materialposition",
        readonly=True,
        ondelete="set null",
    )
    purchase_order_id = fields.Many2one(
        "purchase.order",
        string="Bestellung",
        readonly=True,
        ondelete="set null",
    )
    project_id = fields.Many2one(
        "project.project",
        string="Projekt",
        readonly=True,
        ondelete="set null",
    )
    procurement_bom_id = fields.Many2one(
        "sab.project.bom",
        string="Materialanforderung",
        readonly=True,
        ondelete="set null",
    )
    source_cabinet_bom_id = fields.Many2one(
        "sab.project.bom",
        string="Verteiler / Schaltschrank",
        readonly=True,
        ondelete="set null",
    )
    product_id = fields.Many2one(
        "product.product",
        string="Produkt",
        required=True,
        readonly=True,
        ondelete="restrict",
    )
    supplier_article_number = fields.Char(
        string="Lieferanten-Art.-Nr.",
        readonly=True,
    )
    quantity_received = fields.Float(
        string="Geliefert",
        digits="Product Unit of Measure",
        readonly=True,
    )
    quantity_project = fields.Float(
        string="Projektmenge",
        digits="Product Unit of Measure",
        readonly=True,
    )
    quantity_free_stock = fields.Float(
        string="Freier Lagerbestand",
        digits="Product Unit of Measure",
        readonly=True,
    )
    uom_id = fields.Many2one(
        "uom.uom",
        string="Einheit",
        required=True,
        readonly=True,
        ondelete="restrict",
    )
    destination_location_id = fields.Many2one(
        "stock.location",
        string="Lagerziel",
        readonly=True,
        ondelete="set null",
    )


    sab_ledger_status = fields.Char(string="Bewertungsnachweis", compute="_compute_sab_ledger_values",
                                    compute_sudo=False, groups="sab_project.group_sab_purchasing,sab_project.group_sab_purchase_approver,base.group_system")
    sab_ledger_unit_cost = fields.Char(string="Gebuchter Journal-EK / Einheit", compute="_compute_sab_ledger_values",
                                       compute_sudo=False, groups="sab_project.group_sab_purchasing,sab_project.group_sab_purchase_approver,base.group_system")
    sab_ledger_value = fields.Char(string="Gebuchter Journalwert", compute="_compute_sab_ledger_values",
                                   compute_sudo=False, groups="sab_project.group_sab_purchasing,sab_project.group_sab_purchase_approver,base.group_system")
    sab_native_value = fields.Char(string="Aktueller nativer Lagerwert", compute="_compute_sab_ledger_values",
                                   compute_sudo=False, groups="sab_project.group_sab_purchasing,sab_project.group_sab_purchase_approver,base.group_system")

    @api.depends_context('uid', 'company')
    @api.depends('stock_move_id', 'stock_move_id.state', 'purchase_order_id', 'product_id',
                 'purchase_requirement_id', 'project_id', 'uom_id', 'quantity_received',
                 'quantity_project', 'quantity_free_stock')
    def _compute_sab_ledger_values(self):
        units = {self.env.ref(xmlid).id: unit for unit, xmlid in (
            ('pcs', 'uom.product_uom_unit'), ('m', 'uom.product_uom_meter'), ('kg', 'uom.product_uom_kgm'))}
        for row in self:
            row.sab_ledger_status = _("Kein eindeutiger Buchungsnachweis")
            row.sab_ledger_unit_cost = row.sab_ledger_value = row.sab_native_value = '—'
            try:
                move, order = row.stock_move_id, row.purchase_order_id
                row.assignment_list_id.check_access('read')
                move.check_access('read')
                order.check_access('read')
                if (not move or not order or move.company_id != self.env.company
                        or order.company_id != move.company_id or not order.sab_is_suite_order
                        or move.state != 'done' or move.picking_id != row.assignment_list_id.picking_id
                        or move.purchase_line_id.order_id != order or move.product_id != row.product_id
                        or move.origin_returned_move_id or move.location_id.usage != 'supplier'
                        or move.location_dest_id.usage not in ('internal', 'transit')):
                    continue
                receipts = self.env['sab.stock.movement'].search([
                    ('odoo_stock_move_id', '=', move.id), ('odoo_bridge_event', '=', 'receipt')], limit=2)
                if not _receipt_journal_matches(row, receipts, units.get(row.uom_id.id)):
                    continue
                receipt = receipts[0]
                currency = receipt.sab_receipt_currency_id
                if not currency:
                    row.sab_ledger_status = _("Journal vorhanden; Buchungswährung nicht nachgewiesen")
                    continue
                row.sab_ledger_status = _("Journal nachgewiesen")
                row.sab_ledger_unit_cost = '%s %.4f' % (currency.name, receipt.unit_cost)
                row.sab_ledger_value = '%s %.4f' % (currency.name, receipt.total_value)
                if ('value' in move._fields and currency == move.company_id.currency_id
                        and math.isfinite(move.value) and move.value >= 0):
                    row.sab_native_value = '%s %.4f' % (currency.name, move.value)
                    if not move.value and receipt.total_value > 0:
                        row.sab_ledger_status = _("Journal nachgewiesen; nativer Lagerwert 0 – prüfen")
            except AccessError:
                # No elevated access to the order, move, journal or valuation.
                continue


    def _sab_receipt_finance_scope(self):
        self.ensure_one()
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(_('Buchhaltungsleitung erforderlich.'))
        self.check_access('read')
        assignment, move, order = self.assignment_list_id, self.stock_move_id, self.purchase_order_id
        picking = assignment.picking_id
        for record in (assignment, picking, move, order):
            record.check_access('read')
        company = self.env.company
        if (not picking or not move or not order or not picking.sab_is_suite_receipt
                or picking.state != 'done' or move.state != 'done'
                or picking.company_id != company or move.company_id != company
                or order.company_id != company or not order.sab_is_suite_order
                or move.picking_id != picking or move.purchase_line_id.order_id != order
                or move.product_id != self.product_id or move.origin_returned_move_id
                or move.location_id.usage != 'supplier'
                or move.location_dest_id.usage not in ('internal', 'transit')):
            raise ValidationError(_('Kein eindeutiger abgeschlossener Lieferantenwareneingang der aktiven Firma.'))
        return move, company

    def _sab_receipt_finance_action(self, *, accounts=False):
        move, company = self._sab_receipt_finance_scope()
        lines = self.env['account.move.line'].with_context({}, allowed_company_ids=company.ids).with_company(company)
        lines.check_access('read')
        domain = [('company_id', '=', company.id), ('parent_state', '=', 'posted')]
        if accounts:
            resolved = move.product_id.with_company(company).product_tmpl_id.get_product_accounts()
            valuation = resolved['stock_valuation']
            variation = resolved['stock_variation'] or company.expense_account_id
            if not valuation or not variation:
                raise ValidationError(_('Bestandsbewertungs- und Bestandsveränderungskonto nicht vollständig konfiguriert.'))
            relevant = (valuation | variation | valuation.account_stock_expense_id
                        | move.location_id.valuation_account_id | move.location_dest_id.valuation_account_id)
            relevant.check_access('read')
            domain.append(('account_id', 'in', relevant.ids))
            title = _('Bestandskonten der Firma – keine Wareneingangszuordnung')
        else:
            document = move.account_move_id
            document.check_access('read')
            if document and (document.company_id != company or document.move_type != 'entry'):
                raise ValidationError(_('Der verknüpfte Finanzbeleg ist kein Bestandsjournal der aktiven Firma.'))
            posted = document.filtered(lambda record: record.state == 'posted')
            domain.append(('move_id', 'in', posted.ids))
            title = (_('Verknüpfter Finanzbeleg – gesamter Beleg, keine Positionswertzuordnung') if posted
                     else _('Kein direkt verknüpfter gebuchter Finanzbeleg'))
        return {'type': 'ir.actions.act_window', 'name': title, 'res_model': 'account.move.line',
                'view_mode': 'list', 'views': [(self.env.ref('sab_project.view_sab_finished_finance_line_list').id, 'list')],
                'domain': domain, 'context': {'allowed_company_ids': company.ids, 'create': False,
                                             'edit': False, 'delete': False}}

    def action_sab_receipt_finance(self):
        return self._sab_receipt_finance_action()

    def action_sab_receipt_accounts(self):
        return self._sab_receipt_finance_action(accounts=True)


    def _sab_receipt_stock_balance_scope(self):
        move, company = self._sab_receipt_finance_scope()
        return _stock_balance_scope_for_product(move.product_id, company)

    def _sab_receipt_stock_balance_values(self):
        return dict(_stock_balance_values_for_scope(*self._sab_receipt_stock_balance_scope()),
                    assignment_line_id=self.id)

    def action_sab_receipt_stock_balance(self):
        self.ensure_one()
        wizard = self.env['sab.receipt.stock.balance'].create({'assignment_line_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Bestandsabgleich – Firma / Bewertungskonto'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new',
                'views': [(self.env.ref('sab_project.view_sab_receipt_stock_balance').id, 'form')]}


class SabWarehouseStockBalance(models.Model):
    _inherit = 'product.template'

    sab_can_open_warehouse_balance = fields.Boolean(compute='_compute_sab_can_open_warehouse_balance')

    @api.depends_context('uid', 'company')
    @api.depends('is_storable', 'company_id', 'product_variant_ids')
    def _compute_sab_can_open_warehouse_balance(self):
        company = self.env.company
        allowed = (self.env.user.has_group('account.group_account_manager')
                   and self.env.user.has_group('stock.group_stock_manager'))
        for template in self:
            template.sab_can_open_warehouse_balance = bool(
                allowed and template.is_storable
                and (not template.company_id or template.company_id == company)
                and len(template.with_context(active_test=False).product_variant_ids) == 1)

    def _sab_warehouse_stock_balance_scope(self):
        self.ensure_one()
        if not (self.env.user.has_group('account.group_account_manager')
                and self.env.user.has_group('stock.group_stock_manager')):
            raise AccessError(_('Lagerleitung und Buchhaltungsleitung sind für den firmenweiten Bestandsabgleich erforderlich.'))
        self.check_access('read')
        company = self.env.company
        if self.company_id and self.company_id != company:
            raise AccessError(_('Für den Bestandsabgleich zuerst die Firma des Artikels aktivieren.'))
        variants = self.with_context(active_test=False).product_variant_ids
        if not self.is_storable or len(variants) != 1:
            raise ValidationError(_('Für den Bestandsabgleich ist ein eindeutiger Lagerartikel erforderlich.'))
        return _stock_balance_scope_for_product(variants, company)

    def action_sab_warehouse_stock_balance(self):
        self.ensure_one()
        wizard = self.env['sab.receipt.stock.balance'].create({'warehouse_template_id': self.id})
        return {'type': 'ir.actions.act_window', 'name': _('Bestandsabgleich – Firma / Bewertungskonto'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new',
                'views': [(self.env.ref('sab_project.view_sab_receipt_stock_balance').id, 'form')]}


class SabReceiptStockBalance(models.TransientModel):
    _name = 'sab.receipt.stock.balance'
    _description = 'Lesender Bestandsabgleich zum Bewertungskonto'

    assignment_line_id = fields.Many2one('sab.receipt.assignment.list.line', readonly=True, ondelete='cascade')
    production_id = fields.Many2one('sab.production.order', string='Fertigungsauftrag', readonly=True, ondelete='cascade')
    warehouse_template_id = fields.Many2one('product.template', string='Lagerartikel', readonly=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', string='Firma', required=True, readonly=True)
    account_id = fields.Many2one('account.account', string='Bestandsbewertungskonto', required=True, readonly=True)
    currency_id = fields.Many2one('res.currency', required=True, readonly=True)
    as_of = fields.Date(string='Stichtag', required=True, readonly=True)
    product_count = fields.Integer(string='Artikel auf diesem Konto', readonly=True)
    stock_value = fields.Monetary(string='Nativer Lagerwert', readonly=True)
    accounting_value = fields.Monetary(string='Gebuchter Kontensaldo', readonly=True)
    difference = fields.Monetary(string='Differenz Lagerwert minus Kontensaldo', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        if not (self.env.user.has_group('account.group_account_manager')
                and self.env.user.has_group('stock.group_stock_manager')):
            raise AccessError(_('Lagerleitung und Buchhaltungsleitung sind für den firmenweiten Bestandsabgleich erforderlich.'))
        prepared = []
        for vals in vals_list:
            if set(vals) == {'assignment_line_id'} and vals['assignment_line_id']:
                row = self.env['sab.receipt.assignment.list.line'].browse(vals['assignment_line_id']).exists()
                if not row:
                    raise ValidationError(_('Wareneingangsposition nicht vorhanden.'))
                prepared.append(dict(row._sab_receipt_stock_balance_values(), production_id=False, warehouse_template_id=False))
            elif set(vals) == {'production_id'} and vals['production_id']:
                production = self.env['sab.production.order'].browse(vals['production_id']).exists()
                if not production:
                    raise ValidationError(_('Fertigungsauftrag nicht vorhanden.'))
                scope = production._sab_finished_stock_balance_scope()
                prepared.append(dict(_stock_balance_values_for_scope(*scope), production_id=production.id,
                                     assignment_line_id=False, warehouse_template_id=False))
            elif set(vals) == {'warehouse_template_id'} and vals['warehouse_template_id']:
                template = self.env['product.template'].browse(vals['warehouse_template_id']).exists()
                if not template:
                    raise ValidationError(_('Lagerartikel nicht vorhanden.'))
                scope = template._sab_warehouse_stock_balance_scope()
                prepared.append(dict(_stock_balance_values_for_scope(*scope), warehouse_template_id=template.id,
                                     assignment_line_id=False, production_id=False))
            else:
                raise ValidationError(_('Bestandsabgleich ausschließlich aus einer Wareneingangsposition, einem Fertigungsauftrag oder einem Lagerartikel öffnen.'))
        return super().create(prepared)

    def write(self, vals):
        raise ValidationError(_('Bestandsabgleich nicht veränderbar. Bitte erneut öffnen.'))

    def _sab_balance_source_scope(self):
        self.ensure_one()
        if sum(bool(source) for source in (self.assignment_line_id, self.production_id, self.warehouse_template_id)) != 1:
            raise ValidationError(_('Eindeutiger Ursprung für Bestandsabgleich erforderlich.'))
        if self.warehouse_template_id:
            return self.warehouse_template_id._sab_warehouse_stock_balance_scope()
        if self.production_id:
            return self.production_id._sab_finished_stock_balance_scope()
        return self.assignment_line_id._sab_receipt_stock_balance_scope()

    def action_open_posted_lines(self):
        self.ensure_one()
        self.check_access('read')
        _product, company, account = self._sab_balance_source_scope()
        if company != self.company_id or account != self.account_id:
            raise ValidationError(_('Bewertungskonto oder Firma geändert. Bitte den Bestandsabgleich erneut öffnen.'))
        return {'type': 'ir.actions.act_window', 'name': _('Gebuchte Bestandskontenzeilen zum Stichtag'),
                'res_model': 'account.move.line', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.view_sab_finished_finance_line_list').id, 'list')],
                'domain': [('company_id', '=', company.id), ('parent_state', '=', 'posted'),
                           ('account_id', '=', account.id), ('date', '<=', fields.Date.to_string(self.as_of))],
                'context': {'allowed_company_ids': company.ids, 'create': False, 'edit': False, 'delete': False}}


class StockPickingSabReceiptAssignment(models.Model):
    _inherit = "stock.picking"

    sab_receipt_partial_entry = fields.Boolean(
        string="Teilmenge im Wareneingang erfasst",
        compute="_compute_sab_receipt_partial_entry",
    )

    @api.depends("sab_is_suite_receipt", "picking_type_code", "move_ids.state",
                 "move_ids.product_uom_qty", "move_ids.quantity", "move_ids.product_uom")
    def _compute_sab_receipt_partial_entry(self):
        for picking in self:
            picking.sab_receipt_partial_entry = False
            if not picking.sab_is_suite_receipt or picking.picking_type_code != "incoming":
                continue
            moves = picking.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
            picking.sab_receipt_partial_entry = (
                any(m.quantity > 0 for m in moves)
                and any(m.product_uom and m.product_uom.compare(m.quantity, m.product_uom_qty) < 0
                        for m in moves)
            )

    sab_receipt_assignment_list_ids = fields.One2many(
        "sab.receipt.assignment.list",
        "picking_id",
        string="Projektzuordnungslisten",
        readonly=True,
        copy=False,
    )
    sab_receipt_assignment_list_count = fields.Integer(
        string="Anzahl Projektzuordnungslisten",
        compute="_compute_sab_receipt_assignment_list_count",
    )

    @api.depends("sab_receipt_assignment_list_ids")
    def _compute_sab_receipt_assignment_list_count(self):
        for picking in self:
            picking.sab_receipt_assignment_list_count = len(
                picking.sab_receipt_assignment_list_ids
            )

    def _sab_receipt_assignment_quantity(self, move):
        requirement = move.sab_purchase_requirement_id
        if requirement:
            return self._sab_move_quantity_in_requirement_uom(move, requirement)
        return move.quantity

    def _sab_receipt_project_assignment(self, move, requirement, received_quantity, *, require_known=False):
        """Only historical receipts may fall back to the legacy allocation calculation."""
        receipts = self.env["sab.stock.movement"].sudo().search([
            ("odoo_stock_move_id", "=", move.id),
            ("odoo_bridge_event", "=", "receipt"),
        ], limit=2)
        if not receipts:
            if require_known:
                raise ValidationError(_("Neue Projektlieferung ohne nachgewiesene Lagerzuordnung. Buchung abgebrochen."))
            return None
        if len(receipts) != 1:
            raise ValidationError(_("Mehrdeutige Zuordnung des Wareneingangs."))
        if receipts.purchase_requirement_id != requirement:
            raise ValidationError(_("Die gespeicherte Projektzuordnung stimmt nicht mit dem Wareneingang überein."))
        if not receipts.sab_receipt_allocation_known:
            if require_known:
                raise ValidationError(_("Neue Projektlieferung ohne nachgewiesene Lagerzuordnung. Buchung abgebrochen."))
            return None
        quantity = receipts.sab_receipt_project_quantity
        if (receipts.movement_type != "receipt" or receipts.odoo_product_id != move.product_id
                or receipts.unit != requirement.unit
                or not math.isfinite(received_quantity) or received_quantity <= 0
                or not math.isfinite(receipts.quantity) or receipts.quantity <= 0
                or not math.isfinite(quantity) or quantity < 0
                or abs(receipts.quantity - received_quantity) > 0.000500001
                or quantity > received_quantity + 0.000500001):
            raise ValidationError(_("Die gespeicherte Projektzuordnung stimmt nicht mit dem Wareneingang überein."))
        return min(quantity, received_quantity)

    def _sab_allocate_receipt_project_quantity(self, requirement, received_quantity, AssignmentLine, remaining_by_requirement):
        if requirement.id not in remaining_by_requirement:
            previous = AssignmentLine.search([
                ("purchase_requirement_id", "=", requirement.id),
                ("assignment_list_id.picking_id", "!=", self.id),
            ])
            previously_assigned = sum(previous.mapped("quantity_project"))
            if previously_assigned > 0.0:
                # Assignment lists are immutable receipt snapshots. A posted
                # supplier return releases project reservation in requirement
                # units; count that release once, without rewriting the list.
                releases = self.env["sab.stock.movement"].sudo().search([
                    ("purchase_requirement_id", "=", requirement.id),
                    ("odoo_product_id", "=", requirement.odoo_product_id.id),
                    ("unit", "=", requirement.unit),
                    ("odoo_bridge_event", "=", "return_release"),
                    ("movement_type", "=", "release"),
                    ("odoo_stock_move_id.state", "=", "done"),
                    ("odoo_stock_move_id.location_dest_id.usage", "=", "supplier"),
                    ("odoo_stock_move_id.origin_returned_move_id", "in", previous.mapped("stock_move_id").ids),
                ])
                previously_assigned = max(
                    previously_assigned - sum(releases.mapped("quantity")), 0.0,
                )
            remaining_by_requirement[requirement.id] = max(
                (requirement.quantity or 0.0) - previously_assigned, 0.0,
            )
        project_quantity = min(received_quantity, remaining_by_requirement[requirement.id])
        remaining_by_requirement[requirement.id] = max(
            remaining_by_requirement[requirement.id] - project_quantity, 0.0,
        )
        return project_quantity

    def _sab_create_receipt_assignment_list(self, *, new_direct_move_ids=()):
        Assignment = self.env["sab.receipt.assignment.list"].sudo()
        AssignmentLine = self.env["sab.receipt.assignment.list.line"].sudo()
        for picking in self.filtered(
            lambda record: record.sab_is_suite_receipt and record.state == "done"
        ):
            existing = Assignment.search([("picking_id", "=", picking.id)], limit=1)
            if existing:
                if set(picking.move_ids.ids).intersection(new_direct_move_ids):
                    raise ValidationError(_("Für neu gebuchte Projektmengen existiert bereits eine Projektzuordnungsliste. Bitte den Wareneingang prüfen."))
                continue

            done_moves = picking.move_ids.filtered(
                lambda move: move.state == "done"
                and move.quantity > 0
                and move.location_dest_id.usage in ("internal", "transit")
            )
            if not done_moves:
                continue

            line_commands = []
            purchase_orders = self.env["purchase.order"]
            # Command.create rows are not persisted until the list is created.
            # Consume the remaining requirement once across all moves in this receipt.
            remaining_by_requirement = {}
            for move in done_moves.sorted('id'):
                requirement = move.sab_purchase_requirement_id
                purchase_line = move.purchase_line_id
                purchase_order = purchase_line.order_id if purchase_line else False
                if purchase_order:
                    purchase_orders |= purchase_order
                received_quantity = picking._sab_receipt_assignment_quantity(move)

                project_quantity = 0.0
                if requirement:
                    actual = picking._sab_receipt_project_assignment(
                        move, requirement, received_quantity,
                        require_known=move.id in new_direct_move_ids,
                    )
                    if actual is None:
                        # Old receipts have no allocation evidence. Preserve
                        # their existing historical calculation if requested.
                        project_quantity = picking._sab_allocate_receipt_project_quantity(
                            requirement, received_quantity, AssignmentLine, remaining_by_requirement,
                        )
                    else:
                        project_quantity = actual

                free_quantity = max(received_quantity - project_quantity, 0.0)
                line_commands.append(
                    Command.create(
                        {
                            "stock_move_id": move.id,
                            "purchase_requirement_id": requirement.id if requirement else False,
                            "purchase_order_id": purchase_order.id if purchase_order else False,
                            "project_id": (
                                requirement.project_id.id
                                if requirement
                                else move.sab_project_id.id or False
                            ),
                            "procurement_bom_id": (
                                requirement.bom_id.id
                                if requirement
                                else move.sab_procurement_bom_id.id or False
                            ),
                            "source_cabinet_bom_id": (
                                requirement.source_cabinet_bom_id.id
                                if requirement
                                else move.sab_source_cabinet_bom_id.id or False
                            ),
                            "product_id": move.product_id.id,
                            "supplier_article_number": (
                                (purchase_line.sab_supplier_article_number
                                 or purchase_line.sab_free_stock_article_id.supplier_article_number)
                                if purchase_line
                                else False
                            ),
                            "quantity_received": received_quantity,
                            "quantity_project": project_quantity,
                            "quantity_free_stock": free_quantity,
                            "uom_id": (
                                requirement._sab_expected_odoo_uom().id
                                if requirement
                                else move.product_uom.id
                            ),
                            "destination_location_id": move.location_dest_id.id,
                        }
                    )
                )

            assignment = Assignment.create(
                {
                    "name": _("Projektzuordnung %s") % picking.name,
                    "picking_id": picking.id,
                    "purchase_order_ids": [Command.set(purchase_orders.ids)],
                    "line_ids": line_commands,
                }
            )
            picking.message_post(
                body=_(
                    "Die Kommissionierungs- und Projektzuordnungsliste %s wurde aus den tatsächlich gebuchten Wareneingangsmengen erzeugt."
                )
                % assignment.name,
                subtype_xmlid="mail.mt_note",
            )
        return True

    def _action_done(self):
        if not self.filtered("sab_is_suite_receipt"):
            return super()._action_done()
        # The stock bridge records the actual allocation inside super().
        # An absent/unknown allocation for a new direct receipt is an error,
        # not permission to reconstruct the project split from legacy lists.
        previously_done = completed_move_ids(self.move_ids)
        with self.env.cr.savepoint():
            result = super()._action_done()
            new_direct_moves = newly_completed_moves(self.move_ids, previously_done).filtered(
                lambda move: move.sab_purchase_requirement_id
                and move.quantity > 0
                and move.picking_id.sab_is_suite_receipt
                and move.picking_id.picking_type_id.code == "incoming"
                and not move.picking_id.return_id
                and not move.origin_returned_move_id
                and move.location_id.usage == "supplier"
                and move.location_dest_id.usage in ("internal", "transit")
            )
            self._sab_create_receipt_assignment_list(new_direct_move_ids=set(new_direct_moves.ids))
        return result

    def button_validate(self):
        result = super().button_validate()
        if not isinstance(result, dict):
            assignments = self.filtered(
                lambda picking: picking.state == "done"
                and picking.sab_receipt_assignment_list_ids
            ).mapped("sab_receipt_assignment_list_ids")
            if len(assignments) == 1:
                return assignments.action_print()
        return result

    def action_open_receipt_assignment_lists(self):
        self.ensure_one()
        if len(self.sab_receipt_assignment_list_ids) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": _("Projektzuordnungsliste"),
                "res_model": "sab.receipt.assignment.list",
                "res_id": self.sab_receipt_assignment_list_ids.id,
                "view_mode": "form",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Projektzuordnungslisten"),
            "res_model": "sab.receipt.assignment.list",
            "view_mode": "list,form",
            "domain": [("picking_id", "=", self.id)],
        }
