"""Explicit, transactional Odoo.sh DEV shell fixture. No installer or automatic hook.

Run in a fresh odoo-bin shell --workers=0. Inspect eur_offer before deciding
whether to persist this transaction. The shell's default exit rolls it back.
"""
from unittest.mock import patch


def prepare_eur_offer(shell_env):
    admin = shell_env.ref('base.user_admin')
    if (not shell_env['sab.batch.import']._sab_is_test_database()
            or not (shell_env.su or shell_env.uid == admin.id) or not admin.active):
        raise RuntimeError('Only the SAB-P development shell and its active admin are allowed')
    batch = shell_env['sab.batch.import'].with_user(admin).with_context(
        {}, tracking_disable=True, mail_create_nosubscribe=True, mail_create_nolog=True,
        mail_notify_force_send=False, l10n_no_install=True,
    )
    if not batch._can_load_test_data():
        raise RuntimeError('Administrator lacks the required test data permissions')
    root = batch.env
    settings = root['ir.config_parameter'].sudo()
    key = 'sab_project.dev.eur_offer_v1'
    name = 'SAB-P Test EUR'
    euro = root.ref('base.EUR')
    original_company = admin.company_id
    marker = settings.get_param(key)
    if marker:
        company_id, project_id, order_id = map(int, marker.split(':'))
        data = root(context=dict(root.context, allowed_company_ids=[company_id]))
        offer = data['sale.order'].browse(order_id).exists().ensure_one()
        if (offer.company_id != data.company or offer.sab_project_id.id != project_id
                or offer.currency_id != euro or data.company.currency_id != euro):
            raise RuntimeError('EUR fixture was changed. No automatic repair.')
        return offer
    if root['res.company'].sudo().with_context(active_test=False).search_count([('name', '=', name)]):
        raise RuntimeError('Company already exists without the EUR marker. Refusing to reuse it.')

    def forbidden(*args, **kwargs):
        raise RuntimeError('Module installation and mail dispatch are disabled in this fixture')

    # Keep side effects disabled even if another installed extension tries to
    # bootstrap a localization or send an automatic notification. Shell only.
    module = type(root['ir.module.module'])
    with root.cr.savepoint(), patch.object(module, 'button_immediate_install', forbidden), \
            patch.object(module, 'button_install', forbidden), patch.object(type(root['mail.mail']), 'send', forbidden):
        reservation = settings.create({'key': key, 'value': 'initializing'})
        company = root['res.company'].create({'name': name, 'currency_id': euro.id})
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
        customer = data['res.partner'].create({
            'name': 'SAB-P Musterkunde EUR', 'company_id': company.id, 'is_company': True,
            'country_id': de.id, 'property_product_pricelist': prices.id,
        })
        project = data['project.project'].create({
            'name': 'EUR-Musterangebot UV 5 und UV 66', 'company_id': company.id, 'partner_id': customer.id,
        })
        offer = data['sale.order'].create({
            'company_id': company.id, 'sab_project_id': project.id, 'partner_id': customer.id,
            'pricelist_id': prices.id, 'sab_calculation_source': 'lv', 'sab_vat_rate': 19,
            'sab_material_factor': 1, 'sab_margin_factor': 1.15, 'sab_hourly_rate': 94.95,
            'sab_packaging_factor': 1, 'sab_skonto_factor': 1, 'sab_rebate_factor': 1,
            'sab_additional_order_factor': 1.15,
        })
        # Free quotation positions avoid importing or editing any catalog data.
        def item(position, description, qty, cost):
            return {'lv_position': position, 'is_ntg': position.startswith('NTG '),
                    'description': description, 'quantity': qty, 'sab_free_position': True,
                    'sab_free_mode': 'standard', 'sab_free_ek': cost}

        rows = [
            {'line_type': 'cabinet', 'description': 'UV 5'},
            item('1', 'Feldverteiler mit Hauptschalter', 1, 2000),
            {'line_type': 'cabinet_end'},
            {'line_type': 'cabinet', 'description': 'UV 66'},
            item('2', 'Wandschrank mit Tür und Montageplatte', 1, 1200),
            item('NTG 1', 'Zusätzliche Abgangsklemmen', 4, 40),
            {'line_type': 'cabinet_end'},
        ]
        lines = data['sab.offer.calculation.line'].create([
            dict(row, order_id=offer.id, sequence=seq * 10) for seq, row in enumerate(rows, 1)
        ])
        lines._normalize_section_membership()
        data.flush_all()
        ntg = lines.filtered('is_ntg').ensure_one()
        sales = offer.order_line.filtered(lambda line: not line.display_type)
        if (offer.state != 'draft' or offer.sab_offer_release_state != 'draft' or offer.currency_id != euro
                or ntg.lv_position != 'NTG 1' or ntg.parent_cabinet_id.description != 'UV 66'
                or len(sales) != 3 or any(line.tax_ids.mapped('amount') != [19] for line in sales)
                or any(euro.compare_amounts(actual, target) for actual, target in (
                    (offer.sab_offer_net_total, 3891.60), (offer.sab_offer_vat_total, 739.40),
                    (offer.amount_untaxed, 3891.60), (offer.amount_tax, 739.40),
                    (offer.amount_total, 4631.00), (offer.sab_offer_gross_total, 4631.00),
                ))):
            raise RuntimeError('EUR draft, NTG or VAT mismatch. Fixture rolled back.')
        reservation.value = f'{company.id}:{project.id}:{offer.id}'
        return offer


eur_offer = prepare_eur_offer(env)
print('SAB_DEV_EUR_READY', eur_offer.company_id.id, eur_offer.sab_project_id.id, eur_offer.id,
      eur_offer.name, eur_offer.currency_id.name, eur_offer.amount_untaxed, eur_offer.amount_tax,
      eur_offer.amount_total, eur_offer.state)
