"""Prepare native review invoices for documented purchasing NTG, without posting."""
from contextvars import ContextVar
from math import isclose, isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from .sab_purchase_ntg_billing import _acquire_billing_gates, _lock_ntg_source_rows
from .sab_purchase_ntg_overview import _documented_approval_matches


_DRAFT_FIELD = 'sab_purchase_ntg_draft_review_id'
_DRAFT_CREATE = ContextVar('sab_purchase_ntg_draft_create', default=None)


def _same_number(a, b):
    return isfinite(a) and isfinite(b) and isclose(a, b, rel_tol=0, abs_tol=1e-8)


def _approved_sale_rows(review):
    """Resolve only the new calculated lines, never copied contractual rows."""
    result = []
    for entry in review.sab_purchase_ntg_approved_snapshot['lines']:
        lines = review.order_line.filtered(lambda row:
            row.sab_calculation_source_line_id.id == entry['calculation_line_id'])
        if len(lines) != 1:
            raise ValidationError(_('Die genehmigte NTG-Position benötigt genau eine native Verkaufsposition.'))
        line = lines.ensure_one()
        if (line.display_type or line.is_downpayment or not line.sab_generated_from_calculation
                or line.sab_calculation_source_line_id.sab_purchase_ntg_origin_line_id
                or not line.product_id or not line.product_uom_id or line.product_id.type == 'combo'
                or line.discount or not _same_number(line.product_uom_qty, entry['quantity'])
                or not _same_number(line.price_unit, entry['unit_vk'])
                or review.currency_id.compare_amounts(line.price_subtotal, entry['net']) != 0):
            raise ValidationError(_('Native Verkaufsposition und dokumentierter Nachtragsumfang stimmen nicht überein.'))
        result.append((line, entry))
    if not result or len({line.id for line, entry in result}) != len(result):
        raise ValidationError(_('Der Nachtragsumfang ist nicht eindeutig.'))
    return result


def _check_draft_amounts(move, pairs):
    expected = {line.id: (line, entry) for line, entry in pairs}
    seen = set()
    for row in move.invoice_line_ids:
        ids = row.sale_line_ids.ids
        if len(ids) != 1 or ids[0] not in expected or ids[0] in seen:
            raise ValidationError(_('Der Prüfentwurf enthält eine fremde oder doppelte Position.'))
        line, entry = expected[ids[0]]
        seen.add(line.id)
        if (row.display_type not in (False, 'product') or row.product_id != line.product_id
                or row.product_uom_id != line.product_uom_id or row.tax_ids != line.tax_ids
                or row.discount or not _same_number(row.quantity, entry['quantity'])
                or not _same_number(row.price_unit, entry['unit_vk'])
                or move.currency_id.compare_amounts(row.price_subtotal, entry['net']) != 0):
            raise ValidationError(_('Der Prüfentwurf weicht vom dokumentierten NTG ab.'))
    if seen != set(expected) or move.currency_id.compare_amounts(
            move.amount_untaxed, sum(entry['net'] for line, entry in pairs)) != 0:
        raise ValidationError(_('Der Prüfentwurf enthält nicht den vollständigen genehmigten Netto-Umfang.'))


class SaleOrderPurchaseNtgInvoiceDraft(models.Model):
    _inherit = 'sale.order'

    def _sab_check_ntg_invoice_draft_user(self):
        if not (self.env.is_superuser() or self.env.user.has_group('account.group_account_invoice')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Die Vorbereitung einer Nachtragsrechnung benötigt Rechnungsrechte.'))
        self.check_access('read')

    def action_sab_prepare_ntg_invoice_draft(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        origin = self.sab_revision_of_id
        if not origin or not self.sab_purchase_ntg_review:
            raise ValidationError(_('Bitte einen dokumentierten technischen Nachtrag öffnen.'))
        origin.check_access('read')
        if self.company_id != self.env.company or origin.company_id != self.company_id:
            raise AccessError(_('Die Nachtragsrechnung gehört nicht zur aktiven Firma.'))
        Move = self.env['account.move'].with_company(self.company_id)
        with self.env.cr.savepoint():
            self.env.flush_all()
            (origin | self)._sab_lock_bom_order()
            _acquire_billing_gates(self.env.cr, origin.ids)
            self.env.invalidate_all(flush=False)
            review = self.sudo()
            rows = review.sab_purchase_ntg_source_ids
            _lock_ntg_source_rows(rows | rows.source_cabinet_line_id)
            if not _documented_approval_matches(review, origin.sudo()):
                raise ValidationError(_('Nur ein aktuell übereinstimmender, dokumentierter Nachtrag kann vorbereitet werden.'))
            existing = Move.sudo().search([(_DRAFT_FIELD, '=', self.id)])
            if existing:
                move = Move.browse(existing.id)
                move.check_access('read')
                return self._sab_ntg_invoice_draft_action(move)
            if review.invoice_ids:
                raise ValidationError(_('Es existieren bereits Rechnungsverknüpfungen zu diesem Nachtrag. Bitte kaufmännisch prüfen.'))
            if any(getattr(review, field) != getattr(origin.sudo(), field) for field in (
                    'partner_invoice_id', 'partner_shipping_id', 'fiscal_position_id', 'payment_term_id')):
                raise ValidationError(_('Rechnungskunde oder Konditionen des Nachtrags weichen vom Ursprungsauftrag ab.'))
            # The user must be entitled to read each source line and create
            # an invoice. No sudo creation or new accounting authorization.
            pairs = _approved_sale_rows(review)
            sale_lines = self.env['sale.order.line'].browse([line.id for line, entry in pairs])
            sale_lines.check_access('read')
            values = origin._prepare_invoice()
            # Separate review must not consume payment transactions or down
            # payments from the original contract.
            values.update({'transaction_ids': [Command.clear()], 'state': 'draft', 'auto_post': 'no',
                           'invoice_origin': '%s / %s' % (origin.name, self.name),
                           'narration': False, _DRAFT_FIELD: self.id,
                           'invoice_line_ids': [Command.create(sale_lines.browse(line.id)._prepare_invoice_line(
                               quantity=entry['quantity'], sequence=sequence,
                               name='%s – %s' % (entry['lv_position'], entry['description'])))
                               for sequence, (line, entry) in enumerate(pairs, 1)]})
            token = _DRAFT_CREATE.set((self.env.cr, self.env.uid, self.id))
            try:
                move = Move.with_context({}, allowed_company_ids=[self.company_id.id],
                                         default_move_type='out_invoice').create(values)
            finally:
                _DRAFT_CREATE.reset(token)
            if (move.state != 'draft' or move.move_type != 'out_invoice'
                    or move.company_id != origin.company_id or move.currency_id != origin.currency_id
                    or move.partner_id != origin.partner_invoice_id
                    or move.sab_purchase_ntg_draft_review_id != self):
                raise ValidationError(_('Der native Nachtrags-Prüfentwurf ist nicht eindeutig.'))
            _check_draft_amounts(move.sudo(), pairs)
            return self._sab_ntg_invoice_draft_action(move)

    def _sab_ntg_invoice_draft_action(self, move):
        return {'type': 'ir.actions.act_window', 'name': _('Nachtragsrechnung – Prüfentwurf'),
                'res_model': 'account.move', 'res_id': move.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current', 'context': {'create': False}}

    def action_sab_open_ntg_invoice_drafts(self):
        self.ensure_one()
        self._sab_check_ntg_invoice_draft_user()
        reviews = self.sab_purchase_ntg_review_ids if not self.sab_purchase_ntg_review else self
        reviews.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Nachtragsrechnungen – Prüfentwürfe'),
                'res_model': 'account.move', 'view_mode': 'list,form', 'target': 'current',
                'domain': [(_DRAFT_FIELD, 'in', reviews.ids)], 'context': {'create': False}}


class AccountMovePurchaseNtgInvoiceDraft(models.Model):
    _inherit = 'account.move'

    sab_purchase_ntg_draft_review_id = fields.Many2one('sale.order', string='Technischer Nachtragsentwurf',
        readonly=True, copy=False, index=True, ondelete='restrict', check_company=True)
    _unique_ntg_draft = models.Constraint('UNIQUE(sab_purchase_ntg_draft_review_id)',
        'Für diesen Nachtrag existiert bereits ein Rechnungs-Prüfentwurf.')

    @api.model_create_multi
    def create(self, vals_list):
        default_review = self.env.context.get('default_' + _DRAFT_FIELD)
        for vals in vals_list:
            review_id = vals.get(_DRAFT_FIELD, default_review)
            if review_id and _DRAFT_CREATE.get() != (self.env.cr, self.env.uid, review_id):
                raise AccessError(_('Nachtragsrechnungsentwürfe werden nur über den dokumentierten Nachtrag erstellt.'))
        return super().create([dict(vals, **{_DRAFT_FIELD: vals.get(_DRAFT_FIELD, default_review) or False})
                               for vals in vals_list])

    def write(self, vals):
        if _DRAFT_FIELD in vals:
            raise AccessError(_('Die Herkunft des Nachtrags-Prüfentwurfs ist festgeschrieben.'))
        return super().write(vals)

    def copy_data(self, default=None):
        if self.sudo().filtered(_DRAFT_FIELD):
            raise ValidationError(_('Nachtrags-Prüfentwürfe dürfen nicht dupliziert werden.'))
        return super().copy_data(default)

    def _post(self, soft=True):
        # Do not relax the existing final invoice/NTG posting gates. This
        # marker also prevents posting if someone removes the sale-line links.
        if self.sudo().filtered(_DRAFT_FIELD):
            raise ValidationError(_('Nachtrags-Prüfentwurf: Die verbindliche revisionsübergreifende Rechnungsfreigabe ist noch nicht verfügbar.'))
        return super()._post(soft=soft)
