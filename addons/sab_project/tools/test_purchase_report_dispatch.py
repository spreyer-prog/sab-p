"""Isolated checks for the real report and controller overrides."""
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


class Base:
    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        self.calls.append(('pdf', res_ids))
        return b'pdf', 'pdf'

    def _render_qweb_html(self, report_ref, docids, data=None):
        self.calls.append(('html', docids))
        return b'html', 'html'

    def _render_qweb_text(self, report_ref, docids, data=None):
        self.calls.append(('text', docids))
        return b'text', 'text'


class Denied(Exception):
    pass


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


root = Path(__file__).resolve().parents[1]
odoo = ModuleType('odoo')
odoo.models = SimpleNamespace(Model=Base)
http = ModuleType('odoo.http')
http.route = lambda **kwargs: lambda func: func
http.request = SimpleNamespace(get_http_params=lambda: {})
odoo.http = http
web_report = ModuleType('odoo.addons.web.controllers.report')
web_report.ReportController = object
with patch.dict(sys.modules, {'odoo': odoo, 'odoo.http': http,
                             'odoo.addons.web.controllers.report': web_report}):
    model = load('sab_test.models.sab_purchase_report_dispatch',
                 root / 'models/sab_purchase_report_dispatch.py')
    controller = load('sab_test.controllers.purchase_report_dispatch',
                      root / 'controllers/purchase_report_dispatch.py')


class Report(model.SabPurchaseReportDispatch):
    def __init__(self, name='purchase.report_purchaseorder', model_name='purchase.order', denied=True):
        self.calls = []
        self.name = name
        self.model_name = model_name
        self.denied = denied
        self.env = {'purchase.order': self}

    def _get_report(self, ref):
        return SimpleNamespace(model=self.model_name, report_name=self.name)

    def browse(self, ids):
        self.calls.append(('browse', ids))
        return self

    def _sab_check_open_order_dispatch(self):
        self.calls.append('check')
        if self.denied:
            raise Denied()


class ReportTests(unittest.TestCase):
    def test_native_formats_block_before_render(self):
        for name in model.NATIVE_PURCHASE_REPORTS:
            for fmt in ('pdf', 'html', 'text'):
                report = Report(name=name)
                with self.assertRaises(Denied):
                    getattr(report, '_render_qweb_' + fmt)('ref', [3, 5])
                self.assertEqual(report.calls, [('browse', [3, 5]), 'check'])

    def test_approved_report_reaches_native_renderer(self):
        report = Report(denied=False)
        self.assertEqual(report._render_qweb_pdf('ref', 3), (b'pdf', 'pdf'))
        self.assertEqual(report.calls, [('browse', [3]), 'check', ('pdf', 3)])

    def test_unrelated_report_and_empty_ids_are_not_checked(self):
        for report in (Report(name='custom.internal'), Report(model_name='sale.order')):
            report._render_qweb_pdf('ref', [3])
            self.assertEqual(report.calls, [('pdf', [3])])
        report = Report()
        report._render_qweb_pdf('ref')
        self.assertEqual(report.calls, [('pdf', None)])

    def test_direct_route_uses_primary_for_native_refs_only(self):
        for name in model.NATIVE_PURCHASE_REPORT_REFS:
            self.assertFalse(controller._sab_report_routes_readonly(None, None, {'reportname': name}))
        self.assertTrue(controller._sab_report_routes_readonly(None, None, {'reportname': 'sale.report_saleorder'}))

    def test_download_routes_use_primary_for_native_refs_only(self):
        for fmt in ('pdf', 'text'):
            for name in model.NATIVE_PURCHASE_REPORT_REFS | {'sale.report_saleorder'}:
                value = json.dumps([f'/report/{fmt}/{name}/3?x=1', f'qweb-{fmt}'])
                with patch.object(http.request, 'get_http_params', return_value={'data': value}):
                    self.assertEqual(controller._sab_report_download_readonly(None, None, {}),
                                     name not in model.NATIVE_PURCHASE_REPORT_REFS)

    def test_malformed_download_parameters_do_not_change_standard_routing(self):
        for value in ('', 'null', '{}', '[]', '[null, "qweb-pdf"]', '["bad", "qweb-pdf"]'):
            with patch.object(http.request, 'get_http_params', return_value={'data': value}):
                self.assertTrue(controller._sab_report_download_readonly(None, None, {}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
