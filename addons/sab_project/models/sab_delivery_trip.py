"""One confirmed outbound delivery note consumes one delivery, irrespective of cabinet count."""
from math import isfinite

from odoo import Command, _, api, fields, models
from odoo.exceptions import ValidationError

from .sab_purchase_ntg_billing import _acquire_billing_gates

_BILLING = 'account.group_account_invoice,base.group_system'
_TRIP_FIELDS = {'sab_trip_anchor_id', 'sab_trip_number', 'sab_trip_confirmed_by'}
_PRICE_FIELDS = {'sab_later_delivery_price', 'sab_delivery_price_proof', 'sab_delivery_price_user_id'}


class DeliveryTrip(models.Model):
    _inherit = 'stock.picking'

    sab_trip_anchor_id = fields.Many2one('stock.picking', string='Lieferschein der Anlieferung',
                                         index=True, readonly=True, copy=False, ondelete='restrict')
    sab_trip_number = fields.Integer(string='Anlieferung Nr.', readonly=True, copy=False)
    sab_trip_confirmed_by = fields.Many2one('res.users', readonly=True, copy=False)
    sab_trip_status = fields.Char(string='Anlieferung', compute='_compute_sab_trip_status', groups=_BILLING)
    sab_trip_needs_price = fields.Boolean(compute='_compute_sab_trip_status', groups=_BILLING)
    _trip_per_order = models.UniqueIndex(
        '(sab_dispatch_order_id, sab_trip_number) WHERE sab_trip_anchor_id = id')

    @api.model_create_multi
    def create(self, vals_list):
        if (any(_TRIP_FIELDS.intersection(vals) for vals in vals_list)
                or any(self.env.context.get('default_' + key) for key in _TRIP_FIELDS)):
            raise ValidationError(_('Eine Fahrt entsteht erst beim Bestätigen der Auslieferung.'))
        result = super().create(vals_list)
        if any(p.sab_trip_anchor_id or p.sab_trip_number or p.sab_trip_confirmed_by for p in result.sudo()):
            raise ValidationError(_('Unzulässige Vorgabe für die Anlieferung.'))
        return result

    def write(self, vals):
        if _TRIP_FIELDS.intersection(vals):
            raise ValidationError(_('Die Anlieferungsnummer wird bei der Auslieferung festgeschrieben.'))
        # The existing dispatch guard validates the private posting scope first.
        result = super().write(vals)
        if vals.get('sab_dispatch_booked_at'):
            for slip in self.sorted('id'):
                order = slip.sudo().sab_dispatch_order_id
                if not order.sab_per_slip_delivery or slip.return_id:
                    continue
                if (slip.sab_trip_number or not slip._sab_booked_delivery_day()
                        or slip.picking_type_id.code != 'outgoing' or order.sab_purchase_ntg_review):
                    raise ValidationError(_('Anlieferung und gebuchten Lieferschein prüfen.'))
                _acquire_billing_gates(self.env.cr, order.ids)
                last = self.sudo().search([('sab_dispatch_order_id', '=', order.id),
                                           ('sab_trip_number', '>', 0)], order='sab_trip_number desc', limit=1)
                super(DeliveryTrip, slip.sudo()).write({
                    'sab_trip_anchor_id': slip.id, 'sab_trip_number': (last.sab_trip_number or 0) + 1,
                    'sab_trip_confirmed_by': slip.sab_dispatch_booked_by_id.id})
                order.sab_project_id.invalidate_recordset(['sab_contract_overview'])
        return result

    @api.depends('state', 'return_id', 'sab_trip_number', 'sab_dispatch_order_id.sab_included_deliveries',
                 'sab_dispatch_order_id.sab_extra_delivery_price', 'sab_dispatch_order_id.sab_later_delivery_price')
    @api.depends_context('uid', 'company')
    def _compute_sab_trip_status(self):
        for slip in self:
            order = slip.sab_dispatch_order_id
            slip.sab_trip_status = False
            slip.sab_trip_needs_price = False
            if slip.sab_trip_number and slip.state == 'done' and not slip.return_id:
                price = order.sab_extra_delivery_price or order.sab_later_delivery_price
                if slip.sab_trip_number <= order.sab_included_deliveries:
                    label = _('enthalten')
                elif price:
                    label = ('%.2f' % price).replace('.', ',') + ' ' + order.currency_id.symbol
                else:
                    label = _('Preis klären')
                    slip.sab_trip_needs_price = True
                slip.sab_trip_status = '%d · %s' % (slip.sab_trip_number, label)

    def action_sab_agree_delivery_price(self):
        self.ensure_one()
        order = self._sab_delivery_invoice_navigation_order()
        if not self.sab_trip_needs_price or not order.sab_per_slip_delivery:
            raise ValidationError(_('Für diese Lieferung ist keine Preisrückfrage offen.'))
        return {'type': 'ir.actions.act_window', 'name': _('Transportpreis nach Rückfrage bestätigen'),
                'res_model': 'sab.delivery.price.confirm', 'view_mode': 'form', 'target': 'new',
                'context': {'default_picking_id': self.id}}

    def _sab_delivery_charge(self, order, *, final=False, existing=None, full=False):
        """For a final invoice subtract only extras already on posted, unreversed deliveries."""
        order.ensure_one()
        if not order.sab_per_slip_delivery:
            return {}
        if final:
            docs = order._sab_billable_slips()
        else:
            if any(p.sab_dispatch_order_id != order or not p.sab_trip_number or p.return_id
                   or p.sab_trip_anchor_id != p or not p._sab_booked_delivery_day() for p in self):
                raise ValidationError(_('Bestätigte Anlieferung und Auftrag stimmen nicht überein.'))
            docs = self.filtered(lambda p: p.sab_trip_number > order.sab_included_deliveries)
        if not docs:
            return {}
        if not full:
            lines = self.env['account.move.line'].sudo().search([
                ('sab_charge_slip_ids', 'in', docs.ids), ('move_id.state', '!=', 'cancel'),
                ('move_id.move_type', '=', 'out_invoice'), ('move_id', 'not in', existing.ids if existing else [])])
            for line in lines:
                if line.move_id.state == 'draft':
                    raise ValidationError(_('Für diese Zusatzlieferung besteht bereits ein Rechnungsentwurf.'))
                credits = line.move_id.reversal_move_ids.filtered(lambda m: m.state != 'cancel')
                if credits:
                    if (len(credits) != 1 or credits.state != 'posted'
                            or credits.invoice_line_ids.sab_charge_slip_ids != line.sab_charge_slip_ids):
                        raise ValidationError(_('Gutschrift der Transportkosten prüfen.'))
                    continue
                if not final:
                    raise ValidationError(_('Die Transportkosten dieses Lieferscheins wurden bereits abgerechnet.'))
                docs -= line.sab_charge_slip_ids.with_env(self.env)
        if not docs:
            return {}
        docs = docs.sorted('sab_trip_number')
        price = order._sab_agreed_delivery_rate()
        base = order.order_line.filtered(lambda l: not l.display_type and not l.is_downpayment
                                         and l.sab_generated_from_calculation and not l.sab_generated_freight)
        product = self.env['product.product'].search([('default_code', '=', 'SAB-CALC'), ('type', '=', 'service'),
                                                      ('company_id', 'in', [False, order.company_id.id])])
        if len(product) != 1 or not base or any(row.tax_ids != base[0].tax_ids for row in base):
            raise ValidationError(_('Serviceartikel oder Steuern für die Anlieferung sind nicht eindeutig.'))
        return dict(qty=len(docs), price=price, net=order.currency_id.round(len(docs) * price),
                    name=_('Transportkosten') + ' · ' + ', '.join(docs.mapped('name')),
                    product=product, taxes=base[0].tax_ids, slips=docs)

    @api.model
    def _sab_charge_line(self, charge, sequence):
        product = charge['product']
        return dict(product_id=product.id, product_uom_id=product.uom_id.id, name=charge['name'],
                    quantity=charge['qty'], price_unit=charge['price'], discount=0, sequence=sequence,
                    tax_ids=[Command.set(charge['taxes'].ids)], sab_delivery_charge=True,
                    sab_charge_slip_ids=[Command.set(charge['slips'].ids)])


class DeliveryTripOrder(models.Model):
    _inherit = 'sale.order'

    sab_trip_slip_ids = fields.One2many('stock.picking', 'sab_dispatch_order_id', readonly=True, copy=False)
    sab_later_delivery_price = fields.Monetary(string='Nachträglich bestätigter Transportpreis', readonly=True, copy=False)
    sab_delivery_price_proof = fields.Char(string='Kundenbestätigung Transportpreis', readonly=True, copy=False)
    sab_delivery_price_user_id = fields.Many2one('res.users', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if any(any(o[k] for k in _PRICE_FIELDS) for o in records.sudo()):
            raise ValidationError(_('Keine vorweggenommene Kundenbestätigung für Transportkosten.'))
        return records

    def write(self, vals):
        if _PRICE_FIELDS.intersection(vals):
            raise ValidationError(_('Preis nur nach Rückfrage am betroffenen Lieferschein bestätigen.'))
        return super().write(vals)

    def _sab_agreed_delivery_rate(self):
        self.ensure_one()
        price = self.sab_extra_delivery_price or self.sab_later_delivery_price
        if not isfinite(price) or price <= 0:
            raise ValidationError(_('Transportpreis fehlt. Erst beim Kunden rückfragen und in der '
                                    'Lieferscheinliste „Preis bestätigen“ wählen.'))
        if self.sab_transport_cost or not self.sab_delivery_terms_active:
            raise ValidationError(_('Transportpauschale und Angebotsbedingungen prüfen.'))
        return price

    def _sab_billable_slips(self):
        self.ensure_one()
        if not self.sab_per_slip_delivery:
            return self.env['stock.picking']
        docs = self.sudo().sab_trip_slip_ids.filtered(lambda p: p.state == 'done' and not p.return_id)
        if any(p.sab_trip_anchor_id != p or not p.sab_trip_number or not p._sab_booked_delivery_day() for p in docs):
            raise ValidationError(_('Lieferschein ohne eindeutige Anlieferungsnummer.'))
        extra = docs.filtered(lambda p: p.sab_trip_number > self.sab_included_deliveries).with_env(self.env)
        if extra:
            extra.check_access('read')
        return extra

    def _sab_trip_extra_net(self):
        extra = self._sab_billable_slips()
        return self.currency_id.round(len(extra) * self._sab_agreed_delivery_rate()) if extra else 0.0


class DeliveryPriceConfirm(models.TransientModel):
    _name = 'sab.delivery.price.confirm'
    _description = 'Kundenbestätigung des Transportpreises'

    picking_id = fields.Many2one('stock.picking', required=True, readonly=True)
    order_id = fields.Many2one(related='picking_id.sab_dispatch_order_id')
    currency_id = fields.Many2one(related='order_id.currency_id')
    price = fields.Monetary(string='Nettopreis je weiterer Anlieferung', required=True)
    proof = fields.Char(string='Nachweis der Kundenbestätigung', required=True)

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        slip = self.picking_id
        order = slip._sab_delivery_invoice_navigation_order()
        self.env.flush_all()
        order._sab_lock_bom_order()
        _acquire_billing_gates(self.env.cr, order.ids)
        self.env.invalidate_all(flush=False)
        if (order.state not in ('sale', 'done') or order.sab_offer_release_state != 'released'
                or slip not in order._sab_billable_slips() or order.sab_extra_delivery_price
                or order.sab_later_delivery_price or order.sab_transport_cost or not (self.proof or '').strip()
                or not isfinite(self.price) or self.price <= 0):
            raise ValidationError(_('Zusatzlieferung, Preis oder Nachweis der Kundenbestätigung prüfen.'))
        super(DeliveryTripOrder, order.sudo()).write({
            'sab_later_delivery_price': self.price, 'sab_delivery_price_proof': self.proof.strip(),
            'sab_delivery_price_user_id': self.env.uid})
        order.sab_project_id.invalidate_recordset(['sab_contract_overview'])
        return {'type': 'ir.actions.client', 'tag': 'reload'}


class DeliveryChargeLine(models.Model):
    _inherit = 'account.move.line'

    sab_delivery_charge = fields.Boolean(string='Transportkosten je Lieferschein', readonly=True, copy=True)
    sab_charge_slip_ids = fields.Many2many('stock.picking', 'sab_charge_slip_rel', 'line_id', 'picking_id',
                                            string='Abgerechnete Zusatzlieferungen', readonly=True, copy=True, check_company=True)

    def write(self, vals):
        if {'sab_delivery_charge', 'sab_charge_slip_ids'}.intersection(vals) and any(
                move.state == 'posted' or move.posted_before for move in self.sudo().move_id):
            raise ValidationError(_('Die Zuordnung gebuchter Transportkosten ist unveränderlich.'))
        return super().write(vals)

    def _sab_check_delivery_charge(self, order, expected=None):
        self.ensure_one()
        move = self.move_id
        origin = move.reversed_entry_id if move.move_type == 'out_refund' else move
        docs = self.sab_charge_slip_ids
        if (not self.sab_delivery_charge or not docs or self.sale_line_ids or self.is_downpayment
                or self.display_type != 'product' or docs.sab_dispatch_order_id != order
                or not origin or (origin.sab_purchase_ntg_final_origin_id != order
                                   and bool(docs - origin._sab_invoice_deliveries()))
                or move.invoice_line_ids.filtered(lambda l: l.display_type == 'product')[-1:] != self):
            raise ValidationError(_('Unzulässiger Lieferscheinbezug der Transportkosten.'))
        charge = expected if expected is not None else docs._sab_delivery_charge(order, full=True)
        if (not charge or docs != charge['slips'] or self.quantity != charge['qty']
                or self.price_unit != charge['price'] or self.discount or self.product_id != charge['product']
                or self.product_uom_id != charge['product'].uom_id or self.tax_ids != charge['taxes']
                or self.name != charge['name'] or move.currency_id != order.currency_id
                or move.currency_id.compare_amounts(self.price_subtotal, charge['net'])):
            raise ValidationError(_('Transportkosten stimmen nicht mit den bestätigten Lieferscheinen überein.'))
        return charge['net']


class DeliveryChargeInvoice(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        seen = set()
        for move in self:
            rows = move.invoice_line_ids.filtered(lambda row: row.sab_delivery_charge or row.sab_charge_slip_ids)
            original = move.reversed_entry_id if move.move_type == 'out_refund' else move
            if move.move_type == 'out_refund' and original.sudo().invoice_line_ids.sab_charge_slip_ids:
                # A reversal must restore the exact set of charged deliveries only once.
                if len(rows) != 1 or original.id in seen:
                    raise ValidationError(_('Transportkosten der Gutschrift fehlen oder sind doppelt.'))
                seen.add(original.id)
                _acquire_billing_gates(self.env.cr, original.sudo().invoice_line_ids.sab_charge_slip_ids.sab_dispatch_order_id.ids)
                if self.sudo().search_count([('reversed_entry_id', '=', original.id), ('id', '!=', move.id),
                                             ('state', '!=', 'cancel'), ('move_type', '=', 'out_refund'),
                                             ('invoice_line_ids.sab_delivery_charge', '=', True)]):
                    raise ValidationError(_('Zu diesen Transportkosten gibt es bereits eine Gutschrift.'))
            if not rows:
                continue
            order = original.sab_purchase_ntg_final_origin_id or original.sab_invoice_cabinet_picking_id.sab_dispatch_order_id
            if not order or len(rows) != 1 or move.move_type not in ('out_invoice', 'out_refund'):
                raise ValidationError(_('Transportkosten nur über die Lieferscheinabrechnung buchen.'))
            if move.move_type == 'out_refund' and original.invoice_line_ids.sab_charge_slip_ids != rows.sab_charge_slip_ids:
                raise ValidationError(_('Gutschrift und Transportkosten stimmen nicht überein.'))
            rows._sab_check_delivery_charge(order)
        return super()._post(soft=soft)
