"""Internal, read-only quote comparison. No refresh of a released line or its EP."""
from math import isfinite

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.tools import float_round
from odoo.tools.misc import format_amount

_PRICE_GROUPS = 'sales_team.group_sale_salesman,project.group_project_manager,base.group_system'


def _current_ek(product, company, today):
    """Same priority as the calculator, excluding obsolete or foreign price lists."""
    if not product or not product.active:
        return None
    native = product._name == 'product.product'
    if native and product.company_id and product.company_id != company:
        return None
    mode = product.sab_price_mode if native else product.price_mode
    if mode == 'supplier':
        links = product.sab_supplier_product_ids if native else product.supplier_product_ids
        valid = links.filtered(lambda p:
            p.active and p.supplier_id.active
            and (not p.valid_from or p.valid_from <= today)
            and (not p.valid_until or p.valid_until >= today)
            and (not p.supplier_id.partner_id.company_id or p.supplier_id.partner_id.company_id == company))
        if links and not valid:
            return None
        if valid:
            pool = valid.filtered('preferred') or valid
            return min(pool.mapped('net_purchase_price'))
    if native:
        return product.sab_calculated_purchase_price or (product.standard_price if mode == 'supplier' else None)
    return product.calculated_purchase_price


def _basis(line):
    if not line.sab_project_price_bound:
        return line
    source = line.sab_project_price_source_id
    if (source and source.line_type == 'item' and source._sab_price_scope() == line._sab_price_scope()
            and source._sab_price_identity() == line._sab_price_identity()
            and source.lv_position == line.lv_position and source.is_ntg == line.is_ntg):
        return source
    return None


def _parts(line):
    return line.component_snapshot_ids.filtered(
        lambda c: c.position_type == 'normal' and not c.optional and c.quantity_per_unit)


def _signature(parts):
    return sorted((c.odoo_product_id.id, c.product_id.id, c.unit, c.quantity_per_unit)
                  for c in parts)


def _preview(line, material):
    # Reuse the real offer formula, including NTG, H placeholders and unit rounding.
    # No product/position identity on the simulation: the actual EP stays bound.
    test = line.env['sab.offer.calculation.line'].new({
        'order_id': line.order_id.id, 'line_type': 'item', 'quantity': line.quantity,
        'unit_material_purchase': material, 'unit_auxiliary_purchase': line.unit_auxiliary_purchase,
        'unit_total_minutes': line.unit_total_minutes, 'sab_placeholder_snapshot': line.sab_placeholder_snapshot,
        'is_ntg': line.is_ntg, 'sab_ntg_factor_v1': line._sab_ntg_factor_enabled(),
        'sab_project_price_bound': False, 'lv_position': False, 'sab_position_choice': False,
    })
    return test.recommended_net_price


def _compare_line(line, price):
    """Use frozen quantities, never today's catalogue composition or cabinet totals."""
    source = _basis(line)
    if not source:
        return None
    currency = line.currency_id
    old = source.unit_material_purchase
    if not isfinite(old) or old < 0:
        return None
    if source.odoo_product_id:
        product = source.odoo_product_id
        now = price(product)
        if now is None or old <= 0:
            return None
        now = currency.round(now)
        return old, now, [product.display_name] if now > old else []
    if not source.calculation_item_id:
        return old, old, []
    parts = _parts(source)
    if source != line and _signature(parts) != _signature(_parts(line)):
        return None
    try:
        fixed_costs = [row['cost'] for row in source.sab_placeholder_snapshot or ()]
        if any(not isfinite(cost) or cost < 0 for cost in fixed_costs):
            return None
        fixed = sum(fixed_costs)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    # Never infer a price change from a historical snapshot which cannot
    # explain the frozen material EK. Missing components are not zero cost.
    frozen = fixed
    for part in parts:
        if (not isfinite(part.unit_purchase_price) or part.unit_purchase_price <= 0
                or not isfinite(part.quantity_per_unit) or part.quantity_per_unit <= 0):
            return None
        extended = part.unit_purchase_price * part.quantity_per_unit
        if not isfinite(extended):
            return None
        frozen += float_round(extended, precision_digits=2)
    if not isfinite(frozen) or currency.compare_amounts(frozen, old):
        return None
    if not parts:
        return old, old, []
    current = fixed
    increases = []
    for part in parts:
        product = part.odoo_product_id or part.product_id
        unit = price(product)
        if unit is None:
            return None
        # The catalogue rounds the extended component cost, not the unit input.
        current += float_round(unit * part.quantity_per_unit, precision_digits=2)
        if float_round(unit, precision_digits=2) > part.unit_purchase_price:
            increases.append(product.display_name)
    return old, currency.round(current), increases


class SaleOrderOfferPriceAlert(models.Model):
    _inherit = 'sale.order'

    sab_offer_price_alert = fields.Html(
        string='Interner Materialpreisvergleich', compute='_compute_sab_offer_price_alert',
        compute_sudo=False, groups=_PRICE_GROUPS, exportable=False)

    def _sab_offer_price_comparison(self):
        self.ensure_one()
        order = self.with_company(self.company_id).with_context(active_test=False)
        currency = order.currency_id
        today = fields.Date.context_today(order)
        prices = {}

        def price(product):
            if product not in prices:
                amount = _current_ek(product, order.company_id, today)
                prices[product] = amount if amount and isfinite(amount) and amount > 0 else None
            return prices[product]

        old_ek = new_ek = delta = 0.0
        missing = 0
        increased = False
        names = {}
        for line in order.sab_calculation_line_ids:
            if line.line_type != 'item' or not line.quantity:
                continue
            result = _compare_line(line, price)
            if result is None:
                missing += 1
                continue
            old, new, rises = result
            old_ek += currency.round(old * line.quantity)
            new_ek += currency.round(new * line.quantity)
            increased |= bool(rises) or new > old
            for name in rises:
                names.setdefault(name, None)
            if new != old:
                delta += _preview(line, new) - _preview(line, old)

        subtotal = order.sab_offer_subtotal
        discount = order.sab_object_discount_percent
        freight = order.sab_transport_cost
        old_vk = order.sab_offer_net_total
        new_vk = currency.round((subtotal + delta) * (1 - discount / 100) + freight) if delta else old_vk
        gap = currency.round(new_vk - old_vk)
        # Keep the original EP and freight. Only simulate lowering the discount.
        available = max(0, currency.round(subtotal + freight - old_vk))
        left = max(0, currency.round(available - max(0, gap)))
        percent = float_round(100 * left / subtotal, precision_digits=2) if subtotal > 0 else 0
        # The input accepts two decimals. Do not promise full recovery if rounding
        # the proposed discount back into the order leaves a shortfall.
        if gap > 0 and percent > 0 and currency.compare_amounts(
                subtotal * (1 - percent / 100) + freight, new_vk) < 0:
            percent = float_round(percent - 0.01, precision_digits=2)
        projected = currency.round(subtotal * (1 - percent / 100) + freight)
        return dict(old_ek=currency.round(old_ek), new_ek=currency.round(new_ek),
                    delta_ek=currency.round(new_ek - old_ek), old_vk=old_vk, new_vk=new_vk,
                    delta_vk=gap, missing=missing, increased=increased, articles=list(names),
                    discount_percent=percent, uncovered=max(0, currency.round(gap - available)),
                    discount_left=currency.round(subtotal * percent / 100),
                    projected=projected, available=available)

    @api.depends_context('uid', 'company', 'lang', 'tz')
    @api.depends('state', 'sab_project_id', 'sab_calculation_source', 'sab_purchase_ntg_review',
                 'sab_offer_subtotal', 'sab_offer_net_total', 'sab_transport_cost', 'sab_object_discount_percent',
                 'sab_calculation_line_ids.quantity', 'sab_calculation_line_ids.unit_material_purchase',
                 'sab_calculation_line_ids.component_snapshot_ids.unit_purchase_price',
                 'sab_calculation_line_ids.odoo_product_id.sab_calculated_purchase_price',
                 'sab_calculation_line_ids.component_snapshot_ids.odoo_product_id.sab_calculated_purchase_price')
    def _compute_sab_offer_price_alert(self):
        for record in self:
            # Never insert a preview row into an unsaved form's inverse cache.
            order = record._origin
            record.sab_offer_price_alert = False
            if (not order or not order.sab_project_id or order.state not in ('draft', 'sent')
                    or order.sab_purchase_ntg_review or order.sab_calculation_source not in ('lv', 'schematic')):
                continue
            try:
                if not order.sab_calculation_line_ids:
                    continue
                if order.currency_id != order.company_id.currency_id:
                    record.sab_offer_price_alert = _notice('Fremdwährung. Material-EK und Wechselkurs bitte prüfen.')
                    continue
                data = order._sab_offer_price_comparison()
                if data['increased'] or data['delta_ek'] or data['missing'] or data['delta_vk']:
                    record.sab_offer_price_alert = _render(order, data)
            except (AccessError, MissingError, ValidationError):
                record.sab_offer_price_alert = _notice('Material-EK nicht vollständig abrufbar. Bitte Preise prüfen.')


def _notice(text):
    return Markup('<div role="alert" class="alert alert-warning">%s</div>') % text


def _render(order, data):
    def money(amount):
        return format_amount(order.env, amount, order.currency_id)

    def signed(amount):
        return ('+' if amount > 0 else '') + money(amount)

    def pct(number):
        return ('%.2f' % number).replace('.', ',') + ' %'

    if data['increased']:
        color, title = 'danger', 'Materialpreise gestiegen'
    elif data['missing']:
        color, title = 'warning', 'Materialpreise prüfen'
    else:
        color, title = 'info', 'Materialpreise gesunken'
    heading = Markup('<strong>%s</strong> · Interne Vorschau · EP unverändert') % title
    names = data['articles']
    if names:
        heading += Markup(' · %s') % (', '.join(names[:3]) + (' …' if len(names) > 3 else ''))
    rows = [heading]
    if data['missing']:
        rows.append(Markup('EK nicht eindeutig für %s Position(en). Nur prüfbare Änderungen, keine Gesamtempfehlung.')
                    % data['missing'])
        if data['old_ek'] or data['new_ek']:
            rows.append(Markup('Material-EK der prüfbaren Positionen <strong>%s</strong>') % signed(data['delta_ek']))
    else:
        rows.append(Markup(
            '<div class="row"><div class="col-sm-6"><strong>Material-EK %s</strong><br/>%s → %s</div>'
            '<div class="col-sm-6"><strong>VK netto %s</strong><br/>%s → %s</div></div>') % (
                signed(data['delta_ek']), money(data['old_ek']), money(data['new_ek']),
                signed(data['delta_vk']), money(data['old_vk']), money(data['new_vk'])))
        if data['delta_vk'] > 0:
            if data['available']:
                rows.append(Markup('Möglicher Nachlass %s → <strong>%s</strong> · verbleibend %s') % (
                    pct(order.sab_object_discount_percent), pct(data['discount_percent']), money(data['discount_left'])))
            if data['uncovered']:
                rows.append(Markup('<strong>Bei 0 %% Nachlass fehlen noch %s netto.</strong>') % money(data['uncovered']))
            elif data['projected'] != data['new_vk']:
                rows.append(Markup('Mit gerundetem Nachlass ergibt sich ein Netto-VK von %s.') % money(data['projected']))
    rows.append(Markup('<small>Gespeichertes Angebot → heutige EK. Hilfsmaterial, Zeit und Fracht unverändert.</small>'))
    return Markup('<div role="alert" class="alert alert-%s mb-2">%s</div>') % (
        color, Markup('').join(Markup('<div>%s</div>') % row for row in rows))
