"""Per-article, per-cabinet comparison of the same access-filtered matrix rows."""
from collections import Counter, defaultdict
from markupsafe import Markup

from .sab_material_matrix import matrix_data
from .sab_material_matrix_columns import render_percent_delta

from .sab_material_matrix_export import ARTICLE_CABINET_HEADER


def article_cabinet_rows(columns, current, offer, technical, references):
    """Use each cabinet's frozen reference even if another is not yet known.

    Keep removed/replaced articles with reference quantities, optional demand
    separate, and unassigned material separate. Never multiply a project-wide
    reference by the number of cabinets or invent a zero for missing data.
    """
    ids = {cid for cid, _ in columns}
    if len(ids) != len(columns) or not all(ids):
        raise ValueError('Verteilerzuordnung ist nicht eindeutig.')
    labels = Counter(name for _, name in columns)
    current_by = defaultdict(list)
    for row in current:
        if not row.get('removed'):
            cid = row.get('cabinet_id')
            current_by[cid if cid in ids else None].append(row)

    def cabinet_reference(cid, index):
        if cid not in references:
            return None
        rows = references[cid][index]
        if rows is None or any(r.get('cabinet_id') != cid for r in rows):
            return None
        return rows

    def unassigned_reference(rows):
        if rows is None:
            return None
        return [r for r in rows if not r.get('removed') and r.get('cabinet_id') not in ids]

    scopes = [(cid, name if labels[name] == 1 else '%s (#%s)' % (name, cid),
               cabinet_reference(cid, 0), cabinet_reference(cid, 1))
              for cid, name in columns]
    unassigned_offer = unassigned_reference(offer)
    unassigned_tech = unassigned_reference(technical)
    if current_by[None] or unassigned_offer or unassigned_tech:
        scopes.append((None, 'Nicht zugeordnet', unassigned_offer, unassigned_tech))

    result = []
    for cid, name, baseline, tech in scopes:
        scope_columns = [(cid, name)] if cid is not None else []
        for row in matrix_data(scope_columns, current_by[cid], baseline, tech):
            result.append((name, row))
    return result


def render_article_cabinet_costs(columns, current, offer, technical, references, currency='EUR'):
    def qty(value):
        return 'Nicht erfasst' if value is None else format(value.normalize(), 'f')

    def money(value, signed=False):
        return 'Nicht erfasst' if value is None else ('%+.2f' if signed else '%.2f') % value + ' ' + currency

    def delta(now, base):
        if now is None or base is None:
            return 'Nicht erfasst'
        value = now - base
        color = 'text-danger' if value > 0 else 'text-success' if value < 0 else ''
        return Markup('<span class="%s">%s</span>') % (color, money(value, True))

    head = Markup('').join(Markup('<th>%s</th>') % label for label in ARTICLE_CABINET_HEADER)
    body = []
    for name, row in article_cabinet_rows(columns, current, offer, technical, references):
        now, base, tech = row['costs']
        qnow, qbase, qtech = row['stage_quantities']
        cells = (name, row['product'], row['unit'], 'Optional' if row['optional'] else 'Verbindlich',
                 qty(qbase), qty(qnow), qty(qtech), money(base), money(now), delta(now, base),
                 money(tech), delta(now, tech), row['key'],
                 render_percent_delta(now, base), render_percent_delta(now, tech))
        body.append(Markup('<tr>%s</tr>') % Markup('').join(
            Markup('<td>%s</td>') % cell for cell in cells))
    return Markup('<h5>Material-EK je Artikel und Verteiler</h5><div class="table-responsive">'
                  '<table class="table table-sm table-striped"><thead><tr>%s</tr></thead>'
                  '<tbody>%s</tbody></table></div>') % (head, Markup('').join(body))
