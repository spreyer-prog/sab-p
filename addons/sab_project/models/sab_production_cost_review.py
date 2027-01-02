"""Read-only manufacturing cost evidence per actual cabinet, not a stock posting."""
from collections import defaultdict
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


def _sum_nonnegative(values):
    values = list(values)
    if any(not isfinite(value) or value < 0 for value in values):
        raise ValueError('Invalid booked cost or quantity')
    result = sum(values)
    if not isfinite(result):
        raise ValueError('Invalid booked total')
    return result


def _confirmed_labor_cost(rows):
    """Return a cost only when every booked hour has positive cost evidence."""
    total = 0.0
    for hours, rate, cost in rows:
        if any(type(value) not in (int, float) or not isfinite(value) or value <= 0
               for value in (hours, rate, cost)):
            return None
        total += cost
        if not isfinite(total):
            return None
    return total


def _material_coverage_differences(expected, disposed):
    """Compare mandatory cabinet material with the actual purchasing demand.

    Keys contain the material identity and ledger unit. Missing demand is not
    the same thing as material that has already been fully commissioned.
    """
    from collections import defaultdict
    from math import isfinite

    def totals(rows):
        result = defaultdict(float)
        for key, quantity in rows:
            if not key[1] or not key[2] or not isfinite(quantity) or quantity <= 0:
                raise ValueError('Invalid cabinet material evidence')
            result[key] += quantity
            if not isfinite(result[key]):
                raise ValueError('Invalid cabinet material total')
        return result

    source, demand = totals(expected), totals(disposed)
    return [(key, source.get(key, 0.0), demand.get(key, 0.0))
            for key in sorted(set(source) | set(demand))
            if abs(source.get(key, 0.0) - demand.get(key, 0.0)) > 0.000500001]


def _material_key(line):
    product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
    return product._name, product.id, line.unit


def _cabinet_sources_complete(job, source, requirements, *, require_all=True):
    """Every mapped source must have one verified demand; optionally require all."""
    job.order_id.check_access('read')
    source.check_access('read')
    requirements.check_access('read')
    expected = {line.id: line for line in source}
    seen = set()
    for requirement in requirements:
        if not job.order_id._sab_cabinet_requirement_matches_source(job.bom_id, requirement):
            return False
        origin = requirement.bom_line_id.source_cabinet_line_id
        if origin.id not in expected or origin.id in seen:
            return False
        original = expected[origin.id]
        if (_material_key(requirement.bom_line_id) != _material_key(original)
                or not isfinite(requirement.quantity) or not isfinite(original.quantity)
                or abs(requirement.quantity - original.quantity) > 0.000500001):
            return False
        seen.add(origin.id)
    return not require_all or seen == set(expected)


class ProductionCostReview(models.Model):
    _inherit = 'sab.production.order'

    sab_production_cost_overview = fields.Text(
        string='Ist-Kosten des Verteilers', compute='_compute_sab_production_cost_overview',
        compute_sudo=False, groups='project.group_project_manager')

    def _sab_production_cost_review(self):
        """Use complete source sets, under the calling user's read rights."""
        self.ensure_one()
        order = self._sab_check_dispatch_navigation()
        env = self.env
        requirements = env['sab.purchase.requirement'].sudo().search([
            ('source_cabinet_bom_id', '=', self.bom_id.id),
            ('bom_id.bom_scope', '=', 'procurement'),
        ]).with_env(env)
        moves = env['stock.move'].sudo().search([
            ('picking_id.sab_is_suite_commissioning', '=', True), '|',
            ('sab_source_cabinet_bom_id', '=', self.bom_id.id),
            ('sab_purchase_requirement_id', 'in', requirements.ids),
        ]).with_env(env)
        entries = env['sab.time.entry'].sudo().search([
            ('production_order_id', '=', self.id),
        ]).with_env(env)
        issues = env['sab.stock.movement'].sudo().search([
            ('movement_type', '=', 'issue'), ('odoo_bridge_event', '!=', 'return_issue'), '|',
            ('purchase_requirement_id', 'in', requirements.ids),
            ('odoo_stock_move_id', 'in', moves.ids),
        ]).with_env(env)
        for records in (requirements, moves, entries, issues):
            records.check_access('read')
        if any(row.order_id != order or row.project_id != self.project_id
               or row.source_cabinet_bom_id != self.bom_id for row in requirements):
            raise ValidationError(_('Materialherkunft ist nicht eindeutig.'))
        if any(entry.project_id != self.project_id or entry.production_step_id not in self.step_ids
               for entry in entries):
            raise ValidationError(_('Zeitbuchungsherkunft ist nicht eindeutig.'))

        required = requirements.filtered(lambda row: row.state != 'cancel' and not row.optional)
        source = self.bom_id.sudo().line_ids.with_env(env)
        source.check_access('read')
        source = source.filtered(lambda row: not row.optional and not row.sab_material_removed)
        required.mapped('bom_line_id').check_access('read')
        labels = {}

        def key_for(line):
            native = line.odoo_product_id or line.product_id.odoo_product_id
            product = native or line.product_id
            product.check_access('read')
            key = ('native' if native else 'legacy', product.id, line.unit)
            labels[key] = product.display_name
            return key

        coverage = _material_coverage_differences(
            [(key_for(line), line.quantity) for line in source],
            [(key_for(row.bom_line_id), row.quantity) for row in required])
        coverage_rows = [{'product': labels[key], 'unit': key[2],
                          'source': expected, 'demand': actual}
                         for key, expected, actual in coverage]
        done = moves.filtered(lambda move: move.state == 'done')
        native_supported = 'value' in moves._fields and 'is_out' in moves._fields
        native_valued = native_supported and bool(done)
        # Equal product totals alone do not prove that the correct cabinet
        # positions were commissioned. Keep valid partial evidence, but reject
        # duplicate, foreign or mismatched origins even when the totals agree.
        package_ids = set(self.bom_id.sudo().sab_source_package_ids.ids)
        required.mapped('bom_id').check_access('read')
        source_review = (any(row.bom_id.id not in package_ids for row in required)
                         or not _cabinet_sources_complete(self, source, required,
                                                          require_all=not coverage))
        review = source_review
        quantities = defaultdict(float)
        for move in done:
            requirement = move.sab_purchase_requirement_id
            if (not requirement or requirement not in requirements or move.company_id != order.company_id
                    or move.sab_project_id != self.project_id or move.sab_source_cabinet_bom_id != self.bom_id
                    or move.picking_id.sab_procurement_bom_id != requirement.bom_id
                    or move.location_id.usage != 'internal' or move.location_dest_id.usage != 'production'):
                raise ValidationError(_('Kommissionierbewegung ist nicht eindeutig zugeordnet.'))
            quantity = move.picking_id._sab_move_quantity_in_requirement_uom(move, requirement)
            if not isfinite(quantity) or quantity <= 0:
                raise ValidationError(_('Ungültige gebuchte Materialmenge.'))
            quantities[requirement.id] += quantity
            matching = issues.filtered(lambda row: row.odoo_stock_move_id == move)
            if (len(matching) != 1 or matching.odoo_bridge_event != 'commission_issue'
                    or matching.purchase_requirement_id != requirement or matching.odoo_product_id != move.product_id
                    or matching.project_id != self.project_id or matching.unit != requirement.unit
                    or not isfinite(matching.quantity) or abs(matching.quantity - quantity) > 0.000500001):
                review = True
            if native_supported and not move.is_out:
                native_valued = False
        if len(issues) != len(done) or set(issues.odoo_stock_move_id.ids) != set(done.ids):
            review = True
        for requirement in requirements:
            quantity = quantities[requirement.id]
            if (not isfinite(quantity) or not isfinite(requirement.commissioned_quantity)
                    or abs(quantity - requirement.commissioned_quantity) > 0.000500001
                    or (requirement.state == 'cancel' and quantity > 0)):
                review = True
        pending_ids = [row.id for row in required
            if row.bom_id.state != 'released' or row.bom_id.purchase_release_state != 'released'
            or quantities[row.id] + 0.000500001 < row.quantity]
        if any(not isfinite(row.quantity) or row.quantity <= 0 for row in required):
            review = True
        confirmed = entries.filtered(lambda entry: entry.state == 'confirmed')
        labor = _confirmed_labor_cost(entry._sab_labor_cost_values() for entry in confirmed)
        hours = _sum_nonnegative(confirmed.mapped('hours'))
        ledger = _sum_nonnegative(issues.mapped('total_value')) if done and not review else None
        native = _sum_nonnegative(done.mapped('value')) if native_valued and not review else None
        return {'required': len(required), 'open': len(pending_ids), 'pending_ids': pending_ids,
                'moves': len(done),
                'confirmed': len(confirmed), 'draft': len(entries - confirmed), 'hours': hours,
                'labor': labor, 'ledger': ledger, 'native': native, 'review': review,
                'coverage': coverage_rows, 'source_review': source_review}

    @api.depends_context('uid', 'company')
    @api.depends('bom_id', 'state', 'step_ids')
    def _compute_sab_production_cost_overview(self):
        for production in self:
            production.sab_production_cost_overview = False
            if not production.bom_id or production.bom_id.bom_scope != 'cabinet' or not production.id:
                continue
            try:
                data = production._sab_production_cost_review()
                currency = production.order_id.company_id.currency_id
                unknown = _('nicht nachgewiesen')
                def amount(value):
                    return currency.format(value) if value is not None else unknown
                status = _('Gebuchte Teilwerte; keine vollständige Herstellkostenfreigabe.')
                if data['review']:
                    status = _('Prüfung erforderlich: Materialmengen oder Bewegungszuordnungen sind nicht eindeutig.')
                elif data['coverage'] or not data['required'] or data['open'] or not data['confirmed'] or data['draft'] or data['native'] is None or data['labor'] is None:
                    status = _('Noch nicht vollständig: Materialbereitstellung, native Bewertung oder Zeitbuchungen prüfen.')
                rows = [status,
                        _('Materialbedarf: %(total)s Positionen, davon %(open)s noch nicht vollständig kommissioniert; %(moves)s gebuchte native Bewegungen.') % dict(total=data['required'], open=data['open'], moves=data['moves']),
                        _('Materialwert laut nativen Lagerbewegungen: %s') % amount(data['native']),
                        _('Materialwert laut SAB-P-Lagerjournal (Vergleich, nicht zusätzlich): %s') % amount(data['ledger']),
                        _('Gebuchte Fertigungszeit: %(hours).2f h / %(count)s Buchungen; %(draft)s offene Zeitbuchungen.') % dict(hours=data['hours'], count=data['confirmed'], draft=data['draft']),
                        _('Lohnkosten laut gebuchten Zeiten: %s') % (amount(data['labor']) if data['confirmed'] else unknown)]
                if data['confirmed'] and data['labor'] is None:
                    rows.append(_('Lohnkosten nicht nachgewiesen: Mindestens eine gebuchte Zeit hat keinen positiven, gültigen Kostensatz oder Kostenbetrag. Stunden bleiben gebucht; Kostennachweis vor Einlagerung klären.'))
                if data.get('source_review'):
                    rows.append(_('Materialherkunft prüfen: Einkaufsbedarf ist nicht eindeutig einer verpflichtenden Einzelstücklistenposition dieses Verteilers zugeordnet. Keine vollständige Herstellkostenfreigabe.'))
                if data['coverage']:
                    rows.append(_('Stückliste / Einkaufsbedarf: %s Artikel-/Einheitengruppen weichen ab. Keine vollständige Materialdeckung nachgewiesen.') % len(data['coverage']))
                    for item in data['coverage'][:10]:
                        rows.append(_('%(product)s: Stückliste %(source)g %(unit)s / Einkaufsbedarf %(demand)g %(unit)s') % item)
                    if len(data['coverage']) > 10:
                        rows.append(_('Weitere Abweichungen: %s. Aktuelle Stückliste und Materialbereitstellung prüfen.') % (len(data['coverage']) - 10))
                if data['native'] is not None and data['ledger'] is not None:
                    rows.append(_('Bewertungsdifferenz nativ minus SAB-P (nur Vergleich): %s') % amount(data['native'] - data['ledger']))
                if data['native'] is not None and data['confirmed'] and data['labor'] is not None:
                    rows.append(_('Gebuchte direkte Teilkosten (nativer Materialwert + Lohn): %s') % amount(data['native'] + data['labor']))
                rows.append(production._sab_finished_cost_reconciliation_text())
                rows.append(_('Nicht enthalten: nicht zugeordnete Projektzeiten, weitere Herstellkosten und Gemeinkosten. Keine Einlagerung oder Finanzbuchung.'))
                production.sab_production_cost_overview = '\n'.join(rows)
            except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                production.sab_production_cost_overview = _('Ist-Kosten nicht eindeutig oder nicht vollständig lesbar. Keine Nullpreisannahme.')

    def action_sab_view_dispatch_time_entries(self):
        order = self._sab_check_dispatch_navigation()
        self.env['sab.time.entry'].check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Zeitbuchungen – %s') % self.display_name,
                'res_model': 'sab.time.entry', 'view_mode': 'list,form', 'target': 'current',
                'views': [(self.env.ref('sab_project.view_sab_production_time_readonly_list').id, 'list'), (False, 'form')],
                'domain': [('production_order_id', '=', self.id), ('project_id', '=', self.project_id.id)],
                'context': {'allowed_company_ids': [order.company_id.id], 'create': False, 'edit': False, 'delete': False}}
