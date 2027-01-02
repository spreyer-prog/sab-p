"""Cabinet-level booking status. Physical release remains a separate decision."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.misc import formatLang

from .sab_production_dispatch import dispatch_state
from .sab_cabinet_delivery import (
    _cabinet_selection_totals, _has_unlinked_customer_delivery, _cabinet_stock_route_jobs,
    _cabinet_delivery_type_eligible, _cabinet_delivery_route_snapshot,
)


_BOOKING = dict(compute='_compute_sab_dispatch_booking', compute_sudo=False,
                groups='project.group_project_manager')


class DispatchBooking(models.Model):
    _inherit = 'sab.production.order'

    sab_booking_material = fields.Char(string='Entnahmen', **_BOOKING)
    sab_booking_time = fields.Char(string='Ist-Zeit', **_BOOKING)
    sab_booking_output = fields.Char(string='Lieferschein', **_BOOKING)
    sab_booking_route = fields.Char(string='Lieferweg', **_BOOKING)
    sab_booking_delivery_quantities = fields.Char(string='Liefermengen', **_BOOKING)
    sab_booking_note = fields.Text(string='Buchungsstand', **_BOOKING)
    sab_booking_warehouse = fields.Boolean(**_BOOKING)
    sab_booking_editable = fields.Boolean(**_BOOKING)
    sab_booking_needs_material = fields.Boolean(**_BOOKING)
    sab_booking_needs_time = fields.Boolean(**_BOOKING)
    sab_booking_can_store = fields.Boolean(**_BOOKING)

    def _sab_dispatch_booking_closed(self):
        # Existence only. Do not expose stock records to users without warehouse rights.
        self.ensure_one()
        Move = self.env['stock.move'].sudo()
        if Move.search_count([('sab_finished_production_id', '=', self.id)], limit=1):
            return _('Einlagerungsbeleg vorhanden')
        if Move.search_count([('sab_dispatch_production_id', '=', self.id),
                              ('state', '!=', 'cancel'),
                              '|', ('picking_id.sab_direct_dispatch', '=', False),
                              ('state', '!=', 'draft')], limit=1):
            return _('Lieferbeleg vorhanden')
        return False

    def _sab_check_dispatch_booking(self):
        self.ensure_one()
        if not self.env.user.has_group('project.group_project_manager'):
            raise AccessError(_('Nur die Projektleitung darf Buchungen aus der Freigabe nachholen.'))
        self.check_access('read')
        self.check_access('write')
        for record in (self.order_id, self.project_id, self.bom_id, self.bom_id.cabinet_line_id, self.step_ids):
            record.check_access('read')
        if not self.project_id.active or dispatch_state(self) not in ('ready', 'released'):
            raise ValidationError(_('Nur abgeschlossene Verteiler eines aktiven Projekts der aktuellen Firma sind zulässig.'))
        closed = self._sab_dispatch_booking_closed()
        if closed:
            raise ValidationError(_('%s. Nachbuchung gesperrt. Bitte Belege prüfen.') % closed)
        return self.order_id

    def _sab_lock_dispatch_booking(self):
        self._sab_check_dispatch_booking()
        self.env.flush_all()
        self._sab_lock_dispatch_step_parent()
        self.env.invalidate_all(flush=False)
        return self._sab_check_dispatch_booking()

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('sab_dispatch_state', 'project_id.active', 'sab_finished_output_move_id',
                 'order_id.warehouse_id.delivery_steps', 'order_id.warehouse_id.out_type_id.active',
                 'order_id.warehouse_id.out_type_id.default_location_src_id',
                 'bom_id.sab_source_package_ids.purchase_requirement_ids.stock_movement_ids.quantity',
                 'bom_id.sab_source_package_ids.purchase_requirement_ids.state',
                 'bom_id.sab_source_package_ids.purchase_release_state',
                 'sab_dispatch_history_move_ids.state', 'sab_dispatch_history_move_ids.product_uom_qty',
                 'sab_dispatch_history_move_ids.quantity', 'sab_dispatch_history_move_ids.origin_returned_move_id',
                 'sab_dispatch_history_move_ids.returned_move_ids.state', 'sab_dispatch_history_move_ids.picking_id.state',
                 'sab_dispatch_history_move_ids.picking_id.sab_direct_dispatch',
                 'sab_dispatch_history_move_ids.picking_id.sab_dispatch_booked_at',
                 'sab_dispatch_history_move_ids.picking_id.sab_dispatch_booked_by_id')
    def _compute_sab_dispatch_booking(self):
        warehouse = (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                     or self.env.user.has_group('sab_project.group_sab_warehouse'))
        for job in self:
            job.sab_booking_warehouse = warehouse
            job.sab_booking_material = job.sab_booking_time = job.sab_booking_output = False
            job.sab_booking_note = False
            job.sab_booking_route = False
            job.sab_booking_delivery_quantities = False
            job.sab_booking_editable = job.sab_booking_can_store = False
            job.sab_booking_needs_material = job.sab_booking_needs_time = False
            if not job.id or job.sab_dispatch_state not in ('ready', 'released'):
                continue
            try:
                job._sab_read_dispatch_bookings()
            except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                job.sab_booking_material = _('Prüfen')
                job.sab_booking_time = _('Prüfen')
                job.sab_booking_editable = job.sab_booking_can_store = False
                job.sab_booking_needs_material = job.sab_booking_needs_time = False
                job.sab_booking_note = _('Buchungsnachweise oder Zugriffsrechte prüfen. Keine automatische Buchung.')
            # Delivery evidence is independent of the cost and time review.
            if job.sab_can_open_dispatch and job.project_id.active:
                try:
                    status, quantities, route = job._sab_dispatch_document_details()
                    job.sab_booking_output = status
                    job.sab_booking_delivery_quantities = quantities
                    job.sab_booking_route = route
                except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                    job.sab_booking_output = _('Belege prüfen')
                    job.sab_booking_delivery_quantities = False
                    job.sab_booking_route = False
                    job.sab_booking_editable = job.sab_booking_can_store = False

    def _sab_read_dispatch_bookings(self):
        self.ensure_one()
        if not self.project_id.active:
            self.sab_booking_note = _('Projekt archiviert')
            return
        closed = self._sab_dispatch_booking_closed()
        entries = self.env['sab.time.entry'].sudo().search([
            ('production_order_id', '=', self.id)]).with_env(self.env)
        entries.check_access('read')
        if any(entry.project_id != self.project_id or entry.production_step_id not in self.step_ids
               for entry in entries):
            raise ValidationError(_('Zeitbuchungsherkunft ist nicht eindeutig.'))
        confirmed = entries.filtered(lambda e: e.state == 'confirmed')
        drafts = len(entries - confirmed)
        hours = formatLang(self.env, sum(confirmed.mapped('hours')), digits=2)
        time = _('%s h') % hours if confirmed else _('Fehlt')
        if drafts:
            time = _('%s Entwurf') % drafts if drafts == 1 else _('%s Entwürfe') % drafts
            if confirmed:
                time = _('%(hours)s h + %(open)s') % {'hours': hours, 'open': time}
        self.sab_booking_time = time
        self.sab_booking_editable = not closed and self.has_access('write')
        self.sab_booking_needs_time = not confirmed or bool(drafts)
        self.sab_booking_output = closed or _('Offen')
        notes = []
        if drafts:
            notes.append((_('Ist-Zeit · %s. Entwürfe prüfen.') if closed else
                          _('Ist-Zeit · %s. Entwürfe prüfen und buchen.')) % time)
        elif not confirmed:
            notes.append(_('Ist-Zeit fehlt. Nachweis prüfen.') if closed else
                         _('Ist-Zeit fehlt. Tatsächliche Stunden einem erledigten Arbeitsschritt zuordnen.'))
        else:
            notes.append(_('Ist-Zeit · %s gebucht. Vollständigkeit prüfen.') % time)

        if not self.sab_can_open_dispatch:
            self.sab_booking_material = _('Lagerzugriff fehlt')
            notes.insert(0, _('Material vom Lager prüfen lassen.'))
        else:
            data = self._sab_production_cost_review()
            if data['review'] or data['coverage'] or not data['required']:
                self.sab_booking_material = _('Bedarf prüfen')
                notes.insert(0, _('Stückliste, Einkaufsbedarf und Lagerbewegungen abgleichen.'))
            elif data['open']:
                self.sab_booking_material = _('%(open)s von %(total)s offen') % dict(
                    open=data['open'], total=data['required'])
                self.sab_booking_needs_material = True
                notes.insert(0, (_('Materialentnahmen · %s. Nachweis prüfen.') if closed else
                                 _('Materialentnahmen · %s. Nur tatsächlich entnommene Mengen buchen.')) %
                             self.sab_booking_material)
            elif not data['moves'] or data['native'] is None:
                self.sab_booking_material = _('Bewertung prüfen')
                notes.insert(0, _('Bewertung der gebuchten Lagerbewegungen prüfen.'))
            else:
                self.sab_booking_material = _('Gebucht')
                notes.insert(0, _('Material vollständig entnommen und bewertet.'))
                self.sab_booking_can_store = not closed and not self.sab_booking_needs_time
        if closed:
            notes.insert(0, _('%s. Nachbuchung gesperrt; vorhandene Nachweise nur prüfen.') % closed)
        else:
            notes.append(_('Lieferschein ohne Einlagerung. Die tatsächliche Auslieferung separat bestätigen.'))
        self.sab_booking_note = '\n'.join(notes)

    def _sab_dispatch_document_details(self):
        self.ensure_one()
        if self.sab_dispatch_state == 'ready':
            return _('Freigabe fehlt'), False, False
        moves = self.env['stock.move'].sudo().search([
            ('sab_dispatch_production_id', '=', self.id)]).with_env(self.env)
        moves.check_access('read')
        approved, reserved, delivered, remaining, review = _cabinet_selection_totals(self, moves, 'released')
        if review or not approved or _has_unlinked_customer_delivery(self.env, self.order_id):
            return _('Belege prüfen'), False, _('Lieferweg prüfen')
        stocked = bool(_cabinet_stock_route_jobs(self, moves))
        direct = bool(moves.filtered(lambda move: move.state != 'cancel' and move.picking_id.sab_direct_dispatch))
        if stocked and direct:
            return _('Belege prüfen'), False, _('Lieferweg prüfen')
        eligible = _cabinet_delivery_type_eligible(self.order_id.warehouse_id.out_type_id, self.order_id.company_id)
        route, _direct_qty = _cabinet_delivery_route_snapshot(
            'released', stocked, direct, approved, remaining, False, eligible)
        route_blocked = not stocked and not eligible and bool(remaining)
        quantities = (_('%(delivered)s/%(approved)s geliefert · %(reserved)s vorbereitet · %(open)s offen (Lieferweg prüfen)')
                      if route_blocked else _('%(delivered)s/%(approved)s geliefert · %(reserved)s vorbereitet · %(open)s auswählbar')) % {
            'delivered': delivered, 'approved': approved, 'reserved': reserved, 'open': remaining}
        if moves.filtered(lambda m: m.origin_returned_move_id and m.state not in ('done', 'cancel')):
            return _('Rücknahme offen'), quantities, route
        if reserved:
            return (_('Teillieferung / Entwurf') if delivered else _('Entwurf')), quantities, route
        if route_blocked:
            return _('Lieferweg prüfen'), quantities, route
        if delivered:
            return (_('Teillieferung') if remaining else _('Geliefert')), quantities, route
        return (_('Erstellen') if remaining else _('Belege prüfen')), quantities, route

    def _sab_dispatch_document_summary(self):
        return self._sab_dispatch_document_details()[:2]

    def _sab_dispatch_document_status(self):
        return self._sab_dispatch_document_summary()[0]

    def action_sab_dispatch_document(self):
        """Open an existing note, or create one draft for the selected released cabinets."""
        if not self or len(self.ids) != len(set(self.ids)):
            raise ValidationError(_('Bitte jeden freigegebenen Verteiler genau einmal auswählen.'))
        order = self[0]._sab_check_dispatch_navigation()
        for job in self:
            if job._sab_check_dispatch_navigation() != order or dispatch_state(job) != 'released':
                raise ValidationError(_('Bitte nur zur Auslieferung freigegebene Verteiler desselben Auftrags auswählen.'))
        moves = self.env['stock.move'].sudo().search([
            ('sab_dispatch_production_id', 'in', self.ids), ('state', '!=', 'cancel')]).with_env(self.env)
        moves.check_access('read')
        opened = moves.filtered(lambda m: m.state != 'done')
        if opened:
            if len(opened.picking_id) == 1 and opened.sab_dispatch_production_id == self:
                return opened.picking_id._sab_open_cabinet_picking(opened.picking_id)
            raise ValidationError(_('Für einen Teil der Auswahl gibt es bereits Entwürfe. Bitte die Belege einzeln öffnen.'))
        if moves:
            by_job = moves.grouped('sab_dispatch_production_id')
            if all(job in by_job and _cabinet_selection_totals(job, by_job[job], 'released')[3:] == (0, False)
                   for job in self):
                if len(moves.picking_id) == 1:
                    return moves.picking_id._sab_open_cabinet_picking(moves.picking_id)
                return (self.action_sab_view_dispatch_documents() if len(self) == 1
                        else order.action_sab_view_order_cabinet_documents())
        # Preserve the stock path for actual inventory and historic stock deliveries.
        stocked = _cabinet_stock_route_jobs(self, moves)
        if stocked and stocked != self:
            raise ValidationError(_('Eingelagerte und direkt gelieferte Verteiler bitte getrennt auswählen.'))
        if stocked:
            return (self.action_sab_prepare_cabinet_delivery() if len(self) == 1
                    else self.action_sab_prepare_selected_cabinets())
        if len(self) > 1 or any(job.sab_dispatch_approved_quantity > 1 for job in self):
            return self.action_sab_prepare_direct_delivery_quantities()
        return self.action_sab_direct_delivery()


class ProjectDispatchSelection(models.Model):
    _inherit = 'project.project'

    def action_sab_choose_dispatch(self):
        action = self.action_view_sab_dispatch_releases()
        action['name'] = _('Verteiler für Lieferschein auswählen')
        action['domain'].extend([('state', '=', 'done'), ('sab_dispatch_approved_at', '!=', False)])
        return action


class OrderDispatchSelection(models.Model):
    _inherit = 'sale.order'

    def action_sab_choose_dispatch(self):
        self.ensure_one()
        self.check_access('read')
        order = self._sab_checked_delivery_origin() if self.sab_purchase_ntg_review else self
        if not order.sab_can_create_order_cabinet_delivery:
            raise ValidationError(_('Bitte einen beauftragten SAB-P-Auftrag der aktuellen Firma öffnen.'))
        action = order.sab_project_id.action_sab_choose_dispatch()
        action['domain'].append(('order_id', '=', order.id))
        action['name'] = _('Lieferschein · %s') % order.name
        return action
