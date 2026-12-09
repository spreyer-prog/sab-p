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
