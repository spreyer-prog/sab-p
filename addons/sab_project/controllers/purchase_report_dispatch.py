import json

from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.report import ReportController

from ..models.sab_purchase_report_dispatch import NATIVE_PURCHASE_REPORT_REFS


def _sab_report_routes_readonly(controller, rule, args):
    return args.get('reportname') not in NATIVE_PURCHASE_REPORT_REFS


def _sab_report_download_readonly(controller, rule, args):
    # Native report_download catches exceptions, so the HTTP read-only retry
    # cannot be relied on for SELECT FOR UPDATE inside the approval check.
    # Match the same URL segments as the standard download method.
    try:
        url, report_type = json.loads(request.get_http_params().get('data', ''))
        pattern = {'qweb-pdf': '/report/pdf/', 'qweb-text': '/report/text/'}[report_type]
        name = url.split(pattern)[1].split('?')[0].split('/')[0]
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return True
    return name not in NATIVE_PURCHASE_REPORT_REFS


class SabPurchaseReportController(ReportController):
    @http.route(readonly=_sab_report_routes_readonly)
    def report_routes(self, reportname, docids=None, converter=None, **data):
        return super().report_routes(reportname, docids=docids, converter=converter, **data)

    @http.route(readonly=_sab_report_download_readonly)
    def report_download(self, data, context=None, token=None, readonly=True):
        return super().report_download(data, context=context, token=token, readonly=readonly)
