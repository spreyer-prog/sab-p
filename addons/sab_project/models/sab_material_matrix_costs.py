"""Read-only matrix cost comparison by cabinet and scope; no ORM writes."""
from collections import Counter
from decimal import Decimal
from markupsafe import Markup

from .sab_material_logic import number, row_cost
from .sab_material_matrix_columns import render_percent_delta


def _amount(rows, optional):
    if rows is None:
        return None
    total = Decimal(0)
    for row in rows:
        if row.get('removed') or bool(row.get('optional')) != optional:
            continue
        cost = row_cost(row)
        if number(row.get('quantity')) > 0 and not number(row.get('unit_purchase_price')):
            return None
        total += cost
    return total


def cabinet_costs(columns, current, offer, technical, references):
    """References are immutable per-cabinet snapshots (None = unknown).

    Current allocations come from exactly the rows used by the article matrix.
    Scope totals exclude optional material; unknown costs never become zero.
    Unassigned allocations stay separate and are included in scope totals.
    """
    ids = {cid for cid, _ in columns}
    if len(ids) != len(columns) or not all(ids):
        raise ValueError('Verteilerzuordnung ist nicht eindeutig.')
    labels = Counter(name for _, name in columns)

    def partition(rows, cid):
        if rows is None:
            return None
        return [r for r in rows if (r.get('cabinet_id') if r.get('cabinet_id') in ids else None) == cid]

    def reference(cid, index, global_rows):
        if cid is None:
            return partition(global_rows, None)
        if cid not in references:
            return None
        rows = references[cid][index]
        if rows is None or any(r.get('cabinet_id') != cid for r in rows):
            return None
        return rows

    scopes = [(cid, name if labels[name] == 1 else '%s (#%s)' % (name, cid))
              for cid, name in columns]
    if any(partition(rows, None) for rows in (current, offer, technical)):
        scopes.append((None, 'Nicht zugeordnet'))
    result = []
    for optional in (False, True):
        details = []
        for cid, name in scopes:
            amounts = tuple(_amount(rows, optional) for rows in (
                partition(current, cid), reference(cid, 0, offer), reference(cid, 1, technical)))
            details.append((name, optional, amounts))
        total = tuple(None if any(row[2][i] is None for row in details)
                      else sum((row[2][i] for row in details), Decimal(0)) for i in range(3))
        result.append(('Gesamt', optional, total))
        result.extend(details)
    return result


def render_cabinet_review_actions(columns, review_cabinet_ids, handover_cabinet_ids=()):
    allowed = set(review_cabinet_ids)
    handover = set(handover_cabinet_ids) - allowed
    labels = Counter(name for _, name in columns)
    links = []
    for cid, name in columns:
        label = name if labels[name] == 1 else '%s (#%s)' % (name, cid)
        if cid in allowed:
            links.append(Markup('<a class="btn btn-outline-primary btn-sm" href="#sab-matrix/review/%s">%s – Technik prüfen und freigeben</a>') %
                         (cid, label))
        elif cid in handover:
            links.append(Markup('<a class="btn btn-outline-primary btn-sm" href="#sab-matrix/handover/%s">%s – Für Einkauf zusammenfassen</a>') %
                         (cid, label))
    if not links:
        return Markup('')
    return Markup('<div class="d-flex flex-wrap gap-2 mb-2 d-print-none">%s</div>') % Markup(' ').join(links)


def render_cabinet_costs(columns, current, offer, technical, references, currency='EUR', *, review_cabinet_ids=(), handover_cabinet_ids=()):
    def money(value, signed=False):
        if value is None:
            return 'Nicht erfasst'
        return ('%+.2f' if signed else '%.2f') % value + ' ' + currency

    def delta(now, base):
        if now is None or base is None:
            return 'Nicht erfasst'
        value = now - base
        color = 'text-danger' if value > 0 else 'text-success' if value < 0 else ''
        return Markup('<span class="%s">%s</span>') % (color, money(value, True))

    rows = []
    for name, optional, (now, base, tech) in cabinet_costs(columns, current, offer, technical, references):
        cells = [name, 'Optional' if optional else 'Verbindlich', money(base), money(now),
                 delta(now, base), money(tech), delta(now, tech),
                 render_percent_delta(now, base), render_percent_delta(now, tech)]
        rows.append(Markup('<tr>%s</tr>') % Markup('').join(
            Markup('<td>%s</td>') % cell for cell in cells))
    head = Markup('').join(Markup('<th>%s</th>') % h for h in (
        'Verteiler / Umfang', 'Materialart', 'Angebots-EK', 'Aktueller EK', 'Δ Angebot', 'Technik-EK', 'Δ Technik', 'Δ Angebot (%)', 'Δ Technik (%)'))
    actions = render_cabinet_review_actions(columns, review_cabinet_ids, handover_cabinet_ids)
    return Markup('<h5>Material-EK je Verteiler und gesamt</h5>%s<div class="table-responsive">'
                  '<table class="table table-sm table-striped"><thead><tr>%s</tr></thead>'
                  '<tbody>%s</tbody></table></div>') % (actions, head, Markup('').join(rows))
