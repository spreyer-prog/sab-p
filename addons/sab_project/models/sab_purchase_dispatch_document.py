"""Commercial document fingerprint and read-only Odoo field adapter."""
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256


# Explicit versioned contract. The ORM adapter must populate every key
# from the same locked order, not from caller context or a cached attachment.
HEADER = {
    'company_id': 'id', 'order_id': 'id', 'partner_id': 'id',
    'currency_id': 'id', 'payment_term_id': 'optional_id',
    'destination_id': 'optional_id', 'picking_type_id': 'optional_id',
    'incoterm_id': 'optional_id', 'fiscal_position_id': 'optional_id',
    'name': 'text', 'partner_ref': 'text', 'origin': 'text',
    'date_order': 'text', 'date_planned': 'text', 'notes': 'text',
    'incoterm_location': 'text',
}
LINE = {
    'line_id': 'id', 'sequence': 'integer', 'display_type': 'text',
    'product_id': 'optional_id', 'uom_id': 'optional_id', 'name': 'text',
    'quantity': 'number', 'price_unit': 'number', 'discount': 'number',
    'date_planned': 'text', 'tax_ids': 'ids',
}


def _normalize(kind, value):
    if kind in ('id', 'optional_id', 'integer'):
        if kind == 'optional_id' and value is None:
            return None
        if type(value) is not int or (kind != 'integer' and value <= 0):
            raise ValueError('Invalid document identifier or sequence')
        return value
    if kind == 'text':
        if not isinstance(value, str):
            raise ValueError('Invalid document text')
        return value
    if kind == 'ids':
        if not isinstance(value, (tuple, list)):
            raise ValueError('Invalid document tax identifiers')
        ids = [_normalize('id', item) for item in value]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate document tax identifier')
        return sorted(ids)
    if kind == 'number':
        if not isinstance(value, (int, float, str, Decimal)) or isinstance(value, bool):
            raise ValueError('Invalid document number')
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError) as error:
            raise ValueError('Invalid document number') from error
        if not number.is_finite():
            raise ValueError('Non-finite document number')
        # Exact ratio: no currency rounding or Decimal context rounding.
        numerator, denominator = number.as_integer_ratio()
        return [numerator, denominator]
    raise ValueError('Unknown document field type')


def _record(schema, record):
    if not isinstance(record, dict) or record.keys() != schema.keys():
        raise ValueError('Incomplete or unexpected document fields')
    return {key: _normalize(kind, record[key]) for key, kind in schema.items()}


def dispatch_document_digest(header, lines):
    """Hash commercial values and all lines, including section/note lines.

    Sort by sequence and identity, never by input iteration order. Tax IDs
    bind associations, not mutable tax definitions. Partner/address master
    data, rendered bytes, recipients and approval state need separate checks.
    A restored commercial value has the same digest; this is not a revision
    counter and must not be used as proof of approval or delivery permission.
    """
    head = _record(HEADER, header)
    rows = [_record(LINE, line) for line in lines]
    if len({row['line_id'] for row in rows}) != len(rows):
        raise ValueError('Duplicate document line')
    rows.sort(key=lambda row: (row['sequence'], row['line_id']))
    payload = ['sab-purchase-dispatch-document-v1', head, rows]
    return sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True).encode('utf-8')).hexdigest()


def _orm_id(record):
    return None if record.id is False else record.id


def _orm_text(value):
    return '' if value is False else value


def _orm_datetime(value):
    if value is False:
        return ''
    if not isinstance(value, datetime) or value.tzinfo is not None:
        raise ValueError('Expected an Odoo UTC datetime')
    return value.isoformat(sep=' ', timespec='microseconds')


def dispatch_document_digest_from_order(order, lines):
    """Adapt actual Odoo 19 fields; caller supplies complete locked membership.

    No search, sudo, writes, context defaults or fallback field aliases. The
    supplied rows include sections and notes. This binds values and relation
    IDs, not the related master data or the actual rendered report bytes.
    """
    order.ensure_one()
    header = dict(
        company_id=_orm_id(order.company_id), order_id=order.id,
        partner_id=_orm_id(order.partner_id), currency_id=_orm_id(order.currency_id),
        payment_term_id=_orm_id(order.payment_term_id),
        destination_id=_orm_id(order.dest_address_id),
        picking_type_id=_orm_id(order.picking_type_id),
        incoterm_id=_orm_id(order.incoterm_id),
        fiscal_position_id=_orm_id(order.fiscal_position_id),
        name=_orm_text(order.name), partner_ref=_orm_text(order.partner_ref),
        origin=_orm_text(order.origin), date_order=_orm_datetime(order.date_order),
        date_planned=_orm_datetime(order.date_planned), notes=_orm_text(order.note),
        incoterm_location=_orm_text(order.incoterm_location),
    )
    rows = []
    for line in lines:
        if line.order_id.id != order.id:
            raise ValueError('Document line belongs to another order')
        rows.append(dict(
            line_id=line.id, sequence=line.sequence,
            display_type=_orm_text(line.display_type), product_id=_orm_id(line.product_id),
            uom_id=_orm_id(line.product_uom_id), name=_orm_text(line.name),
            quantity=line.product_qty, price_unit=line.price_unit, discount=line.discount,
            date_planned=_orm_datetime(line.date_planned), tax_ids=line.tax_ids.ids,
        ))
    return dispatch_document_digest(header, rows)
