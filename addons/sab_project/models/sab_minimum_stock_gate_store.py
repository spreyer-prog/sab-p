"""Private persistence for the future shared procurement transaction fence."""
from odoo import api, fields, models
from odoo.exceptions import AccessError


class SabMinimumStockTransactionGate(models.Model):
    _name = 'sab.minimum.stock.transaction.gate'
    _description = 'SAB-P Lagerplanung – interne Transaktionssperre'
    _log_access = False

    company_snapshot_id = fields.Integer(required=True, readonly=True)
    product_snapshot_id = fields.Integer(required=True, readonly=True)
    flip = fields.Boolean(required=True, readonly=True, default=False)
    _unique_scope = models.Constraint(
        'UNIQUE(company_snapshot_id, product_snapshot_id)', 'Lagerplanungssperre bereits vorhanden.')

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError('Interne Lagerplanungssperren sind nicht direkt bearbeitbar.')

    def write(self, vals):
        raise AccessError('Interne Lagerplanungssperren sind nicht direkt bearbeitbar.')

    @api.ondelete(at_uninstall=False)
    def _unlink_transaction_gate(self):
        raise AccessError('Interne Lagerplanungssperren dürfen nicht gelöscht werden.')
