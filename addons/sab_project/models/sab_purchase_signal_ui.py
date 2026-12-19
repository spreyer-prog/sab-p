"""Public, role-checked entry points for the private article audit."""
from odoo import fields, models
from odoo.exceptions import AccessError, ValidationError


class PurchaseOrderSignalUI(models.Model):
    _inherit = 'purchase.order'

    def action_sab_open_signal_request(self):
        self.ensure_one()
        if not self.env.user.has_group('sab_project.group_sab_purchasing'):
            raise AccessError('Nur der Einkauf darf Artikelanträge stellen.')
        self.check_access('read')
        if self.company_id not in self.env.companies or self.state not in ('draft', 'sent', 'to approve'):
            raise ValidationError('Keine offene Bestellung in der aktiven Firma.')
        return {
            'type': 'ir.actions.act_window', 'name': 'Artikelfreigabe beantragen',
            'res_model': 'sab.purchase.signal.request.wizard', 'view_mode': 'form',
            'target': 'new', 'context': {'default_order_id': self.id},
        }


class PurchaseSignalRequestWizard(models.TransientModel):
    _name = 'sab.purchase.signal.request.wizard'
    _description = 'Artikelfreigabe beantragen'

    order_id = fields.Many2one('purchase.order', required=True, readonly=True)
    line_id = fields.Many2one('purchase.order.line', required=True)
    reason = fields.Text(required=True)

    def action_submit(self):
        self.ensure_one()
        self.check_access('write')
        if not self.env.user.has_group('sab_project.group_sab_purchasing'):
            raise AccessError('Nur der Einkauf darf Artikelanträge stellen.')
        self.order_id.check_access('read')
        self.env['sab.purchase.signal.request']._sab_create_signal_request(
            self.line_id.id, self.reason, expected_order_id=self.order_id.id,
        )
        return {'type': 'ir.actions.act_window_close'}


class PurchaseSignalRequestUI(models.Model):
    _inherit = 'sab.purchase.signal.request'

    def action_approve(self):
        self.ensure_one()
        self.check_access('read')
        return self._sab_decide_signal_request('approved')

    def action_deny(self):
        self.ensure_one()
        self.check_access('read')
        return self._sab_decide_signal_request('denied')
