"""Read-only material comparisons, including allocations deleted by engineering."""
from markupsafe import Markup
from odoo import api, fields, models, _

from .sab_material_logic import allocation_comparison, cost_delta, material_reference, totals
from .sab_material_cost_visibility import (
    known_amount, reference_price_missing, visible_delta, visible_reference_amount,
)


def _money(amount, currency):
    if amount is None:
        return _('Nicht erfasst')
    precision = currency.decimal_places if currency else 2
    value = format(amount, ',.%df' % precision).replace(',', '_').replace('.', ',').replace('_', '.')
    return '%s %s' % (value, currency.name if currency else '')


def _difference(amount, percent, currency):
    if amount is None:
        return _('Nicht erfasst')
    value = ('+' if amount > 0 else '') + _money(amount, currency)
    value = '%s (%+.2f %%)' % (value, percent) if percent is not None else value
    color = 'text-danger' if amount > 0 else 'text-success' if amount < 0 else ''
    return Markup('<span class="%s">%s</span>') % (color, value)


def _table(headers, rows):
    heading = Markup('').join(Markup('<th>%s</th>') % label for label in headers)
    body = Markup('').join(Markup('<tr>%s</tr>') % Markup('').join(
        Markup('<td>%s</td>') % cell for cell in row) for row in rows)
    return Markup('<div class="table-responsive"><table class="table table-sm table-striped">'
                  '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>') % (heading, body)


def _reference_cell(reference, currency):
    if not reference['known']:
        return _('Nicht erfasst')
    if not reference['matched']:
        return Markup('%s<br/><strong>%s</strong>') % (_('Nicht enthalten'), _money(0, currency))
    optional = _(' (optional)') if reference['optional'] else ''
    amount = visible_reference_amount(reference, bool(reference['optional']))
    unit_price = None if reference_price_missing(reference) else reference['unit_price']
    return Markup('%s%s<br/><small>%s %s × %s</small><br/><strong>%s</strong>') % (
        reference['product'], optional, '%g' % reference['quantity'], reference['unit'],
        _money(unit_price, currency), _money(amount, currency))


class MaterialComparisonBom(models.Model):
    _inherit = 'sab.project.bom'

    sab_material_comparison_html = fields.Html(string='Materialkosten je Schrank und Position',
        compute='_compute_material_comparison_html', sanitize=True)

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('line_ids', 'line_ids.quantity', 'line_ids.unit_purchase_price',
        'line_ids.product_id', 'line_ids.odoo_product_id', 'line_ids.optional',
        'line_ids.sab_material_removed', 'line_ids.sab_lv_position',
        'sab_material_baseline', 'sab_material_baseline_known',
        'sab_material_release_rows', 'sab_material_release_rows_known',
        'sab_material_release_ek', 'sab_material_release_known',
        'source_cabinet_bom_ids.sab_material_baseline',
        'source_cabinet_bom_ids.sab_material_release_rows',
        'source_cabinet_bom_ids.sab_material_baseline_known',
        'source_cabinet_bom_ids.sab_material_release_rows_known',
        'source_cabinet_bom_ids.sab_material_release_ek',
        'source_cabinet_bom_ids.sab_material_release_known',
        'project_id.sab_bom_ids', 'project_id.sab_bom_ids.line_ids',
        'project_id.sab_bom_ids.line_ids.quantity',
        'project_id.sab_bom_ids.line_ids.unit_purchase_price',
        'project_id.sab_bom_ids.line_ids.optional',
        'project_id.sab_bom_ids.line_ids.sab_material_removed',
        'project_id.sab_bom_ids.sab_material_baseline',
        'project_id.sab_bom_ids.sab_material_baseline_known',
        'project_id.sab_bom_ids.sab_material_release_ek',
        'project_id.sab_bom_ids.sab_material_release_known')
    def _compute_material_comparison_html(self):
        for bom in self:
            if not bom.sab_cabinet_first or not bom.order_id or not bom.project_id:
                bom.sab_material_comparison_html = False
                continue
            try:
                bom.sab_material_comparison_html = bom._sab_render_material_comparison(bom._sab_material_rows())
            except ValueError as error:
                bom.sab_material_comparison_html = Markup('<p class="text-warning">%s</p>') % str(error)

    def _sab_render_material_comparison(self, current_rows):
        """Use explicit proposal/release identities; never infer from product names.

        Preview callers supply a whole projected package. Project totals count
        physical cabinet lists once and replace this package's cabinet rows by
        that projection, so purchasing copies cannot inflate project cost.
        """
        self.ensure_one()
        self.check_access('read')
        currency = self.sab_material_currency_id
        cabinets = self.source_cabinet_bom_ids if self.bom_scope == 'procurement' else self
        summary_rows, detail_rows = [], []
        for cabinet in cabinets:
            cabinet_id = cabinet._origin.id or cabinet.id or False
            now = [r for r in current_rows if r.get('cabinet_id') == cabinet_id]
            offer_known, offer = cabinet._sab_material_baseline_rows()
            technical_known, technical = cabinet._sab_material_technical_rows()
            tech_cost_known, tech_cost = cabinet._sab_material_technical_cost()
            current_cost = known_amount(now, False)
            offer_cost = known_amount(offer if offer_known else None, False)
            # Retain a known historical aggregate when no detailed snapshot exists.
            # When the detailed snapshot DOES show an unpriced item, it is not zero.
            if not tech_cost_known or (technical_known and known_amount(technical, False) is None):
                tech_cost = None
            offer_delta = visible_delta(current_cost, offer_cost)
            technical_delta = visible_delta(current_cost, tech_cost)
            label = next((r.get('cabinet') for r in now + offer + technical if r.get('cabinet')), cabinet.name)
            summary_rows.append((label, _money(offer_cost, currency),
                _money(tech_cost, currency),
                _money(current_cost, currency),
                _difference(offer_delta['delta'], offer_delta['percent'], currency),
                _difference(technical_delta['delta'], technical_delta['percent'], currency),
                _money(known_amount(now, True), currency)))
            for position in allocation_comparison(now, offer, technical, offer_known, technical_known):
                row = position['current']
                if row is None or row.get('removed'):
                    current_cell = Markup('%s<br/><strong>%s</strong>') % (_('Entfallen'), _money(0, currency))
                else:
                    optional = _(' (optional)') if row.get('optional') else ''
                    amount = known_amount([row], bool(row.get('optional')))
                    unit_price = None if amount is None else row.get('unit_purchase_price', 0)
                    current_cell = Markup('%s%s<br/><small>%s %s × %s</small><br/><strong>%s</strong>') % (
                        row.get('product') or '', optional, '%g' % row.get('quantity', 0), row.get('unit') or '',
                        _money(unit_price, currency), _money(amount, currency))
                current_normal = known_amount([row] if row is not None else [], False)
                offer_change = visible_delta(current_normal, visible_reference_amount(position['offer']))
                tech_change = visible_delta(current_normal, visible_reference_amount(position['technical']))
                detail_rows.append((Markup('%s<br/><small>%s</small>') % (label, position['lv']),
                    _reference_cell(position['offer'], currency),
                    _reference_cell(position['technical'], currency), current_cell,
                    _difference(offer_change['delta'], offer_change['percent'], currency),
                    _difference(tech_change['delta'], tech_change['percent'], currency)))

        # Pure approvers can inspect this package, but cannot traverse sale.order.
        # Avoid displaying partial totals or granting any extra sales permissions.
        project_access = self.env['sale.order'].has_access('read')
        if project_access:
            # Restrict project totals to this company and actual generated cabinets.
            company = self._sab_purchase_workflow_order().company_id
            project_cabinets = self.env['sab.project.bom'].search([
                ('project_id', '=', self.project_id.id), ('order_id.company_id', '=', company.id),
                ('bom_scope', '=', 'cabinet'), ('sab_cabinet_first', '=', True)])
            projected_ids = {c._origin.id or c.id for c in cabinets}
            project_rows = [r for c in project_cabinets if c.id not in projected_ids for r in c._sab_material_rows()]
            project_rows += current_rows
            project_offer = [r for c in project_cabinets for r in (c.sab_material_baseline or [])]
            project_offer_known = bool(project_cabinets) and all(c.sab_material_baseline_known for c in project_cabinets)
            project_tech_known = bool(project_cabinets) and all(c.sab_material_release_known for c in project_cabinets)
            project_offer_cost = known_amount(project_offer if project_offer_known else None, False)
            project_tech_cost = sum(project_cabinets.mapped('sab_material_release_ek')) if project_tech_known else None
            if any(c.sab_material_release_rows_known
                   and known_amount(c.sab_material_release_rows or [], False) is None
                   for c in project_cabinets):
                project_tech_cost = None
            project_current_cost = known_amount(project_rows, False)
            project_offer_delta = visible_delta(project_current_cost, project_offer_cost)
            project_tech_delta = visible_delta(project_current_cost, project_tech_cost)
            summary_rows.append((Markup('<strong>%s</strong>') % _('Projekt: alle erzeugten Schrankstücklisten'),
                _money(project_offer_cost, currency), _money(project_tech_cost, currency),
                _money(project_current_cost, currency),
                _difference(project_offer_delta['delta'], project_offer_delta['percent'], currency),
                _difference(project_tech_delta['delta'], project_tech_delta['percent'], currency),
                _money(known_amount(project_rows, True), currency)))
        summary = _table([_('Schrank / Projekt'), _('Angebot'), _('Technikfreigabe'), _('Aktuell'),
            _('Abweichung Angebot'), _('Abweichung Technik'), _('Optional aktuell')], summary_rows)
        detail = _table([_('Schrank / LV'), _('Angebot: Artikel, Menge, EK'),
            _('Technik: Artikel, Menge, EK'), _('Aktuell: Artikel, Menge, EK'),
            _('Abweichung Angebot'), _('Abweichung Technik')], detail_rows)
        note = Markup('<p class="text-muted">%s</p>') % _(
            'Netto-Materialkosten. Optionale Positionen sind separat bewertet und nicht in den '
            'Abweichungen enthalten. Nicht erfasst bedeutet unbekannte Vergleichsbasis oder fehlender EK, nicht null Euro. '
            'Projektkosten zählen jede erzeugte Schrankstückliste einmal; Beschaffungspakete werden nicht addiert.')
        if not project_access:
            note = Markup('<p class="text-muted">%s</p>') % _(
                'Netto-Materialkosten der ausgewählten Verteiler. Für die Projektsumme fehlt die Leseberechtigung.')
        return summary + note + detail


class MaterialComparisonLine(models.Model):
    _inherit = 'sab.project.bom.line'

    sab_cost_currency_id = fields.Many2one(related='bom_id.sab_material_currency_id')
    sab_offer_reference_known = fields.Boolean(compute='_compute_offer_reference')
    sab_offer_product = fields.Char(string='Artikel im Angebot', compute='_compute_offer_reference')
    sab_offer_quantity = fields.Float(string='Angebotsmenge', compute='_compute_offer_reference', digits=(16, 3))
    sab_offer_unit_price = fields.Float(string='Angebots-EK je Einheit', compute='_compute_offer_reference', digits=(16, 4))
    sab_offer_line_ek = fields.Monetary(string='Angebots-Material-EK', currency_field='sab_cost_currency_id', compute='_compute_offer_reference')
    sab_offer_delta_ek = fields.Monetary(string='Abweichung Angebot', currency_field='sab_cost_currency_id', compute='_compute_offer_reference')
    sab_offer_delta_percent = fields.Float(string='Abweichung Angebot (%)', compute='_compute_offer_reference', digits=(16, 2))
    sab_offer_percent_known = fields.Boolean(compute='_compute_offer_reference')

    @api.depends('quantity', 'unit_purchase_price', 'optional', 'sab_material_removed',
        'product_id', 'odoo_product_id', 'bom_id.sab_material_baseline', 'bom_id.sab_material_baseline_known',
        'source_cabinet_bom_id.sab_material_baseline', 'source_cabinet_bom_id.sab_material_baseline_known')
    def _compute_offer_reference(self):
        for line in self:
            cabinet = line.source_cabinet_bom_id or line.bom_id
            known, baseline = cabinet._sab_material_baseline_rows() if cabinet else (False, [])
            row = line._sab_material_row()
            reference = material_reference(row, baseline, known)
            line.sab_offer_reference_known = reference['known']
            line.sab_offer_product = reference['product'] or (_('Zusätzliche Position') if known else _('Basis nicht erfasst'))
            line.sab_offer_quantity = reference['quantity'] or 0.0
            line.sab_offer_unit_price = reference['unit_price'] or 0.0
            line.sab_offer_line_ek = reference['amount'] or 0.0
            try:
                difference = cost_delta(totals([row])['normal'], reference['amount'], known)
            except ValueError:
                difference = {'delta': None, 'percent': None}
            line.sab_offer_delta_ek = difference['delta'] or 0.0
            line.sab_offer_delta_percent = difference['percent'] or 0.0
            line.sab_offer_percent_known = difference['percent'] is not None


class MaterialComparisonGroup(models.Model):
    _inherit = 'sab.bom.material.group'

    offer_known = fields.Boolean(compute='_compute_cost_references')
    technical_known = fields.Boolean(compute='_compute_cost_references')
    offer_ek = fields.Monetary(string='Angebots-EK zugeordnet', currency_field='currency_id', compute='_compute_cost_references')
    technical_ek = fields.Monetary(string='Technik-EK zugeordnet', currency_field='currency_id', compute='_compute_cost_references')
    offer_delta = fields.Monetary(string='Abweichung Angebot', currency_field='currency_id', compute='_compute_cost_references')
    technical_delta = fields.Monetary(string='Abweichung Technik', currency_field='currency_id', compute='_compute_cost_references')

    @api.depends('line_ids', 'line_ids.quantity', 'line_ids.unit_purchase_price',
        'line_ids.optional', 'line_ids.sab_material_removed',
        'bom_id.source_cabinet_bom_ids.sab_material_baseline',
        'bom_id.source_cabinet_bom_ids.sab_material_baseline_known',
        'bom_id.source_cabinet_bom_ids.sab_material_release_rows',
        'bom_id.source_cabinet_bom_ids.sab_material_release_rows_known')
    def _compute_cost_references(self):
        for group in self:
            rows = [line._sab_material_row() for line in group.line_ids]
            current = totals(rows)['normal']
            for prefix, (known, baseline) in (
                ('offer', group.bom_id._sab_material_baseline_rows()),
                ('technical', group.bom_id._sab_material_technical_rows()),
            ):
                amounts = [material_reference(row, baseline, known)['amount'] for row in rows]
                reference_cost = sum(amounts) if known else 0.0
                group[prefix + '_known'] = known
                group[prefix + '_ek'] = reference_cost
                group[prefix + '_delta'] = cost_delta(current, reference_cost, known)['delta'] or 0.0
