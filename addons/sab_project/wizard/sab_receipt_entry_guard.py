"""Server-owned receipt review state, independent of client context flags."""
from contextvars import ContextVar
from base64 import b64decode
from binascii import Error as BinaryError


_REVIEW_CREATION = ContextVar('sab_receipt_entry_review_creation', default=None)
_HEADER_FIELDS = frozenset(('delivery_note', 'delivery_date', 'delivery_file',
                            'delivery_filename', 'discrepancy_note', 'line_ids'))
_LINE_FIELDS = frozenset(('delivery_qty', 'confirm_overdelivery', 'is_skipped', 'previous_delivery_qty'))
_ERROR = 'Wareneingangszuordnung und Prüfstand werden ausschließlich serverseitig erzeugt. Bitte Dialog neu öffnen.'


def create_reviewed_entry(model, vals):
    """Only called by the private order action after reconstructing the review."""
    token = _REVIEW_CREATION.set((model.env.cr, model.env.uid))
    try:
        return model.create(vals)
    finally:
        _REVIEW_CREATION.reset(token)


def assert_review_creation(model):
    scope = _REVIEW_CREATION.get()
    if not scope or scope[0] is not model.env.cr or scope[1] != model.env.uid:
        raise ValueError(_ERROR)


def assert_line_edit(vals):
    if set(vals) - _LINE_FIELDS:
        raise ValueError(_ERROR)


def assert_header_edit(vals, member_ids=()):
    if set(vals) - _HEADER_FIELDS:
        raise ValueError(_ERROR)
    if 'line_ids' not in vals:
        return
    if not isinstance(vals['line_ids'], (list, tuple)):
        raise ValueError(_ERROR)
    members = set(member_ids)
    seen = set()
    # The editable native list sends UPDATE commands. Neither membership
    # changes nor changes of a server-owned line attribute are legal edits.
    for command in vals['line_ids']:
        if (not isinstance(command, (list, tuple)) or len(command) != 3
                or command[0] != 1 or command[1] not in members
                or command[1] in seen or not isinstance(command[2], dict)):
            raise ValueError(_ERROR)
        seen.add(command[1])
        assert_line_edit(command[2])


def receipt_document_values(note, date, data, filename, discrepancy):
    """Native picking metadata only; never derive quantities from a document."""
    values = {'sab_supplier_delivery_note_number': note.strip(),
              'sab_supplier_delivery_note_date': date}
    if data:
        try:
            if not isinstance(data, (str, bytes)) or not b64decode(data, validate=True):
                raise ValueError('empty document')
        except (BinaryError, ValueError, TypeError) as exc:
            raise ValueError('Ungültige Lieferscheindatei. Bitte erneut hochladen.') from exc
        name = (filename or '').replace('\\', '/').rsplit('/', 1)[-1].strip()
        if any(ord(char) < 32 or ord(char) == 127 for char in name):
            raise ValueError('Ungültiger Dateiname des Lieferscheins.')
        values.update(sab_supplier_delivery_note_file=data,
                      sab_supplier_delivery_note_filename=name if name not in ('', '.', '..') else 'Lieferschein')
    if discrepancy and discrepancy.strip():
        values['sab_supplier_receipt_discrepancy'] = discrepancy.strip()
    return values


def receipt_rejection_values(entries, note, date, data, filename, discrepancy):
    """Reject every delivered item without making a zero-quantity stock booking."""
    if not entries or any(quantity != 0 for _, quantity in entries):
        raise ValueError('Für eine vollständige Ablehnung müssen alle Liefermengen exakt 0 sein.')
    if not (note or '').strip() or not date:
        raise ValueError('Bitte Lieferscheinnummer und Datum angeben.')
    if not (discrepancy or '').strip():
        raise ValueError('Bitte die Begründung der vollständigen Lieferablehnung erfassen.')
    return receipt_document_values(note, date, data, filename, discrepancy)
