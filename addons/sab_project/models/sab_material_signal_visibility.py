"""Read-only article signal in the material selection workflow.

This extension does not grant approval or change material/stock/order data.
"""
from odoo import api, fields, models


class MaterialSignalBomLine(models.Model):
    _inherit = 'sab.project.bom.line'

    sab_signal_product_id = fields.Many2one('product.product',
        compute='_compute_sab_signal_product', readonly=True)
    sab_purchase_signal = fields.Selection(
        related='sab_signal_product_id.product_tmpl_id.sab_purchase_signal',
        depends=['sab_signal_product_id',
                 'odoo_product_id.product_tmpl_id.sab_purchase_signal',
                 'product_id.odoo_product_id.product_tmpl_id.sab_purchase_signal'],
        string='Artikel-Ampel', readonly=True)
    sab_purchase_max_quantity = fields.Float(
        related='sab_signal_product_id.product_tmpl_id.sab_purchase_max_quantity',
        depends=['sab_signal_product_id',
                 'odoo_product_id.product_tmpl_id.sab_purchase_max_quantity',
                 'product_id.odoo_product_id.product_tmpl_id.sab_purchase_max_quantity'],
        string='Gelbe Höchstmenge', readonly=True)

    @api.depends('odoo_product_id', 'product_id.odoo_product_id')
    def _compute_sab_signal_product(self):
        for line in self:
            line.sab_signal_product_id = line.odoo_product_id or line.product_id.odoo_product_id


class MaterialSignalGroup(models.Model):
    _inherit = 'sab.bom.material.group'

    sab_purchase_signal = fields.Selection(
        related='odoo_product_id.product_tmpl_id.sab_purchase_signal',
        depends=['odoo_product_id',
                 'line_ids.odoo_product_id.product_tmpl_id.sab_purchase_signal',
                 'line_ids.product_id.odoo_product_id.product_tmpl_id.sab_purchase_signal'],
        string='Artikel-Ampel', readonly=True)
    sab_purchase_max_quantity = fields.Float(
        related='odoo_product_id.product_tmpl_id.sab_purchase_max_quantity',
        depends=['odoo_product_id',
                 'line_ids.odoo_product_id.product_tmpl_id.sab_purchase_max_quantity',
                 'line_ids.product_id.odoo_product_id.product_tmpl_id.sab_purchase_max_quantity'],
        string='Gelbe Höchstmenge', readonly=True)


class MaterialSignalSupplierChoice(models.TransientModel):
    _inherit = 'sab.supplier.choice.wizard.line'

    sab_purchase_signal = fields.Selection(
        related='odoo_product_id.product_tmpl_id.sab_purchase_signal',
        string='Artikel-Ampel', readonly=True)
    sab_purchase_max_quantity = fields.Float(
        related='odoo_product_id.product_tmpl_id.sab_purchase_max_quantity',
        string='Gelbe Höchstmenge', readonly=True)
