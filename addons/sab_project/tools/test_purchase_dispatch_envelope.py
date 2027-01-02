"""Isolated outgoing payload and transport fingerprint regressions."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

spec = spec_from_file_location('dispatch_envelope', Path(__file__).resolve().parents[1]
                               / 'models' / 'sab_purchase_dispatch_envelope.py')
module = module_from_spec(spec)
spec.loader.exec_module(module)


def binding(**changes):
    return dict(order_id=7, signal_digest='a' * 64, document_digest='b' * 64,
                sender='einkauf@example.org', recipients=['lieferant@example.org']) | changes


def payload(**changes):
    return binding(reply_to='antwort@example.org', subject='Bestellung',
                   body_html='<p>Bitte liefern</p>', body_plain='Bitte liefern',
                   attachments=[('Bestellung.pdf', 'application/pdf', b'%PDF-1.7\norder')]) | changes


class DispatchEnvelopeTests(unittest.TestCase):
    def test_every_payload_field_is_bound(self):
        base = module.dispatch_payload_digest(**payload())
        changes = dict(order_id=8, signal_digest='c' * 64, document_digest='c' * 64,
                       sender='other@example.org', recipients=['bcc@example.org'],
                       reply_to='', subject='Andere Bestellung', body_html='', body_plain='',
                       attachments=[])
        for key, value in changes.items():
            with self.subTest(key=key):
                self.assertNotEqual(base, module.dispatch_payload_digest(**payload(**{key: value})))

    def test_actual_attachment_bytes_and_metadata(self):
        base = module.dispatch_payload_digest(**payload())
        for item in [('Other.pdf', 'application/pdf', b'%PDF-1.7\norder'),
                     ('Bestellung.pdf', 'application/octet-stream', b'%PDF-1.7\norder'),
                     ('Bestellung.pdf', 'application/pdf', b'%PDF-1.7\nORDER')]:
            with self.subTest(item=item):
                self.assertNotEqual(base, module.dispatch_payload_digest(**payload(attachments=[item])))
        a, b = ('a', 'text/plain', b'a'), ('b', 'text/plain', b'b')
        self.assertNotEqual(module.dispatch_payload_digest(**payload(attachments=[a, b])),
                            module.dispatch_payload_digest(**payload(attachments=[b, a])))

    def test_recipient_order_multiplicity_and_case(self):
        a, b = 'a@example.org', 'b@example.org'
        base = module.dispatch_payload_digest(**payload(recipients=[a, b]))
        for recipients in ([b, a], [a, b, b], [a], [a, 'B@example.org']):
            self.assertNotEqual(base, module.dispatch_payload_digest(**payload(recipients=recipients)))

    def test_exact_unicode_and_container_equivalence(self):
        a = module.dispatch_payload_digest(**payload(subject='é'))
        self.assertRegex(a, r'^[0-9a-f]{64}$')
        self.assertNotEqual(a, module.dispatch_payload_digest(**payload(subject='e\u0301')))
        self.assertEqual(a, module.dispatch_payload_digest(**payload(subject='é',
                         recipients=('lieferant@example.org',),
                         attachments=(('Bestellung.pdf', 'application/pdf', b'%PDF-1.7\norder'),))))

    def test_bad_payload_inputs_fail_closed(self):
        invalid = [dict(order_id=True), dict(order_id=0), dict(signal_digest='bad'),
                   dict(document_digest='A' * 64), dict(sender=''), dict(sender=' a@b'),
                   dict(recipients=[]), dict(recipients='a@b'), dict(recipients=['a@b\r\nBcc: x']),
                   dict(recipients=[None]), dict(reply_to=None), dict(body_plain=b'bytes'),
                   dict(attachments=None), dict(attachments=[('x', 'text/plain')]),
                   dict(attachments=[('x', 'text/plain', 'YWJj')]),
                   dict(attachments=[('x', 'text/plain', bytearray(b'x'))])]
        for changes in invalid:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                module.dispatch_payload_digest(**payload(**changes))

    def test_transport_binds_actual_mime_and_bcc(self):
        mime = b'To: lieferant@example.org\r\n\r\nPDF payload'
        base = module.dispatch_transport_digest(**binding(mime_bytes=mime))
        for changes in [dict(mime_bytes=mime + b'!'), dict(sender='other@example.org'),
                        dict(recipients=['lieferant@example.org', 'bcc@example.org']),
                        dict(order_id=8), dict(signal_digest='c' * 64),
                        dict(document_digest='c' * 64)]:
            with self.subTest(changes=changes):
                self.assertNotEqual(base, module.dispatch_transport_digest(**binding(mime_bytes=mime) | changes))
        self.assertNotEqual(base, module.dispatch_payload_digest(**payload()))

    def test_transport_requires_bytes_and_actual_recipients(self):
        for changes in [dict(mime_bytes=b''), dict(mime_bytes='MIME'),
                        dict(mime_bytes=bytearray(b'MIME')), dict(recipients=[])]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                module.dispatch_transport_digest(**binding(mime_bytes=b'MIME') | changes)


if __name__ == '__main__':
    unittest.main(verbosity=2)
