"""Currency bootstrap restricted to the explicitly designated Odoo.sh sandbox."""


def new_test_company(batch):
    if not batch._can_load_test_data() or batch.env.uid != batch.env.ref('base.user_admin').id:
        raise RuntimeError('Only the authorized development administrator may prepare the EUR fixture')
    root = batch.with_context(l10n_no_install=True).env
    admin = root.user
    original_company = admin.company_id
    name = 'SAB-P Test EUR'
    euro = root.ref('base.EUR')
    if root['res.company'].sudo().with_context(active_test=False).search_count([('name', '=', name)]):
        raise RuntimeError('A test company with this name already exists')
    company = root['res.company'].create({'name': name, 'currency_id': euro.id,
                                          'tax_calculation_rounding_method': 'round_globally'})
    if company not in admin.company_ids or admin.company_id != original_company:
        raise RuntimeError('Company creation did not preserve the admin default and access')
    data = root(context=dict(root.context, allowed_company_ids=company.ids))
    if data.company != company or data.company.currency_id != euro:
        raise RuntimeError('Expected the new company in EUR')
    de = data.ref('base.de')
    # Synthetic sender for the new, isolated EUR sandbox only. Existing companies
    # and real addresses must never be overwritten by a module update.
    data.company.partner_id.write({
        'country_id': de.id, 'state_id': False, 'city': 'Bonn', 'zip': '53111',
        'street': 'Prüfstraße 1', 'email': 'sender@example.invalid',
        'phone': '+49 228 000000', 'vat': 'DE123456788',
    })
    # A company created without a localisation can have no stock routes.
    # This is material stock only. Direct cabinet delivery needs no stock entry.
    warehouses = data['stock.warehouse'].with_context(active_test=False)
    if not warehouses.search_count([('company_id', '=', company.id)]):
        warehouses.create({
            'name': 'SAB-P Test EUR Material', 'code': 'SBEUR', 'company_id': company.id,
        })
    receipt_id = data['purchase.order'].default_get(['picking_type_id']).get('picking_type_id')
    receipt = data['stock.picking.type'].browse(receipt_id).exists()
    if (not receipt or not receipt.active or receipt.code != 'incoming'
            or receipt.warehouse_id.company_id != company
            or receipt.default_location_dest_id != receipt.warehouse_id.lot_stock_id):
        raise RuntimeError('No direct material receipt available for the new EUR test company')
    tax_domain = [('company_id', '=', company.id), ('amount_type', '=', 'percent'),
                  ('type_tax_use', '=', 'sale'), ('amount', '=', 19)]
    if not data['account.tax'].search_count(tax_domain):
        group = data['account.tax.group'].create({'name': 'Test USt 19 %', 'company_id': company.id})
        data['account.tax'].create({
            'name': 'Test USt 19 %', 'company_id': company.id, 'tax_group_id': group.id,
            'amount_type': 'percent', 'type_tax_use': 'sale', 'amount': 19,
        })
    prices = data['product.pricelist'].search([
        ('company_id', '=', company.id), ('currency_id', '=', euro.id),
    ], limit=1) or data['product.pricelist'].create({
        'name': 'SAB-P Testpreise EUR', 'company_id': company.id, 'currency_id': euro.id,
    })
    setup_invoice_fixture(data)
    return data, prices


def euro_seed_context(batch):
    """Use a separate EUR company for the first import on a new dev database."""
    if not batch._can_load_test_data():
        raise RuntimeError('Only the SAB-P development database supports this fixture')
    if batch.env.company.currency_id.name == 'EUR':
        return batch
    data, _prices = new_test_company(batch)
    data.user.write({'company_id': data.company.id})
    return data['sab.batch.import']


def setup_invoice_fixture(data):
    """Minimal sales and purchase accounts for the isolated EUR demo; no chart migration."""
    from odoo import Command

    company = data.company
    if (not data['sab.batch.import']._can_load_test_data()
            or data.uid != data.ref('base.user_admin').id or data.companies != company
            or company.name != 'SAB-P Test EUR' or company.currency_id != data.ref('base.EUR')
            or company.country_id != data.ref('base.de')):
        raise RuntimeError('Expected the dedicated EUR development company')
    accounts = data['account.account']
    journals = data['account.journal']
    if (accounts.with_context(active_test=False).search_count([('company_ids', 'in', company.ids)])
            or journals.with_context(active_test=False).search_count([('company_id', '=', company.id)])):
        return

    def account(kind, code, name):
        return accounts.create({
            'name': name, 'code': code, 'account_type': kind,
            'company_ids': [Command.set(company.ids)],
            'reconcile': kind in ('asset_receivable', 'liability_payable'),
        })

    income = account('income', 'SBP8401', 'Test Erlöse')
    due = account('asset_receivable', 'SBP1411', 'Test Forderungen')
    vat = account('liability_current', 'SBP1776', 'Test Umsatzsteuer')
    expense = account('expense', 'SBP3401', 'Test Materialaufwand')
    payable = account('liability_payable', 'SBP1601', 'Test Verbindlichkeiten')
    input_tax = account('asset_current', 'SBP1576', 'Test Vorsteuer')
    journals.create({
        'name': 'SAB-P Testrechnungen', 'code': 'SBND', 'company_id': company.id,
        'type': 'sale', 'default_account_id': income.id,
    })
    journals.create({
        'name': 'SAB-P Testeingangsrechnungen', 'code': 'SBPE', 'company_id': company.id,
        'type': 'purchase', 'default_account_id': expense.id,
    })
    for model, field, target in (
        ('res.partner', 'property_account_receivable_id', due),
        ('res.partner', 'property_account_payable_id', payable),
        ('product.category', 'property_account_income_categ_id', income),
        ('product.category', 'property_account_expense_categ_id', expense),
    ):
        if not data[model]._fields[field].company_dependent:
            raise RuntimeError('Only company-scoped accounting defaults are allowed')
        data['ir.default'].sudo().set(model, field, target.id, company_id=company.id)
    taxes = data['account.tax']
    for usage, label, tax_account, default_field in (
        ('sale', 'Test USt 19 %', vat, 'account_sale_tax_id'),
        ('purchase', 'Test VSt 19 %', input_tax, 'account_purchase_tax_id'),
    ):
        tax = taxes.search([
            ('company_id', '=', company.id), ('amount_type', '=', 'percent'),
            ('type_tax_use', '=', usage), ('amount', '=', 19),
        ])
        if not tax:
            group = data['account.tax.group'].create({'name': label, 'company_id': company.id})
            tax = taxes.create({
                'name': label, 'company_id': company.id, 'tax_group_id': group.id,
                'amount_type': 'percent', 'type_tax_use': usage, 'amount': 19,
            })
        tax.ensure_one()
        distribution = tax.invoice_repartition_line_ids | tax.refund_repartition_line_ids
        distribution.filtered(lambda line: line.repartition_type == 'tax' and not line.account_id).write({
            'account_id': tax_account.id,
        })
        if not company[default_field]:
            company[default_field] = tax
