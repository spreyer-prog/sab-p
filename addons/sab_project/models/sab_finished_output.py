"""One native finished-cabinet output per production, without re-consuming components."""
from contextvars import ContextVar
from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from psycopg2.errors import LockNotAvailable

from .sab_production_dispatch import dispatch_quantity, dispatch_state, dispatch_scope, lock_dispatch_rows
from .sab_cabinet_delivery import _cabinet_delivery_type_eligible, _cabinet_stock_readiness_rows

_OUTPUT_CATEGORY_DOMAIN = [('property_cost_method', 'in', ['fifo', 'average'])]
_OUTPUT = ContextVar('sab_finished_output_scope', default=None)
_EVIDENCE = frozenset({'sab_finished_production_id', 'sab_finished_value',
                       'sab_finished_value_note', 'sab_finished_booked_by_id', 'sab_finished_cost_breakdown'})
_STRUCTURE = frozenset({'product_id', 'product_uom', 'product_uom_qty', 'quantity', 'picked',
                       'location_id', 'location_dest_id', 'location_final_id', 'company_id',
                       'picking_id', 'picking_type_id', 'move_line_ids', 'state', 'is_inventory',
                       'origin_returned_move_id', 'move_orig_ids', 'move_dest_ids', 'scrapped',
                       'rule_id', 'procure_method', 'value_manual'})


def _output_allowed(env, production_id):
    return _OUTPUT.get() == (env.cr, env.uid, production_id)


def _validated_value(value, reason, currency, known_direct):
    if (not isfinite(value) or value <= 0 or not (reason or '').strip()
            or not isfinite(known_direct) or known_direct < 0
            or currency.compare_amounts(value, known_direct) < 0):
        raise ValidationError(_('Herstellwert mit Beleggrund angeben; er darf nachgewiesene direkte Kosten nicht unterschreiten.'))
    return currency.round(value)


def _output_direct_cost(native, ledger, labor, currency):
    """Never turn missing or conflicting native valuation into zero manufacturing cost."""
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (native, ledger, labor)):
        raise ValidationError(_('Material- oder Lohnkostennachweis fehlt oder ist ungültig.'))
    if currency.is_zero(native) and not currency.is_zero(ledger):
        raise ValidationError(_('Native Materialbewertung ist null, obwohl das SAB-P-Lagerjournal einen Wert nachweist. Bewertung vor Einlagerung klären.'))
    total = native + labor
    if not isfinite(total):
        raise ValidationError(_('Ungültige Summe der gebuchten Direktkosten.'))
    return total


def _reviewed_output_costs(direct, reviewed, auxiliary, other, currency):
    """Only add explicitly reviewed costs not already in native issues or time."""
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (direct, reviewed, auxiliary, other)):
        raise ValidationError(_('Herstellkosten müssen endlich und nicht negativ sein.'))
    if currency.compare_amounts(direct, reviewed):
        raise ValidationError(_('Material- oder Lohnkosten wurden geändert. Kosten neu prüfen.'))
    amounts = [currency.round(value) for value in (direct, auxiliary, other)]
    total = sum(amounts)
    if not isfinite(total) or total <= 0:
        raise ValidationError(_('Ein positiver nachgewiesener Herstellwert ist erforderlich.'))
    return {'version': 1, 'direct': amounts[0], 'auxiliary': amounts[1],
            'other': amounts[2], 'total': currency.round(total)}


def _read_reviewed_output_costs(snapshot, value, currency):
    """Old or inconsistent postings have no separate confirmed cost evidence."""
    if not isinstance(snapshot, dict) or snapshot.get('version') != 1:
        return None
    keys = ('direct', 'auxiliary', 'other', 'total')
    if any(type(snapshot.get(key)) not in (int, float)
           or not isfinite(snapshot[key]) or snapshot[key] < 0 for key in keys):
        return None
    summed = sum(snapshot[key] for key in keys[:3])
    if (not isfinite(summed) or not isfinite(value) or value <= 0
            or currency.compare_amounts(summed, snapshot['total'])
            or currency.compare_amounts(value, snapshot['total'])):
        return None
    return snapshot


def _finished_cost_delta(booked, current, currency):
    """Compare independently rounded, nonnegative direct-cost evidence."""
    if any(type(value) not in (int, float) or not isfinite(value) or value < 0
           for value in (booked, current)):
        return None
    delta = currency.round(current) - currency.round(booked)
    if not isfinite(delta):
        return None
    return currency.round(delta)


def _finished_cost_reconciliation_text(data, currency):
    status = data['status']
    if status == 'not_booked':
        return _('Kein Einlagerungsbeleg')
    if status == 'legacy':
        return _('Einlagerungsbeleg ohne vergleichbare Direktkostenaufteilung')
    if status == 'current_missing':
        return _('Direktkosten bei Einlagerung: %s; aktueller Kostennachweis nicht vollständig') % currency.format(data['booked'])
    if status not in ('matched', 'changed'):
        return _('Einlagerungsnachweis nicht eindeutig oder nicht lesbar')
    return _('%(status)s: bei Einlagerung %(booked)s / aktuell %(current)s / Abweichung %(delta)s') % {
        'status': _('Direktkosten unverändert') if status == 'matched' else _('Direktkosten seit Einlagerung geändert – Kostenklärung erforderlich'),
        'booked': currency.format(data['booked']), 'current': currency.format(data['current']),
        'delta': currency.format(data['delta']),
    }


class NativeFinishedOutput(models.Model):
    _inherit = 'stock.move'

    sab_finished_production_id = fields.Many2one('sab.production.order', string='SAB-P Fertigprodukteinlagerung',
        readonly=True, copy=False, index=True, ondelete='restrict')
    sab_finished_value = fields.Monetary(string='Bestätigter Herstellwert', currency_field='company_currency_id',
        readonly=True, copy=False)
    sab_finished_value_note = fields.Text(string='Herstellwertnachweis', readonly=True, copy=False)
    sab_finished_cost_breakdown = fields.Json(string='Bestätigte Herstellkostenaufteilung', readonly=True, copy=False)
    sab_finished_booked_by_id = fields.Many2one('res.users', readonly=True, copy=False, ondelete='restrict')

    _sab_unique_finished_output = models.Constraint('UNIQUE(sab_finished_production_id)',
        'Für diesen Fertigungsauftrag existiert bereits eine Fertigprodukteinlagerung.')

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(list(_EVIDENCE))
        for vals in vals_list:
            pid = vals.get('sab_finished_production_id', defaults.get('sab_finished_production_id'))
            if (pid or _EVIDENCE.intersection(vals) or any(defaults.get(key) for key in _EVIDENCE)):
                if not pid or not _output_allowed(self.env, pid):
                    raise AccessError(_('Fertigprodukte ausschließlich über die SAB-P Fertigung einlagern.'))
        return super().create(vals_list)

    def write(self, vals):
        if _EVIDENCE.intersection(vals):
            raise AccessError(_('Der Nachweis der Fertigprodukteinlagerung ist unveränderlich.'))
        for move in self.filtered('sab_finished_production_id'):
            if _STRUCTURE.intersection(vals) and not _output_allowed(self.env, move.sab_finished_production_id.id):
                raise AccessError(_('Gebuchte Fertigprodukteinlagerung nicht direkt ändern.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered('sab_finished_production_id'):
            raise AccessError(_('Fertigprodukteinlagerung nicht löschen.'))
        return super().unlink()

    def copy_data(self, default=None):
        if self.filtered('sab_finished_production_id'):
            raise AccessError(_('Fertigprodukteinlagerung nicht kopieren.'))
        return super().copy_data(default)

    def _action_done(self, *args, **kwargs):
        if any(not _output_allowed(self.env, move.sab_finished_production_id.id)
               for move in self.filtered('sab_finished_production_id')):
            raise AccessError(_('Fertigprodukte ausschließlich über die SAB-P Fertigung einlagern.'))
        return super()._action_done(*args, **kwargs)

    def _skip_push(self):
        self.ensure_one()
        return bool(self.sab_finished_production_id) or super()._skip_push()

    def _get_value_from_production(self, quantity, at_date=None):
        self.ensure_one()
        if not self.sab_finished_production_id:
            return super()._get_value_from_production(quantity, at_date=at_date)
        total_qty = dispatch_quantity(self.product_uom_qty)
        if not total_qty or not isfinite(quantity) or quantity < 0 or quantity > total_qty:
            raise ValidationError(_('Unzulässige Wertmenge der Fertigprodukteinlagerung.'))
        if not isfinite(self.sab_finished_value) or self.sab_finished_value <= 0:
            raise ValidationError(_('Fertigprodukt hat keinen bestätigten Herstellwert.'))
        return {'value': self.sab_finished_value * quantity / total_qty, 'quantity': quantity,
                'description': _('SAB-P bestätigter Herstellwert der Fertigprodukteinlagerung')}


class NativeFinishedOutputLine(models.Model):
    _inherit = 'stock.move.line'

    def _sab_check_finished_output_lines(self, moves):
        if any(not _output_allowed(self.env, move.sab_finished_production_id.id)
               for move in moves.filtered('sab_finished_production_id')):
            raise AccessError(_('Gebuchte Fertigprodukteinlagerung nicht direkt ändern.'))

    @api.model_create_multi
    def create(self, vals_list):
        default_move = self.default_get(['move_id']).get('move_id')
        self._sab_check_finished_output_lines(self.env['stock.move'].browse(
            [mid for vals in vals_list if (mid := vals.get('move_id', default_move))]))
        return super().create(vals_list)

    def write(self, vals):
        moves = self.move_id | self.env['stock.move'].browse(vals.get('move_id') or [])
        self._sab_check_finished_output_lines(moves)
        return super().write(vals)

    def unlink(self):
        self._sab_check_finished_output_lines(self.move_id)
        return super().unlink()


class ProductionFinishedOutput(models.Model):
    _inherit = 'sab.production.order'

    sab_dispatch_history_move_ids = fields.One2many('stock.move', 'sab_dispatch_production_id',
        string='Verknüpfte Lieferbewegungen', readonly=True, copy=False, groups='stock.group_stock_user')

    sab_can_manage_finished_output = fields.Boolean(compute='_compute_sab_finished_output',
        compute_sudo=False, groups='project.group_project_manager')
    sab_can_open_finished_output = fields.Boolean(compute='_compute_sab_finished_output',
        compute_sudo=False, groups='project.group_project_manager')
    sab_finished_output_move_id = fields.Many2one('stock.move', compute='_compute_sab_finished_output',
        string='Fertigprodukteinlagerung', compute_sudo=False, groups='project.group_project_manager')
    sab_finished_output_status = fields.Char(compute='_compute_sab_finished_output',
        string='Einlagerungsstatus', compute_sudo=False, groups='project.group_project_manager')

    def _sab_finished_output_move(self):
        self.ensure_one()
        self.check_access('read')
        result = self.env['stock.move'].sudo().search([('sab_finished_production_id', '=', self.id)]).with_env(self.env)
        result.check_access('read')
        return result

    def _sab_finished_output_has_delivery(self):
        self.ensure_one()
        return bool(self.env['stock.move'].sudo().search_count([
            ('sab_dispatch_production_id', '=', self.id), ('state', '!=', 'cancel')], limit=1))

    @api.depends_context('uid', 'company')
    @api.depends('state', 'bom_id', 'finished_at', 'sab_dispatch_state', 'sab_dispatch_history_move_ids.state')
    def _compute_sab_finished_output(self):
        for production in self:
            production.sab_can_manage_finished_output = bool(
                self.env.user.has_group('project.group_project_manager')
                and self.env.user.has_group('stock.group_stock_manager'))
            production.sab_can_open_finished_output = False
            production.sab_finished_output_move_id = False
            production.sab_finished_output_status = False
            if (not production.id or production.bom_id.bom_scope != 'cabinet'
                    or not self.env.user.has_group('stock.group_stock_user')):
                continue
            try:
                move = production._sab_finished_output_move()
                production.sab_finished_output_move_id = move
                if move:
                    production.sab_finished_output_status = _('Eingelagert') if move.state == 'done' else _('Buchung prüfen')
                elif production.state == 'done' and dispatch_state(production) in ('ready', 'released'):
                    if production._sab_finished_output_has_delivery():
                        production.sab_finished_output_status = _('Lieferbeleg vorhanden – keine nachträgliche Einlagerung')
                    else:
                        production.sab_finished_output_status = _('Noch nicht eingelagert – Direktlieferung oder Einlagerung möglich')
                        production.sab_can_open_finished_output = production.sab_can_manage_finished_output
            except AccessError:
                production.sab_finished_output_status = _('Einlagerungsnachweis nicht lesbar')

    def _sab_check_finished_output_role(self):
        self.ensure_one()
        if not (self.env.user.has_group('project.group_project_manager')
                and self.env.user.has_group('stock.group_stock_manager')):
            raise AccessError(_('Projektleitung und Lagerverwaltung sind für diese Einlagerung erforderlich.'))
        self.check_access('write')
        return self._sab_check_dispatch_navigation()

    def action_sab_finish_and_open_output(self):
        self.ensure_one()
        self._sab_check_finished_output_role()
        self.action_mark_done()
        return self.action_sab_open_finished_output()

    def action_sab_open_finished_output(self):
        self.ensure_one()
        self._sab_check_finished_output_role()
        move = self._sab_finished_output_move()
        if move:
            return self.action_sab_view_finished_output()
        if dispatch_state(self) not in ('ready', 'released'):
            raise ValidationError(_('Nur vollständig fertiggestellte Verteiler können eingelagert werden.'))
        if self._sab_finished_output_has_delivery():
            raise ValidationError(_('Es existieren bereits Lieferbelege. Keine nachträgliche Einlagerung ohne gesonderte Prüfung.'))
        return {'type': 'ir.actions.act_window', 'name': _('Fertigprodukt einlagern'),
                'res_model': 'sab.finished.output.wizard', 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_finished_output_wizard_form').id, 'form')],
                'context': {'default_production_id': self.id}, 'target': 'new'}

    def action_sab_view_finished_output(self):
        self.ensure_one()
        self._sab_check_dispatch_navigation()
        move = self._sab_finished_output_move()
        if not move:
            raise ValidationError(_('Noch keine Fertigprodukteinlagerung vorhanden.'))
        return {'type': 'ir.actions.act_window', 'name': _('Fertigprodukteinlagerung'),
                'res_model': 'stock.move', 'view_mode': 'list',
                'views': [(self.env.ref('sab_project.view_sab_finished_output_move_list').id, 'list')],
                'domain': [('id', '=', move.id)],
                'context': {'create': False, 'edit': False, 'delete': False}}

    def _sab_finished_output_material_source(self):
        self.ensure_one()
        data = self._sab_production_cost_review()
        if (data['review'] or data['coverage'] or not data['required'] or data['open']
                or not data['moves'] or data['native'] is None):
            raise ValidationError(_('Material muss vollständig und eindeutig kommissioniert und nativ bewertet sein.'))
        if data['draft'] or not data['confirmed']:
            raise ValidationError(_('Vor Einlagerung die tatsächlichen Fertigungszeiten vollständig buchen.'))
        if data['labor'] is None:
            raise ValidationError(_('Lohnkosten nicht nachgewiesen: Gebuchte Zeiten ohne positiven gültigen Kostensatz oder Kostenbetrag vor Einlagerung klären.'))
        moves = self.env['stock.move'].sudo().search([
            ('sab_source_cabinet_bom_id', '=', self.bom_id.id),
            ('picking_id.sab_is_suite_commissioning', '=', True), ('state', '=', 'done'),
        ]).with_env(self.env)
        moves.check_access('read')
        source = moves.location_dest_id
        if (len(moves) != data['moves'] or len(source) != 1 or source.usage != 'production'
                or (source.company_id and source.company_id != self.order_id.company_id)):
            raise ValidationError(_('Eindeutiger Produktionslagerort der gebuchten Materialentnahmen fehlt.'))
        return source, _output_direct_cost(data['native'], data['ledger'], data['labor'],
                                           self.order_id.company_id.currency_id)

    def _sab_finished_cost_reconciliation(self):
        """Read the immutable booked direct costs against the current complete evidence."""
        self.ensure_one()
        result = dict(status='unknown', booked=None, current=None, delta=None)
        try:
            order = self._sab_check_dispatch_navigation()
            currency = order.company_id.currency_id
            move = self._sab_finished_output_move()
            if not move:
                return dict(result, status='not_booked')
            if (len(move) != 1 or move.state != 'done' or move.company_id != order.company_id
                    or not move.sab_finished_booked_by_id or not isfinite(move.value)
                    or not isfinite(move.sab_finished_value) or move.sab_finished_value <= 0
                    or self._sab_finished_native_value(move) is None):
                return result
            snapshot = _read_reviewed_output_costs(move.sab_finished_cost_breakdown,
                                                   move.sab_finished_value, currency)
            if snapshot is None:
                return dict(result, status='legacy')
            result.update(status='current_missing', booked=snapshot['direct'])
            _source, current = self._sab_finished_output_material_source()
            delta = _finished_cost_delta(result['booked'], current, currency)
            if delta is not None:
                result.update(status='matched' if currency.is_zero(delta) else 'changed',
                              current=current, delta=delta)
        except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
            pass
        return result

    def _sab_finished_cost_reconciliation_text(self):
        self.ensure_one()
        data = self._sab_finished_cost_reconciliation()
        return _finished_cost_reconciliation_text(data, self.order_id.company_id.currency_id)

    def _sab_book_finished_output(self, category, value, reason, *, reviewed_costs=None):
        self.ensure_one()
        order = self._sab_check_finished_output_role()
        env = self.env
        env.flush_all()
        try:
            with env.cr.savepoint():
                lock_dispatch_rows(env.cr, 'sab_production_order', self.ids)
                env.invalidate_all(flush=False)
                order = self._sab_check_finished_output_role()
                existing = self._sab_finished_output_move()
                if existing:
                    if existing.state != 'done':
                        raise ValidationError(_('Vorhandenen Einlagerungsnachweis prüfen.'))
                    return existing
                bom, project, cabinet, steps = self.bom_id, self.project_id, self.bom_id.cabinet_line_id, self.step_ids
                for table, records in [('sale_order', order), ('project_project', project),
                        ('sab_project_bom', bom), ('sab_offer_calculation_line', cabinet), ('sab_production_step', steps)]:
                    records.check_access('read')
                    lock_dispatch_rows(env.cr, table, records.ids)
                env.invalidate_all(flush=False)
                if (self.order_id != order or self.project_id != project or self.bom_id != bom
                        or self.bom_id.cabinet_line_id != cabinet or self.step_ids != steps
                        or dispatch_state(self) not in ('ready', 'released')):
                    raise ValidationError(_('Fertigungsumfang nicht mehr gültig.'))
                if self._sab_finished_output_has_delivery():
                    raise ValidationError(_('Es existieren bereits Lieferbelege. Keine nachträgliche Einlagerung ohne gesonderte Prüfung.'))
                qty = dispatch_scope(self)['quantity']
                source, known_direct = self._sab_finished_output_material_source()
                company = order.company_id
                currency = company.currency_id
                breakdown = None
                if reviewed_costs is not None:
                    breakdown = _reviewed_output_costs(known_direct, *reviewed_costs, currency)
                    value = breakdown['total']
                value = _validated_value(value, reason, currency, known_direct)
                warehouse = order.warehouse_id
                if not _cabinet_delivery_type_eligible(warehouse.out_type_id, company):
                    raise ValidationError(_('Direktes Auslieferungslager des Auftrags fehlt.'))
                destination = warehouse.lot_stock_id
                for record in (source, destination, category):
                    record.check_access('read')
                if not category or category.with_company(company).property_cost_method not in ('fifo', 'average'):
                    raise ValidationError(_('Eine Fertigproduktkategorie mit FIFO oder Durchschnittskosten ist erforderlich.'))
                # The authorized output transaction generates only its own fixed
                # company-specific technical product, just like direct dispatch.
                # No general product-create permission is granted; stock booking
                # and the read check below run with the actual operator's rights.
                product = env['product.product'].with_context({},
                    allowed_company_ids=[company.id]).sudo().create({
                        'name': '%s / %s / %s' % (project.display_name, order.name, cabinet.description),
                        'default_code': 'SAB-FP-%s' % self.id, 'type': 'consu', 'is_storable': True,
                        'tracking': 'none', 'uom_id': env.ref('uom.product_uom_unit').id,
                        'company_id': company.id, 'categ_id': category.id, 'sale_ok': False,
                        'purchase_ok': False, 'sab_is_finished_switchboard': True,
                    }).with_env(env)
                product.check_access('read')
                if product.cost_method not in ('fifo', 'average'):
                    raise ValidationError(_('Produktbewertung unterstützt den bestätigten Herstellwert nicht.'))
                if product.valuation == 'real_time' and not source.valuation_account_id:
                    raise ValidationError(_('Für permanente Bewertung muss der Produktionslagerort ein Bewertungskonto besitzen.'))
                token = _OUTPUT.set((env.cr, env.uid, self.id))
                try:
                    move = env['stock.move'].with_context({}, allowed_company_ids=[company.id]).create({
                        'product_id': product.id, 'product_uom': product.uom_id.id,
                        'product_uom_qty': qty, 'company_id': company.id,
                        'location_id': source.id, 'location_dest_id': destination.id,
                        'origin': self.name, 'procure_method': 'make_to_stock',
                        'sab_finished_production_id': self.id,
                        'sab_finished_value': value, 'sab_finished_value_note': reason.strip(),
                        'sab_finished_booked_by_id': env.uid,
                        **({'sab_finished_cost_breakdown': breakdown} if breakdown else {}),
                    })
                    move._action_confirm(merge=False, create_proc=False)
                    move.quantity = qty
                    move.picked = True
                    done = move._action_done(cancel_backorder=True)
                    if (done != move or move.state != 'done' or move.quantity != qty
                            or not move.is_in or currency.compare_amounts(move.value, value)
                            or move.location_id != source or move.location_dest_id != destination
                            or move.picking_id or move.move_orig_ids or move.move_dest_ids):
                        raise ValidationError(_('Native Einlagerung oder Bewertung entspricht nicht dem bestätigten Umfang.'))
                finally:
                    _OUTPUT.reset(token)
                self.invalidate_recordset(['sab_finished_output_move_id', 'sab_finished_output_status',
                                           'sab_stored_cost_status', 'sab_can_record_stored_costs'])
                return move
        except LockNotAvailable as exc:
            raise ValidationError(_('Fertigungsauftrag wird gleichzeitig bearbeitet. Bitte neu öffnen.')) from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


class FinishedOutputWizard(models.TransientModel):
    _name = 'sab.finished.output.wizard'
    _description = 'SAB-P Fertigprodukt sicher einlagern'

    production_id = fields.Many2one('sab.production.order', required=True, readonly=True, ondelete='cascade')
    quantity = fields.Float(related='production_id.sab_dispatch_ordered_quantity', readonly=True)
    currency_id = fields.Many2one(related='production_id.order_id.company_id.currency_id', readonly=True)
    category_id = fields.Many2one('product.category', string='Fertigproduktkategorie',
                                  domain=_OUTPUT_CATEGORY_DOMAIN)
    category_missing = fields.Boolean(compute='_compute_category_missing')
    direct_value = fields.Monetary(string='Gebuchtes Material und Lohn', readonly=True, currency_field='currency_id')
    direct_known = fields.Boolean(readonly=True)
    cost_status = fields.Char(string='Kostenprüfung', readonly=True)
    followup_editable = fields.Boolean(related='production_id.sab_booking_editable', readonly=True, compute_sudo=False)
    followup_warehouse = fields.Boolean(related='production_id.sab_booking_warehouse', readonly=True, compute_sudo=False)
    auxiliary_value = fields.Monetary(string='Zusätzlicher belegter Hilfsmaterial-EK', currency_field='currency_id')
    other_value = fields.Monetary(string='Weitere zurechenbare Herstellkosten', currency_field='currency_id')
    value = fields.Monetary(string='Herstellwert gesamt', compute='_compute_value', currency_field='currency_id')
    reason = fields.Text(string='Nachweis / Begründung der zusätzlichen Kosten (auch bei null)')
    costs_confirmed = fields.Boolean(string='Zusatzkosten vollständig geprüft; keine bereits enthaltenen Kosten erneut angesetzt')
    confirmed = fields.Boolean(string='Fertigprodukte physisch fertig und noch nicht eingelagert')

    @api.model
    def _sab_has_output_category(self):
        return bool(self.env['product.category'].search(_OUTPUT_CATEGORY_DOMAIN, limit=1))

    @api.depends_context('uid', 'company')
    @api.depends('category_id')
    def _compute_category_missing(self):
        available = self._sab_has_output_category()
        for wizard in self:
            wizard.category_missing = not available and not wizard.category_id

    @api.model
    def _sab_cost_preview(self, production):
        production._sab_check_finished_output_role()
        try:
            if dispatch_state(production) not in ('ready', 'released'):
                raise ValidationError(_('Fertigungsumfang noch nicht freigegeben.'))
            if production._sab_finished_output_has_delivery():
                raise ValidationError(_('Es existieren bereits Lieferbelege. Keine nachträgliche Einlagerung ohne gesonderte Prüfung.'))
            _source, direct = production._sab_finished_output_material_source()
            if not isfinite(direct) or direct < 0:
                raise ValidationError(_('Ungültige gebuchte Direktkosten.'))
            return {'direct_value': production.order_id.company_id.currency_id.round(direct),
                    'direct_known': True, 'cost_status': _('Gebuchte Material- und Lohnkosten vollständig geprüft. Zusatzkosten separat bestätigen.')}
        except ValidationError as exc:
            return {'direct_value': 0.0, 'direct_known': False, 'cost_status': str(exc)}
        except (AccessError, ValueError, TypeError, OverflowError):
            return {'direct_value': 0.0, 'direct_known': False, 'cost_status': _('Kostenquellen nicht eindeutig oder nicht lesbar.')}

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        production = self.env['sab.production.order'].browse(values.get('production_id') or self.env.context.get('default_production_id') or []).exists()
        if production:
            preview = self._sab_cost_preview(production)
            values.update({key: value for key, value in preview.items() if key in fields_list})
        return values

    @api.depends('direct_value', 'direct_known', 'auxiliary_value', 'other_value', 'currency_id')
    def _compute_value(self):
        for wizard in self:
            wizard.value = 0.0
            if wizard.direct_known and wizard.currency_id:
                try:
                    wizard.value = _reviewed_output_costs(wizard.direct_value, wizard.direct_value,
                        wizard.auxiliary_value, wizard.other_value, wizard.currency_id)['total']
                except (ValidationError, ValueError, TypeError, OverflowError):
                    pass

    def _sab_cost_followup_production(self):
        self.ensure_one()
        self.check_access('read')
        production = self.production_id
        production._sab_check_finished_output_role()
        return production

    def action_sab_open_cost_times(self):
        return self._sab_cost_followup_production().action_sab_view_dispatch_time_entries()

    def action_sab_open_cost_material(self):
        return self._sab_cost_followup_production().action_sab_view_dispatch_material()

    def action_sab_open_cost_commissioning(self):
        return self._sab_cost_followup_production().action_sab_view_dispatch_commissioning()

    def action_sab_open_cost_material_booking(self):
        return self._sab_cost_followup_production().action_sab_dispatch_material()

    def action_sab_open_cost_time_booking(self):
        return self._sab_cost_followup_production().action_sab_dispatch_time()

    def action_refresh_costs(self):
        self.ensure_one()
        self.check_access('write')
        self.write(dict(self._sab_cost_preview(self.production_id), costs_confirmed=False, confirmed=False))
        return {'type': 'ir.actions.act_window', 'name': _('Fertigprodukt einlagern'),
                'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_finished_output_wizard_form').id, 'form')], 'target': 'new'}

    def action_book(self):
        self.ensure_one()
        self.check_access('write')
        if not self.confirmed:
            raise ValidationError(_('Physische Fertigstellung und noch fehlende Einlagerung ausdrücklich bestätigen.'))
        if not self.direct_known or not self.costs_confirmed:
            raise ValidationError(_('Gebuchte Kosten aktualisieren und zusätzliche Kosten ausdrücklich prüfen.'))
        production = self.production_id
        production._sab_book_finished_output(self.category_id, self.value, self.reason,
            reviewed_costs=(self.direct_value, self.auxiliary_value, self.other_value))
        return production.action_sab_view_finished_output()


class CabinetDeliveryFinishedOutput(models.TransientModel):
    _inherit = 'sab.cabinet.delivery.wizard'

    def _sab_select_delivery_picking_type(self, *, preserve=False):
        """Use a unique currently sufficient warehouse for native finished outputs."""
        self.ensure_one()
        selected = self.picking_type_id
        super()._sab_select_delivery_picking_type(preserve=preserve)
        # Preserve an explicit choice, including the base method's rejection
        # of a choice that is no longer eligible.
        if preserve and selected:
            return
        eligible = self._eligible_delivery_picking_types()
        if not self.order_id or not eligible:
            return
        products = self.env['product.product']
        demands = {}
        for command in self._line_commands():
            if command[0] != 0:
                continue
            row = command[2]
            quantity = dispatch_quantity(row.get('available_quantity', 0))
            if not row.get('production_id') or not quantity or row.get('review'):
                continue
            production = self.env['sab.production.order'].browse(row['production_id'])
            output = production._sab_finished_output_move()
            if not output:
                continue
            # The output proves identity, not current location. A subsequent
            # internal transfer or reservation may have changed availability.
            self.picking_type_id = False
            if (len(output) != 1 or output.state != 'done'
                    or output.company_id != self.order_id.company_id):
                return
            product = output.product_id
            if (not product or product.id in demands
                    or product not in self._eligible_finished_products(production)):
                return
            products |= product
            demands[product.id] = quantity
        if not demands:
            return
        try:
            matching = eligible.filtered(lambda picking_type: all(
                not row['shortage'] for row in _cabinet_stock_readiness_rows(
                    self.env, self.order_id.company_id,
                    picking_type.default_location_src_id, products, demands)))
        except (AccessError, ValidationError):
            # Never elevate stock-read access or turn incomplete evidence into
            # a default. Explicit selection and booking preflight remain available.
            return
        if len(matching) == 1:
            self.picking_type_id = matching

    def _eligible_finished_products(self, production):
        products = super()._eligible_finished_products(production)
        if not products or not production:
            return products
        own = production._sab_finished_output_move()
        if own:
            return products & own.product_id if own.state == 'done' else products.browse()
        outputs = self.env['stock.move'].sudo().search([
            ('sab_finished_production_id', '!=', False), ('product_id', 'in', products.ids)])
        return products - outputs.product_id.with_env(self.env)

    def _check_finished_product(self, production, product, moves):
        super()._check_finished_product(production, product, moves)
        if product not in self._eligible_finished_products(production):
            raise ValidationError(_('Fertigprodukt gehört zu einem anderen Fertigungsauftrag.'))

    def _line_commands(self):
        commands = super()._line_commands()
        for command in commands:
            if command[0] != 0 or not command[2].get('production_id'):
                continue
            production = self.env['sab.production.order'].browse(command[2]['production_id'])
            own = production._sab_finished_output_move()
            if own and own.state == 'done':
                command[2]['product_id'] = own.product_id.id
        return commands
