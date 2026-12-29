"""Server-only, record-specific authorization for an accepted supplier AB."""
from contextlib import contextmanager
from contextvars import ContextVar


_SCOPE = ContextVar('sab_supplier_confirmation_write_scope', default=None)
_FIELDS = {
    'purchase.order.line': {'product_qty', 'price_unit', 'date_planned'},
    'purchase.order': {'sab_supplier_confirmation_state',
                       'sab_supplier_confirmation_accepted_by_id',
                       'sab_supplier_confirmation_accepted_at'},
}


def confirmation_values(line, to_date, to_datetime):
    """Return only actual changes; an unchanged calendar day keeps its time."""
    values = {}
    quantity = (0.0 if line.sab_supplier_zero_quantity_confirmed else
                line.sab_supplier_confirmed_quantity or line.product_qty)
    price = (0.0 if line.sab_supplier_zero_price_confirmed else
             line.sab_supplier_confirmed_price or line.price_unit)
    day = line.sab_supplier_confirmed_delivery_date
    if quantity != line.product_qty:
        values['product_qty'] = quantity
    if price != line.price_unit:
        values['price_unit'] = price
    if day and day != to_date(line.date_planned):
        values['date_planned'] = to_datetime(day)
    return values


@contextmanager
def supplier_confirmation_write_scope(record, vals):
    record.ensure_one()
    if not vals or not set(vals) <= _FIELDS.get(record._name, set()):
        raise ValueError('Invalid supplier confirmation write scope')
    revision = (max(1, record.sab_purchase_line_revision or 0) + 1
                if record._name == 'purchase.order.line' and 'product_qty' in vals else None)
    token = _SCOPE.set((record.env.cr, record.env.uid, record._name,
                        record.id, dict(vals), revision))
    try:
        yield
    finally:
        _SCOPE.reset(token)


def supplier_confirmation_write_allowed(records, vals):
    scope = _SCOPE.get()
    if not (scope and scope[0] is records.env.cr and scope[1] == records.env.uid
            and scope[2] == records._name and records.ids == [scope[3]]):
        return False
    values = dict(vals)
    # The existing outer revision guard derives this field from a quantity edit.
    if 'sab_purchase_line_revision' in values:
        if scope[5] is None or values.pop('sab_purchase_line_revision') != scope[5]:
            return False
    return values == scope[4]
