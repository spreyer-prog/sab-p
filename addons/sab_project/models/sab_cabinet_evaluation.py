"""Read-only cabinet evaluation, using the existing immutable offer and operational sources."""
from math import isfinite

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_comparison import _table, _money
from .sab_odoo_purchase_project_status import _verified_native_requirement_quantities
from .sab_receipt_cost import check_receipt_company_currency, project_purchase_net_cost
from .sab_project_controlling import _contract_basis


def _sum_known(values):
    values = list(values)
    if any(value is None or not isfinite(value) for value in values):
        return None
    result = sum(values)
    return result if isfinite(result) else None


def _cost_status(known, uncertain, incomplete, currency):
    if uncertain:
        return _('%s (bekannt; weitere Zuordnung prüfen)') % _money(known, currency)
    if incomplete:
        return _('%s (bisher bestellt)') % _money(known, currency)
    return _money(known, currency)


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
        notice = _('Beauftragte Originalaufträge des Projekts. Nachträge getrennt; deren zusätzliche Planzeiten sind hier noch nicht zugeordnet.')
        return orders, notice

    def _sab_cabinet_ordered_ek(self, bom):
        """Confirmed net purchase amounts only. Never count an entire grouped PO line per UV."""
        if not bom:
            return 0.0, False, True
        env = self.env
        reqs = env['sab.purchase.requirement'].sudo().search([
            ('source_cabinet_bom_id', '=', bom.id), ('bom_id.bom_scope', '=', 'procurement'),
            ('state', '!=', 'cancel'), ('optional', '=', False),
        ]).with_env(env)
        reqs.check_access('read')
        required = bom.sudo().line_ids.with_env(env)
        required.check_access('read')
        required = required.filtered(lambda row: not row.optional and not row.sab_material_removed)
        covered_ids = reqs.bom_line_id.source_cabinet_line_id
        uncertain = bool(reqs and (set(required.ids) != set(covered_ids.ids)
                                  or len(reqs) != len(covered_ids)))
        incomplete = not reqs
        total = 0.0
        for requirement in reqs:
            if (requirement.order_id != bom.order_id or requirement.project_id != bom.project_id
                    or requirement.bom_line_id.source_cabinet_line_id not in required):
                uncertain = True
                continue
            line = requirement.odoo_purchase_line_id
            if not line or line.order_id.state == 'cancel':
                # Stock-covered is not purchased; the actual material issues
                # are displayed independently. No sum of different stock units.
                if requirement.purchase_order_line_id:
                    uncertain = True
                elif requirement.project_reserved_quantity + requirement.commissioned_quantity < requirement.quantity - 1e-6:
                    incomplete = True
                continue
            line.check_access('read')
            line.order_id.check_access('read')
            if line.order_id.state not in ('purchase', 'done'):
                incomplete = True
                continue
            try:
                requirement._sab_check_bom_source()
                line._sab_check_persisted_material_allocations()
                check_receipt_company_currency(line, bom.order_id.company_id)
                ordered, _received = _verified_native_requirement_quantities(requirement, line, round_quantity=False)
                # A legacy combined minimum-stock share is not reliably the
                # cabinet's cost. Do not silently charge it to the project.
                if (not line.sab_material_allocation_tracked or requirement.include_minimum_stock_replenishment
                        or ordered > requirement.quantity + 1e-6 or requirement.sab_native_quantity_issue
                        or ordered <= 0):
                    raise ValidationError(_('Bestellanteil für Lagerauffüllung oder Menge nicht eindeutig.'))
                net = project_purchase_net_cost(line, requirement)
                amount = ordered * net
                if not isfinite(amount) or amount < 0:
                    raise ValidationError(_('Ungültiger Bestell-EK.'))
                total += amount
                if max(ordered, requirement.project_reserved_quantity + requirement.commissioned_quantity) < requirement.quantity - 1e-6:
                    incomplete = True
            except (ValidationError, ValueError):
                uncertain = True
        return total, uncertain, incomplete

    def _sab_cabinet_evaluation_rows(self, orders):
        env = self.env
        rows = []
        for order in orders.sorted('id'):
            calc = order.sudo().sab_calculation_line_ids.with_env(env)
            calc.check_access('read')
            cabinets = calc.filtered(lambda line: line.line_type == 'cabinet').sorted(key=lambda line: (line.sequence, line.id))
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
                row = {'name': cabinet.description, 'order': order.sab_offer_reference or order.name,
                       'qty': cabinet.quantity, 'currency': order.currency_id,
                       'material': _sum_known(items.mapped('material_purchase_total')),
                       'auxiliary': _sum_known(items.mapped('auxiliary_purchase_total')),
                       'mechanical': _sum_known([v / 60 for v in items.mapped('mechanical_time_minutes')]),
                       'wiring': _sum_known([v / 60 for v in items.mapped('wiring_time_minutes')]),
                       'testing': _sum_known([v / 60 for v in items.mapped('testing_time_minutes')]),
                       'planned': _sum_known(items.mapped('total_hours')), 'ordered': 0.0,
                       'uncertain': False, 'incomplete': True, 'actual': None, 'draft': None,
                       'issued': None, 'labor': None, 'state': _('Nicht begonnen'),
                       'actual_mechanical': None, 'actual_wiring': None, 'actual_testing': None}
                if order.state in ('sale', 'done'):
                    try:
                        row['ordered'], row['uncertain'], row['incomplete'] = self._sab_cabinet_ordered_ek(bom)
                    except (AccessError, ValidationError, ValueError):
                        row['ordered'], row['uncertain'] = 0.0, True
                if production:
                    row['state'] = dict(production._fields['state']._description_selection(env)).get(production.state, production.state)
                    try:
                        entries = env['sab.time.entry'].sudo().search([
                            ('production_order_id', '=', production.id)]).with_env(env)
                        entries.check_access('read')
                        if any(entry.project_id != order.sab_project_id or entry.production_step_id not in production.step_ids
                               for entry in entries):
                            raise ValidationError(_('Zeitbuchungsherkunft nicht eindeutig.'))
                        confirmed = entries.filtered(lambda entry: entry.state == 'confirmed')
                        if confirmed:
                            row['actual'] = _sum_known(confirmed.mapped('hours'))
                            row['labor'] = _sum_known(confirmed.mapped('cost_total'))
                            for activity in ('mechanical', 'wiring', 'testing'):
                                row['actual_' + activity] = _sum_known(confirmed.filtered(
                                    lambda entry: entry.activity_type == activity).mapped('hours'))
                        row['draft'] = _sum_known((entries - confirmed).mapped('hours'))
                    except (AccessError, ValidationError, ValueError):
                        pass
                    try:
                        cost = production._sab_production_cost_review()
                        if not cost['review']:
                            row['issued'] = cost['native']
                    except (AccessError, ValidationError, ValueError):
                        pass
                rows.append(row)
        return rows

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('sab_project_id', 'state', 'sab_calculation_line_ids')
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
                def pair(row, key):
                    return '%s / %s' % (hours(row[key]), hours(row['actual_' + key]))
                def delta(row):
                    if row['actual'] is None or row['planned'] is None:
                        return _('Nicht erfasst')
                    diff = row['actual'] - row['planned']
                    label = '%+.2f h' % diff
                    if row['planned']:
                        label += ' (%+.1f %%)' % (100 * diff / row['planned'])
                    return Markup('<span class="%s">%s</span>') % (
                        'text-danger' if diff > 0 else 'text-success' if diff < 0 else '', label)
                money_rows, time_rows = [], []
                for row in rows:
                    currency = row['currency']
                    label = '%s / %s' % (row['order'], row['name'])
                    money_rows.append((label, '%g' % row['qty'], _money(row['material'], currency),
                        _cost_status(row['ordered'], row['uncertain'], row['incomplete'], currency),
                        _money(row['auxiliary'], currency), _('Nicht separat erfasst'),
                        _money(row['issued'], currency), _money(row['labor'], currency)))
                    time_rows.append((label, row['state'], hours(row['planned']), hours(row['actual']),
                        delta(row), pair(row, 'mechanical'), pair(row, 'wiring'), pair(row, 'testing'),
                        hours(row['draft'])))
                if rows and len({row['currency'].id for row in rows}) == 1:
                    currency = rows[0]['currency']
                    total = {key: _sum_known(row[key] for row in rows) for key in
                             ('material', 'ordered', 'auxiliary', 'issued', 'labor', 'planned', 'actual',
                              'mechanical', 'wiring', 'testing', 'actual_mechanical', 'actual_wiring',
                              'actual_testing', 'draft')}
                    money_rows.append((_('Gesamt'), '', _money(total['material'], currency),
                        _cost_status(total['ordered'], any(r['uncertain'] for r in rows),
                                     any(r['incomplete'] for r in rows), currency),
                        _money(total['auxiliary'], currency), _('Nicht separat erfasst'),
                        _money(total['issued'], currency), _money(total['labor'], currency)))
                    time_rows.append((_('Gesamt'), '', hours(total['planned']), hours(total['actual']),
                        delta(total), pair(total, 'mechanical'), pair(total, 'wiring'), pair(total, 'testing'),
                        hours(total['draft'])))
                project_entries = order.env['sab.time.entry'].sudo().search([
                    ('project_id', '=', order.sab_project_id.id), ('production_order_id', '=', False),
                    ('state', '=', 'confirmed')]).with_env(order.env)
                try:
                    project_entries.check_access('read')
                    unassigned = hours(_sum_known(project_entries.mapped('hours')))
                except AccessError:
                    unassigned = _('Nicht erfasst')
                order.sab_cabinet_evaluation_html = Markup(
                    '<p>%s</p><h4>%s</h4>%s<h4>%s</h4>%s<p>%s</p><p>%s</p>') % (
                    notice, _('Material und Hilfsmaterial (Netto)'),
                    _table([_('Auftrag / Verteiler'), _('Stück'), _('Material-EK Soll'),
                            _('Bestell-EK Ist'), _('Hilfsmaterial Soll'), _('Hilfsmaterial Ist'),
                            _('Gebuchter Materialwert'), _('Gebuchte Lohnkosten')], money_rows),
                    _('Fertigungszeiten Soll / Ist'),
                    _table([_('Auftrag / Verteiler'), _('Fertigung'), _('Soll gesamt'), _('Ist gebucht'),
                            _('Abweichung'), _('Mechanik Soll / Ist'), _('Verdrahtung Soll / Ist'),
                            _('Prüfung Soll / Ist'), _('Offene Zeit')], time_rows),
                    _('Projektzeiten ohne Verteilerzuordnung (nicht in Verteilersummen): %s') % unassigned,
                    _('Hilfsmaterial ist bisher Kalkulationsbestandteil, keine eigene physische Stücklistenposition. Bestell-EK ist nicht der gebuchte Entnahmewert; beide nicht addieren. Nicht eindeutige oder fehlende Werte werden nicht als Null-Herstellkosten interpretiert.'))
            except (AccessError, ValidationError, ValueError):
                order.sab_cabinet_evaluation_html = Markup('<p>%s</p>') % _('Verteilerauswertung nicht vollständig lesbar oder Zuordnung prüfen.')
