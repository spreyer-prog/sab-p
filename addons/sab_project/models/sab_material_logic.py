"""Pure material arithmetic; no Odoo writes and no automatic quantity distribution."""
from collections import OrderedDict
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
import math

UNITS = {'pcs', 'm', 'kg', 'min', 'h', 'flat'}


def number(value):
    if isinstance(value, bool):
        raise ValueError('Eine Zahl statt eines Wahrheitswerts eingeben.')
    result = float(value or 0)
    if not math.isfinite(result):
        raise ValueError('Mengen und Einkaufspreise müssen endlich sein.')
    return result


def material_key(row):
    native, legacy = row.get('odoo_product_id'), row.get('product_id')
    if not (native or legacy):
        raise ValueError('Jede Materialposition benötigt ein Produkt.')
    unit = row.get('unit', 'pcs')
    if unit not in UNITS:
        raise ValueError('Unbekannte Mengeneinheit.')
    return '%s:%s:%s:%s' % ('odoo' if native else 'sab', native or legacy,
                             unit, int(bool(row.get('optional'))))


def row_cost(row):
    quantity, price = number(row.get('quantity')), number(row.get('unit_purchase_price'))
    if quantity < 0 or price < 0:
        raise ValueError('Negative Mengen oder Einkaufspreise sind nicht zulässig.')
    return Decimal(str(quantity)) * Decimal(str(price))


def totals(rows):
    normal = Decimal('0')
    optional = Decimal('0')
    zero_prices = 0
    for row in rows:
        if row.get('removed'):
            continue
        cost = row_cost(row)
        if row.get('optional'):
            optional += cost
        else:
            normal += cost
            if number(row.get('quantity')) > 0 and number(row.get('unit_purchase_price')) == 0:
                zero_prices += 1
    return {'normal': float(normal), 'optional': float(optional), 'zero_prices': zero_prices}


def comparison(baseline, current, known=True):
    before, after = totals(baseline), totals(current)
    difference = cost_delta(after['normal'], before['normal'], known)
    return dict(base=before['normal'] if known else None, current=after['normal'],
                optional=after['optional'], **difference,
                zero_prices=after['zero_prices'])


def cost_delta(current, base, known=True):
    """Signed cost difference; an unknown or zero reference has no percentage.

    Decimal subtraction avoids displaying binary floating point artefacts as a
    cost change. Missing reference data is distinct from a genuinely zero cost.
    """
    current_amount = Decimal(str(number(current)))
    if not known:
        return {'delta': None, 'percent': None}
    if base is None:
        raise ValueError('Eine bekannte Kostenbasis benötigt einen Betrag.')
    base_amount = Decimal(str(number(base)))
    delta = current_amount - base_amount
    return {'delta': float(delta),
            'percent': float(delta / base_amount * 100) if base_amount else None}


def _source_key(row):
    """Persistent cabinet allocation identity, never an article/text match."""
    return (row.get('cabinet_id') or False,
            row.get('source_id') or row.get('id') or False)


def _reference_index(rows):
    result = {}
    for row in rows:
        key = _source_key(row)
        if not key[1]:
            raise ValueError('Eine gespeicherte Kostenbasis benötigt eine Ursprungsposition.')
        if key in result:
            raise ValueError('Die Kostenbasis enthält eine doppelte Ursprungsposition.')
        result[key] = row
    return result


def _reference_details(reference, known):
    empty = {'known': bool(known), 'matched': False,
             'amount': 0.0 if known else None,
             'optional_amount': 0.0 if known else None,
             'quantity': 0.0 if known else None,
             'unit_price': 0.0 if known else None,
             'product': '', 'unit': '', 'optional': False, 'removed': False,
             'product_id': False, 'odoo_product_id': False}
    if not known or reference is None:
        return empty
    value = totals([reference])
    return {**empty, 'matched': True,
            'amount': value['normal'], 'optional_amount': value['optional'],
            'quantity': number(reference.get('quantity')),
            'unit_price': number(reference.get('unit_purchase_price')),
            'product': reference.get('product') or '',
            'unit': reference.get('unit') or '',
            'optional': bool(reference.get('optional')),
            'removed': bool(reference.get('removed')),
            'product_id': reference.get('product_id') or False,
            'odoo_product_id': reference.get('odoo_product_id') or False}


def material_reference(row, baseline, known=True):
    """Read an immutable offer/release allocation without guessing provenance.

    Package rows carry ``source_id`` pointing to a cabinet row. Cabinet snapshot
    rows use their own ``id``. Callers must normalize wizard references to that
    identity before comparing; a wizard's package-line ID is not a source ID.
    An allocation absent from a complete snapshot was added afterwards and has
    a known reference cost of zero. Unknown historical snapshots stay unknown.
    """
    index = _reference_index(baseline) if known else {}
    return _reference_details(index.get(_source_key(row)), known)


def material_preview(original_rows, edits):
    """Overlay explicit edits onto a full package, preserving every other row.

    Edits use the existing *package* row ID, or no ID for a new allocation. An
    existing row is only removed by its explicit ``removed`` flag; omission
    cannot silently discard another allocation or its cost. Persistent source,
    cabinet and LV links cannot be reassigned by the preview.
    """
    originals = {}
    for row in original_rows:
        line_id = row.get('id')
        if not line_id or line_id in originals:
            raise ValueError('Der Ausgangsstand enthält eine fehlende oder doppelte Position.')
        originals[line_id] = row
    changed = {}
    added = []
    for edit in edits:
        line_id = edit.get('id')
        if not line_id:
            if edit.get('source_id'):
                raise ValueError('Eine neue Position darf keine fremde Ursprungsposition verwenden.')
            added.append(deepcopy(edit))
            continue
        if line_id not in originals or line_id in changed:
            raise ValueError('Doppelte oder fremde Position im Kostenvergleich.')
        previous = originals[line_id]
        for key in ('source_id', 'cabinet_id', 'lv'):
            if key in edit and (edit[key] or False) != (previous.get(key) or False):
                raise ValueError('Die ursprüngliche Schrank-/LV-Zuordnung bleibt erhalten.')
        projected = {**deepcopy(previous), **deepcopy(edit)}
        for key in ('source_id', 'cabinet_id', 'lv'):
            if key in previous:
                projected[key] = previous[key]
        changed[line_id] = projected
    return [changed.get(row['id'], deepcopy(row)) for row in original_rows] + added


def allocation_comparison(current_rows, offer_rows, technical_rows,
                          offer_known=True, technical_known=True):
    """Compare all allocations, retaining original-only deleted positions.

    Results keep current order, followed by offer-only and release-only rows.
    ``position`` is a display fallback for deleted allocations; ``current`` is
    None for these rows and their current cost is zero. Unknown references are
    never treated as zero. Multiple unsaved new allocations remain distinct.
    """
    offer_index = _reference_index(offer_rows) if offer_known else {}
    technical_index = _reference_index(technical_rows) if technical_known else {}
    positions = OrderedDict()
    for index, row in enumerate(current_rows):
        key = _source_key(row)
        if not key[1]:
            key = (key[0], ('new', index))
        if key in positions:
            raise ValueError('Der aktuelle Stand enthält eine doppelte Ursprungsposition.')
        positions[key] = row
    for key in list(offer_index) + list(technical_index):
        positions.setdefault(key, None)
    result = []
    for key, current in positions.items():
        position = current if current is not None else offer_index.get(key, technical_index.get(key))
        offer = _reference_details(offer_index.get(key), offer_known)
        technical = _reference_details(technical_index.get(key), technical_known)
        now = totals([current]) if current is not None else totals([])
        offer_change = cost_delta(now['normal'], offer['amount'], offer['known'])
        technical_change_value = cost_delta(now['normal'], technical['amount'], technical['known'])
        result.append({'identity': key, 'current': deepcopy(current),
            'position': deepcopy(position), 'offer': offer, 'technical': technical,
            'cabinet_id': position.get('cabinet_id') or False,
            'cabinet': position.get('cabinet') or '', 'lv': position.get('lv') or '',
            'current_amount': now['normal'], 'current_optional_amount': now['optional'],
            'offer_delta': offer_change['delta'], 'offer_percent': offer_change['percent'],
            'technical_delta': technical_change_value['delta'],
            'technical_percent': technical_change_value['percent']})
    return result


def aggregate(rows):
    buckets = OrderedDict()
    for row in rows:
        if row.get('removed'):
            continue
        key = material_key(row)
        bucket = buckets.setdefault(key, {'key': key, 'line_ids': [], 'quantity': Decimal('0'),
            'cost': Decimal('0'), 'allocations': OrderedDict(), 'unit': row.get('unit', 'pcs'),
            'optional': bool(row.get('optional')), 'odoo_product_id': row.get('odoo_product_id'),
            'product_id': row.get('product_id')})
        bucket['line_ids'].append(row.get('id'))
        bucket['quantity'] += Decimal(str(number(row.get('quantity'))))
        bucket['cost'] += row_cost(row)
        allocation = (row.get('cabinet_id'), row.get('cabinet', ''), row.get('lv', '') or '')
        bucket['allocations'][allocation] = bucket['allocations'].get(allocation, Decimal('0')) + Decimal(str(number(row.get('quantity'))))
    result = []
    for bucket in buckets.values():
        bucket['quantity'] = float(bucket['quantity'])
        bucket['cost'] = float(bucket['cost'])
        bucket['unit_price'] = bucket['cost'] / bucket['quantity'] if bucket['quantity'] else 0.0
        bucket['allocation_text'] = '; '.join('%s: %g%s' %
            (name or 'Schrank #%s' % cid, qty, (' [LV %s]' % lv) if lv else '')
            for (cid, name, lv), qty in bucket['allocations'].items())
        bucket.pop('allocations')
        result.append(bucket)
    return result


def fingerprint(rows):
    return hashlib.sha256(json.dumps(sorted(rows, key=lambda r: r.get('id', 0)),
        sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=str).encode()).hexdigest()


def validate_change(rows, permitted_cabinets, expected_source_ids):
    """Each old allocation is retained explicitly or marked removed; no guessing."""
    seen = set()
    for row in rows:
        cabinet = row.get('cabinet_id')
        if cabinet not in permitted_cabinets:
            raise ValueError('Jede Teilmenge benötigt einen zu dieser Gesamtstückliste gehörenden Schrank.')
        source = row.get('source_id')
        if source:
            if source in seen or source not in expected_source_ids:
                raise ValueError('Doppelte oder fremde Ursprungsposition.')
            seen.add(source)
        material_key(row)
        qty = number(row.get('quantity'))
        price = number(row.get('unit_purchase_price'))
        if price < 0 or qty < 0:
            raise ValueError('Negative Mengen oder Preise sind nicht zulässig.')
        if row.get('removed'):
            if not source:
                raise ValueError('Eine neue Position kann nicht gleichzeitig entfernt werden.')
        elif qty <= 0:
            raise ValueError('Menge muss größer null sein; zum Entfernen das Kontrollfeld verwenden.')
    if seen != set(expected_source_ids):
        raise ValueError('Eine ursprüngliche Zuordnung fehlt. Bitte ausdrücklich als Entfernen markieren.')
    return True


def technical_change(values, previous):
    keys = ('product_id', 'odoo_product_id', 'quantity', 'unit', 'optional')
    return (any(values.get(key) != previous.get(key) for key in keys)
            or bool(values.get('sab_material_removed')) != bool(previous.get('removed')))
