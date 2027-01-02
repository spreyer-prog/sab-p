"""Read-only project quotations. Customer approval and proof of sending are independent."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_dispatch_proposal import _original_message, _sent_revision


_CONTRACT_FIELDS = (
    'state', 'sab_offer_release_state', 'currency_id', 'amount_untaxed', 'sab_offer_reference', 'name',
    'sab_purchase_ntg_review_ids.sab_purchase_ntg_overview_status',
    'sab_purchase_ntg_review_ids.sab_purchase_ntg_approved_at',
    'sab_purchase_ntg_review_ids.sab_purchase_ntg_approved_net',
)


def _contract_stand(origin):
    """Count only accepted deltas. A revised offer includes copies of the original lines."""
    if (not origin or origin.sab_purchase_ntg_review or origin.state not in ('sale', 'done')
            or origin.sab_offer_release_state != 'released'):
        return False, 0.0
    reviews = origin.sudo().sab_purchase_ntg_review_ids.with_env(origin.env)
    if not reviews.has_access('read'):
        return False, 0.0
    approved = reviews.filtered(lambda review: review.sab_purchase_ntg_overview_status == 'documented')
    latest = approved.sorted(lambda review: (review.sab_purchase_ntg_approved_at, review.id))[-1:]
    return (latest or origin), origin.currency_id.round(
        origin.amount_untaxed + sum(approved.mapped('sab_purchase_ntg_approved_net')))


def _affected_cabinets(order):
    lines = order.sab_calculation_line_ids
    if order.sab_purchase_ntg_review:
        # Copied headers which contain no change do not belong in this row.
        changed = lines.filtered(lambda row: row.sab_purchase_ntg_material_line_id or row.sab_increase_material_id)
        cabinets = changed.parent_cabinet_id.sab_purchase_ntg_origin_line_id
        sources = order.sab_purchase_ntg_source_ids.filtered(lambda row: not row.sab_material_removed)
        cabinets |= sources.source_cabinet_bom_id.cabinet_line_id
    else:
        cabinets = lines.filtered(lambda row: row.line_type == 'cabinet')
    return ', '.join(c.description.strip() for c in cabinets.sorted(lambda c: (c.sequence, c.id))
                     if c.description and c.description.strip())


def _dispatch_evidence(order):
    if order.state == 'cancel':
        return 'cancelled', False
    if not order.sab_purchase_ntg_review:
        evidence = _original_message(order)
        return ('sent', evidence[0]) if evidence else ('unproven', False)
    evidence = _sent_revision(order)
    if evidence:
        return ('external' if evidence[1] == 'extern' else 'sent'), evidence[0]
    state = order.sab_ntg_offer_mail_status
    if state == 'sent' and order.sab_ntg_offer_test:
        return 'test', False
    if state == 'changed' and any(m.sab_ntg_test and m.state == 'sent'
                                  for m in order.sudo().sab_ntg_dispatch_mail_ids):
        return 'prior_test', False
    return {'outgoing': 'outgoing', 'changed': 'changed', 'exception': 'failed',
            'cancel': 'failed'}.get(state, 'unproven'), False


class SaleOrderOfferOverview(models.Model):
    _inherit = 'sale.order'

    sab_overview_role = fields.Selection([
        ('quote', 'Angebot'), ('main', 'Hauptauftrag'), ('approved', 'Nachbeauftragung'),
        ('draft', 'Nachtragsangebot'), ('stale', 'Beauftragung prüfen'),
        ('no_bill', 'Ohne Berechnung'), ('cancelled', 'Storniert')],
        string='Vorgang', compute='_compute_sab_overview_contract')
    sab_overview_origin = fields.Char(string='Hauptauftrag', compute='_compute_sab_overview_contract')
    sab_overview_current = fields.Boolean(string='Aktuell beauftragter Stand', compute='_compute_sab_overview_contract')
    sab_overview_amount = fields.Monetary(string='Aktuell beauftragt netto', currency_field='currency_id',
        compute='_compute_sab_overview_contract',
        help='Hauptauftrag zuzüglich aller unverändert bestätigten Nachträge. Nur am aktuellen Stand ausgewiesen.')
    sab_overview_cabinets = fields.Char(string='Verteiler', compute='_compute_sab_overview_cabinets',
        help='Beim Nachtrag nur die Verteiler mit Zusatzpositionen oder Mengenänderungen.')
    sab_overview_dispatch = fields.Selection([
        ('sent', 'Versendet'), ('external', 'Extern versendet'), ('test', 'Nur Testversand'),
        ('outgoing', 'Im Postausgang'), ('changed', 'Stand geändert'), ('failed', 'Versand fehlgeschlagen'),
        ('prior_test', 'Früherer Testversand · Stand prüfen'),
        ('unproven', 'Nicht belegt'), ('cancelled', 'Storniert')],
        string='Kundenversand', compute='_compute_sab_overview_dispatch')
    sab_overview_dispatched_date = fields.Date(string='Versendet am', compute='_compute_sab_overview_dispatch')

    @api.depends('sab_purchase_ntg_review', 'sab_purchase_ntg_overview_status', 'sab_revision_of_id',
                 *_CONTRACT_FIELDS, *('sab_revision_of_id.' + field for field in _CONTRACT_FIELDS))
    @api.depends_context('uid', 'company')
    def _compute_sab_overview_contract(self):
        stands = {}
        for order in self:
            review = order.sab_purchase_ntg_review
            origin = (order.sab_revision_of_id if review else order)._origin
            if not origin or not origin.has_access('read'):
                origin = False
            if origin not in stands:
                stands[origin] = _contract_stand(origin)
            current, amount = stands[origin]
            if review:
                role = {'documented': 'approved', 'stale': 'stale', 'no_bill': 'no_bill',
                        'cancelled': 'cancelled'}.get(order.sab_purchase_ntg_overview_status, 'draft')
            elif order.state == 'cancel':
                role = 'cancelled'
            else:
                role = 'main' if order.state in ('sale', 'done') and order.sab_offer_release_state == 'released' else 'quote'
            active = bool(current and order._origin == current)
            order.sab_overview_role = role
            order.sab_overview_origin = (origin.sab_offer_reference or origin.name) if review and origin else False
            order.sab_overview_current = active
            order.sab_overview_amount = amount if active else 0.0

    @api.depends('sab_purchase_ntg_review', 'sab_calculation_line_ids.line_type',
                 'sab_calculation_line_ids.description', 'sab_calculation_line_ids.sequence',
                 'sab_calculation_line_ids.sab_purchase_ntg_material_line_id',
                 'sab_calculation_line_ids.sab_increase_material_id',
                 'sab_calculation_line_ids.parent_cabinet_id.sab_purchase_ntg_origin_line_id.description',
                 'sab_purchase_ntg_source_ids.sab_material_removed',
                 'sab_purchase_ntg_source_ids.source_cabinet_bom_id.cabinet_line_id.description')
    @api.depends_context('uid', 'company', 'lang')
    def _compute_sab_overview_cabinets(self):
        for order in self:
            stored = order._origin
            order.sab_overview_cabinets = (_affected_cabinets(stored.sudo())
                                           if stored and stored.has_access('read') else False)

    @api.depends('state', 'sab_purchase_ntg_review', 'sab_offer_released_at', 'sab_ntg_offer_mail_status',
                 'sab_ntg_offer_test', 'sab_ntg_external_log', 'sab_ntg_dispatch_mail_ids.state',
                 'sab_ntg_dispatch_mail_ids.sab_ntg_envelope', 'partner_id.write_date',
                 'message_ids.notification_ids.notification_status', 'message_ids.attachment_ids')
    @api.depends_context('uid', 'company', 'lang')
    def _compute_sab_overview_dispatch(self):
        for order in self:
            stored = order._origin
            status, date = 'unproven', False
            if stored and stored.has_access('read'):
                try:
                    status, date = _dispatch_evidence(stored.sudo())
                    date = fields.Date.to_date(date)
                except (AccessError, ValidationError, KeyError, TypeError, ValueError):
                    # An invalid historical proof must never turn into a delivery claim.
                    status, date = 'unproven', False
            order.sab_overview_dispatch = status
            order.sab_overview_dispatched_date = date


class ProjectOfferOverview(models.Model):
    _inherit = 'project.project'

    sab_order_net_summary = fields.Char(
        string='Beauftragt inkl. Nachträge netto', compute='_compute_sab_order_net_summary',
        help='Je Hauptauftrag zählt nur der aktuelle beauftragte Stand. Verschiedene Währungen bleiben getrennt.')

    @api.depends('sab_sale_order_ids.sab_overview_current', 'sab_sale_order_ids.sab_overview_amount',
                 'sab_sale_order_ids.currency_id')
    @api.depends_context('uid', 'company', 'lang')
    def _compute_sab_order_net_summary(self):
        for project in self:
            project.sab_order_net_summary = False
            if not project._origin:
                continue
            orders = project._origin.sudo().sab_sale_order_ids.with_env(self.env)
            if not orders or not orders.has_access('read'):
                continue
            totals = {}
            for current in orders.filtered('sab_overview_current'):
                currency = current.currency_id
                totals[currency] = totals.get(currency, 0) + current.sab_overview_amount
            if totals:
                project.sab_order_net_summary = ' · '.join(
                    currency.format(currency.round(value)) for currency, value in totals.items())

    def action_view_sab_quotations(self):
        action = super().action_view_sab_quotations()
        if action.get('view_mode') == 'list,form':
            view = self.env.ref('sab_project.view_sab_project_offer_overview_list')
            action['views'] = [(view.id, 'list'), (False, 'form')]
        return action
