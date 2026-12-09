"""Pure, versioned fingerprints for outgoing purchase message payloads.

Neither fingerprint authorizes a send. Callers must obtain the actual routing
and bytes from a trusted server-side path, not from RPC/context arguments.
"""
import hashlib
import json
import re


def _digest(value):
    if not isinstance(value, str) or re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise ValueError('Expected a SHA-256 digest')
    return value


def _text(value):
    if not isinstance(value, str):
        raise ValueError('Expected message text')
    return value


def _routing(value):
    # Opaque, already resolved SMTP mailbox; do not parse or case-fold it.
    # Reject whitespace at the edges and control characters, not valid
    # quoted local parts or international addresses. Not an email validator.
    if (not isinstance(value, str) or not value or value != value.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError('Invalid resolved mail routing value')
    return value


def _recipients(values):
    if not isinstance(values, (tuple, list)) or not values:
        raise ValueError('Expected non-empty resolved recipient sequence')
    # Preserve order and multiplicity: partial sends and duplicate deliveries
    # must not accidentally compare equal to a different SMTP invocation.
    return [_routing(value) for value in values]


def _bytes_digest(value):
    if not isinstance(value, bytes):
        raise ValueError('Expected decoded immutable message bytes')
    return [len(value), hashlib.sha256(value).hexdigest()]


def _binding(order_id, signal_digest, document_digest):
    if type(order_id) is not int or order_id <= 0:
        raise ValueError('Invalid purchase order identifier')
    return [order_id, _digest(signal_digest), _digest(document_digest)]


def _hash(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=True,
                                     separators=(',', ':')).encode('ascii')).hexdigest()


def dispatch_payload_digest(*, order_id, signal_digest, document_digest,
                            sender, recipients, reply_to, subject, body_html,
                            body_plain, attachments):
    """Bind one resolved message's logical content, routing and decoded files.

    Attachment entries are ordered (filename, media type, decoded bytes)
    triples, not database IDs, URL references or base64 strings. Empty body
    alternatives/reply-to are explicit empty strings. No automatic recipient
    normalization, deduplication, attachment sorting or HTML rewriting.
    """
    if not isinstance(attachments, (tuple, list)):
        raise ValueError('Expected attachment sequence')
    files = []
    for item in attachments:
        if not isinstance(item, (tuple, list)) or len(item) != 3:
            raise ValueError('Invalid attachment triple')
        name, media_type, data = item
        files.append([_text(name), _text(media_type), _bytes_digest(data)])
    return _hash(['sab-purchase-dispatch-payload-v1',
                  _binding(order_id, signal_digest, document_digest),
                  _routing(sender), _recipients(recipients), _text(reply_to),
                  _text(subject), _text(body_html), _text(body_plain), files])


def dispatch_transport_digest(*, order_id, signal_digest, document_digest,
                              sender, recipients, mime_bytes):
    """Bind exact serialized MIME bytes and final SMTP envelope, including BCC.

    A separate contract from the logical payload; it is not stable across
    MIME generation, new Message-IDs, timestamps or transport rewrites.
    Capture at the last trusted boundary before SMTP, not by regenerating
    a PDF or reserializing an earlier message object.
    """
    if not mime_bytes:
        raise ValueError('Empty MIME message')
    return _hash(['sab-purchase-dispatch-transport-v1',
                  _binding(order_id, signal_digest, document_digest),
                  _routing(sender), _recipients(recipients), _bytes_digest(mime_bytes)])


_PREPARED_TEXT_KEYS = (
    'email_from', 'email_to_raw', 'subject', 'body', 'body_alternative',
    'reply_to', 'message_id', 'references', 'object_id',
)
_PREPARED_LIST_KEYS = ('email_to', 'email_cc', 'email_to_normalized')
_PREPARED_KEYS = frozenset(_PREPARED_TEXT_KEYS + _PREPARED_LIST_KEYS + (
    'attachments', 'headers', 'partner_id',
))


def _optional_text(value):
    if value is False:
        return False
    return _text(value)


def _prepared_variant(variant, order_id):
    # Odoo 19 mail.mail._prepare_outgoing_list returns one dictionary for
    # each generic To/Cc group or personalized partner. This is BEFORE the
    # _send loop pops partner_id/email_to_normalized or builds MIME.
    if not isinstance(variant, dict) or set(variant) != _PREPARED_KEYS:
        raise ValueError('Unexpected prepared Odoo mail shape')
    if variant['object_id'] != f'{order_id}-purchase.order':
        raise ValueError('Prepared mail targets a different document')
    partner_id = variant['partner_id']
    if partner_id is not False:
        partner_id = getattr(partner_id, 'id', None)
        if type(partner_id) is not int or partner_id <= 0:
            raise ValueError('Expected persisted Odoo recipient partner')
    recipients = []
    for key in _PREPARED_LIST_KEYS:
        value = variant[key]
        if not isinstance(value, (tuple, list)):
            raise ValueError('Expected Odoo address sequence')
        recipients.append([_optional_text(address) for address in value])
    headers = variant['headers']
    if not isinstance(headers, dict):
        raise ValueError('Expected prepared mail headers')
    # Preserve header insertion order and spelling. Custom values other
    # than text are intentionally unsupported until reviewed against Odoo.
    header_values = [[_text(key), _optional_text(value)]
                     for key, value in headers.items()]
    attachments = variant['attachments']
    if not isinstance(attachments, (tuple, list)):
        raise ValueError('Expected prepared attachments')
    files = []
    for attachment in attachments:
        if not isinstance(attachment, (tuple, list)) or len(attachment) != 3:
            raise ValueError('Unexpected Odoo attachment shape')
        # Native Odoo order is filename, raw bytes, MIME type (not the
        # filename, MIME type, bytes order of dispatch_payload_digest).
        name, raw, media_type = attachment
        files.append([_text(name), _bytes_digest(raw), _optional_text(media_type)])
    return [partner_id, [_optional_text(variant[key]) for key in _PREPARED_TEXT_KEYS],
            recipients, header_values, files]


def dispatch_prepared_digest(*, order_id, signal_digest, document_digest,
                             mail_id, message_record_id, build_sender, variants):
    """Capture the ordered native prepared variants without altering them.

    This is not the final SMTP envelope. Odoo can still rewrite sender,
    recipients and headers, and MIME generation adds transport metadata.
    Call only on the already prepared list from the trusted mail path.
    """
    if any(type(value) is not int or value <= 0
           for value in (mail_id, message_record_id)):
        raise ValueError('Expected persisted mail and message IDs')
    if not isinstance(variants, (tuple, list)) or not variants:
        raise ValueError('Expected non-empty prepared Odoo mail list')
    return _hash(['sab-purchase-dispatch-prepared-v1',
                  _binding(order_id, signal_digest, document_digest),
                  mail_id, message_record_id, _optional_text(build_sender),
                  [_prepared_variant(variant, order_id) for variant in variants]])
