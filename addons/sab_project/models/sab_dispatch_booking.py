"""Cabinet-level booking status. Physical release remains a separate decision."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.tools.misc import formatLang

from .sab_production_dispatch import dispatch_state


_BOOKING = dict(compute='_compute_sab_dispatch_booking', compute_sudo=False,
                groups='project.group_project_manager')


class DispatchBooking(models.Model):
    _inherit = 'sab.production.order'

    sab_booking_material = fields.Char(string='Entnahmen', **_BOOKING)
    sab_booking_time = fields.Char(string='Ist-Zeit', **_BOOKING)
    sab_booking_output = fields.Char(string='Einlagerung', **_BOOKING)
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
                              ('state', '!=', 'cancel')], limit=1):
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
                 'bom_id.sab_source_package_ids.purchase_requirement_ids.stock_movement_ids.quantity',
                 'bom_id.sab_source_package_ids.purchase_requirement_ids.state',
                 'bom_id.sab_source_package_ids.purchase_release_state')
    def _compute_sab_dispatch_booking(self):
        warehouse = (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                     or self.env.user.has_group('sab_project.group_sab_warehouse'))
        category_missing = (self.env.user.has_group('stock.group_stock_manager')
                            and not self.env['sab.finished.output.wizard']._sab_has_output_category())
        for job in self:
            job.sab_booking_warehouse = warehouse
            job.sab_booking_material = job.sab_booking_time = job.sab_booking_output = False
            job.sab_booking_note = False
            job.sab_booking_editable = job.sab_booking_can_store = False
            job.sab_booking_needs_material = job.sab_booking_needs_time = False
            if not job.id or job.sab_dispatch_state not in ('ready', 'released'):
                continue
            try:
                job._sab_read_dispatch_bookings()
                if category_missing and job.sab_booking_editable and job.sab_can_open_dispatch:
                    job.sab_booking_output = _('Offen · Kategorie fehlt')
                    job.sab_booking_note += '\n' + _(
                        'Unter „Fertigprodukt einlagern“ eine Kategorie mit FIFO oder Durchschnittskosten einrichten.')
            except (AccessError, ValidationError, ValueError, TypeError, OverflowError):
                job.sab_booking_material = _('Prüfen')
                job.sab_booking_note = _('Buchungsnachweise oder Zugriffsrechte prüfen. Keine automatische Buchung.')
                job.sab_booking_can_store = False

    def _sab_read_dispatch_bookings(self):
        self.ensure_one()
        if not self.project_id.active:
            self.sab_booking_note = _('Projekt archiviert')
            return
        closed = self._sab_dispatch_booking_closed()
        if self.sab_finished_output_move_id:
            self.sab_booking_output = self.sab_finished_output_status
            self.sab_booking_note = self.sab_finished_output_status
            return
        entries = self.env['sab.time.entry'].sudo().search([
            ('production_order_id', '=', self.id)]).with_env(self.env)
        entries.check_access('read')
        confirmed = entries.filtered(lambda e: e.state == 'confirmed')
        drafts = len(entries - confirmed)
        hours = formatLang(self.env, sum(confirmed.mapped('hours')), digits=2)
        time = _('%s h') % hours if confirmed else _('Fehlt')
        if drafts:
            time = _('%s Entwurf') % drafts if drafts == 1 else _('%s Entwürfe') % drafts
            if confirmed:
                time = _('%(hours)s h + %(open)s') % {'hours': hours, 'open': time}
        self.sab_booking_time = time
        if closed:
            self.sab_booking_output = closed
            self.sab_booking_note = _('%s. Bestehende Belege prüfen.') % closed
            return
        self.sab_booking_editable = self.has_access('write')
        self.sab_booking_needs_time = not confirmed or bool(drafts)
        self.sab_booking_output = _('Offen')
        notes = []
        if drafts:
            notes.append(_('Ist-Zeit · %s. Entwürfe prüfen und buchen.') % time)
        elif not confirmed:
            notes.append(_('Ist-Zeit fehlt. Tatsächliche Stunden einem erledigten Arbeitsschritt zuordnen.'))
        else:
            notes.append(_('Ist-Zeit · %s gebucht. Vollständigkeit prüfen.') % time)

        if not self.sab_can_open_dispatch:
            self.sab_booking_material = _('Lagerzugriff fehlt')
            notes.insert(0, _('Material und Einlagerung vom Lager prüfen lassen.'))
        else:
            data = self._sab_production_cost_review()
            if data['review'] or data['coverage'] or not data['required']:
                self.sab_booking_material = _('Bedarf prüfen')
                notes.insert(0, _('Stückliste, Einkaufsbedarf und Lagerbewegungen abgleichen.'))
            elif data['open']:
                self.sab_booking_material = _('%(open)s von %(total)s offen') % dict(
                    open=data['open'], total=data['required'])
                self.sab_booking_needs_material = True
                notes.insert(0, _('Materialentnahmen · %s. Nur tatsächlich entnommene Mengen buchen.') %
                             self.sab_booking_material)
            elif not data['moves'] or data['native'] is None:
                self.sab_booking_material = _('Bewertung prüfen')
                notes.insert(0, _('Bewertung der gebuchten Lagerbewegungen prüfen.'))
            else:
                self.sab_booking_material = _('Gebucht')
                notes.insert(0, _('Material vollständig entnommen und bewertet.'))
                self.sab_booking_can_store = not self.sab_booking_needs_time
        if self.sab_booking_can_store:
            self.sab_booking_output = _('Kosten prüfen')
            notes.append(_('Herstellkosten prüfen und Fertigprodukt einlagern.'))
        elif self.sab_can_open_dispatch:
            notes.append(_('Einlagerung offen. Die technische Freigabe bucht weder Material noch Zeit.'))
        self.sab_booking_note = '\n'.join(notes)
