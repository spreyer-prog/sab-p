"""One read-only reconciliation of offer, posted revenue and production evidence."""
from math import isfinite

from markupsafe import Markup
from odoo import _
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_comparison import _money, _table
from .sab_cabinet_revenue import cabinet_revenue
from .sab_project_controlling import _contract_basis, _booked_cost_sources, _project_billing_history
from .sab_production_cost_review import _confirmed_labor_cost
from .sab_purchase_ntg_invoice_draft import _approved_sale_rows


def _add(values, currency):
    values = list(values)
    if not values or any(type(v) not in (int, float) or not isfinite(v) for v in values):
        return None
    return currency.round(sum(values))


def _outcome(net, direct, total, currency):
    """Report both layers. An explicit zero for extra costs differs from missing proof."""
    def difference(cost):
        if cost is None or net is None:
            return None
        return _add([net, -cost], currency)
    result = difference(total) if direct is not None else None
    margin = result * 100.0 / net if result is not None and net > 0 else None
    return dict(contribution=difference(direct), result=result, margin=margin)


def _values(label, contract, net, issued, labor, direct, extra, currency, reason):
    total = _add([direct, extra], currency)
    return dict(label=label, contract=contract, net=net, issued=issued, labor=labor,
                direct=direct, extra=extra, total=total, reason=reason,
                **_outcome(net, direct, total, currency))


def _cabinet_contract(order, ids):
    """The main contract contributes once. A revision contributes only signed deltas."""
    result = dict.fromkeys(ids, 0.0)
    lines = order.sudo().order_line.with_env(order.env)
    lines.check_access('read')
    for line in lines:
        if line.display_type or line.is_downpayment or line.sab_generated_freight:
            continue
        source = line.sab_calculation_source_line_id
        if not source or not source.parent_cabinet_id:
            continue
        if source.order_id != order or source.parent_cabinet_id.id not in result:
            raise ValidationError(_('Verteilerbezug im Hauptauftrag prüfen.'))
        result[source.parent_cabinet_id.id] += line.price_subtotal
    for review in order.sab_purchase_ntg_review_ids:
        if review.sab_purchase_ntg_overview_status != 'documented':
            continue
        for line, entry in _approved_sale_rows(review):
            origin = entry['cabinet_origin_id']
            if (origin not in result or
                    line.sab_calculation_source_line_id.parent_cabinet_id.sab_purchase_ntg_origin_line_id.id != origin):
                raise ValidationError(_('Verteilerbezug im Nachtrag prüfen.'))
            result[origin] += entry['net']
    return {key: order.currency_id.round(amount) for key, amount in result.items()}


def _additional_labor(project, status, rows, time_gaps):
    """Only proven, separately booked general project work may extend the cabinet totals."""
    sources = _booked_cost_sources(project, status)
    if not sources or time_gaps['outside'] != (0, 0) or time_gaps['total'][1] != 0:
        return None
    _totals, entries, issues = sources
    jobs = {row['production_id'] for row in rows}
    boms = {row['bom_id'] for row in rows}
    if not all(jobs) or not all(boms) or len(jobs) != len(rows) or len(boms) != len(rows):
        return None
    if any(entry.production_order_id and entry.production_order_id.id not in jobs for entry in entries):
        return None
    if any(m.odoo_bridge_event != 'commission_issue' or not m.odoo_stock_move_id
           or m.odoo_stock_move_id.sab_source_cabinet_bom_id.id not in boms for m in issues):
        return None
    separate = entries.filtered(lambda r: not r.production_order_id)
    # General project time cannot use the proof reserved for production jobs.
    return _confirmed_labor_cost((e.hours, e.hourly_cost, e.cost_total) for e in separate)


def _billing_differs(contract, billed, rows, currency):
    return bool(currency.compare_amounts(contract, billed)
                or any(currency.compare_amounts(r['contract'], r['net']) for r in rows))


def project_results(order, scope, rows, gaps, time_gaps):
    order._sab_check_cabinet_evaluation()
    project = order.sab_project_id
    currency = order.company_id.currency_id
    contract, status = _contract_basis(project)
    history = _project_billing_history(project, status)
    if not history or not rows or any(o.sab_project_id != project for o in scope):
        raise ValidationError(_('Vertragsbasis oder Rechnungshistorie prüfen.'))
    billed, documents = history
    contracts, amounts, unassigned, count = {}, {}, 0.0, 0
    pending, separate_sales = set(), False
    for original in scope:
        ids = [row['cabinet_id'] for row in rows if row['order_id'] == original.id]
        sales = cabinet_revenue(original, ids)
        if sales['pending']:
            pending.add(original.id)
        separate_sales |= not sales['complete']
        amounts.update(sales['by_cabinet'])
        contracts.update(_cabinet_contract(original, ids))
        unassigned += sales['unassigned']
        count += sales['count']
    if (len(amounts) != len(rows) or count != len(documents)
            or currency.compare_amounts(billed, sum(amounts.values()) + unassigned)):
        raise ValidationError(_('Belegabgleich für das Projekt nicht eindeutig.'))
    results = []
    for row in rows:
        key = row['cabinet_id']
        direct = row['current_direct']
        split = _add([row['issued'], row['labor']], currency)
        if split is None or direct is None or currency.compare_amounts(split, direct):
            direct = None
        extra = _add([row['auxiliary_actual'], row['other_actual']], currency)
        if direct is None:
            reason = _('Entnahmen oder Zeiten prüfen')
        elif extra is None:
            reason = _('Zusatzkosten offen')
        elif row.get('pending_return'):
            reason = _('Rücknahme offen')
        elif row['order_id'] in pending:
            reason = _('Belegentwurf offen')
        elif status == 'open':
            reason = _('Nachträge prüfen')
        elif row['open_delivery_qty'] != 0:
            reason = _('Lieferung prüfen')
        elif currency.compare_amounts(contracts[key], amounts[key]):
            reason = _('Abrechnung offen oder abweichend')
        else:
            reason = _('Stand gebucht')
        label = '%s · %s' % (row['order'], row['name']) if len(scope) > 1 else row['name']
        results.append(_values(label, contracts[key], amounts[key],
                               row['issued'], row['labor'], direct, extra, currency, reason))

    additional = _additional_labor(project, status, rows, time_gaps)
    issued = _add([r['issued'] for r in results], currency)
    labor = _add([r['labor'] for r in results] + [additional], currency)
    direct = _add([r['direct'] for r in results] + [additional], currency) if not gaps else None
    extra = _add([r['extra'] for r in results], currency)
    if direct is None:
        reason = _('Kostenzuordnung prüfen')
    elif extra is None:
        reason = _('Zusatzkosten offen')
    elif status == 'open':
        reason = _('Offene Nachträge')
    elif pending or any(row.get('pending_return') for row in rows):
        reason = _('Entwurf oder Rücknahme offen')
    elif _billing_differs(contract, billed, results, currency) or any(row['open_delivery_qty'] != 0 for row in rows):
        reason = _('Lieferung oder Abrechnung offen')
    elif separate_sales:
        reason = _('Projektpositionen separat')
    else:
        reason = _('Stand gebucht')
    total = _values(_('Gesamtprojekt'), contract, billed, issued, labor, direct, extra, currency, reason)
    return dict(rows=results, project=total, references=', '.join(documents.mapped('name')),
                separate_sales=separate_sales, remainder=currency.round(unassigned), other_contract=currency.round(contract - sum(contracts.values())),
                other_labor=additional)


def result_panel(order, scope, rows, gaps, time_gaps):
    if not rows or order.state not in ('sale', 'done'):
        return Markup('')
    env = order.env
    if not (env.is_superuser() or env.user.has_group('account.group_account_invoice')
            or env.user.has_group('base.group_system')):
        return Markup('<p>%s</p>') % _('Für gebuchten Umsatz und Marge sind zusätzlich Rechnungsrechte erforderlich.')
    try:
        data = project_results(order, scope, rows, gaps, time_gaps)
    except (AccessError, ValidationError, KeyError, TypeError, ValueError, OverflowError):
        return Markup('<p class="text-warning">%s</p>') % _(
            'Ergebnis offen. Vertrag, Rechnungsbezüge, Gutschriften und Leserechte prüfen.')
    currency = order.company_id.currency_id

    def money(value):
        if value is None:
            return '–'
        label = _money(value, currency)
        if currency.name == 'EUR':
            label = label.replace(' EUR', ' €')
        return Markup('<span class="d-block text-end text-nowrap">%s</span>') % label

    def cells(row):
        pct = row['margin']
        margin = ('%.2f %%' % pct).replace('.', ',') if pct is not None else '–'
        margin = Markup('<span class="d-block text-end text-nowrap">%s</span>') % margin
        values = [money(row[k]) for k in ('contract', 'net', 'issued', 'labor', 'extra', 'total', 'contribution', 'result')]
        result = [row['label'], *values, margin, row['reason']]
        return [Markup('<strong>%s</strong>') % cell for cell in result] if row is data['project'] else result

    table = _table([_('Verteiler'), _('Auftrag inkl. NTG'), _('Gebucht netto'),
                    _('Verbrauch'), _('Lohn'), _('Zusatz'), _('Herstellkosten'), _('Nach Direktkosten'),
                    _('Ergebnis'), _('Marge'), _('Prüfstand')], [cells(row) for row in data['rows'] + [data['project']]])
    notes = [_('Belege') + ' · ' + (data['references'] or _('Noch keine gebuchte Rechnung'))]
    if data['separate_sales']:
        notes.append(_('Belegpositionen ohne Verteilerbezug, etwa Fracht oder Abschläge, sind nur im Projekt enthalten.'))
    if data['remainder'] or data['other_contract'] or data['other_labor']:
        notes.append(Markup('%s · %s / %s / %s') % (
            _('Nur im Projekt enthalten (Auftrag / Umsatz / zusätzlicher Lohn)'),
            money(data['other_contract']), money(data['remainder']), money(data['other_labor'])))
    notes.append(_('Gebuchtes Netto abzüglich Verbrauch und Lohn ergibt den Beitrag nach Direktkosten. '
                   'Für das Ergebnis werden auch belegte Zusatzkosten abgezogen. Marge bezogen auf den gebuchten Umsatz. '
                   'Zwischenstand bis zur vollständigen Abrechnung. Fehlende Nachweise bleiben offen. '
                   'Fremdleistungen und Gemeinkosten außerhalb der Herstellkosten sind separat zu prüfen.'))
    return Markup('<h4>%s</h4>%s<p>%s</p>') % (
        _('Nachkalkulation nach gebuchtem Umsatz'), table, Markup('<br/>').join(notes))
