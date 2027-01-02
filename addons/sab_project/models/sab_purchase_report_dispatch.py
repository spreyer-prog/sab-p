from odoo import models


NATIVE_PURCHASE_REPORTS = frozenset({
    'purchase.report_purchaseorder',
    'purchase.report_purchasequotation',
})
NATIVE_PURCHASE_REPORT_REFS = NATIVE_PURCHASE_REPORTS | {
    'purchase.action_report_purchase_order',
    'purchase.report_purchase_quotation',
}


class SabPurchaseReportDispatch(models.Model):
    _inherit = 'ir.actions.report'

    def _sab_check_native_purchase_report(self, report_ref, docids):
        if not docids:
            return
        report = self._get_report(report_ref)
        if report.model != 'purchase.order' or report.report_name not in NATIVE_PURCHASE_REPORTS:
            return
        ids = [docids] if isinstance(docids, int) else docids
        # Use the caller environment, not the sudo report-action environment.
        orders = self.env['purchase.order'].browse(ids)
        orders._sab_check_open_order_dispatch()

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        # Check before Odoo may reuse an existing report attachment.
        self._sab_check_native_purchase_report(report_ref, res_ids)
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _render_qweb_html(self, report_ref, docids, data=None):
        self._sab_check_native_purchase_report(report_ref, docids)
        return super()._render_qweb_html(report_ref, docids, data=data)

    def _render_qweb_text(self, report_ref, docids, data=None):
        self._sab_check_native_purchase_report(report_ref, docids)
        return super()._render_qweb_text(report_ref, docids, data=data)
