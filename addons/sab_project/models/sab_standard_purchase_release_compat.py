from odoo import models


class SabPurchaseRequirementReleaseCompat(models.Model):
    _inherit = "sab.purchase.requirement"

    def _sab_standard_purchase_requirements(self):
        """Never forge purchasing approval for legacy procurement packages.

        Technical release and purchasing release are separate decisions. The
        underlying standard Odoo purchase guard rejects packages lacking the
        explicitly documented purchasing release. Existing legitimate release
        metadata is left unchanged.
        """
        return super()._sab_standard_purchase_requirements()
