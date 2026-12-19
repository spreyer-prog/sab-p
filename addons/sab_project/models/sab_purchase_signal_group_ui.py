"""Public entry points for group audit; no order transition gate."""
from odoo import fields, models
from odoo.exceptions import AccessError, ValidationError


class PurchaseOrderSignalGroupUI(models.Model):
    _inherit = 'purchase.order'

    def action_sab_open_signal_group_request(self):
        self.ensure_one()
        if not self.env.user.has_group('sab_project.group_sab_purchasing'):
            raise AccessError('Nur der Einkauf darf Gruppenanträge stellen.')
        self.check_access('write')
        if self.company_id not in self.env.companies or self.state not in ('draft', 'sent', 'to approve'):
            raise ValidationError('Keine offene Bestellung in der aktiven Firma.')
        return {
            'type': 'ir.actions.act_window', 'name': 'Artikel-Gruppenfreigabe beantragen',
            'res_model': 'sab.purchase.signal.group.request.wizard', 'view_mode': 'form',
            'target': 'new', 'context': {'default_order_id': self.id},
        }


class PurchaseSignalGroupRequestWizard(models.TransientModel):
    _name = 'sab.purchase.signal.group.request.wizard'
    _description = 'Artikel-Gruppenfreigabe beantragen'

    order_id = fields.Many2one('purchase.order', required=True, readonly=True)
    line_id = fields.Many2one('purchase.order.line', required=True)
    reason = fields.Text(required=True)

    def action_submit(self):
        self.ensure_one()
        self.check_access('write')
        if not self.env.user.has_group('sab_project.group_sab_purchasing'):
            raise AccessError('Nur der Einkauf darf Gruppenanträge stellen.')
        order = self.order_id.exists()
        line = self.line_id.exists()
        if not order or not line:
            raise ValidationError('Bestellung oder Position ist nicht mehr vorhanden.')
        order.check_access('write')
        line.check_access('read')
        if line.order_id != order or line.display_type or not line.product_id:
            raise ValidationError('Die Artikelposition gehört nicht zur ausgewählten Bestellung.')
        # The selected row only identifies the product; the private request
        # derives the entire group and its current revision under locks.
        self.env['sab.purchase.signal.group.request']._sab_create_group_request(
            order.id, line.product_id.id, self.reason,
        )
        return {'type': 'ir.actions.act_window_close'}


class PurchaseSignalGroupRequestUI(models.Model):
    _inherit = 'sab.purchase.signal.group.request'

    def action_approve(self):
        self.ensure_one()
        self.check_access('read')
        return self._sab_decide_group_request(self.id, 'approved')

    def action_deny(self):
        self.ensure_one()
        self.check_access('read')
        return self._sab_decide_group_request(self.id, 'denied')
