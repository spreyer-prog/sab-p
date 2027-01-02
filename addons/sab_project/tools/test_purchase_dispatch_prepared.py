"""Isolated native Odoo 19 prepared mail contract regressions."""
import ast
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

spec = spec_from_file_location('dispatch_envelope', Path(__file__).resolve().parents[1]
                               / 'models' / 'sab_purchase_dispatch_envelope.py')
module = module_from_spec(spec)
spec.loader.exec_module(module)


def variant(**changes):
    return dict(attachments=[('Bestellung.pdf', b'%PDF-1.7', 'application/pdf')],
                body='<p>Liefern</p>', body_alternative='Liefern',
                email_cc=['Kopie <copy@example.org>'], email_from='Einkauf <buy@example.org>',
                email_to=['Lieferant <vendor@example.org>'],
                email_to_normalized=['vendor@example.org', 'copy@example.org'],
                email_to_raw='vendor@example.org', headers={'Return-Path': 'bounce@example.org'},
                message_id='<test@example.org>', object_id='7-purchase.order', partner_id=False,
                references=False, reply_to=False, subject='Bestellung') | changes


def binding(**changes):
    return dict(order_id=7, signal_digest='a' * 64, document_digest='b' * 64,
                mail_id=11, message_record_id=12, build_sender='buy@example.org',
                variants=[variant()]) | changes


class PreparedMailTests(unittest.TestCase):
    def test_native_shape_and_no_mutation(self):
        values = binding(variants=[variant(), variant(partner_id=SimpleNamespace(id=42))])
        before = deepcopy(values)
        digest = module.dispatch_prepared_digest(**values)
        self.assertRegex(digest, r'^[0-9a-f]{64}$')
        self.assertEqual(values, before)
        self.assertEqual(digest, module.dispatch_prepared_digest(**values))

    def test_every_native_field_is_bound(self):
        base = module.dispatch_prepared_digest(**binding())
        changes = dict(attachments=[('Bestellung.pdf', b'%PDF-1.8', 'application/pdf')],
                       body='Other HTML', body_alternative='Other text', email_cc=[],
                       email_from='other@example.org', email_to=['other@example.org'],
                       email_to_normalized=['other@example.org'], email_to_raw=False,
                       headers={'Return-Path': 'other@example.org'}, message_id=False,
                       partner_id=SimpleNamespace(id=42), references='new',
                       reply_to='reply@example.org', subject='Anfrage')
        for key, value in changes.items():
            with self.subTest(key=key):
                self.assertNotEqual(base, module.dispatch_prepared_digest(**binding(
                    variants=[variant(**{key: value})])))

    def test_order_and_multiplicity_of_variants_and_headers(self):
        a, b = variant(), variant(partner_id=SimpleNamespace(id=42))
        digest = module.dispatch_prepared_digest(**binding(variants=[a, b]))
        for variants in ([b, a], [a, b, b], [a]):
            self.assertNotEqual(digest, module.dispatch_prepared_digest(**binding(variants=variants)))
        a, b = variant(headers={'X-A': 'a', 'X-B': 'b'}), variant(headers={'X-B': 'b', 'X-A': 'a'})
        self.assertNotEqual(module.dispatch_prepared_digest(**binding(variants=[a])),
                            module.dispatch_prepared_digest(**binding(variants=[b])))

    def test_mail_and_snapshot_identity(self):
        base = module.dispatch_prepared_digest(**binding())
        for changes in (dict(mail_id=13), dict(message_record_id=13), dict(build_sender=False),
                        dict(signal_digest='c' * 64), dict(document_digest='c' * 64),
                        dict(order_id=8, variants=[variant(object_id='8-purchase.order')])):
            self.assertNotEqual(base, module.dispatch_prepared_digest(**binding(**changes)))

    def test_unsupported_or_wrong_document_fails_closed(self):
        for bad in (variant(object_id='8-purchase.order'), variant(email_bcc=['x@example.org']),
                    variant(partner_id=42), variant(partner_id=SimpleNamespace(id=True)),
                    variant(headers={'X-A': ['unsupported']}), variant(email_to='not a list'),
                    variant(attachments=[('x', 'application/pdf', b'wrong order')]),
                    variant(attachments=[('x', 'base64', 'application/pdf')]),
                    {key: value for key, value in variant().items() if key != 'reply_to'}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                module.dispatch_prepared_digest(**binding(variants=[bad]))
        for changes in (dict(variants=[]), dict(mail_id=True), dict(message_record_id=0)):
            with self.assertRaises(ValueError):
                module.dispatch_prepared_digest(**binding(**changes))

    def test_url_only_attachment_body_and_false_are_not_normalized_away(self):
        a = variant(attachments=[], body='<a href="/web/content/17?access_token=A">PDF</a>')
        b = variant(attachments=[], body='<a href="/web/content/17?access_token=B">PDF</a>')
        self.assertNotEqual(module.dispatch_prepared_digest(**binding(variants=[a])),
                            module.dispatch_prepared_digest(**binding(variants=[b])))
        self.assertNotEqual(module.dispatch_prepared_digest(**binding(variants=[variant(reply_to=False)])),
                            module.dispatch_prepared_digest(**binding(variants=[variant(reply_to='')])))


class AdapterTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'models' / 'sab_purchase_mail_prepared_adapter.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
        method = next(node for node in cls.body if isinstance(node, ast.FunctionDef))
        namespace = dict(ValidationError=ValueError, dispatch_prepared_digest=module.dispatch_prepared_digest)
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), namespace)
        self.capture = namespace[method.name]
        self.order = Mock(id=7)
        self.order.exists.return_value = self.order
        self.order._sab_open_dispatch_orders.return_value = self.order
        self.order._sab_locked_dispatch_document_snapshot.return_value = (('key',), 'a' * 64, 'b' * 64)
        self.mail = Mock(id=11, model='purchase.order', res_id=7,
                         mail_message_id=SimpleNamespace(id=12),
                         env={'purchase.order': Mock()})
        self.mail.env['purchase.order'].browse.return_value = self.order

    def test_adapter_binds_actual_record_and_snapshot(self):
        variants = [variant()]
        expected = module.dispatch_prepared_digest(**binding(variants=variants))
        self.assertEqual(self.capture(self.mail, variants, 'buy@example.org'),
                         (('key',), 'a' * 64, 'b' * 64, expected))
        self.mail.check_access.assert_called_once_with('read')
        self.order.check_access.assert_called_once_with('read')
        self.order._sab_check_purchase_action_user.assert_called_once_with()
        self.order._sab_locked_dispatch_document_snapshot.assert_called_once_with()
        self.mail._prepare_outgoing_list.assert_not_called()
        self.mail.write.assert_not_called()

    def test_adapter_rejects_non_purchase_or_closed_order(self):
        self.mail.model = 'sale.order'
        with self.assertRaises(ValueError):
            self.capture(self.mail, [variant()], 'buy@example.org')
        self.mail.model = 'purchase.order'
        self.order._sab_open_dispatch_orders.return_value = False
        with self.assertRaises(ValueError):
            self.capture(self.mail, [variant()], 'buy@example.org')
        self.order._sab_locked_dispatch_document_snapshot.assert_not_called()

    def test_adapter_checks_rights_before_snapshot(self):
        self.order._sab_check_purchase_action_user.side_effect = PermissionError('denied')
        with self.assertRaises(PermissionError):
            self.capture(self.mail, [variant()], 'buy@example.org')
        self.order._sab_locked_dispatch_document_snapshot.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)
