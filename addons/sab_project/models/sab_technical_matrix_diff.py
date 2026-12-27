"""Quantity-only edits and technical review against the immutable offer."""
import math

from .sab_material_logic import material_key
from .sab_material_matrix_costs import _amount


def valid_ids(ids):
    return (isinstance(ids, list) and bool(ids)
            and all(type(value) is int and value > 0 for value in ids)
            and len(ids) == len(set(ids)))


def allocation_label(row):
    return ' · '.join(filter(None, (row.get('lv'), row.get('bmk'), 'Nr. %s' % row['id'])))


def validate_edits(changes, editable, snapshots):
    """Match immutable line + cabinet + product/unit/option, never row order."""
    if not isinstance(changes, list) or not changes:
        raise ValueError('Keine Mengenänderungen erhalten.')
    existing = {(cid, material_key(row), row['id']): row['quantity']
                for cid in editable for row in snapshots[cid] if not row.get('removed')}
    occupied = {(cid, key) for cid, key, _ in existing}
    seen = set()
    for change in changes:
        if not isinstance(change, dict) or set(change) != {'bom_id', 'key', 'line_id', 'qty'}:
            raise ValueError('Nur Mengenänderungen an eindeutigen Positionen sind zulässig.')
        cid, key, line_id, qty = (change[k] for k in ('bom_id', 'key', 'line_id', 'qty'))
        if (type(cid) is not int or cid not in editable or type(line_id) is not int or line_id < 0
                or not isinstance(key, str) or not key or len(key) > 64):
            raise ValueError('Die Zuordnung ist ungültig oder der Verteiler ist gesperrt.')
        if (type(qty) not in (int, float) or not 0 <= qty < 10**13
                or not math.isfinite(qty) or round(qty, 3) != qty):
            raise ValueError('Bitte eine nichtnegative Menge mit höchstens drei Nachkommastellen eingeben.')
        identity = (cid, key, line_id)
        if identity in seen:
            raise ValueError('Eine Zuordnung wurde mehrfach übergeben.')
        seen.add(identity)
        if line_id:
            if identity not in existing:
                raise ValueError('Artikel und Ursprungsposition gehören nicht zu diesem Verteiler.')
        elif not qty or (cid, key) in occupied:
            raise ValueError('Nur leere Zellen dürfen mit einer neuen positiven Menge belegt werden.')


def _costs(before, after, optional=False):
    old, new = _amount(before, optional), _amount(after, optional)
    delta = new - old if old is not None and new is not None else None
    return tuple(float(value) if value is not None else None for value in (old, new, delta))


def cost_notice(before, after, currency):
    previous, current, delta = _costs(before, after)
    return dict(previous=previous, current=current, delta=delta, currency=currency)


def technical_decisions(reviews, decisions):
    """Resolve only the choices offered for the selected, locked cabinets.

    Quantities and material links always come from the server's review.
    """
    required = {(cabinet['id'], change['decision_key']): change
                for cabinet in reviews for change in cabinet['changes'] if change.get('decision_key')}
    if decisions is None:
        decisions = []
    if not isinstance(decisions, list) or len(decisions) != len(required):
        raise ValueError('Bitte für jede zusätzliche Materialmenge die Verwendung auswählen.')
    result = {}
    allowed = {'quantity': ('project_internal', 'project_quantity'),
               'new': ('project_internal', 'project_ntg'), 'internal': ('project_internal',)}
    for choice in decisions:
        if (not isinstance(choice, dict) or set(choice) != {'bom_id', 'key', 'usage'}
                or type(choice['bom_id']) is not int or not isinstance(choice['key'], str)):
            raise ValueError('Ungültige Entscheidung zur Materialverwendung.')
        cid, key, usage = choice['bom_id'], choice['key'], choice['usage']
        change = required.pop((cid, key), None)
        if not change or usage not in allowed[change['decision_kind']]:
            raise ValueError('Die Materialentscheidung passt nicht zur geprüften Position.')
        result[cid, int(key)] = (usage, change['extra_qty'], change['decision_kind'])
    return result


def _allocations(rows):
    # A replacement is a removal and an addition, even with the same line ID.
    result = {}
    for row in rows or []:
        if row.get('removed'):
            continue
        key = (row['id'], material_key(row))
        if key in result:
            raise ValueError('Doppelte Materialzuordnung in der Kostenbasis.')
        result[key] = row
    return result


def cabinet_review(cid, name, baseline, current, numbers, *, linked_ids=None, offered=None):
    old, new = _allocations(baseline), _allocations(current)
    # Corrections compare costs with the last release, while only quantities
    # exceeding the original quotation can become customer extras.
    original = _allocations(offered) if offered is not None else old
    previous_keys = {key for _, key in (*original, *old)}
    offer, actual, delta = _costs(baseline, current)
    differences = []
    for key in dict.fromkeys([*old, *new]):
        before, after = old.get(key), new.get(key)
        if before and after and all(before.get(k) == after.get(k) for k in (
                'quantity', 'unit_purchase_price', 'supplier_product_id', 'lv', 'bmk')):
            continue
        row = after or before
        optional = bool(row.get('optional'))
        cost, next_cost, change = _costs(
            [before] if before else ([] if baseline is not None else None),
            [after] if after else [], optional)
        label = allocation_label(row)
        if before and after and before.get('supplier_product_id') != after.get('supplier_product_id'):
            label += ' · Lieferant geändert'
        if before and after and allocation_label(before) != allocation_label(after):
            label = '%s → %s' % (allocation_label(before), label)
        change_row = {
            'name': row.get('product') or key[1], 'number': numbers.get(key[1], ''), 'material_key': key[1],
            'label': label, 'optional': optional, 'unit': row['unit'],
            'before': before['quantity'] if before else (0 if baseline is not None else None),
            'after': after['quantity'] if after else 0,
            'before_cost': cost, 'after_cost': next_cost, 'delta': change,
        }
        if linked_ids is not None and after and not optional and baseline is not None:
            previous_qty = before['quantity'] if before else 0
            quoted_qty = original[key]['quantity'] if key in original else 0
            extra = round(after['quantity'] - max(previous_qty, quoted_qty), 3)
            if extra > 0:
                # Never reclassify a known article as NTG merely because a
                # user first removed and then re-added the original row.
                if key in original and key[0] in linked_ids:
                    kind = 'quantity'
                elif key[1] not in previous_keys and after.get('odoo_product_id'):
                    kind = 'new'
                else:
                    kind = 'internal'
                change_row.update(decision_key=str(key[0]), decision_kind=kind, extra_qty=extra)
        differences.append(change_row)
    return {'id': cid, 'name': name, 'offer': offer, 'current': actual, 'delta': delta,
            'unknown': delta is None or any(d['delta'] is None for d in differences),
            'changes': differences}
