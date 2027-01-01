"""Read-only cabinet evaluation, using the existing immutable offer and operational sources."""
from math import isclose, isfinite

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_comparison import _table, _money
from .sab_odoo_purchase_project_status import (
    _verified_native_requirement_quantities, _reconciled_native_requirement_quantities,
)
from .sab_receipt_cost import check_receipt_company_currency, project_purchase_net_cost
from .sab_project_controlling import _contract_basis, _contract_hours
from .sab_finished_output import _read_reviewed_output_costs, _finished_cost_reconciliation_text
from .sab_production_cost_review import _confirmed_labor_cost
from .sab_cabinet_delivery import _cabinet_history_totals, _direct_dispatch_product_valid
from .sab_production_dispatch import dispatch_scope, dispatch_state


def _sum_known(values):
    values = list(values)
    if any(value is None or not isfinite(value) for value in values):
        return None
    result = sum(values)
    return result if isfinite(result) else None


def _known_subtotal(values):
    values = list(values)
    known = [value for value in values if value is not None and isfinite(value)]
    total = sum(known) if known else None
    if total is not None and not isfinite(total):
        return None, len(values)
    return total, len(values) - len(known)


def _subtotal_text(values, formatter):
    values = list(values)
    total, missing = _known_subtotal(values)
    label = formatter(total)
    if missing:
        return _('%(value)s (%(missing)s/%(count)s Verteiler ohne Nachweis; nur bekannte Werte)') % {
            'value': label, 'missing': missing, 'count': len(values)}
    return label


def _currency_groups(rows, currency_key):
    groups = {}
    for row in rows:
        currency = row[currency_key]
        groups.setdefault(currency.id, (currency, []))[1].append(row)
    return list(groups.values())


def _currency_total_text(rows, currency_key, formatter):
    groups = _currency_groups(rows, currency_key)
    if len(groups) == 1:
        currency, members = groups[0]
        return formatter(members, currency)
    return '; '.join('%s: %s' % (currency.name, formatter(members, currency))
                     for currency, members in groups)


def _documented_cabinet_hours(entries, cabinet_ids):
    """Only additive approved snapshot rows, never copied offer lines."""
    result = dict.fromkeys(cabinet_ids, 0.0)
    sources, lines = set(), set()
    for entry in entries:
        cabinet_id = entry.get('cabinet_origin_id')
        source_id = entry.get('material_id')
        line_id = entry.get('calculation_line_id')
        quantity, minutes = entry.get('quantity'), entry.get('minutes_per_unit')
        if (any(type(key) is not int or key <= 0 for key in (cabinet_id, source_id, line_id))
                or cabinet_id not in result or source_id in sources or line_id in lines
                or any(type(value) not in (int, float) or not isfinite(value)
                       for value in (quantity, minutes)) or quantity <= 0 or minutes < 0):
            raise ValueError('Unklare NTG-Planzeitzuordnung')
        sources.add(source_id)
        lines.add(line_id)
        result[cabinet_id] += quantity * minutes / 60.0
        if not isfinite(result[cabinet_id]):
            raise ValueError('Ungültige NTG-Planzeit')
    return result


def _approved_work_minutes(review, entry):
    """Use frozen calculation fields, never today's catalogue or a guessed split."""
    lines = review.sab_calculation_line_ids
    lines.check_access('read')
    line = lines.filtered(lambda row: row.id == entry.get('calculation_line_id'))
    if (len(line) != 1 or line.order_id != review or line.line_type != 'item'
            or line.parent_cabinet_id.sab_purchase_ntg_origin_line_id.id != entry.get('cabinet_origin_id')
            or line.unit_total_minutes != entry.get('minutes_per_unit')):
        return None
    keys = ('unit_mechanical_minutes', 'unit_wiring_minutes', 'unit_testing_minutes')
    values = tuple(line[key] for key in keys)
    if entry.get('kind') == 'quantity':
        base = line.sab_purchase_ntg_origin_line_id
        base.check_access('read')
        if (not base or base.order_id != review.sab_revision_of_id
                or base.parent_cabinet_id.id != entry.get('cabinet_origin_id')
                or tuple(base[key] for key in keys) != values):
            return None
    return values


def _documented_cabinet_work_hours(entries, minutes_by_line, cabinet_ids):
    """Only a complete evidenced split is suitable for a work-type variance."""
    _documented_cabinet_hours(entries, cabinet_ids)
    result = {key: (0.0, 0.0, 0.0) for key in cabinet_ids}
    for entry in entries:
        cabinet_id = entry['cabinet_origin_id']
        previous = result[cabinet_id]
        if previous is None:
            continue
        values = minutes_by_line.get(entry['calculation_line_id'])
        if (not isinstance(values, (tuple, list)) or len(values) != 3
                or any(type(value) not in (int, float) or not isfinite(value) or value < 0 for value in values)
                or not isclose(sum(values), entry['minutes_per_unit'], rel_tol=0, abs_tol=1e-8)):
            result[cabinet_id] = None
            continue
        current = tuple(old + entry['quantity'] * value / 60.0 for old, value in zip(previous, values))
        result[cabinet_id] = current if all(isfinite(value) for value in current) else None
    return {key: value if value is not None else (None, None, None) for key, value in result.items()}


def _documented_cabinet_material_costs(entries, cabinet_ids, currency):
    """Material basis of approved deltas, not current purchasing or valuation."""
    _documented_cabinet_hours(entries, cabinet_ids)
    result = dict.fromkeys(cabinet_ids, 0.0)
    for entry in entries:
        cabinet_id = entry['cabinet_origin_id']
        previous = result[cabinet_id]
        if previous is None:
            continue
        quantity, unit_ek = entry.get('material_quantity'), entry.get('unit_ek')
        if (entry.get('kind') not in (None, 'quantity')
                or any(type(value) not in (int, float) or not isfinite(value) or value <= 0
                       for value in (quantity, unit_ek))):
            result[cabinet_id] = None
            continue
        try:
            amount = quantity * unit_ek
            total = previous + currency.round(amount) if isfinite(amount) else None
            result[cabinet_id] = currency.round(total) if total is not None and isfinite(total) else None
        except (ValueError, TypeError, OverflowError):
            result[cabinet_id] = None
        if result[cabinet_id] is not None and not isfinite(result[cabinet_id]):
            result[cabinet_id] = None
    return result


def _cabinet_ntg_material_table(rows, total_label, *, gaps=False):
    """Keep the additional, documented material reference separate from actual costs."""
    def combined(row):
        return _sum_known((row['material'], row['ntg_material']))

    def total(value):
        return _currency_total_text(rows, 'currency', lambda members, currency:
            _subtotal_text((value(row) for row in members), lambda amount: _money(amount, currency)))

    def variance(members, currency):
        if gaps:
            return _('Nicht vergleichbar (nicht zugeordnete Projektpositionen)')
        return _purchase_variance_text(members, currency, include_ntg=True)

    details = [('%s / %s' % (row['order'], row['name']),
                _money(row['material'], row['currency']),
                _money(row['ntg_material'], row['currency']),
                _money(combined(row), row['currency']),
                row['ntg_reference'], row['ntg_status'],
                _cost_status(row['ordered'], row['uncertain'], row['incomplete'], row['cost_currency']),
                _purchase_variance_text([row], row['cost_currency'], include_ntg=True)) for row in rows]
    if rows:
        details.append((total_label, total(lambda row: row['material']),
                        total(lambda row: row['ntg_material']), total(combined), '', '',
                        _currency_total_text(rows, 'cost_currency', _ordered_purchase_total_text),
                        _currency_total_text(rows, 'cost_currency', variance)))
    return Markup('<h4>%s</h4><p>%s</p>%s') % (
        _('Material-EK: dokumentierte Nachträge'),
        _('Materialmenge mal festgeschriebener Netto-EK aus dem genehmigten Nachtragsnachweis. '
          'Offene Nachträge sind nicht enthalten. Die Summe ist eine zusätzliche Kostenreferenz, '
          'kein Bestell-, Verbrauchs- oder Lagerwert. Der ursprüngliche Sollvergleich bleibt unverändert. '
          'Der zusätzliche Bestell-EK-Vergleich setzt vollständige, eindeutige Beschaffung und gleiche '
          'Währung voraus. Lagerdeckung kann den Bestell-EK reduzieren; eine Materialkostenersparnis '
          'oder vollständige Nachtragskalkulation wird daraus nicht abgeleitet.'),
        _table([_('Auftrag / Verteiler'), _('Material-EK Ursprung'),
                _('Genehmigter NTG-Material-EK'), _('Ursprung + genehmigter NTG-Material-EK'),
                _('Nachtragsbezug'), _('Nachtragsstand'), _('Bestell-EK zur Referenz'),
                _('Bestell-EK minus dokumentierte Materialreferenz')], details))


def _time_variance(planned, actual):
    """Compare only known nonnegative hours; no percentage from a zero plan."""
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (planned, actual)):
        return None, None
    diff = actual - planned
    if not isfinite(diff):
        return None, None
    percent = 100.0 * (diff / planned) if planned else None
    return diff, percent if percent is not None and isfinite(percent) else None


def _cost_status(known, uncertain, incomplete, currency):
    if known is None:
        return _('Nicht erfasst (Zuordnung prüfen)') if uncertain else _('Noch kein bestätigter Bestell-EK nachgewiesen')
    if uncertain:
        return _('%s (bekannt; weitere Zuordnung prüfen)') % _money(known, currency)
    if incomplete:
        return _('%s (bisher bestellt)') % _money(known, currency)
    return _money(known, currency)


def _ordered_purchase_total_text(rows, currency):
    total, missing = _known_subtotal(row['ordered'] for row in rows)
    label = _cost_status(total, any(row['uncertain'] for row in rows),
                         any(row['incomplete'] for row in rows), currency)
    if missing:
        label += _(' (%(missing)s/%(count)s Verteiler ohne nachgewiesenen Bestell-EK)') % {
            'missing': missing, 'count': len(rows)}
    return label


def _open_purchase_balance(ordered, received, unit_net):
    """Remaining commercial quantity/value, never inventory valuation."""
    if any(not isfinite(value) or value < 0 for value in (ordered, received, unit_net)):
        raise ValueError('Ungültige Bestell-/Empfangsmenge oder Netto-EK')
    remaining = max(ordered - received, 0.0)
    amount = remaining * unit_net
    if not isfinite(amount):
        raise ValueError('Ungültiger offener Bestellwert')
    return remaining, amount


def _purchase_coverage(required, reserved, commissioned, open_quantity):
    """Physical project coverage plus still-open order quantity, without double counting receipts."""
    if any(not isfinite(value) or value < 0 for value in (required, reserved, commissioned, open_quantity)):
        raise ValueError('Ungültiger Materialdeckungsnachweis')
    physical = reserved + commissioned
    if not isfinite(physical):
        raise ValueError('Ungültiger Materialdeckungsnachweis')
    physical = min(required, physical)
    return physical, max(required - physical - open_quantity, 0.0)


def _purchase_received_value(received, unit_net):
    """Commercial receipt value at the agreed price, not a stock valuation."""
    if any(not isfinite(value) or value < 0 for value in (received, unit_net)):
        raise ValueError('Ungültiger Netto-Bestellwert des Wareneingangs')
    amount = received * unit_net
    if not isfinite(amount):
        raise ValueError('Ungültiger Netto-Bestellwert des Wareneingangs')
    return amount


def _purchase_unit_price_text(value, currency):
    if value is None:
        return _('Nicht erfasst')
    # Currency rounding would hide small but real component prices.
    return '%s %s' % (format(value, '.12g').replace('.', ','), currency.name)


def _open_purchase_value_text(details, currency, uncertain=False, *, value_key='open_value'):
    """Expose known commercial subtotals without inventing missing receipt amounts."""
    if not details:
        return _('Nicht erfasst / Zuordnung prüfen') if uncertain else _('Keine bestätigte Bestellposition nachgewiesen')
    amount, missing = _known_subtotal(row[value_key] for row in details)
    value = _money(amount, currency)
    if missing or uncertain:
        return _('%s (nur nachgewiesene Werte; Zuordnung prüfen)') % value
    return value


def _purchase_variance_text(rows, currency, *, include_ntg=False):
    """Compare only complete, proven purchase totals in the offer currency."""
    if not rows or any(row['currency'].id != currency.id or row['cost_currency'].id != currency.id for row in rows):
        return _('Nicht vergleichbar (Währung oder Umfang)')
    if any(row['uncertain'] or row['incomplete'] for row in rows):
        return _('Noch nicht vergleichbar (Beschaffung / Zuordnung offen)')
    keys = ('ordered', 'material', 'ntg_material') if include_ntg else ('ordered', 'material')
    amounts = [row.get(key) for row in rows for key in keys]
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0 for value in amounts):
        return _('Nicht vergleichbar (EK-Nachweis fehlt)')
    delta = _sum_known(row['ordered'] - row['material'] - (row['ntg_material'] if include_ntg else 0)
                       for row in rows)
    if delta is None:
        return _('Nicht vergleichbar (EK-Nachweis fehlt)')
    return ('+' if delta > 0 else '') + _money(delta, currency)


def _cabinet_time_totals(confirmed, draft):
    """An entirely readable empty booking set proves zero hours, not zero costs."""
    confirmed, draft = list(confirmed), list(draft)
    totals = {'actual': _sum_known(entry.hours for entry in confirmed),
              'draft': _sum_known(entry.hours for entry in draft)}
    activities = ('mechanical', 'wiring', 'testing')
    for activity in activities:
        totals['actual_' + activity] = _sum_known(entry.hours for entry in confirmed
                                                 if entry.activity_type == activity)
    totals['actual_other'] = _sum_known(entry.hours for entry in confirmed
                                       if entry.activity_type not in activities)
    return totals


class SaleOrderCabinetEvaluation(models.Model):
    _inherit = 'sale.order'

    sab_cabinet_evaluation_html = fields.Html(string='Verteilerauswertung',
        compute='_compute_sab_cabinet_evaluation', compute_sudo=False, sanitize=True,
        groups='project.group_project_manager')

    def action_sab_cabinet_evaluation(self):
        self.ensure_one()
        self._sab_check_cabinet_evaluation()
        return {'type': 'ir.actions.act_window', 'name': _('Verteiler auswerten'),
                'res_model': 'sale.order', 'res_id': self.id, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_cabinet_evaluation_form').id, 'form')],
                'target': 'new', 'context': {'create': False, 'edit': False, 'delete': False}}

    def action_sab_cabinet_evaluation_productions(self):
        self.ensure_one()
        orders, _notice = self._sab_cabinet_evaluation_orders()
        boms = self.env['sab.project.bom'].sudo().search([
            ('order_id', 'in', orders.ids), ('bom_scope', '=', 'cabinet'),
        ]).with_env(self.env)
        boms.check_access('read')
        productions = self.env['sab.production.order'].sudo().search([
            ('bom_id', 'in', boms.ids),
        ]).with_env(self.env)
        productions.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Fertigungsaufträge zum Kostenabgleich'),
                'res_model': 'sab.production.order', 'view_mode': 'list,form',
                'views': [(self.env.ref('sab_project.view_sab_production_order_list').id, 'list'),
                          (self.env.ref('sab_project.view_sab_production_order_form').id, 'form')],
                'domain': [('id', 'in', productions.ids)], 'target': 'current',
                'context': {'create': False, 'delete': False}}

    def action_sab_cabinet_evaluation_boms(self):
        """Navigate to the real technical sources without generating any records."""
        self.ensure_one()
        orders, _notice = self._sab_cabinet_evaluation_orders()
        orders = orders.filtered(lambda order: order.state in ('sale', 'done'))
        if any(order.company_id != self.env.company or order.sab_project_id != self.sab_project_id
               for order in orders):
            raise ValidationError(_('Stücklisten gehören nicht zum ausgewerteten Projekt der aktiven Firma.'))
        boms = self.env['sab.project.bom'].sudo().search([
            ('order_id', 'in', orders.ids), ('project_id', '=', self.sab_project_id.id),
            ('bom_scope', '=', 'cabinet'),
        ]).with_env(self.env)
        boms.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Einzelstücklisten zum Materialabgleich'),
                'res_model': 'sab.project.bom', 'view_mode': 'list,form',
                'views': [(self.env.ref('sab_project.view_sab_project_bom_list').id, 'list'),
                          (self.env.ref('sab_project.view_sab_project_bom_form').id, 'form')],
                'domain': [('id', 'in', boms.ids)], 'target': 'current',
                'context': {'create': False, 'edit': False, 'delete': False}}

    def action_sab_cabinet_evaluation_requirements(self):
        """Open the actual procurement sources, including not-yet-ordered demand."""
        self.ensure_one()
        orders, _notice = self._sab_cabinet_evaluation_orders()
        orders = orders.filtered(lambda order: order.state in ('sale', 'done'))
        if any(order.company_id != self.env.company or order.sab_project_id != self.sab_project_id
               for order in orders):
            raise ValidationError(_('Einkaufsbedarf gehört nicht zum ausgewerteten Projekt der aktiven Firma.'))
        reqs = self.env['sab.purchase.requirement'].sudo().search([
            ('order_id', 'in', orders.ids), ('project_id', '=', self.sab_project_id.id),
            ('bom_id.bom_scope', '=', 'procurement'), ('state', '!=', 'cancel'),
            ('optional', '=', False),
        ]).with_env(self.env)
        reqs.check_access('read')
        reqs.source_cabinet_bom_id.check_access('read')
        reqs.odoo_purchase_order_id.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Materialbedarf und Bestellnachweise prüfen'),
                'res_model': 'sab.purchase.requirement', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.view_sab_cabinet_evaluation_requirement_list').id, 'list')],
                'domain': [('id', 'in', reqs.ids)], 'target': 'current',
                'context': {'create': False, 'edit': False, 'delete': False}}

    def _sab_check_cabinet_evaluation(self):
        self.ensure_one()
        if not self.env.user.has_group('project.group_project_manager'):
            raise AccessError(_('Verteilerauswertung nur für Projektleitung.'))
        self.check_access('read')
        if not self.sab_project_id or self.company_id != self.env.company or self.sab_purchase_ntg_review:
            raise ValidationError(_('Nur ein reguläres Angebot oder Auftrag der aktiven Projektfirma ist zulässig.'))
        self.sab_project_id.check_access('read')

    def _sab_cabinet_evaluation_orders(self):
        self._sab_check_cabinet_evaluation()
        if self.state not in ('sale', 'done'):
            return self, _('Angebotsstand, noch nicht beauftragt.')
        project = self.sab_project_id
        _amount, status = _contract_basis(project)
        if status not in ('confirmed', 'open'):
            return self, _('Projektweite Vertragsbasis nicht eindeutig. Nur gewählten Auftrag anzeigen.')
        orders = project.sudo().sab_sale_order_ids.with_env(self.env)
        orders.check_access('read')
        orders = orders.filtered(lambda order: order.state in ('sale', 'done')
                                  and not order.sab_purchase_ntg_review)
        # Revisionsabrechnung is separate; never add copied contract positions.
        notice = _('Beauftragte Originalaufträge des Projekts. Dokumentierte zusätzliche NTG-Planzeiten sind separat ausgewiesen; offene und abweichende Nachträge sind nicht eingerechnet.')
        return orders, notice

    def _sab_cabinet_unconfirmed_coverage(self, requirement, line):
        """Display current demand separately from binding purchase evidence."""
        detail = {'purchase': _('Keine verbindliche Bestellung'), 'article': '',
                  'requirement': requirement.name, 'unit': '', 'ordered': None,
                  'unit_net': None, 'ordered_value': None, 'received_value': None,
                  'received': None, 'open': None, 'open_value': None,
                  'required': None, 'physical': None, 'undisposed': None,
                  'status': _('Zuordnung oder Bestellhistorie prüfen')}
        try:
            requirement._sab_check_bom_source()
            product = requirement.odoo_product_id or requirement.product_id
            if not product:
                raise ValidationError(_('Artikelzuordnung prüfen.'))
            product.check_access('read')
            unit = dict(requirement._fields['unit']._description_selection(self.env)).get(requirement.unit)
            if not unit:
                raise ValidationError(_('Bedarfseinheit prüfen.'))
            physical, missing = _purchase_coverage(
                requirement.quantity, requirement.project_reserved_quantity,
                requirement.commissioned_quantity, 0.0)
            detail.update(article=product.display_name, unit=unit,
                          required=requirement.quantity, physical=physical)
            # Never present a cancelled/legacy/ambiguous purchasing history as
            # a verified lack of commitments. The physical figures remain useful.
            if requirement.purchase_order_line_id:
                return detail
            if line:
                line.check_access('read')
                line.order_id.check_access('read')
                detail['purchase'] = line.order_id.name
                if line.order_id.state not in ('draft', 'sent', 'to approve'):
                    return detail
                line._sab_check_persisted_material_allocations()
                _ordered, received = _verified_native_requirement_quantities(
                    requirement, line, round_quantity=False)
                if abs(received) > 1e-9:
                    return detail
                detail['status'] = _('Bestellentwurf – noch nicht verbindlich')
            else:
                detail['status'] = (_('Lagergedeckt – keine Bestellung erforderlich')
                                    if missing <= 1e-6 else _('Noch nicht verbindlich bestellt'))
            detail['undisposed'] = missing
        except (AccessError, ValidationError, ValueError, OverflowError):
            pass
        return detail

    def _sab_cabinet_unlinked_material(self, bom, line):
        """Show actual cabinet material even before a procurement requirement exists."""
        detail = {'purchase': _('Keine Bedarfszuordnung'), 'article': '',
                  'requirement': '%s / %s' % (bom.name, line.sequence), 'unit': '',
                  'ordered': None, 'unit_net': None, 'ordered_value': None,
                  'received_value': None, 'received': None, 'open': None,
                  'open_value': None, 'required': None, 'physical': None,
                  'undisposed': None, 'status': _('Einkaufsbedarf fehlt / Zuordnung prüfen')}
        try:
            line.check_access('read')
            if line.bom_id != bom or not isfinite(line.quantity) or line.quantity < 0:
                raise ValidationError(_('Stücklistenposition prüfen.'))
            product = line.odoo_product_id or line.product_id
            if not product:
                raise ValidationError(_('Artikelzuordnung prüfen.'))
            product.check_access('read')
            unit = dict(line._fields['unit']._description_selection(self.env)).get(line.unit)
            if not unit:
                raise ValidationError(_('Bedarfseinheit prüfen.'))
            detail.update(article=product.display_name, unit=unit, required=line.quantity)
            if not bom.sab_handover_package_id:
                detail['status'] = (_('Technikentwurf – noch keine Bedarfszuordnung')
                                    if bom.state == 'draft' else
                                    _('Technisch freigegeben – noch keine Bedarfszuordnung'))
        except (AccessError, ValidationError, ValueError, OverflowError):
            pass
        return detail

    def _sab_cabinet_requirement_matches_source(self, bom, requirement):
        """Only a verified, active cabinet source can hide an unlinked material row."""
        if (requirement.order_id != bom.order_id or requirement.project_id != bom.project_id
                or requirement.source_cabinet_bom_id != bom):
            return False
        try:
            requirement._sab_check_bom_source()
        except (ValidationError, ValueError):
            return False
        source = requirement.bom_line_id.source_cabinet_line_id
        source.check_access('read')
        return bool(source and source.bom_id == bom and not source.optional
                    and not source.sab_material_removed)

    def _sab_cabinet_project_variance(self, rows, currency, gaps):
        if gaps:
            return _('Nicht vergleichbar (nicht zugeordnete Projektpositionen)')
        return _purchase_variance_text(rows, currency)

    def _sab_cabinet_ordered_ek(self, bom, receipt_rows=None, pending_rows=None):
        """Confirmed net purchase amounts only. Never count an entire grouped PO line per UV."""
        if not bom:
            return None, False, True
        env = self.env
        reqs = env['sab.purchase.requirement'].sudo().search([
            ('source_cabinet_bom_id', '=', bom.id), ('bom_id.bom_scope', '=', 'procurement'),
            ('state', '!=', 'cancel'), ('optional', '=', False),
        ]).with_env(env)
        reqs.check_access('read')
        required = bom.sudo().line_ids.with_env(env)
        required.check_access('read')
        required = required.filtered(lambda row: not row.optional and not row.sab_material_removed)
        valid_reqs = reqs.filtered(lambda req: self._sab_cabinet_requirement_matches_source(bom, req))
        covered_ids = valid_reqs.bom_line_id.source_cabinet_line_id
        uncertain = bool(reqs and (set(required.ids) != set(covered_ids.ids)
                                  or len(reqs) != len(covered_ids)))
        missing_sources = required - covered_ids
        incomplete = not reqs or bool(missing_sources)
        if pending_rows is not None:
            for source in missing_sources:
                pending_rows.append(self._sab_cabinet_unlinked_material(bom, source))
        total = None
        for requirement in valid_reqs:
            if requirement.bom_line_id.source_cabinet_line_id not in required:
                uncertain = True
                continue
            line = requirement.odoo_purchase_line_id
            if not line or line.order_id.state not in ('purchase', 'done'):
                # Use the same verified coverage for the cost summary and its
                # detail table, even when the caller does not request details.
                pending = self._sab_cabinet_unconfirmed_coverage(requirement, line)
                if pending_rows is not None:
                    pending_rows.append(pending)
                missing = pending['undisposed']
                if missing is None:
                    # Cancelled/legacy orders or unproven stock cannot establish
                    # zero purchase cost or a complete comparison.
                    uncertain = True
                    incomplete = True
                elif line or missing > 1e-6:
                    incomplete = True
                elif total is None:
                    # Fully verified physical coverage, without any active PO.
                    total = 0.0
                continue
            line.check_access('read')
            line.order_id.check_access('read')
            detail = {'purchase': line.order_id.name, 'article': line.product_id.display_name,
                      'requirement': requirement.name, 'unit': '', 'ordered': None,
                      'unit_net': None, 'ordered_value': None, 'received_value': None,
                      'received': None, 'open': None, 'open_value': None,
                      'required': None, 'physical': None, 'undisposed': None,
                      'status': _('Zuordnung oder Wareneingang prüfen')}
            if receipt_rows is not None:
                receipt_rows.append(detail)
            try:
                requirement._sab_check_bom_source()
                line._sab_check_persisted_material_allocations()
                if line.order_id.company_id != bom.order_id.company_id:
                    raise ValidationError(_('Bestellfirma nicht eindeutig.'))
                ordered, _received = _verified_native_requirement_quantities(requirement, line, round_quantity=False)
                # A legacy combined minimum-stock share is not reliably the
                # cabinet's cost. Do not silently charge it to the project.
                if (not line.sab_material_allocation_tracked or requirement.include_minimum_stock_replenishment
                        or ordered > requirement.quantity + 1e-6 or requirement.sab_native_quantity_issue
                        or ordered <= 0):
                    raise ValidationError(_('Bestellanteil für Lagerauffüllung oder Menge nicht eindeutig.'))
                unit = requirement._sab_check_stock_uoms(line.product_uom_id, line.product_id.uom_id)
                detail.update(unit=unit.display_name, ordered=ordered, required=requirement.quantity)
            except (ValidationError, ValueError):
                uncertain = True
                incomplete = True
                continue
            net = None
            try:
                check_receipt_company_currency(line, bom.order_id.company_id)
                net = project_purchase_net_cost(line, requirement)
                amount = ordered * net
                if not isfinite(amount) or amount < 0:
                    raise ValidationError(_('Ungültiger Bestell-EK.'))
                combined = amount if total is None else total + amount
                if not isfinite(combined):
                    raise ValidationError(_('Ungültige Summe der Bestell-EK.'))
                total = combined
                detail.update(unit_net=net, ordered_value=amount)
            except (ValidationError, ValueError, OverflowError):
                # A missing monetary proof does not invalidate independently
                # verified material quantities. Never invent a zero price.
                net = None
                uncertain = True
                detail['status'] = _('EK-Nachweis fehlt; Wareneingang prüfen')
            try:
                # Coverage uses the same reconciled native receipt history as
                # the operational receipt entry; received units may already
                # be reserved or commissioned and must not be added again.
                checked_ordered, received = _reconciled_native_requirement_quantities(
                    requirement, line, round_quantity=False)
                if abs(checked_ordered - ordered) > max(1e-9, abs(ordered) * 1e-12):
                    raise ValidationError(_('Bestellmengen stimmen nicht überein.'))
                remaining = max(ordered - received, 0.0)
                status = (_('Überlieferung') if received > ordered + 1e-9 else
                          _('Offen') if remaining > 1e-9 else _('Vollständig geliefert'))
                detail.update(received=received, open=remaining, status=status)
                if net is not None:
                    _remaining, open_value = _open_purchase_balance(ordered, received, net)
                    received_value = _purchase_received_value(received, net)
                    detail.update(received_value=received_value, open_value=open_value)
                else:
                    detail['status'] += ' / ' + _('EK-Nachweis fehlt')
                physical, undisposed = _purchase_coverage(
                    requirement.quantity, requirement.project_reserved_quantity,
                    requirement.commissioned_quantity, remaining)
                detail.update(physical=physical, undisposed=undisposed)
                if undisposed > 1e-6:
                    incomplete = True
            except (AccessError, ValidationError, ValueError, OverflowError):
                # The verified order EK remains valid, but do not claim
                # complete coverage without a reconciled receipt and stock basis.
                incomplete = True
                detail['status'] += ' / ' + _('Mengen- oder Deckungsnachweis prüfen')
        return total, uncertain, incomplete

    def _sab_documented_cabinet_plan(self, order, cabinets, *, include_work_types=False,
                                      include_material_costs=False):
        """Read only matching, customer-approved additive NTG snapshots."""
        empty = dict.fromkeys(cabinets.ids, None)
        empty_work = dict.fromkeys(cabinets.ids, (None, None, None))

        def result(hours, references, status, work, material):
            values = (hours, references, status)
            if include_work_types:
                values += (work,)
            if include_material_costs:
                values += (material,)
            return values

        if order.state not in ('sale', 'done'):
            return result(empty, {}, _('Noch kein Auftrag'), empty_work, empty)
        try:
            reviews = order.sudo().sab_purchase_ntg_review_ids.with_env(self.env)
            reviews.check_access('read')
            entries, references = [], {}
            minutes_by_line = {}
            pending = 0
            for review in reviews:
                if (not review.sab_purchase_ntg_review or review.sab_revision_of_id != order
                        or review.sab_project_id != order.sab_project_id
                        or review.company_id != order.company_id or review.currency_id != order.currency_id):
                    raise ValueError('Nachtragsherkunft nicht eindeutig')
                status = review.sab_purchase_ntg_overview_status
                if status == 'stale':
                    raise ValueError('Dokumentierter Nachtrag weicht ab')
                if status == 'open':
                    pending += 1
                    continue
                if status in ('no_bill', 'cancelled'):
                    continue
                if status != 'documented':
                    raise ValueError('Nachtragsstand nicht eindeutig')
                snapshot = review.sab_purchase_ntg_approved_snapshot
                if (not isinstance(snapshot, dict) or snapshot.get('origin_id') != order.id
                        or snapshot.get('currency_id') != order.currency_id.id
                        or not isinstance(snapshot.get('lines'), list) or not snapshot['lines']):
                    raise ValueError('NTG-Nachweis unvollständig')
                for entry in snapshot['lines']:
                    if not isinstance(entry, dict):
                        raise ValueError('NTG-Zeile ungültig')
                    cabinet_id = entry.get('cabinet_origin_id')
                    entries.append(entry)
                    if include_work_types:
                        try:
                            minutes_by_line[entry.get('calculation_line_id')] = _approved_work_minutes(review, entry)
                        except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                            # The approved total remains valid even when its work-type split is unavailable.
                            pass
                    references.setdefault(cabinet_id, []).append(
                        '%s / %s' % (review.sab_offer_reference or review.name, entry.get('lv_position') or '–'))
            hours = _documented_cabinet_hours(entries, cabinets.ids)
            status = (_('%s offene Nachträge nicht eingerechnet') % pending if pending
                      else _('Dokumentierter Stand'))
            work = (_documented_cabinet_work_hours(entries, minutes_by_line, cabinets.ids)
                    if include_work_types else {})
            material = (_documented_cabinet_material_costs(entries, cabinets.ids, order.currency_id)
                        if include_material_costs else {})
            return result(hours, {key: ', '.join(values) for key, values in references.items()},
                          status, work, material)
        except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
            return result(empty, {}, _('NTG-Nachweis nicht eindeutig / nicht lesbar'), empty_work, empty)

    def _sab_cabinet_evaluation_dispatch_quantities(self, production):
        """Verify physical and linked delivery quantities independently of valuation."""
        order = production._sab_check_dispatch_navigation()
        quantity = dispatch_scope(production)['quantity']
        if not quantity:
            raise ValidationError(_('Verteilermenge nicht eindeutig.'))
        linked = self.env['stock.move'].sudo().search([
            ('sab_dispatch_production_id', '=', production.id),
        ]).with_env(self.env)
        linked.check_access('read')
        linked.picking_id.check_access('read')
        output = production._sab_finished_output_move()
        release = dispatch_state(production)
        if output:
            native, moves = production._sab_finished_value_history()
            history = (moves - native).with_env(self.env)
            if (native != output or native.quantity != quantity or not native.is_in
                    or native.product_uom != native.product_id.uom_id
                    or not native.sab_finished_booked_by_id or linked - history):
                raise ValidationError(_('Einlagerungs- oder Lieferzuordnung nicht eindeutig.'))
            history.picking_id.check_access('read')
            active = history.filtered(lambda move: move.state != 'cancel')
            if (release not in ('ready', 'released') or (active and release != 'released')
                    or any(move.sab_dispatch_production_id != production
                           or move.picking_id.sab_direct_dispatch for move in active)):
                raise ValidationError(_('Fertigproduktbewegungen nicht eindeutig.'))
            route = _('Einlagerung / Lagerlieferung')
        else:
            history = linked
            active = history.filtered(lambda move: move.state != 'cancel')
            if not active:
                return {}
            if (release != 'released'
                    or any(not move.picking_id.sab_direct_dispatch
                           or not _direct_dispatch_product_valid(order.company_id, move.product_id)
                           for move in active)):
                raise ValidationError(_('Direktlieferungsnachweis nicht eindeutig.'))
            route = _('Direktlieferung ohne Einlagerung')
        reserved, delivered, _available, review = _cabinet_history_totals(production, history, quantity)
        if review:
            raise ValidationError(_('Lieferhistorie nicht eindeutig.'))
        result = dict(delivery_mode='stock' if output else 'direct',
                      pending_return=any(m.origin_returned_move_id and m.state not in ('done', 'cancel') for m in history),
                      delivery_route=route, delivered_qty=delivered,
                      reserved_delivery_qty=reserved, open_delivery_qty=quantity - delivered)
        if output:
            physical = native.product_id.qty_available
            if isfinite(physical) and physical == quantity - delivered:
                result['stock_qty'] = physical
        return result

    def _sab_cabinet_evaluation_rows(self, orders):
        env = self.env
        rows = []
        for order in orders.sorted('id'):
            calc = order.sudo().sab_calculation_line_ids.with_env(env)
            calc.check_access('read')
            cabinets = calc.filtered(lambda line: line.line_type == 'cabinet').sorted(key=lambda line: (line.sequence, line.id))
            ntg_hours, ntg_refs, ntg_status, ntg_work, ntg_material = self._sab_documented_cabinet_plan(
                order, cabinets, include_work_types=True, include_material_costs=True)
            boms = env['sab.project.bom'].sudo().search([
                ('order_id', '=', order.id), ('bom_scope', '=', 'cabinet'),
            ]).with_env(env)
            boms.check_access('read')
            productions = env['sab.production.order'].sudo().search([('bom_id', 'in', boms.ids)]).with_env(env)
            productions.check_access('read')
            for cabinet in cabinets:
                items = calc.filtered(lambda line: line.line_type == 'item' and line.parent_cabinet_id == cabinet)
                bom = boms.filtered(lambda row: row.cabinet_line_id == cabinet)
                if len(bom) > 1:
                    raise ValidationError(_('Mehrere Stücklisten je Verteiler.'))
                production = productions.filtered(lambda row: row.bom_id == bom) if bom else productions.browse()
                if len(production) > 1:
                    raise ValidationError(_('Mehrere Fertigungsaufträge je Verteiler.'))
                row = {'order_id': order.id, 'cabinet_id': cabinet.id, 'bom_id': bom.id if bom else False,
                       'name': cabinet.description, 'order': order.sab_offer_reference or order.name,
                       'qty': cabinet.quantity, 'currency': order.currency_id,
                       'production_id': production.id if production else False,
                       'cost_currency': order.company_id.currency_id,
                       'ntg_planned': ntg_hours.get(cabinet.id), 'ntg_reference': ntg_refs.get(cabinet.id, ''),
                       'ntg_material': ntg_material.get(cabinet.id),
                       'ntg_status': ntg_status, 'finished_value': None, 'native_finished_value': None, 'native_delta': None, 'auxiliary_actual': None, 'other_actual': None,
                       'stock_qty': None, 'delivered_qty': None, 'stock_delta': None, 'delivered_delta': None,
                       'delivery_mode': None, 'delivery_route': _('Kein eindeutiger Liefernachweis'),
                       'reserved_delivery_qty': None, 'open_delivery_qty': None,
                       'finance_review': _('Kein nachgewiesener Einlagerungsbeleg'),
                       'current_direct': None, 'current_total': None, 'total_delta': None, 'extra_reference': _('Nicht nachgewiesen'),
                       'material': _sum_known(items.mapped('material_purchase_total')),
                       'auxiliary': _sum_known(items.mapped('auxiliary_purchase_total')),
                       'mechanical': _sum_known([v / 60 for v in items.mapped('mechanical_time_minutes')]),
                       'wiring': _sum_known([v / 60 for v in items.mapped('wiring_time_minutes')]),
                       'testing': _sum_known([v / 60 for v in items.mapped('testing_time_minutes')]),
                       'planned': _sum_known(items.mapped('total_hours')), 'ordered': None,
                       'uncertain': False, 'incomplete': True, 'receipt_rows': [], 'pending_rows': [], 'actual': None, 'draft': None,
                       'issued': None, 'labor': None, 'state': _('Nicht begonnen'),
                       'actual_mechanical': None, 'actual_wiring': None, 'actual_testing': None,
                       'actual_other': None, 'cost_reconciliation': dict(status='not_booked')}
                row['planned_with_ntg'] = _sum_known((row['planned'], row['ntg_planned']))
                for key, value in zip(('mechanical', 'wiring', 'testing'), ntg_work.get(cabinet.id, (None, None, None))):
                    row['ntg_' + key] = value
                    row[key + '_with_ntg'] = _sum_known((row[key], value))
                if order.state in ('sale', 'done'):
                    try:
                        row['ordered'], row['uncertain'], row['incomplete'] = self._sab_cabinet_ordered_ek(
                            bom, row['receipt_rows'], row['pending_rows'])
                    except (AccessError, ValidationError, ValueError):
                        row['ordered'], row['uncertain'] = None, True
                        row['receipt_rows'] = []
                        row['pending_rows'] = []
                if production:
                    try:
                        row.update(self._sab_cabinet_evaluation_dispatch_quantities(production))
                    except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                        pass
                    row['state'] = dict(production._fields['state']._description_selection(env)).get(production.state, production.state)
                    try:
                        entries = env['sab.time.entry'].sudo().search([
                            ('production_order_id', '=', production.id)]).with_env(env)
                        entries.check_access('read')
                        if any(entry.project_id != order.sab_project_id or entry.production_step_id not in production.step_ids
                               for entry in entries):
                            raise ValidationError(_('Zeitbuchungsherkunft nicht eindeutig.'))
                        confirmed = entries.filtered(lambda entry: entry.state == 'confirmed')
                        row.update(_cabinet_time_totals(confirmed, entries - confirmed))
                        if confirmed:
                            row['labor'] = _confirmed_labor_cost(entry._sab_labor_cost_values() for entry in confirmed)
                    except (AccessError, ValidationError, ValueError):
                        pass
                    try:
                        cost = production._sab_production_cost_review()
                        if not cost['review']:
                            row['issued'] = cost['native']
                    except (AccessError, ValidationError, ValueError):
                        pass
                    try:
                        output = production._sab_finished_output_move()
                        if (output and output.state == 'done' and output.company_id == order.company_id
                                and output.sab_finished_booked_by_id
                                and isfinite(output.sab_finished_value) and output.sab_finished_value > 0
                                and production._sab_finished_native_value(output) is not None):
                            row['finished_value'] = output.sab_finished_value
                            row['native_finished_value'] = production._sab_finished_native_value(output)
                            breakdown = _read_reviewed_output_costs(output.sab_finished_cost_breakdown,
                                output.sab_finished_value, order.company_id.currency_id)
                            if breakdown:
                                row['auxiliary_actual'] = breakdown['auxiliary']
                                row['other_actual'] = breakdown['other']
                    except (AccessError, ValidationError, ValueError):
                        pass
                    row['cost_reconciliation'] = production._sab_finished_cost_reconciliation()
                    row['current_direct'] = row['cost_reconciliation'].get('current')
                    if row['cost_reconciliation']['status'] == 'not_booked':
                        try:
                            if production.state == 'done':
                                _source, direct = production._sab_finished_output_material_source()
                                row['current_direct'] = order.company_id.currency_id.round(direct)
                        except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                            pass
                        try:
                            evidence = production._sab_direct_cost_latest()
                            if evidence:
                                row['auxiliary_actual'] = evidence.auxiliary
                                row['other_actual'] = evidence.other
                                row['extra_reference'] = _('Direktlieferung: Stand %s') % evidence.revision
                        except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                            pass
                    elif row['auxiliary_actual'] is not None and row['other_actual'] is not None:
                        try:
                            evidence = production._sab_direct_cost_latest(stored=True)
                            if evidence:
                                row['auxiliary_actual'] = evidence.auxiliary
                                row['other_actual'] = evidence.other
                                row['extra_reference'] = _('Einlagerung: korrigierter Zusatzkostennachweis Stand %s') % evidence.revision
                            else:
                                row['extra_reference'] = _('Bei Einlagerung bestätigt')
                        except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                            row['auxiliary_actual'] = row['other_actual'] = None
                            row['extra_reference'] = _('Zusatzkostennachweis nicht eindeutig')
                    row['current_total'] = _sum_known((row['current_direct'], row['auxiliary_actual'], row['other_actual']))
                    from .sab_direct_cost_evidence import _stored_cost_delta
                    row['total_delta'] = _stored_cost_delta(row['finished_value'], row['current_total'], order.company_id.currency_id)
                    if row['native_finished_value'] is not None:
                        try:
                            distribution = production._sab_stored_value_distribution()
                            if distribution:
                                row.update(distribution)
                                row['native_delta'] = order.company_id.currency_id.round(
                                    distribution['stock_delta'] + distribution['delivered_delta'])
                                row['finance_review'] = production._sab_finance_review_summary(distribution)
                            else:
                                row['finance_review'] = _('Bestands-/Lieferwert nicht eindeutig nachgewiesen')
                        except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                            pass
                rows.append(row)
        return rows

    def _sab_cabinet_evaluation_project_time_gaps(self, rows):
        """Report excluded project times and the independent complete project total."""
        self.ensure_one()
        covered = sorted({row['production_id'] for row in rows if row['production_id']})
        base = [('project_id', '=', self.sab_project_id.id)]
        domains = {
            'unassigned': [('production_order_id', '=', False)],
            'outside': [('production_order_id', '!=', False), ('production_order_id', 'not in', covered)],
            'total': [],
        }
        result = {}
        for kind, domain in domains.items():
            try:
                entries = self.env['sab.time.entry'].sudo().search(base + domain).with_env(self.env)
                entries.check_access('read')
                booked = entries.filtered(lambda entry: entry.state == 'confirmed')
                result[kind] = (_sum_known(booked.mapped('hours')),
                                _sum_known((entries - booked).mapped('hours')))
            except AccessError:
                result[kind] = (None, None)
        return result

    def _sab_cabinet_evaluation_project_material(self, scope, rows, gaps):
        """Independent original material plan, including LV without cabinet assignment."""
        self.ensure_one()
        self._sab_check_cabinet_evaluation()
        unknown = _('Nicht erfasst')
        result = dict(material=None, auxiliary=None, unassigned_material=None,
                      unassigned_auxiliary=None, ordered_text=unknown, variance=unknown,
                      status=_('Verbindliche projektweite Angebotsbasis nicht eindeutig nachgewiesen.'))
        if self.state not in ('sale', 'done'):
            result['status'] = _('Nur beauftragte Auftragsstände sind vergleichbar.')
            return result
        _amount, status = _contract_basis(self.sab_project_id)
        if status not in ('confirmed', 'open'):
            return result
        currency = self.company_id.currency_id
        try:
            orders = self.sab_project_id.sudo().sab_sale_order_ids.with_env(self.env)
            orders.check_access('read')
            originals = orders.filtered(lambda order: order.state in ('sale', 'done')
                                        and not order.sab_purchase_ntg_review)
            if not originals or set(originals.ids) != set(scope.ids):
                return result
            material, auxiliary, unassigned_material, unassigned_auxiliary = [], [], [], []
            for order in originals:
                if order.company_id != self.company_id or order.currency_id != currency:
                    return result
                lines = order.sudo().sab_calculation_line_ids.with_env(self.env)
                lines.check_access('read')
                items = lines.filtered(lambda line: line.line_type == 'item')
                if not items:
                    return result
                cabinets = lines.filtered(lambda line: line.line_type == 'cabinet')
                for item in items:
                    values = (item.material_purchase_total, item.auxiliary_purchase_total)
                    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
                           for value in values):
                        return result
                    material.append(values[0])
                    auxiliary.append(values[1])
                    if item.parent_cabinet_id not in cabinets:
                        unassigned_material.append(values[0])
                        unassigned_auxiliary.append(values[1])
            totals = tuple(_sum_known(values) for values in
                           (material, auxiliary, unassigned_material, unassigned_auxiliary))
            if any(value is None for value in totals):
                return result
            result.update(material=totals[0], auxiliary=totals[1],
                          unassigned_material=totals[2], unassigned_auxiliary=totals[3],
                          status=_('Ursprüngliche beauftragte Kalkulation einschließlich nicht zugeordneter LV-Positionen; zusätzliche NTG nicht im ursprünglichen Soll.'))
            if not rows or any(row['cost_currency'] != currency or row['currency'] != currency for row in rows):
                result['variance'] = _('Nicht vergleichbar (Verteilerumfang oder Währung)')
                return result
            result['ordered_text'] = _ordered_purchase_total_text(rows, currency)
            cabinet_plan = _sum_known(row['material'] for row in rows)
            if gaps or unassigned_material or cabinet_plan is None or not currency.is_zero(totals[0] - cabinet_plan):
                result['variance'] = _('Nicht vergleichbar (Projektmaterial nicht vollständig zugeordnet)')
            else:
                result['variance'] = self._sab_cabinet_project_variance(rows, currency, gaps)
        except (AccessError, ValidationError, TypeError, ValueError, OverflowError):
            return result
        return result

    def _sab_cabinet_evaluation_project_time_plan(self):
        """Independent project plan, not a sum of the visible cabinet rows."""
        self.ensure_one()
        self._sab_check_cabinet_evaluation()
        if self.state not in ('sale', 'done'):
            return None, _('Nur beauftragte Auftragsstände sind vergleichbar.')
        _amount, status = _contract_basis(self.sab_project_id)
        planned = _contract_hours(self.sab_project_id, status)
        if planned is None or status not in ('confirmed', 'open'):
            return None, _('Verbindliche Projekt-Sollzeit nicht eindeutig nachgewiesen.')
        return planned, (_('Offene Nachträge sind nicht im Projekt-Soll enthalten.')
                         if status == 'open' else _('Verbindlicher Auftragsstand einschließlich dokumentierter NTG.'))

    def action_sab_cabinet_evaluation_project_times(self):
        self.ensure_one()
        self._sab_check_cabinet_evaluation()
        domain = [('project_id', '=', self.sab_project_id.id)]
        entries = self.env['sab.time.entry'].sudo().search(domain).with_env(self.env)
        entries.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Projektzeiten prüfen'),
                'res_model': 'sab.time.entry', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.view_sab_cabinet_evaluation_time_list').id, 'list')],
                'domain': [('id', 'in', entries.ids)], 'target': 'current',
                'context': {'create': False, 'edit': False, 'delete': False}}

    def _sab_cabinet_evaluation_gaps(self, orders):
        """List excluded offer/requirement sources without guessing their cost allocation."""
        rows = []
        for order in orders:
            label = order.sab_offer_reference or order.name
            def row(kind, reference, material=None, auxiliary=None, planned=None):
                return dict(order=label, kind=kind, reference=reference, currency=order.currency_id,
                            material=material, auxiliary=auxiliary, planned=planned)
            try:
                calc = order.sudo().sab_calculation_line_ids.with_env(self.env)
                calc.check_access('read')
                cabinets = calc.filtered(lambda line: line.line_type == 'cabinet')
                for line in calc.filtered(lambda line: line.line_type == 'item' and line.parent_cabinet_id not in cabinets):
                    rows.append(row(_('Kalkulationsposition ohne Verteiler'),
                        '%s / %s' % (line.lv_position or '–', line.description or line.display_name),
                        _sum_known([line.material_purchase_total]), _sum_known([line.auxiliary_purchase_total]),
                        _sum_known([line.total_hours])))
                if order.state not in ('sale', 'done'):
                    continue
                reqs = self.env['sab.purchase.requirement'].sudo().search([
                    ('order_id', '=', order.id), ('bom_id.bom_scope', '=', 'procurement'),
                    ('state', '!=', 'cancel'), ('optional', '=', False),
                ]).with_env(self.env)
                reqs.check_access('read')
                reqs.source_cabinet_bom_id.check_access('read')
                for req in reqs:
                    source = req.source_cabinet_bom_id
                    if (source and source.bom_scope == 'cabinet' and source.order_id == order
                            and source.project_id == order.sab_project_id and req.project_id == order.sab_project_id
                            and source.cabinet_line_id in cabinets
                            and self._sab_cabinet_requirement_matches_source(source, req)):
                        continue
                    rows.append(row(_('Einkaufsbedarf: Bestell-EK nicht zugeordnet'), req.name))
            except (AccessError, ValidationError, ValueError):
                rows.append(row(_('Zuordnung nicht vollständig nachweisbar'), _('Quellen prüfen')))
        return rows

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('sab_project_id', 'state', 'sab_calculation_line_ids',
                 'sab_project_id.sab_sale_order_ids.order_line.invoice_lines.move_id.state',
                 'sab_project_id.sab_sale_order_ids.order_line.invoice_lines.move_id.amount_untaxed',
                 'sab_project_id.sab_sale_order_ids.sab_purchase_ntg_approved_snapshot',
                 'sab_project_id.sab_controlling_time_ids.state',
                 'sab_project_id.sab_controlling_time_ids.cost_total',
                 'sab_project_id.sab_controlling_movement_ids.total_value')
    def _compute_sab_cabinet_evaluation(self):
        for order in self:
            order.sab_cabinet_evaluation_html = False
            if not order.id or not order.sab_project_id:
                continue
            try:
                scope, notice = order._sab_cabinet_evaluation_orders()
                rows = order._sab_cabinet_evaluation_rows(scope)
                def hours(value):
                    return _('Nicht erfasst') if value is None else '%.2f h' % value
                def delta_values(planned, actual):
                    diff, percent = _time_variance(planned, actual)
                    if diff is None:
                        return _('Nicht erfasst')
                    label = '%+.2f h' % diff
                    if percent is not None:
                        label += ' (%+.1f %%)' % percent
                    elif not planned:
                        label += _(' (Soll 0; Prozent nicht definiert)')
                    return Markup('<span class="%s">%s</span>') % (
                        'text-danger' if diff > 0 else 'text-success' if diff < 0 else '', label)
                def delta(row):
                    return delta_values(row['planned_with_ntg'], row['actual'])
                def pair(row, key):
                    actual = row['actual_' + key]
                    planned = row[key + '_with_ntg']
                    return Markup('%s / %s<br/><small>%s: %s · %s: %s<br/>%s: %s</small>') % (
                        hours(planned), hours(actual), _('Ursprung'), hours(row[key]), _('NTG'), hours(row['ntg_' + key]),
                        _('Abweichung'), delta_values(planned, actual))
                money_rows, time_rows, receipt_rows, finished_rows = [], [], [], []
                def pieces(value):
                    return _('Nicht erfasst') if value is None else '%g' % value
                for row in rows:
                    currency = row['currency']
                    cost_currency = row['cost_currency']
                    label = '%s / %s' % (row['order'], row['name'])
                    money_rows.append((label, '%g' % row['qty'], _money(row['material'], currency),
                        _cost_status(row['ordered'], row['uncertain'], row['incomplete'], cost_currency),
                        _purchase_variance_text([row], cost_currency),
                        _money(row['auxiliary'], currency), _money(row['auxiliary_actual'], cost_currency),
                        _money(row['other_actual'], cost_currency),
                        _money(row['issued'], cost_currency), _money(row['labor'], cost_currency),
                        _money(row['finished_value'], cost_currency), _money(row['native_finished_value'], cost_currency),
                        _money(row['current_direct'], cost_currency), _money(row['current_total'], cost_currency),
                         _money(row['total_delta'], cost_currency), _money(row['native_delta'], cost_currency),
                        row['extra_reference'],
                        _finished_cost_reconciliation_text(row['cost_reconciliation'], cost_currency),
                        _open_purchase_value_text(row['receipt_rows'], cost_currency, row['uncertain'],
                                                  value_key='received_value'),
                        _open_purchase_value_text(row['receipt_rows'], cost_currency, row['uncertain'])))
                    finished_rows.append((label, row['delivery_route'],
                        _('Nicht anwendbar') if row['delivery_mode'] == 'direct' else pieces(row['stock_qty']),
                        pieces(row['delivered_qty']), pieces(row['reserved_delivery_qty']), pieces(row['open_delivery_qty']),
                        _money(row['stock_delta'], cost_currency), _money(row['delivered_delta'], cost_currency),
                        row['finance_review']))
                    for detail in row['receipt_rows'] + row['pending_rows']:
                        def qty(key):
                            return _('Nicht erfasst') if detail[key] is None else '%.9g' % detail[key]
                        receipt_rows.append((label, detail['purchase'], detail['article'], detail['requirement'],
                            detail['unit'], qty('ordered'), _purchase_unit_price_text(detail['unit_net'], cost_currency),
                            _money(detail['ordered_value'], cost_currency), qty('received'),
                            _money(detail['received_value'], cost_currency), qty('open'),
                            _money(detail['open_value'], cost_currency), qty('required'),
                            qty('physical'), qty('undisposed'), detail['status']))
                    time_rows.append((label, row['state'], hours(row['planned']), hours(row['ntg_planned']),
                        hours(row['planned_with_ntg']), hours(row['actual']), delta(row), pair(row, 'mechanical'), pair(row, 'wiring'), pair(row, 'testing'),
                        hours(row['actual_other']), hours(row['draft']), row['ntg_status'], row['ntg_reference']))
                gaps = order._sab_cabinet_evaluation_gaps(scope)
                project_material = order._sab_cabinet_evaluation_project_material(scope, rows, gaps)
                project_currency = order.company_id.currency_id
                project_material_comparison = Markup('<p><strong>%s</strong> %s: %s · %s: %s · %s: %s / %s · %s: %s · %s: %s. %s</p>') % (
                    _('Projektmaterial gesamt – ursprüngliches Soll / Bestellnachweis'),
                    _('Material-EK Soll'), _money(project_material['material'], project_currency),
                    _('Hilfsmaterial Soll'), _money(project_material['auxiliary'], project_currency),
                    _('Davon ohne Verteiler (Material / Hilfsmaterial)'),
                    _money(project_material['unassigned_material'], project_currency),
                    _money(project_material['unassigned_auxiliary'], project_currency),
                    _('Nachgewiesener Bestell-EK der Verteiler'), project_material['ordered_text'],
                    _('Projektweiter Bestell-EK-Vergleich'), project_material['variance'], project_material['status'])
                total_label = _('Verteiler gesamt (zugeordnet)') if gaps else _('Verteiler gesamt')
                if gaps:
                    notice += ' ' + _('Nicht zugeordnete Projektpositionen separat prüfen; '
                                      'die Verteilersummen sind kein vollständiger Projektvergleich.')
                if rows:
                    def money_total(key, currency_key='cost_currency'):
                        return _currency_total_text(rows, currency_key, lambda members, currency:
                            _subtotal_text((row[key] for row in members), lambda value: _money(value, currency)))

                    def hours_total(key):
                        return _subtotal_text((row[key] for row in rows), hours)

                    def pair_total(key):
                        actual_key = 'actual_' + key
                        planned_key = key + '_with_ntg'
                        return Markup('%s / %s<br/><small>%s: %s · %s: %s<br/>%s: %s</small>') % (
                            hours_total(planned_key), hours_total(actual_key), _('Ursprung'), hours_total(key),
                            _('NTG'), hours_total('ntg_' + key), _('Abweichung'),
                            delta_values(_sum_known(row[planned_key] for row in rows),
                                         _sum_known(row[actual_key] for row in rows)))

                    # The complete comparison remains unknown if either side is incomplete.
                    total = {key: _sum_known(row[key] for row in rows)
                             for key in ('actual', 'planned_with_ntg')}
                    status_counts = {status: sum(row['cost_reconciliation']['status'] == status for row in rows)
                                     for status in ('matched', 'changed', 'not_booked')}
                    reconciliation_summary = _('%(matched)s unverändert / %(changed)s Abweichung / %(missing)s nicht vergleichbar / %(not_booked)s ohne Einlagerungsbeleg') % dict(
                        status_counts, missing=len(rows) - sum(status_counts.values()))
                    money_rows.append((total_label, '%g' % sum(row['qty'] for row in rows),
                        money_total('material', 'currency'),
                        _currency_total_text(rows, 'cost_currency', _ordered_purchase_total_text),
                        _currency_total_text(rows, 'cost_currency', lambda members, currency:
                            order._sab_cabinet_project_variance(members, currency, gaps)),
                        money_total('auxiliary', 'currency'), money_total('auxiliary_actual'),
                        money_total('other_actual'), money_total('issued'), money_total('labor'),
                        money_total('finished_value'), money_total('native_finished_value'), money_total('current_direct'), money_total('current_total'), money_total('total_delta'), money_total('native_delta'), '',
                        reconciliation_summary,
                        _currency_total_text(rows, 'cost_currency', lambda members, currency:
                            _open_purchase_value_text([detail for member in members for detail in member['receipt_rows']],
                                currency, any(member['uncertain'] for member in members), value_key='received_value')),
                        _currency_total_text(rows, 'cost_currency', lambda members, currency:
                            _open_purchase_value_text([detail for member in members for detail in member['receipt_rows']],
                                currency, any(member['uncertain'] for member in members)))))
                    stock_rows = [row for row in rows if row['delivery_mode'] != 'direct']
                    finished_rows.append((total_label, '',
                        _subtotal_text((row['stock_qty'] for row in stock_rows), pieces) if stock_rows else _('Nicht anwendbar'),
                        _subtotal_text((row['delivered_qty'] for row in rows), pieces),
                        _subtotal_text((row['reserved_delivery_qty'] for row in rows), pieces),
                        _subtotal_text((row['open_delivery_qty'] for row in rows), pieces),
                        money_total('stock_delta'), money_total('delivered_delta'),
                        _('Prüfentscheidung je Verteiler; keine automatische Verrechnung')))
                    time_rows.append((total_label, '', hours_total('planned'), hours_total('ntg_planned'),
                        hours_total('planned_with_ntg'), hours_total('actual'), delta(total),
                        pair_total('mechanical'), pair_total('wiring'), pair_total('testing'),
                        hours_total('actual_other'), hours_total('draft'), '', ''))
                time_gaps = order._sab_cabinet_evaluation_project_time_gaps(rows)
                project_plan, project_plan_status = order._sab_cabinet_evaluation_project_time_plan()
                project_actual, project_draft = time_gaps['total']
                project_time_comparison = Markup('<p><strong>%s</strong> %s: %s · %s: %s · %s: %s · %s: %s. %s</p>') % (
                    _('Projektzeit gesamt – Soll / Ist'), _('Soll inkl. NTG'), hours(project_plan),
                    _('Ist gebucht'), hours(project_actual), _('Offene Zeit'), hours(project_draft),
                    _('Abweichung'), delta_values(project_plan, project_actual), project_plan_status)
                def project_time_text(kind):
                    booked, pending = time_gaps[kind]
                    return _('%(booked)s gebucht / %(open)s offen') % {
                        'booked': hours(booked), 'open': hours(pending)}
                gap_table = (_table([_('Auftrag'), _('Zuordnung'), _('Position / Bedarf'),
                        _('Material-EK Soll'), _('Hilfsmaterial Soll'), _('Planzeit')],
                        [(g['order'], g['kind'], g['reference'], _money(g['material'], g['currency']),
                          _money(g['auxiliary'], g['currency']), hours(g['planned'])) for g in gaps])
                    if gaps else Markup('<p>%s</p>') % _('Keine unzugeordneten Positionen im geprüften Umfang gefunden.'))
                gap_section = Markup('<h4>%s</h4><p>%s</p>%s') % (
                    _('Nicht zugeordnete Positionen'),
                    _('Die Verteilersumme enthält nur Verteiler mit zugeordneten Positionen. '
                      'Nicht zugeordnete Kalkulationswerte und Einkaufsbedarfe sind nicht enthalten. '
                      'Bei einer LV-Kalkulation ohne Verteilerstruktur muss die Zuordnung zuerst geklärt werden.'),
                    gap_table)
                evaluation = Markup(
                    '<p>%s</p>%s<h4>%s</h4>%s<h4>%s</h4>%s<h4>%s</h4>%s<h4>%s</h4>%s%s<p>%s</p><p>%s</p><p>%s</p>%s<p>%s</p>') % (
                    notice, project_material_comparison, _('Material und Hilfsmaterial (Netto)'),
                    _table([_('Auftrag / Verteiler'), _('Stück'), _('Material-EK Soll'),
                            _('Bestell-EK Ist'), _('Bestell-EK minus Material-Soll (kein Verbrauchsvergleich)'), _('Hilfsmaterial Soll'), _('Hilfsmaterial Ist (separat bestätigt)'), _('Weitere bestätigte Herstellkosten'),
                            _('Gebuchter Materialwert'), _('Gebuchte Lohnkosten'), _('Eingelagerter Herstellwert (ursprünglich)'), _('Nativer Einlagerungsbewegungswert gesamt'),
                            _('Aktuell nachgewiesene Direktkosten'), _('Aktuell belegte Herstellkosten (Direkt + Zusatz)'),
                            _('Abweichung zum ursprünglichen Herstellwert'), _('Rechnerische Abweichung Bestand + ausgeliefert (native Werte)'), _('Zusatzkostennachweis'), _('Direktkostenabgleich nach Einlagerung'), _('Netto erhalten zum Bestellpreis'), _('Offener Bestellwert (Netto)')], money_rows),
                    _('Fertigproduktbestand und kaufmännischer Prüfstand'),
                    _table([_('Auftrag / Verteiler'), _('Lieferweg / Nachweis'), _('Lagerstückzahl'), _('Netto ausgeliefert'),
                            _('Lieferentwürfe'), _('Offen inkl. Entwürfe'),
                            _('Lagerwertabweichung'), _('Rechnerische Lieferwertabweichung'),
                            _('Kaufmännischer Prüfstand')], finished_rows),
                    _('Materialdeckung und Bestellnachweise je Verteiler und Bedarf'),
                    _table([_('Auftrag / Verteiler'), _('Bestellung'), _('Artikel'), _('Bedarf'),
                            _('Einheit'), _('Verbindlich bestellt'), _('Netto-EK je Bedarfseinheit'), _('Bestell-EK (Netto)'),
                            _('Netto erhalten'), _('Netto erhalten zum Bestellpreis (kein Entnahmewert)'),
                            _('Offen (Bestellung)'), _('Offener Bestellwert (Netto)'), _('Bedarfsmenge'),
                            _('Physisch gedeckt (reserviert / kommissioniert)'), _('Noch zu disponieren'),
                            _('Beschaffungs-/Wareneingangsstatus')], receipt_rows) if receipt_rows else
                        Markup('<p>%s</p>') % _('Keine eindeutigen Materialbedarfe oder Bestellpositionen nachgewiesen.'),
                    _('Fertigungszeiten Soll / Ist'),
                    _table([_('Auftrag / Verteiler'), _('Fertigung'), _('Soll Ursprung'), _('NTG genehmigt'),
                            _('Soll inkl. NTG'), _('Ist gebucht'), _('Abweichung inkl. NTG'),
                            _('Mechanik Soll inkl. NTG / Ist / Abw.'), _('Verdrahtung Soll inkl. NTG / Ist / Abw.'),
                            _('Prüfung Soll inkl. NTG / Ist / Abw.'), _('Sonstige Ist-Zeiten (ohne Arbeitsart-Soll)'),
                            _('Offene Zeit'), _('NTG-Stand'), _('NTG-Bezug')], time_rows),
                    gap_section,
                    _('Projektzeiten ohne Verteilerzuordnung (nicht in Verteilersummen): %s') % project_time_text('unassigned'),
                    _('Projektzeiten an Fertigungsaufträgen außerhalb des ausgewerteten Verteilerumfangs (nicht in Verteilersummen): %s') % project_time_text('outside'),
                    _('Projekt gesamt – alle Zeitbuchungen (unabhängig vom ausgewerteten Auftragsumfang, kein zusätzlicher Summand): %s') % project_time_text('total'),
                    project_time_comparison,
                    _('Hilfsmaterial-Soll ist Kalkulationsbestandteil. Hilfsmaterial-Ist und weitere Herstellkosten stammen aus der bei Einlagerung bestätigten separaten Kostenaufteilung oder dem aktuellen separat dokumentierten Zusatzkostenstand nach Einlagerung bzw. gebuchter Direktlieferung. Aktuell belegte Herstellkosten addieren nachgewiesene aktuelle Direktkosten und diese Zusatzkosten genau einmal; bei fehlendem Nachweis bleibt der Gesamtwert offen. Keine automatische Neubewertung, Lagerentnahme oder pauschale Ist-Annahme. Native geprüfte Wertkorrekturen werden separat vom ursprünglichen Herstellwert ausgewiesen. Die Lieferwertabweichung bleibt rechnerisch sichtbar, auch wenn die Buchhaltungsleitung eine aktuelle Prüfentscheidung dokumentiert hat. Keine automatische Verrechnung mit Finanzbuchungen; keine Buchungsanweisung. Nicht eindeutig nachgewiesene Lager-/Liefermengen bleiben offen. Angebotswerte in Angebotswährung, Bestell-/Entnahme-/Lohn-/Herstellwerte in Firmenwährung. Offener Bestellwert umfasst nur nachgewiesene bestätigte Bestellanteile abzüglich Nettozugänge inklusive Retouren; nicht bestellter Bedarf und freie Lagerauffüllung sind nicht enthalten. Mengen nur je Bedarfseinheit, keine Addition unterschiedlicher Einheiten. Die Bedarfsdeckung berücksichtigt bereits reservierte oder kommissionierte Projektmengen und ausschließlich die noch offenen, abgeglichenen Bestellmengen; Nettozugänge werden nicht doppelt gezählt. Auch technisch vorhandene Stücklistenpositionen ohne Einkaufsbedarfszuordnung erscheinen mit ihrer Bedarfsmenge. Ohne diese Zuordnung bleiben physische Deckung und offene Disposition unbekannt. Noch nicht verbindlich bestellte und lagergedeckte Bedarfe sind mit eigener Statuskennzeichnung sichtbar; Entwürfe sind keine verbindliche Deckung und ihre Werte sind nicht in den Bestellsummen enthalten. Bestell-EK minus Material-Soll wird nur bei vollständiger, eindeutiger Beschaffung und gleicher Währung berechnet. Lagerdeckung kann den Bestell-EK reduzieren, ist aber keine nachgewiesene Materialkostenersparnis. Bestell-EK, offener Bestellwert, Entnahmewert und eingelagerten Herstellwert nicht addieren. NTG-Zeiten nur zusätzlich aus dokumentierter Kundenbeauftragung; Arbeitsart-Sollwerte zeigen Ursprung und genehmigte NTG getrennt sowie den gemeinsamen Soll-/Ist-Vergleich, sofern die festgeschriebenen Arbeitsartzeiten den dokumentierten NTG-Gesamtzeitwert vollständig erklären. Bei nicht aufgeteilter Zusatzzeit bleibt die Arbeitsart-Abweichung offen; der nachgewiesene NTG-Gesamtzeitwert bleibt erhalten. Sonstige Ist-Zeiten sind im Ist-Gesamtwert enthalten, aber nicht in den drei Arbeitsartvergleichen. Ein vollständig gelesener Fertigungsauftrag ohne gebuchte Zeiten zeigt null gebuchte Stunden, nicht null Lohnkosten; fehlender Fertigungsauftrag oder nicht lesbare Zeitquellen bleiben unbekannt. Gebuchte Stunden ohne positiven gültigen Lohnkostennachweis bleiben im Zeitvergleich enthalten; der Lohnwert ist nicht nachgewiesen. Nicht eindeutige oder fehlende Werte werden nicht als Null-Herstellkosten interpretiert.'))
                from .sab_cabinet_margin import result_panel
                panel = result_panel(order, scope, rows, gaps, time_gaps)
                order.sab_cabinet_evaluation_html = panel + evaluation + _cabinet_ntg_material_table(rows, total_label, gaps=bool(gaps))
            except (AccessError, ValidationError, ValueError):
                order.sab_cabinet_evaluation_html = Markup('<p>%s</p>') % _('Verteilerauswertung nicht vollständig lesbar oder Zuordnung prüfen.')


class ProjectCabinetResult(models.Model):
    _inherit = 'project.project'

    sab_contract_hours_display = fields.Char(
        string='Planstunden inkl. beauftragter NTG', compute='_compute_sab_contract_overview',
        compute_sudo=False, groups='project.group_project_manager')

    sab_contract_overview = fields.Char(
        string='Auftrag netto inkl. NTG', compute='_compute_sab_contract_overview', compute_sudo=False,
        groups='project.group_project_manager',
        help='Beauftragte Hauptpositionen und genehmigte Nachträge in Firmenwährung.')

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('sab_sale_order_ids.state', 'sab_sale_order_ids.order_line.price_subtotal',
                 'sab_sale_order_ids.sab_calculated_hours', 'sab_sale_order_ids.sab_purchase_ntg_review',
                 'sab_sale_order_ids.sab_revision_of_id', 'sab_sale_order_ids.currency_id',
                 'sab_sale_order_ids.sab_purchase_ntg_approved_snapshot',
                 'sab_sale_order_ids.sab_purchase_ntg_overview_status')
    def _compute_sab_contract_overview(self):
        for project in self:
            amount, status = _contract_basis(project)
            hours = _contract_hours(project, status)
            project.sab_contract_hours_display = (
                ('%.2f h' % hours).replace('.', ',') if hours is not None
                else _('Prüfen') if status != 'no_order' else '–')
            value = _money(amount, self.env.company.currency_id).replace(' EUR', ' €')
            if status == 'open':
                value += _(' · NTG offen')
            project.sab_contract_overview = (value if status in ('confirmed', 'open')
                                             else _('Prüfen') if status == 'review' else '–')

    def action_sab_cabinet_result(self):
        self.ensure_one()
        if not self.env.user.has_group('project.group_project_manager'):
            raise AccessError(_('Die Nachkalkulation ist nur für die Projektleitung verfügbar.'))
        self.check_access('read')
        if self.company_id and self.company_id != self.env.company:
            raise AccessError(_('Bitte in die Firma des Projekts wechseln.'))
        if _contract_basis(self)[1] not in ('confirmed', 'open'):
            raise ValidationError(_('Zuerst den Hauptauftrag und den Stand der Nachträge prüfen.'))
        orders = self.sudo().sab_sale_order_ids.with_env(self.env)
        orders.check_access('read')
        origin = orders.filtered(lambda o: o.state in ('sale', 'done') and not o.sab_purchase_ntg_review).sorted('id')[:1]
        if not origin:
            raise ValidationError(_('Noch kein bestätigter Hauptauftrag.'))
        return dict(origin.action_sab_cabinet_evaluation(), name=_('Nachkalkulation · Verteiler und Gesamtprojekt'))
