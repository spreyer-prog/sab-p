"""Read-only matrix presentation: current article rule and quantity-weighted EK."""
from decimal import Decimal, InvalidOperation
from markupsafe import Markup

UNKNOWN = 'Nicht erfasst'


def matrix_signal_cell(current_ids, details):
    """Use only current, visible article rules, never old snapshot rules.

    The yellow limit is expressed in the product reference unit, not in
    the matrix demand unit. This is not a purchase approval decision.
    """
    if not current_ids:
        return '–', ''
    rules = [details.get(line_id, {}).get('signal_rule') for line_id in current_ids]
    if not all(rules) or any(rule != rules[0] for rule in rules[1:]):
        return UNKNOWN, ''
    signal, maximum, unit = rules[0]
    if signal == 'green':
        return 'Grün', 'text-success'
    if signal == 'red':
        return 'Rot', 'text-danger'
    if signal != 'yellow':
        return UNKNOWN, ''
    try:
        limit = Decimal(str(maximum))
    except (InvalidOperation, ValueError, TypeError):
        limit = Decimal(0)
    if not limit.is_finite() or limit <= 0 or not unit:
        return 'Gelb – Bestellgrenze nicht erfasst', 'text-warning'
    return 'Gelb – Bestellgrenze %s %s' % (format(limit.normalize(), 'f'), unit), 'text-warning'


def percent_delta_text(now, base):
    """Known nonzero reference cost only; never invent a percentage."""
    if now is None or base is None:
        return UNKNOWN
    if not base:
        return '–'
    value = format((now - base) / base * 100, '+.2f')
    return ('+0.00' if value == '-0.00' else value) + ' %'


def render_percent_delta(now, base):
    """Use the displayed sign; unknown and rounded-zero values stay neutral."""
    value = percent_delta_text(now, base)
    if value in ('Nicht erfasst', '–', '+0.00 %'):
        return value
    color = 'text-danger' if value.startswith('+') else 'text-success'
    return Markup('<span class="%s sab_matrix_percent_delta">%s</span>') % (color, value)


def reference_unit_cost(quantity, cost, currency):
    """A weighted mean is not a supplier quote or a new price calculation."""
    if quantity is None or cost is None:
        return UNKNOWN
    if quantity == 0:
        return '–'
    return format(cost / quantity, '.4f') + ' ' + currency
