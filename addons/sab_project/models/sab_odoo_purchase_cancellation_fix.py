from odoo import models


class PurchaseOrderSabCancellationFix(models.Model):
    _inherit = "purchase.order"

    def button_cancel(self):
        requirements = self.order_line._sab_material_requirements()
        result = super().button_cancel()
        reopen = requirements.filtered(
            lambda requirement: not requirement.odoo_purchase_line_id
            and requirement.state == "ordered"
        )
        if reopen:
            reopen.write({"state": "open"})
            reopen._sab_prepare_order_quantities(force=True)
        return result
