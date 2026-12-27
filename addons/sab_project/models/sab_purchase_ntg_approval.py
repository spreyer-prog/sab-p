"""Document customer-approved purchasing NTG without billing copied old lines."""
from contextvars import ContextVar
from math import isclose, isfinite

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_comparison import _money, _table
from .sab_purchase_ntg_billing import (_acquire_billing_gates, _lock_ntg_source_rows,
                                      _purchase_ntg_source_snapshot)
from .sab_native_stock_extra import _check_purchase_ntg_review
from .sab_purchase_ntg_calculation import (_same_material_component_quantity,
                                           _ntg_requirement_source_matches)
from .sab_purchase_ntg_scope import nonbilling_scope_aligned

_APPROVAL_WRITE = ContextVar('sab_purchase_ntg_approval_write', default=False)
_REFERENCE = 'sab_purchase_ntg_approval_reference'
_PROPOSAL = 'sab_purchase_ntg_approval_proposal'
_APPROVAL_FIELDS = {_PROPOSAL, 'sab_purchase_ntg_approved_at', 'sab_purchase_ntg_approved_by_id',
                    'sab_purchase_ntg_approved_snapshot', 'sab_purchase_ntg_approved_net'}


def _purchase_ntg_requirement_matches(source, product):
    """Same active procurement identity, quantity, unit and EK as the NTG scope."""
    requirements = source.bom_id.purchase_requirement_ids.filtered(
        lambda row: row.bom_line_id == source and row.state != 'cancel')
    return _ntg_requirement_source_matches(requirements, source, product)


def _approved_delta_row(source, line, components):
    """Use stored calculation snapshots, never a current catalogue price."""
    product = source.odoo_product_id or source.product_id.odoo_product_id
    physical = source.source_cabinet_line_id
    cabinet = source.source_cabinet_bom_id
    if (not product or source.optional or source.sab_material_removed
            or source.sab_extra_material_usage != 'ntg'
            or not physical or physical.bom_id != cabinet
            or physical.optional or physical.sab_material_removed
            or physical.sab_extra_material_usage != 'ntg'
            or (physical.odoo_product_id or physical.product_id.odoo_product_id) != product
            or physical.quantity != source.quantity or physical.unit != source.unit
            or physical.unit_purchase_price != source.unit_purchase_price
            or line.sab_purchase_ntg_material_line_id != source
            or line.sab_purchase_ntg_origin_line_id or line.line_type != 'item'
            or line.parent_cabinet_id.sab_purchase_ntg_origin_line_id != cabinet.cabinet_line_id
            or line.parent_section_id or not line.is_ntg or not line.sab_ntg_factor_v1
            or not (line.lv_position or '').startswith('NTG ')):
        raise ValidationError(_('Zusatzmaterial und Nachtragskalkulation stimmen nicht eindeutig überein.'))
    component_quantity = _same_material_component_quantity(components, product, source.unit, 'quantity_per_unit')
    # Live demand and both BOMs agree on the current EK. Only the offer
    # components and customer evidence reference the original calculation.
    basis = getattr(source, 'sab_ntg_purchase_basis', False) or {}
    calculated_ek = basis.get('unit_purchase_price', source.unit_purchase_price)
    if any(component.unit_purchase_price != calculated_ek for component in components):
        raise ValidationError(_('Zusatzmaterial und Nachtragskalkulation stimmen nicht eindeutig überein.'))
    numbers = (source.quantity, calculated_ek, line.quantity,
               component_quantity, line.unit_recommended_net_price, line.recommended_net_price)
    if (not all(isfinite(n) and n > 0 for n in numbers)
            or not isclose(line.quantity * component_quantity, source.quantity, rel_tol=0, abs_tol=1e-8)
            or not isclose(line.recommended_net_price, line.currency_id.round(line.quantity * line.unit_recommended_net_price), rel_tol=0, abs_tol=1e-8)
            or not isfinite(line.unit_total_minutes) or line.unit_total_minutes < 0
            or not (line.description or '').strip()):
        raise ValidationError(_('Menge, Preis oder Angebotstext des Nachtrags sind nicht eindeutig freigabefähig.'))
    entry = {'material_id': source.id, 'calculation_line_id': line.id,
            'cabinet_id': cabinet.id, 'cabinet_origin_id': cabinet.cabinet_line_id.id,
            'product_id': product.id, 'lv_position': line.lv_position, 'description': line.description,
            'quantity': line.quantity, 'material_quantity': source.quantity, 'material_unit': source.unit,
            'unit_ek': calculated_ek, 'unit_vk': line.unit_recommended_net_price,
            'net': line.recommended_net_price, 'minutes_per_unit': line.unit_total_minutes}
    # Retain the exact old single-component snapshot format. New multi-component
    # approvals also record the individual immutable snapshot quantities.
    if (not isfinite(line.unit_material_purchase)
            or not isfinite(line.unit_auxiliary_purchase)
            or line.currency_id.round(line.unit_material_purchase) !=
                line.currency_id.round(calculated_ek * component_quantity)
            or line.unit_auxiliary_purchase):
        raise ValidationError(_('Der kalkulierte Material-EK stimmt nicht mit den Komponenten überein.'))
    if len(components) > 1:
        entry['component_quantities'] = [[component.id, component.quantity_per_unit]
                                         for component in sorted(components, key=lambda row: row.id)]
    return entry


def _customer_approval_snapshot(review, origin):
    """The exact additive contractual scope, shared by evidence entry and approval."""
    if not nonbilling_scope_aligned(review):
        raise ValidationError(_('Zusatzmaterial und Einzelstückliste stimmen nicht eindeutig überein.'))
    active = review.sab_purchase_ntg_source_ids.filtered(lambda row: not row.sab_material_removed)
    quantities = review._sab_quantity_entries() if hasattr(review, '_sab_quantity_entries') else []
    if not active and not quantities:
        raise ValidationError(_('Kein aktives Zusatzmaterial vorhanden.'))
    entries = []
    selected_ids = set()
    for source in active.sorted('id'):
        cabinet = source.source_cabinet_bom_id
        line = source.sab_purchase_ntg_calculation_ids
        if (source.bom_id.order_id != origin or cabinet.order_id != origin
                or source.bom_id.bom_scope != 'procurement'
                or cabinet not in source.bom_id.source_cabinet_bom_ids
                or len(line) != 1 or line.order_id != review or not line.component_snapshot_ids):
            raise ValidationError(_('Jedes aktive Zusatzmaterial benötigt genau eine vollständige Nachtragskalkulation.'))
        product = source.odoo_product_id or source.product_id.odoo_product_id
        if not _purchase_ntg_requirement_matches(source, product):
            raise ValidationError(_('Materialbedarf und Einkaufspreis zuerst abstimmen.'))
        entries.append(_approved_delta_row(source, line, line.component_snapshot_ids))
        selected_ids.add(line.id)
    if set(review.sab_calculation_line_ids.filtered(lambda line: not line.sab_purchase_ntg_origin_line_id).ids) != selected_ids:
        raise ValidationError(_('Nicht zugeordnete oder entfallene Kalkulationspositionen zuerst klären.'))
    entries.extend(quantities)
    if len({entry['lv_position'] for entry in entries}) != len(entries):
        raise ValidationError(_('Nachtragsnummern müssen eindeutig sein.'))
    return {'origin_id': origin.id, 'currency_id': review.currency_id.id,
            'source': _purchase_ntg_source_snapshot(review), 'lines': entries}


def _customer_approval_proposal(review, reference):
    """Incomplete evidence may be saved, but never authorizes a later scope."""
    reference = (reference or '').strip()
    if not reference:
        return False
    try:
        snapshot = _customer_approval_snapshot(review, review.sab_revision_of_id)
    except ValidationError:
        return False
    return {'reference': reference, 'snapshot': snapshot}


def _require_customer_approval_proposal(review, reference, snapshot):
    expected = {'reference': (reference or '').strip(), 'snapshot': snapshot}
    if not expected['reference'] or review.sab_purchase_ntg_approval_proposal != expected:
        raise ValidationError(_('Nachtragsumfang oder Kundenbeauftragungsnachweis hat sich geändert oder wurde noch nicht vollständig geprüft. Bitte erneut prüfen und den Nachweis speichern.'))
    return snapshot


def _commercial_rows(entries, origin, currency):
    """Render only contractual quantities and prices, with no links to the procurement data."""
    cabinets = {line.id: line.description for line in origin.sab_calculation_line_ids
                if line.line_type == 'cabinet'}
    changes = {(entry['cabinet_origin_id'], (entry['description'] or '').strip().casefold())
               for entry in entries if entry.get('kind') == 'quantity'}

    def quantity(value):
        return format(value, ',.3f').rstrip('0').rstrip('.').replace(',', '_').replace('.', ',').replace('_', '.')

    rows = []
    for entry in entries:
        increase = entry.get('kind') == 'quantity'
        before = entry['base_quantity'] if increase else 0
        added = entry['quantity']
        label = Markup('<strong>%s</strong><br/>%s') % (entry['lv_position'], entry['description'] or '')
        if not increase and (entry['cabinet_origin_id'], (entry['description'] or '').strip().casefold()) in changes:
            label += Markup('<br/><strong class="text-warning">%s</strong>') % origin.env._(
                'Gleicher Angebotstext wie bei einer Mehrmenge in diesem Verteiler. Material und Text prüfen.')
        minutes = entry.get('minutes_per_unit')
        if minutes is not None and minutes > 480:
            label += Markup('<br/><strong class="text-danger">%s</strong>') % origin.env._(
                'Mehr als acht Stunden je Einheit (%s Minuten). Zeitansatz prüfen.', quantity(minutes))
        rows.append((cabinets.get(entry['cabinet_origin_id']) or origin.env._('Verteiler prüfen'), label,
                     quantity(before), quantity(before + added), '+' + quantity(added),
                     _money(entry['unit_vk'], currency), _money(entry['net'], currency)))
    return _table([origin.env._('Verteiler'), origin.env._('Position und Bezeichnung'), origin.env._('Bisher'), origin.env._('Neu'),
                   origin.env._('Differenz'), origin.env._('VK je Einheit'), origin.env._('Mehrpreis netto')], rows)


def _commercial_summary(review, origin):
    """The preview and approval use identical entries. Approved evidence is never repriced."""
    currency = review.currency_id
    approved = bool(review.sab_purchase_ntg_approved_at)
    waived = review.sab_purchase_ntg_no_bill_current
    if review.sab_purchase_ntg_no_bill_at and not waived:
        return origin.env._('Kein Gesamtbetrag. Bitte die geänderten Positionen vor einer neuen Entscheidung prüfen.')
    heading = Markup('<h4>%s · %s</h4>') % (origin.env._('Zusätzlich netto'), _money(0, currency)) if waived else Markup('')
    if approved:
        snapshot = review.sab_purchase_ntg_approved_snapshot
    else:
        try:
            snapshot = _customer_approval_snapshot(review, origin)
        except ValidationError:
            # A missing calculation may coexist with fully priced increases.
            # Show those increases explicitly, but never present a partial total.
            message = (origin.env._('Nicht alle Zusatzpositionen wurden kalkuliert.') if waived else
                       origin.env._('Kein Gesamtbetrag. Bitte im Reiter „Technische Nachträge“ die Kalkulation und die Zuordnung aller Zusatzpositionen prüfen.'))
            notice = heading + Markup('<p class="text-warning">%s</p>') % message
            try:
                increases = review._sab_quantity_entries()
            except ValidationError:
                return notice + Markup('<p>%s</p>') % origin.env._('Bitte auch die Mehrmengen im Angebot prüfen.')
            if increases:
                notice += Markup('<strong>%s</strong>') % origin.env._('Nur die geprüften Mehrmengen')
                notice += _commercial_rows(increases, origin, currency)
            return notice
    if (not isinstance(snapshot, dict) or snapshot.get('origin_id') != origin.id
            or snapshot.get('currency_id') != currency.id or not snapshot.get('lines')):
        return origin.env._('Kein Gesamtbetrag. Bitte die dokumentierten Nachtragspositionen prüfen.')
    entries = snapshot['lines']
    total = currency.round(sum(entry['net'] for entry in entries))
    if approved and currency.compare_amounts(total, review.sab_purchase_ntg_approved_net):
        return origin.env._('Kein Gesamtbetrag. Die Positionen weichen vom dokumentierten Gesamtwert ab.')
    if waived:
        heading += Markup('<p>%s</p>') % origin.env._('Die folgenden kalkulierten Mehrpreise werden nicht berechnet.')
    else:
        heading = Markup('<h4>%s · %s</h4>') % (origin.env._('Zusätzlich netto'), _money(total, currency))
    if (currency.compare_amounts(review.amount_untaxed, review.sab_offer_net_total)
            and any(not line.display_type and not line.is_downpayment and not line.sab_generated_from_calculation
                    for line in review.order_line)):
        heading += Markup('<p class="text-danger">%s</p>') % origin.env._(
            'Vor Versand oder Abrechnung prüfen. Die Verkaufszeilen ergeben netto %(actual)s, '
            'die SAB-P-Kalkulation ergibt %(expected)s. Möglicherweise wurden Positionen doppelt übernommen.',
            actual=_money(review.amount_untaxed, currency), expected=_money(review.sab_offer_net_total, currency))
    if approved and review.sab_purchase_ntg_overview_status != 'documented':
        heading += Markup('<p class="text-warning">%s</p>') % origin.env._(
            'Angezeigt wird der dokumentierte Stand. Die aktuellen Positionen weichen davon ab.')
    extra = currency.round(sum(entry['net'] for entry in entries if entry.get('kind') != 'quantity'))
    increase = currency.round(sum(entry['net'] for entry in entries if entry.get('kind') == 'quantity'))
    heading += Markup('<p>%s <strong>%s</strong> · %s <strong>%s</strong></p>') % (
        origin.env._('Neue Nachtragspositionen'), _money(extra, currency), origin.env._('Mehrmengen'), _money(increase, currency))
    return heading + _commercial_rows(entries, origin, currency)


class SaleOrderPurchaseNtgApproval(models.Model):
    _inherit = 'sale.order'

    sab_purchase_ntg_approval_reference = fields.Text(string='Nachweis der Kundenbeauftragung', copy=False,
        help='Nach Abschluss oder Änderung der Nachtragskalkulation den konkreten Kundenbeauftragungsnachweis erneut prüfen und speichern.')
    sab_purchase_ntg_approval_proposal = fields.Json(
        string='Geprüfter Nachtragsumfang zum Kundenbeauftragungsnachweis', readonly=True, copy=False,
        groups='sales_team.group_sale_manager,base.group_system')
    sab_purchase_ntg_approved_at = fields.Datetime(string='Kundenbeauftragung dokumentiert am', readonly=True, copy=False)
    sab_purchase_ntg_approved_by_id = fields.Many2one('res.users', string='Dokumentiert durch', readonly=True, copy=False, ondelete='restrict')
    sab_purchase_ntg_approved_snapshot = fields.Json(string='Dokumentierter Nachtragsumfang', readonly=True, copy=False)
    sab_purchase_ntg_approved_net = fields.Monetary(string='Dokumentierter NTG netto', currency_field='currency_id', readonly=True, copy=False)
    sab_purchase_ntg_commercial_html = fields.Html(
        string='Zusätzlicher Auftragswert', compute='_compute_sab_purchase_ntg_commercial_html',
        compute_sudo=False, sanitize=True, groups='sales_team.group_sale_manager,account.group_account_invoice,base.group_system')

    @api.depends('sab_purchase_ntg_review', 'sab_revision_of_id', 'company_id', 'currency_id',
                 'sab_purchase_ntg_overview_status', 'sab_purchase_ntg_approved_at',
                 'sab_purchase_ntg_approved_snapshot', 'sab_purchase_ntg_approved_net',
                 'sab_purchase_ntg_no_bill_at', 'sab_purchase_ntg_no_bill_current',
                 'sab_revision_of_id.sab_calculation_line_ids.description',
                 'amount_untaxed', 'sab_offer_net_total', 'order_line.sab_generated_from_calculation',
                 'sab_calculation_line_ids.unit_total_minutes', 'sab_calculation_line_ids.recommended_net_price',
                 'sab_purchase_ntg_source_ids.sab_purchase_ntg_calculation_ids')
    @api.depends_context('uid', 'company', 'lang')
    def _compute_sab_purchase_ntg_commercial_html(self):
        for record in self:
            record.sab_purchase_ntg_commercial_html = False
            if not record.sab_purchase_ntg_review:
                continue
            review = record._origin
            origin = review.sab_revision_of_id
            if (not review or not origin or review.company_id != self.env.company
                    or not review.has_access('read') or not origin.has_access('read')
                    or origin.company_id != review.company_id or origin.sab_project_id != review.sab_project_id):
                record.sab_purchase_ntg_commercial_html = _('Kein Gesamtbetrag. Bitte den Hauptauftrag und den Zugriff prüfen.')
                continue
            # The same sales permissions as the commercial action are required.
            # Only the read-only approval projection needs the underlying BOM records.
            record.sab_purchase_ntg_commercial_html = _commercial_summary(review.sudo(), origin.sudo())

    @api.model_create_multi
    def create(self, vals_list):
        protected = _APPROVAL_FIELDS | {_REFERENCE}
        if (any(any(vals.get(key) for key in protected) for vals in vals_list)
                or any(self.env.context.get('default_' + key) for key in protected)):
            raise AccessError(_('Kundenbeauftragungen werden nur am vorhandenen technischen Nachtragsentwurf dokumentiert.'))
        return super().create(vals_list)

    def write(self, vals):
        if not _APPROVAL_WRITE.get():
            if _APPROVAL_FIELDS.intersection(vals):
                raise AccessError(_('Der dokumentierte Nachtragsumfang ist festgeschrieben.'))
            if _REFERENCE in vals:
                self.ensure_one()
                self._sab_check_no_bill_user()
                self.check_access('write')
                if (not self.sab_purchase_ntg_review or self.sab_purchase_ntg_approved_at
                        or self.sab_purchase_ntg_no_bill_at or self.state != 'draft'):
                    raise ValidationError(_('Der Nachweis ist nur vor der kaufmännischen Entscheidung bearbeitbar.'))
                reference = (vals[_REFERENCE] or '').strip()
                vals = dict(vals, **{_REFERENCE: reference or False,
                                     _PROPOSAL: _customer_approval_proposal(self.sudo(), reference)})
            if self.filtered('sab_purchase_ntg_approved_at') and any(
                    key.startswith('sab_') or key in ('state', 'order_line', 'pricelist_id', 'partner_id',
                        'partner_invoice_id', 'partner_shipping_id', 'company_id', 'currency_id',
                        'fiscal_position_id', 'payment_term_id', 'note') for key in vals):
                raise ValidationError(_('Dokumentierte Nachträge benötigen für Änderungen einen neuen Klärungsvorgang.'))
        return super().write(vals)

    def action_sab_purchase_ntg_approve_customer(self):
        self.ensure_one()
        self._sab_check_no_bill_user()
        self.check_access('write')
        origin = self.sab_revision_of_id
        origin.check_access('read')
        with self.env.cr.savepoint():
            self.env.flush_all()
            (origin | self)._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, origin.ids)
            self.env.invalidate_all(flush=False)
            if self.sab_purchase_ntg_approved_at:
                # A repeat is idempotent only while the documented scope remains current.
                from .sab_purchase_ntg_overview import _documented_approval_matches
                rows = self.sudo().sab_purchase_ntg_source_ids | self.sudo().sab_calculation_line_ids.sab_increase_material_id
                _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
                if not _documented_approval_matches(self.sudo(), origin.sudo()):
                    raise ValidationError(_('Der dokumentierte Nachtragsstand weicht ab. Kaufmännische Klärung erforderlich.'))
                return True
            _check_purchase_ntg_review(origin, self)
            if (not self.sab_purchase_ntg_review or not origin or origin.state not in ('sale', 'done')
                    or origin.sab_offer_release_state != 'released' or not origin.sab_project_id
                    or origin.sab_purchase_ntg_open_review_id != self or self.sab_purchase_ntg_no_bill_at
                    or self.company_id != self.env.company or self.currency_id != self.company_id.currency_id):
                raise ValidationError(_('Kein eindeutig beauftragter Ursprung für diesen Nachtrag.'))
            reference = (self.sab_purchase_ntg_approval_reference or '').strip()
            if not reference:
                raise ValidationError(_('Bitte den konkreten Nachweis der Kundenbeauftragung dokumentieren.'))
            review = self.sudo()
            # Lock existing price snapshots as well as both material scopes.
            lines = review.sab_calculation_line_ids
            components = lines.component_snapshot_ids
            if lines:
                self.env.cr.execute('SELECT id FROM sab_offer_calculation_line WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(sorted(lines.ids))])
                lines.invalidate_recordset()
            if components:
                self.env.cr.execute('SELECT id FROM sab_offer_calculation_component WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(sorted(components.ids))])
                components.invalidate_recordset()
            rows = review.sab_purchase_ntg_source_ids | review.sab_calculation_line_ids.sab_increase_material_id
            _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
            snapshot = _customer_approval_snapshot(review, origin)
            _require_customer_approval_proposal(review, reference, snapshot)
            total = self.currency_id.round(sum(entry['net'] for entry in snapshot['lines']))
            token = _APPROVAL_WRITE.set(True)
            try:
                self.write({_REFERENCE: reference, 'sab_purchase_ntg_approved_at': fields.Datetime.now(),
                    'sab_purchase_ntg_approved_by_id': self.env.user.id, 'sab_purchase_ntg_approved_net': total,
                    'sab_purchase_ntg_approved_snapshot': snapshot, _PROPOSAL: False})
            finally:
                _APPROVAL_WRITE.reset(token)
        return True


class PurchaseNtgApprovedCalculationLine(models.Model):
    _inherit = 'sab.offer.calculation.line'

    @api.model_create_multi
    def create(self, vals_list):
        orders = self.env['sale.order'].sudo().browse([
            vals.get('order_id') or self.env.context.get('default_order_id')
            for vals in vals_list if vals.get('order_id') or self.env.context.get('default_order_id')])
        if orders.filtered('sab_purchase_ntg_approved_at'):
            raise ValidationError(_('Dokumentierte Nachtragskalkulationen sind festgeschrieben.'))
        return super().create(vals_list)

    def write(self, vals):
        target = self.env['sale.order'].sudo().browse(vals.get('order_id') or [])
        if vals and (self.sudo().order_id | target).filtered('sab_purchase_ntg_approved_at'):
            raise ValidationError(_('Dokumentierte Nachtragskalkulationen sind festgeschrieben.'))
        return super().write(vals)

    def unlink(self):
        if self.sudo().order_id.filtered('sab_purchase_ntg_approved_at'):
            raise ValidationError(_('Dokumentierte Nachtragskalkulationen sind festgeschrieben.'))
        return super().unlink()


class PurchaseNtgApprovedComponent(models.Model):
    _inherit = 'sab.offer.calculation.component'

    @api.model_create_multi
    def create(self, vals_list):
        lines = self.env['sab.offer.calculation.line'].sudo().browse([
            vals.get('offer_calculation_line_id') or self.env.context.get('default_offer_calculation_line_id')
            for vals in vals_list if vals.get('offer_calculation_line_id') or self.env.context.get('default_offer_calculation_line_id')])
        if lines.order_id.filtered('sab_purchase_ntg_approved_at'):
            raise ValidationError(_('Dokumentierte Nachtragskomponenten sind festgeschrieben.'))
        return super().create(vals_list)

    def write(self, vals):
        target = self.env['sab.offer.calculation.line'].sudo().browse(vals.get('offer_calculation_line_id') or [])
        if vals and (self.sudo().offer_calculation_line_id | target).order_id.filtered('sab_purchase_ntg_approved_at'):
            raise ValidationError(_('Dokumentierte Nachtragskomponenten sind festgeschrieben.'))
        return super().write(vals)

    def unlink(self):
        if self.sudo().offer_calculation_line_id.order_id.filtered('sab_purchase_ntg_approved_at'):
            raise ValidationError(_('Dokumentierte Nachtragskomponenten sind festgeschrieben.'))
        return super().unlink()
