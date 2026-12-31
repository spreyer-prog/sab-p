"""Manual DEV shell only. Set source_orders explicitly before running this file.

Copy the numerical quotation snapshots 1:1 as new, independent EUR drafts.
No exchange rate, contractual status, deliveries, evidence or invoices migrate.
The caller controls the transaction. An ordinary shell exit rolls it back.
"""
from math import isfinite
from unittest.mock import patch

from odoo.fields import Command


_HEADER = (
    'sab_calculation_source sab_price_rounding_version sab_material_factor sab_aux_material_factor '
    'sab_hourly_rate sab_time_factor sab_difficulty_factor sab_planning_surcharge_factor '
    'sab_packaging_factor sab_skonto_factor sab_margin_factor sab_rebate_factor '
    'sab_additional_order_factor sab_object_discount_percent sab_vat_rate sab_transport_cost '
    'sab_delivery_time_text sab_payment_text sab_service_description sab_reservations_text '
    'sab_additional_terms_text'
).split() + [f'sab_trade_factor_{n}' for n in range(1, 7)]
_LINE = (
    'line_type sequence calculation_item_id odoo_product_id quantity description lv_position '
    'schematic_reference is_ntg sab_ntg_factor_v1 source_write_date sab_placeholder_snapshot '
    'unit_material_purchase unit_auxiliary_purchase unit_mechanical_minutes unit_wiring_minutes '
    'unit_testing_minutes unit_total_minutes unit_space_units note sab_free_position '
    'sab_free_mode sab_free_ek sab_free_minutes sab_free_space'
).split()
_PART = (
    'sequence product_id odoo_product_id position_type quantity_per_unit unit fixed_quantity '
    'optional source_calculation_line_id supplier_product_id unit_purchase_price note'
).split()


def _snapshot(record, fields):
    return {k: record[k].id if record._fields[k].type == 'many2one' else record[k] for k in fields}


def _parts(line):
    return [_snapshot(part, _PART) for part in line.component_snapshot_ids.sorted(lambda p: (p.sequence, p.id))]


def _rows(order):
    return order.sab_calculation_line_ids.sorted(lambda line: (line.sequence, line.id))


def _check_copy(source, draft):
    euro = draft.env.ref('base.EUR')
    if (draft.state != 'draft' or draft.sab_offer_release_state != 'draft' or draft.sab_revision_of_id
            or draft.sab_purchase_ntg_review or draft.sab_purchase_ntg_approved_at or draft.invoice_ids
            or draft.picking_ids or draft.sab_bom_ids or draft.currency_id != euro
            or draft.partner_id != source.partner_id or draft.name == source.name
            or _snapshot(source, _HEADER) != _snapshot(draft, _HEADER)):
        raise RuntimeError(f'{source.name}: unexpected draft header')
    for left, right in zip(_rows(source), _rows(draft), strict=True):
        if (_snapshot(left, _LINE) != _snapshot(right, _LINE) or _parts(left) != _parts(right)
                or right.sab_purchase_ntg_origin_line_id or right.sab_purchase_ntg_material_line_id
                or right.sab_increase_material_id):
            raise RuntimeError(f'{source.name}: snapshot mismatch at {left.sequence}')
        for field in ('unit_recommended_net_price', 'recommended_net_price', 'cabinet_total'):
            if not isfinite(left[field]) or not isfinite(right[field]) or euro.compare_amounts(left[field], right[field]):
                raise RuntimeError(f'{source.name}: {field} mismatch at {left.sequence}')
        if left.line_type == 'item' and min(left.quantity, left.unit_recommended_net_price, left.recommended_net_price) <= 0:
            raise RuntimeError(f'{source.name}: check non-positive item at {left.sequence}')
    for field in ('sab_offer_subtotal', 'sab_object_discount_amount', 'sab_offer_net_total',
                  'sab_offer_vat_total', 'sab_offer_gross_total'):
        if euro.compare_amounts(source[field], draft[field]):
            raise RuntimeError(f'{source.name}: {field} mismatch')
    sales = draft.order_line.filtered(lambda line: not line.display_type)
    if (not sales or draft.sab_offer_net_total <= 0 or euro.compare_amounts(draft.amount_untaxed, source.sab_offer_net_total)
            or any(line.tax_ids.mapped('amount') != [source.sab_vat_rate] for line in sales)):
        raise RuntimeError(f'{source.name}: missing price, native net or tax mismatch')
    # Native line-level rounding and SAB-P quotation-level rounding can differ.
    delta = euro.round(draft.amount_tax - draft.sab_offer_vat_total)
    if delta:
        print('SAB_DEV_EUR_VAT_DELTA', draft.name, delta)
        if abs(delta) > len(sales) * euro.rounding / 2:
            raise RuntimeError(f'{source.name}: unexpected native tax difference')


def copy_eur_drafts(shell_env, sources):
    admin = shell_env.ref('base.user_admin')
    if (not shell_env['sab.batch.import']._sab_is_test_database() or not admin.active
            or not (shell_env.su or shell_env.uid == admin.id)
            or sources._name != 'sale.order' or sources.env.cr is not shell_env.cr
            or len(sources) != 6 or len(set(sources.ids)) != 6):
        raise RuntimeError('Expected the authorized development shell and six selected quotations')
    batch = shell_env['sab.batch.import'].with_user(admin).with_context(
        {}, allowed_company_ids=admin.company_ids.ids, tracking_disable=True,
        mail_create_nosubscribe=True, mail_create_nolog=True, mail_notify_force_send=False,
    )
    if not batch._can_load_test_data():
        raise RuntimeError('Administrator lacks the required test data permissions')
    root = batch.env
    sources = sources.with_env(root).exists().sorted('id')
    sources.check_access('read')
    if (len(sources) != 6 or len(sources.sab_project_id) != 3 or sources.currency_id != root.ref('base.USD')
            or any(not o.sab_project_id or not o.sab_offer_reference or not o.sab_calculation_line_ids
                   or o.partner_id.company_id or o.sab_project_id.partner_id != o.partner_id
                   or o.state == 'cancel' for o in sources)
            or set(sources.sab_calculation_line_ids.mapped('line_type')) - {'cabinet', 'cabinet_end', 'item'}):
        raise RuntimeError('Unexpected source scope or company-specific customer')
    settings = root['ir.config_parameter'].sudo()
    company_id, project_id, example_id = map(int, settings.get_param('sab_project.dev.eur_offer_v1').split(':'))
    data = root(context=dict(root.context, allowed_company_ids=[company_id]))
    example = data['sale.order'].browse(example_id).exists().ensure_one()
    prices = example.pricelist_id
    if (example.company_id != data.company or example.sab_project_id.id != project_id
            or data.company.currency_id != data.ref('base.EUR') or prices.company_id != data.company
            or prices.currency_id != data.company.currency_id):
        raise RuntimeError('Unexpected EUR company or pricelist')
    key = 'sab_project.dev.eur_drafts_v1'
    marker = settings.get_param(key)
    if marker:
        old_ids, new_ids = marker.split(':')
        if list(map(int, old_ids.split(','))) != sources.ids:
            raise RuntimeError('A different selection has already been copied')
        copies = data['sale.order'].browse(list(map(int, new_ids.split(',')))).exists()
        if len(copies) != len(sources) or copies.company_id != data.company:
            raise RuntimeError('EUR drafts changed. No automatic repair.')
        return copies

    def forbidden(*args, **kwargs):
        raise RuntimeError('No mail in the EUR draft copy')

    with data.cr.savepoint(), patch.object(type(data['mail.mail']), 'create', forbidden), \
            patch.object(type(data['mail.mail']), 'send', forbidden):
        reservation = settings.create({'key': key, 'value': 'initializing'})
        projects = {}
        copies = data['sale.order']
        for source in sources:
            old = source.sab_project_id
            if old.id not in projects:
                projects[old.id] = data['project.project'].create({
                    'name': f'EUR-Testkopie {old.sab_project_reference} – {old.name}',
                    'company_id': company_id, 'partner_id': source.partner_id.id,
                })
            draft = data['sale.order'].create({
                **_snapshot(source, _HEADER), 'company_id': company_id, 'pricelist_id': prices.id,
                'partner_id': source.partner_id.id, 'sab_project_id': projects[old.id].id,
                'origin': f'EUR-Testkopie 1:1 aus {source.sab_offer_reference} (USD)',
            })
            # Preserve the exact existing position codes, including empty codes
            # on schematic base rows. Do not allocate fresh LV/NTG numbers.
            rows = data['sab.offer.calculation.line'].with_context(
                sab_inherit_section_position=True, skip_sale_line_sync=True, skip_section_normalize=True,
            ).create([{
                **_snapshot(line, _LINE), 'order_id': draft.id,
                'component_snapshot_ids': [Command.create(values) for values in _parts(line)],
            } for line in _rows(source)]).with_env(data)
            rows._normalize_section_membership()
            rows._sync_customer_order_lines()
            data.flush_all()
            _check_copy(source, draft)
            copies |= draft
        reservation.value = ','.join(map(str, sources.ids)) + ':' + ','.join(map(str, copies.ids))
        return copies


eur_drafts = copy_eur_drafts(env, source_orders)
for _offer in eur_drafts:
    print('SAB_DEV_EUR_DRAFT', _offer.origin, _offer.sab_project_id.id, _offer.id, _offer.name,
          _offer.currency_id.name, _offer.sab_offer_net_total, _offer.sab_offer_gross_total, _offer.state)
