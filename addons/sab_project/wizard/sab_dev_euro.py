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
    data.company.partner_id.write({'country_id': de.id, 'state_id': False})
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
