"""Keep the complete native SAB-P order lifecycle atomic on caught errors."""
from odoo import models


class PurchaseOrderSabLifecycleAtomicity(models.Model):
    _inherit = 'purchase.order'

    def button_confirm(self):
        if not self.filtered('sab_is_suite_order'):
            return super().button_confirm()
        with self.env.cr.savepoint():
            return super().button_confirm()

    def button_approve(self, force=False):
        if not self.filtered('sab_is_suite_order'):
            return super().button_approve(force=force)
        with self.env.cr.savepoint():
            return super().button_approve(force=force)

    def button_cancel(self):
        if not self.filtered('sab_is_suite_order'):
            return super().button_cancel()
        with self.env.cr.savepoint():
            return super().button_cancel()

    def unlink(self):
        if not self.filtered('sab_is_suite_order'):
            return super().unlink()
        with self.env.cr.savepoint():
            return super().unlink()


class PurchaseOrderLineSabLifecycleAtomicity(models.Model):
    _inherit = 'purchase.order.line'

    def unlink(self):
        if not self.filtered(lambda line: line.order_id.sab_is_suite_order
                             or line.sab_purchase_requirement_id
                             or line.sab_free_stock_article_id
                             or line.sab_material_allocation_tracked):
            return super().unlink()
        with self.env.cr.savepoint():
            return super().unlink()
