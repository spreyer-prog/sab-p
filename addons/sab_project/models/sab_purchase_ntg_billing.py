"""Guard customer invoice posting while purchasing NTG reviews are unresolved."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import float_compare


def _pending_purchase_ntg(order):
    # Cancelling a technical draft is not a documented commercial disposition
    # of material which is still assigned to the project.
    return any(review.sab_purchase_ntg_review and (
        review.state != 'cancel' or any(not row.sab_material_removed
                                       for row in review.sab_purchase_ntg_source_ids))
        for review in order.sab_purchase_ntg_review_ids)


def _linked_invoice_quantities(line, pending):
    """Use exact native sale-line links; ignore unrelated unposted drafts."""
    posted = current = 0.0
    for entry in line.invoice_lines:
        move = entry.move_id
        if move in pending:
            if move.move_type == 'out_invoice':
                current += entry.product_uom_id._compute_quantity(
                    entry.quantity, line.product_uom_id, round=False)
        elif ((move.state == 'posted' or move.payment_state == 'invoicing_legacy')
              and move.move_type in ('out_invoice', 'out_refund')):
            quantity = entry.product_uom_id._compute_quantity(
                entry.quantity, line.product_uom_id, round=False)
            posted += quantity if move.move_type == 'out_invoice' else -quantity
    return posted, current


def _closes_original_quantities(lines, pending):
    """Conservative quantity-based closing invoice, not native `final` flag.

    Native down payments have separate lines; a genuine partial invoice leaves
    at least one positive contractual quantity open. Same-batch credits cannot
    offset a new invoice before they have actually posted.
    """
    positive = False
    for line in lines:
        if line.display_type or line.is_downpayment:
            continue
        rounding = line.product_uom_id.rounding
        if float_compare(line.product_uom_qty, 0, precision_rounding=rounding) <= 0:
            continue
        posted, current = _linked_invoice_quantities(line, pending)
        positive = positive or float_compare(current, 0, precision_rounding=rounding) > 0
        if float_compare(posted + current, line.product_uom_qty,
                         precision_rounding=rounding) < 0:
            return False
    return positive


def _acquire_billing_gates(cr, order_ids):
    # Versioned private fence: a bare row lock does not refresh a repeatable-
    # read snapshot. Never write invoice history or contractual order values.
    for order_id in sorted(set(order_ids)):
        cr.execute('''INSERT INTO sab_purchase_ntg_billing_gate
                      (order_snapshot_id, flip) VALUES (%s, TRUE)
                      ON CONFLICT (order_snapshot_id)
                      DO UPDATE SET flip = NOT sab_purchase_ntg_billing_gate.flip''', [order_id])


class PurchaseNtgBillingGate(models.Model):
    _name = 'sab.purchase.ntg.billing.gate'
    _description = 'SAB-P Nachtragsabrechnung – interne Transaktionssperre'
    _log_access = False

    order_snapshot_id = fields.Integer(required=True, readonly=True)
    flip = fields.Boolean(required=True, readonly=True, default=False)
    _unique_order = models.Constraint('UNIQUE(order_snapshot_id)', 'Abrechnungssperre bereits vorhanden.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Interne Abrechnungssperren sind nicht direkt bearbeitbar.'))

    def write(self, vals):
        raise AccessError(_('Interne Abrechnungssperren sind nicht direkt bearbeitbar.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_billing_gate(self):
        raise AccessError(_('Interne Abrechnungssperren dürfen nicht gelöscht werden.'))


class SaleOrderPurchaseNtgBilling(models.Model):
    _inherit = 'sale.order'

    sab_purchase_ntg_pending_billing = fields.Boolean(
        string='Nachtragsabrechnung offen', compute='_compute_purchase_ntg_pending_billing', compute_sudo=True)

    @api.depends('sab_purchase_ntg_review_ids.sab_purchase_ntg_review',
                 'sab_purchase_ntg_review_ids.state',
                 'sab_purchase_ntg_review_ids.sab_purchase_ntg_source_ids.sab_material_removed')
    def _compute_purchase_ntg_pending_billing(self):
        for order in self:
            order.sab_purchase_ntg_pending_billing = _pending_purchase_ntg(order)


class SaleAdvancePaymentPurchaseNtg(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    def _create_invoices(self, sale_orders):
        # The native percentage/fixed advance branch bypasses sale.order's
        # _create_invoices. Guard before it can create down-payment lines.
        sale_orders._sab_require_purchase_ntg_review_complete()
        return super()._create_invoices(sale_orders)


class AccountMovePurchaseNtgBilling(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        today = fields.Date.context_today(self)
        pending = self.filtered(lambda move: move.state == 'draft'
                                and move.move_type == 'out_invoice'
                                and (not soft or move.date <= today))
        if pending:
            pending.check_access('write')
            self.env.flush_all()
            # Accountants need not have sales ACLs. Read only the order links
            # of the invoice they can post; no new sales access is granted.
            orders = pending.sudo().invoice_line_ids.sale_line_ids.order_id.filtered('sab_project_id')
            if orders:
                orders._sab_lock_bom_order()
                _acquire_billing_gates(self.env.cr, orders.ids)
                self.env.invalidate_all(flush=False)
                orders._sab_require_purchase_ntg_review_complete()
                for order in orders:
                    if (_pending_purchase_ntg(order)
                            and _closes_original_quantities(order.order_line, pending.sudo())):
                        raise ValidationError(_(
                            'Schlussrechnung gesperrt: Technische Nachträge sind noch nicht kaufmännisch '
                            'geklärt. Bitte zuerst die Nachtragsabrechnung prüfen. Echte Teil- und '
                            'Abschlagsrechnungen auf der bisherigen Vertragsgrundlage bleiben möglich.'))
        return super()._post(soft=soft)
