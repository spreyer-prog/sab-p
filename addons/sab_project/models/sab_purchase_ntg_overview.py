"""Read-only commercial overview: documented delta is not invoice authority."""
from math import isfinite

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_purchase_ntg_approval import _approved_delta_row, _purchase_ntg_requirement_matches
from .sab_purchase_ntg_billing import _no_bill_current, _purchase_ntg_source_snapshot, _SOURCE_DEPENDS, _QUANTITY_DEPENDS
from .sab_purchase_ntg_scope import (review_has_active_material, nonbilling_scope_aligned,
                                     invoice_customer_matches)


# No accounting write, sale-line creation, order confirmation or release here.
def _documented_approval_matches(review, origin):
    snapshot = review.sab_purchase_ntg_approved_snapshot
    if (not review.sab_purchase_ntg_approved_at or not review.sab_purchase_ntg_approved_by_id
            or not (review.sab_purchase_ntg_approval_reference or '').strip()
            or not review.sab_purchase_ntg_review or review.sab_revision_of_id != origin
            or review.state != 'draft' or review.sab_offer_release_state != 'draft'
            or origin.state not in ('sale', 'done') or origin.sab_offer_release_state != 'released'
            or not origin.sab_project_id or review.sab_project_id != origin.sab_project_id
            or review.company_id != origin.company_id or review.currency_id != origin.currency_id
            or review.partner_id != origin.partner_id or review.sab_purchase_ntg_no_bill_at
            or not isinstance(snapshot, dict) or snapshot.get('origin_id') != origin.id
            or snapshot.get('currency_id') != origin.currency_id.id
            or snapshot.get('source') != _purchase_ntg_source_snapshot(review)
            or not nonbilling_scope_aligned(review)):
        return False
    entries = []
    try:
        for source in sorted(review.sab_purchase_ntg_source_ids, key=lambda row: row.id):
            if source.sab_material_removed:
                continue
            cabinet = source.source_cabinet_bom_id
            line = source.sab_purchase_ntg_calculation_ids
            if (source.bom_id.order_id != origin or cabinet.order_id != origin
                    or source.bom_id.bom_scope != 'procurement'
                    or cabinet not in source.bom_id.source_cabinet_bom_ids
                    or len(line) != 1 or line.order_id != review or not line.component_snapshot_ids):
                return False
            product = source.odoo_product_id or source.product_id.odoo_product_id
            if not _purchase_ntg_requirement_matches(source, product):
                return False
            entries.append(_approved_delta_row(source, line, line.component_snapshot_ids))
        if hasattr(review, '_sab_quantity_entries'):
            entries.extend(review._sab_quantity_entries())
    except ValidationError:
        return False
    if not entries or entries != snapshot.get('lines'):
        return False
    if {entry['calculation_line_id'] for entry in entries if entry.get('kind') != 'quantity'} != {
            line.id for line in review.sab_calculation_line_ids if not line.sab_purchase_ntg_origin_line_id}:
        return False
    return (len({entry['material_id'] for entry in entries}) == len(entries)
            and len({entry['lv_position'] for entry in entries}) == len(entries)
            and review.sab_purchase_ntg_approved_net == origin.currency_id.round(sum(entry['net'] for entry in entries)))


def _review_overview_status(review, origin):
    if review.sab_purchase_ntg_approved_at:
        return 'documented' if _documented_approval_matches(review, origin) else 'stale'
    if _no_bill_current(review):
        return 'no_bill'
    if review.state == 'cancel' and not review_has_active_material(review):
        return 'cancelled'
    return 'open'


def _overview_totals(reviews, origin):
    """Only currently matching documented deltas; never sum copied quotations."""
    net = 0.0
    counts = dict.fromkeys(('documented', 'stale', 'no_bill', 'cancelled', 'open'), 0)
    for review in reviews:
        status = _review_overview_status(review, origin)
        counts[status] += 1
        if status == 'documented':
            net += review.sab_purchase_ntg_approved_net
    return origin.currency_id.round(net), counts


def _linked_posted_net(order):
    """Net invoice/refund subtotals with exact sale-order links, once per line.

    This is not a receivables balance. No assumption about unlinked invoices,
    allocation of mixed-order lines, currency conversion or legacy postings.
    """
    net = 0.0
    excluded = 0
    seen = set()
    for entry in order.order_line.invoice_lines:
        if entry.id in seen:
            continue
        seen.add(entry.id)
        move = entry.move_id
        if move.move_type not in ('out_invoice', 'out_refund') or entry.display_type not in (False, 'product'):
            continue
        if move.state != 'posted':
            if move.payment_state == 'invoicing_legacy':
                excluded += 1
            continue
        if (entry.sale_line_ids.order_id != order or move.company_id != order.company_id
                or move.currency_id != order.currency_id or not isfinite(entry.price_subtotal)
                or not invoice_customer_matches(order, move)):
            excluded += 1
            continue
        net += entry.price_subtotal if move.move_type == 'out_invoice' else -entry.price_subtotal
    return order.currency_id.round(net), excluded


_REVIEW_FIELDS = ('state', 'sab_offer_release_state', 'sab_revision_of_id', 'sab_purchase_ntg_review',
    'sab_project_id', 'partner_id', 'company_id', 'currency_id', 'sab_purchase_ntg_approved_at',
    'sab_purchase_ntg_approved_by_id', 'sab_purchase_ntg_approval_reference', 'sab_purchase_ntg_approved_snapshot',
    'sab_purchase_ntg_approved_net', 'sab_purchase_ntg_no_bill_at', 'sab_purchase_ntg_no_bill_by_id',
    'sab_purchase_ntg_no_bill_reason', 'sab_purchase_ntg_no_bill_snapshot',
    'sab_purchase_ntg_no_bill_reassessments')
_SOURCE = 'sab_purchase_ntg_source_ids.'
_LINE = _SOURCE + 'sab_purchase_ntg_calculation_ids.'
_REVIEW_DEPENDS = (_REVIEW_FIELDS + _QUANTITY_DEPENDS + ('sab_purchase_ntg_source_ids', 'sab_calculation_line_ids',
    'sab_calculation_line_ids.sab_purchase_ntg_origin_line_id',
    'sab_revision_of_id.state', 'sab_revision_of_id.sab_offer_release_state',
    'sab_revision_of_id.sab_project_id', 'sab_revision_of_id.partner_id',
    'sab_revision_of_id.company_id', 'sab_revision_of_id.currency_id',
    _SOURCE + 'bom_id.order_id', _SOURCE + 'bom_id.bom_scope', _SOURCE + 'bom_id.source_cabinet_bom_ids',
    _SOURCE + 'source_cabinet_bom_id.order_id', _SOURCE + 'source_cabinet_bom_id.cabinet_line_id',
    _SOURCE + 'product_id.odoo_product_id', _SOURCE + 'sab_purchase_ntg_calculation_ids')
    + tuple(_SOURCE + 'bom_id.purchase_requirement_ids.' + key for key in (
        'bom_line_id', 'bom_id', 'state', 'optional', 'odoo_product_id', 'quantity', 'unit', 'unit_purchase_price'))
    + (_SOURCE + 'bom_id.purchase_requirement_ids',)
    + tuple(_SOURCE + key for key in _SOURCE_DEPENDS)
    + tuple(_SOURCE + 'source_cabinet_line_id.' + key for key in (
        'bom_id', 'optional', 'sab_material_removed', 'sab_extra_material_usage', 'odoo_product_id',
        'product_id.odoo_product_id', 'quantity', 'unit', 'unit_purchase_price'))
    + tuple(_LINE + key for key in ('order_id', 'sab_purchase_ntg_material_line_id', 'sab_purchase_ntg_origin_line_id',
        'line_type', 'parent_cabinet_id.sab_purchase_ntg_origin_line_id', 'parent_section_id', 'is_ntg',
        'sab_ntg_factor_v1', 'lv_position', 'quantity', 'unit_recommended_net_price', 'recommended_net_price',
        'unit_total_minutes', 'unit_material_purchase', 'unit_auxiliary_purchase', 'description', 'component_snapshot_ids'))
    + tuple(_LINE + 'component_snapshot_ids.' + key for key in ('odoo_product_id', 'product_id.odoo_product_id',
        'position_type', 'optional', 'fixed_quantity', 'unit', 'unit_purchase_price', 'quantity_per_unit')))
_COMMERCIAL_GROUPS = 'sales_team.group_sale_manager,account.group_account_invoice,base.group_system'


class SaleOrderPurchaseNtgOverview(models.Model):
    _inherit = 'sale.order'

    sab_purchase_ntg_overview_status = fields.Selection([
        ('open', 'Kaufmännisch offen'), ('documented', 'Kundenbeauftragung dokumentiert'),
        ('stale', 'Dokumentierter Stand weicht ab'), ('no_bill', 'Nichtabrechnung entschieden'),
        ('cancelled', 'Storniert ohne aktiven Zusatzbedarf')],
        string='Nachtragsstand', compute='_compute_purchase_ntg_overview_status', compute_sudo=True)
    sab_purchase_ntg_documented_current_net = fields.Monetary(string='Dokumentierter NTG netto (übereinstimmender Stand)',
        currency_field='currency_id', compute='_compute_purchase_ntg_overview_totals', compute_sudo=True)
    sab_purchase_ntg_documented_count = fields.Integer(string='Dokumentierte Nachträge',
        compute='_compute_purchase_ntg_overview_totals', compute_sudo=True)
    sab_purchase_ntg_stale_count = fields.Integer(string='Abweichende dokumentierte Nachträge',
        compute='_compute_purchase_ntg_overview_totals', compute_sudo=True)
    sab_purchase_ntg_open_count = fields.Integer(string='Kaufmännisch offene Nachträge',
        compute='_compute_purchase_ntg_overview_totals', compute_sudo=True)
    sab_purchase_ntg_posted_net = fields.Monetary(string='Sichtbare, eindeutig verknüpfte gebuchte Rechnungen netto',
        currency_field='currency_id', compute='_compute_purchase_ntg_posted_net', compute_sudo=False, groups=_COMMERCIAL_GROUPS)
    sab_purchase_ntg_posted_excluded = fields.Integer(string='Nicht eindeutig zuordenbare Rechnungszeilen',
        compute='_compute_purchase_ntg_posted_net', compute_sudo=False, groups=_COMMERCIAL_GROUPS)
    sab_purchase_ntg_posted_available = fields.Boolean(string='Rechnungsdaten lesbar',
        compute='_compute_purchase_ntg_posted_net', compute_sudo=False, groups=_COMMERCIAL_GROUPS)

    @api.depends(*_REVIEW_DEPENDS)
    def _compute_purchase_ntg_overview_status(self):
        for review in self:
            review.sab_purchase_ntg_overview_status = (_review_overview_status(review, review.sab_revision_of_id)
                if review.sab_purchase_ntg_review else False)

    @api.depends('currency_id', 'sab_purchase_ntg_review_ids',
        'sab_purchase_ntg_review_ids.sab_purchase_ntg_overview_status',
        'sab_purchase_ntg_review_ids.sab_purchase_ntg_approved_net')
    def _compute_purchase_ntg_overview_totals(self):
        for order in self:
            net, counts = _overview_totals(order.sab_purchase_ntg_review_ids, order)
            order.sab_purchase_ntg_documented_current_net = net
            order.sab_purchase_ntg_documented_count = counts['documented']
            order.sab_purchase_ntg_stale_count = counts['stale']
            order.sab_purchase_ntg_open_count = counts['open']

    @api.depends('currency_id', 'company_id', 'partner_invoice_id.commercial_partner_id',
        'order_line.invoice_lines.move_id.partner_id.commercial_partner_id', 'order_line.invoice_lines',
        'order_line.invoice_lines.price_subtotal', 'order_line.invoice_lines.display_type',
        'order_line.invoice_lines.sale_line_ids.order_id', 'order_line.invoice_lines.move_id.state',
        'order_line.invoice_lines.move_id.move_type', 'order_line.invoice_lines.move_id.payment_state',
        'order_line.invoice_lines.move_id.company_id', 'order_line.invoice_lines.move_id.currency_id')
    @api.depends_context('uid', 'company')
    def _compute_purchase_ntg_posted_net(self):
        for order in self:
            try:
                net, excluded = _linked_posted_net(order)
                available = True
            except AccessError:
                net, excluded, available = 0.0, 0, False
            order.sab_purchase_ntg_posted_net = net
            order.sab_purchase_ntg_posted_excluded = excluded
            order.sab_purchase_ntg_posted_available = available
