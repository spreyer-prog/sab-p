"""Native customer delivery drafts, exact reservation, posting and selected reversals."""
from contextvars import ContextVar
from collections import defaultdict
from decimal import Decimal
import math

from odoo import api, Command, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain
from psycopg2.errors import LockNotAvailable

from .sab_production_dispatch import dispatch_quantity, dispatch_state, lock_dispatch_rows

_CREATION = ContextVar('sab_cabinet_delivery_creation', default=False)
_CANCELLATION = ContextVar('sab_cabinet_delivery_cancellation', default=frozenset())
_RESERVATION = ContextVar('sab_cabinet_delivery_reservation', default=frozenset())
_CABINET_QUANT_SCOPE = ContextVar('sab_cabinet_quant_scope', default=None)
_POSTING = ContextVar('sab_cabinet_delivery_posting', default=frozenset())


def _cabinet_delivery_type_eligible(picking_type, company):
    """Use exactly the supported direct, firm-owned outgoing stock scope."""
    warehouse = picking_type.warehouse_id
    source = picking_type.default_location_src_id
    return bool(picking_type.active and picking_type.code == 'outgoing'
                and picking_type.company_id == company and warehouse
                and warehouse.company_id == company and warehouse.delivery_steps == 'ship_only'
                and source and source == warehouse.lot_stock_id
                and source.company_id == company and source.usage == 'internal')


def _cabinet_stock_route_jobs(jobs, moves):
    """Use actual output or non-cancelled stock deliveries, never an assumed route."""
    stock_moves = moves.filtered(lambda move: move.state != 'cancel' and not move.picking_id.sab_direct_dispatch)
    return jobs.filtered(lambda job: job._sab_finished_output_move()) | (
        stock_moves.sab_dispatch_production_id.with_env(jobs.env) & jobs)


def _cabinet_delivery_route_snapshot(release_state, stocked, direct, approved, available, review, eligible):
    """Explain direct capacity separately from contractual open quantity."""
    if review or (stocked and direct):
        return _('Lieferweg prüfen'), 0
    if stocked:
        return _('Lagerlieferung'), 0
    if direct:
        route = _('Direktlieferung')
    elif release_state not in ('ready', 'released'):
        return False, 0
    else:
        route = _('Direkt möglich') if eligible else _('Lieferweg prüfen')
    return route, available if release_state == 'released' and approved > 0 and eligible else 0

def _cabinet_direct_reload_values(rows, selections):
    """Keep the explicit cabinet scope and never silently increase a delivery."""
    selected = {}
    for production_id, cabinet_id, quantity, name in selections:
        key = (production_id, cabinet_id)
        if not production_id or not cabinet_id or key in selected:
            raise ValidationError(_('Die bisherige Verteiler-Auswahl ist nicht eindeutig. Bitte den Auftrag neu öffnen.'))
        selected[key] = (quantity, name)
    refreshed, reset, seen = [], [], set()
    for row in rows:
        key = (row.get('production_id'), row.get('cabinet_line_id'))
        if key not in selected:
            continue
        if key in seen:
            raise ValidationError(_('Die aktuelle Verteiler-Auswahl ist nicht eindeutig. Bitte den Auftrag neu öffnen.'))
        seen.add(key)
        quantity, name = selected[key]
        capacity = row.get('direct_available_quantity', 0)
        if (row.get('review') or not capacity
                or (quantity and (not dispatch_quantity(quantity) or quantity > capacity))):
            reset.append(name or _('Unbekannter Verteiler'))
            quantity = 0
        refreshed.append(dict(row, quantity=quantity, product_id=False))
    reset.extend(name or _('Unbekannter Verteiler') for key, (_quantity, name) in selected.items() if key not in seen)
    return refreshed, reset


def _cabinet_finished_product_domain(company, unit, material, cabinet, fixed):
    """Candidates for this cabinet, with the exact piece unit and prior identity."""
    domain = [('active', '=', True), ('company_id', '=', company.id),
              ('type', '=', 'consu'), ('is_storable', '=', True), ('tracking', '=', 'none'),
              ('uom_id', '=', unit.id), ('product_tmpl_id.sab_is_finished_switchboard', '=', True),
              ('product_tmpl_id.sab_is_cabinet_product', '=', False),
              ('id', 'not in', sorted(set(material.ids + cabinet.ids)))]
    if fixed:
        domain.append(('id', 'in', fixed.ids if len(fixed) == 1 else []))
    return domain


def _cabinet_quant_eligibility(company_id):
    """The direct whole-cabinet path accepts only loose firm-owned stock."""
    return [('company_id', '=', company_id), ('location_id.company_id', '=', company_id),
            ('location_id.usage', '=', 'internal'), ('owner_id', '=', False),
            ('lot_id', '=', False), ('package_id', '=', False)]


def whole_free_cabinet_quantity(quantity, reserved):
    """Never promise a complete cabinet from a fractional or invalid quant."""
    if not math.isfinite(quantity) or not math.isfinite(reserved) or reserved < 0:
        raise ValueError('Ungültiger nativer Lagerbestand.')
    return max(0, math.floor(Decimal(str(quantity)) - Decimal(str(reserved))))


def _cabinet_stock_readiness_rows(env, company, source, products, demands):
    """One read-only firm-owned free-stock result for each selected product."""
    source.check_access('read')
    products.check_access('read')
    Quant = env['stock.quant'].with_context({}, allowed_company_ids=[company.id])
    Quant.check_access('read')
    grouped = Quant._read_group([
        ('product_id', 'in', products.ids), ('location_id', 'child_of', source.id),
        *_cabinet_quant_eligibility(company.id),
    ], ['product_id'], ['quantity:sum', 'reserved_quantity:sum'])
    try:
        available = {product.id: whole_free_cabinet_quantity(quantity or 0, reserved or 0)
                     for product, quantity, reserved in grouped}
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return [{'product_id': product.id, 'product': product.display_name,
             'demand': demands[product.id], 'free': available.get(product.id, 0),
             'shortage': max(demands[product.id] - available.get(product.id, 0), 0)}
            for product in products.sorted('id')]


def _cabinet_stock_readiness_text(rows):
    return '\n'.join(
        _('%(product)s: Bedarf %(demand)s Stk. | frei %(free)s Stk. | Fehlmenge %(shortage)s Stk.') % row
        for row in rows)


def draft_totals(approved, entries):
    """Count only actual linked native movements, never infer historical delivery."""
    reserved = delivered = 0
    review = False
    for state, demand, actual in entries:
        if state == 'cancel':
            continue
        qty = dispatch_quantity(demand)
        if not qty:
            review = True
            continue
        if (state == 'draft' and not actual) or (state == 'assigned' and dispatch_quantity(actual) == qty):
            reserved += qty
        elif state == 'done' and dispatch_quantity(actual) == qty:
            delivered += qty
            review = True  # Posted history / returns require a separate native acceptance.
        else:
            review = True
    if reserved + delivered > approved:
        review = True
    return reserved, delivered, 0 if review else max(approved - reserved - delivered, 0), review


def cabinet_history_totals(approved, entries):
    """Count verified postings and bounded reversals; pending returns never create capacity."""
    reserved = delivered = 0
    review = False
    outgoing = {}
    returns = []
    seen = set()
    for move_id, state, demand, actual, posted, origin_id in entries:
        if state == 'cancel':
            continue
        qty = dispatch_quantity(demand)
        if move_id in seen or not qty:
            review = True
            continue
        seen.add(move_id)
        if origin_id:
            returns.append((origin_id, state, qty, actual, posted))
            continue
        if state == 'done' and posted and dispatch_quantity(actual) == qty:
            outgoing[move_id] = qty
            delivered += qty
        elif not posted and ((state == 'draft' and not actual)
                             or (state == 'assigned' and dispatch_quantity(actual) == qty)):
            reserved += qty
        else:
            review = True
    returned_by_origin = defaultdict(int)
    for origin_id, state, qty, actual, posted in returns:
        if origin_id not in outgoing or returned_by_origin[origin_id] + qty > outgoing[origin_id]:
            review = True
            continue
        returned_by_origin[origin_id] += qty
        if state == 'done' and posted and dispatch_quantity(actual) == qty:
            delivered -= qty
        elif not posted and ((state == 'draft' and not actual)
                             or (state == 'assigned' and dispatch_quantity(actual) == qty)):
            pass
        else:
            review = True
    if reserved + delivered > approved or delivered < 0:
        review = True
    return reserved, delivered, 0 if review else max(approved - reserved - delivered, 0), review


def _cabinet_posting_evidence_is_consistent(picking):
    """Only a completed native picking may have the matching SAB-P posting evidence."""
    if not picking:
        return False
    booked_at = picking.sab_dispatch_booked_at
    booked_by = picking.sab_dispatch_booked_by_id
    if picking.state == 'done':
        return bool(booked_at and booked_by and picking.date_done == booked_at)
    return not (booked_at or booked_by or picking.date_done)


def _cabinet_history_totals(production, moves, approved):
    active = moves.filtered(lambda m: m.state != 'cancel')
    invalid = False
    for move in moves:
        picking, origin = move.picking_id, move.origin_returned_move_id
        if move.state == 'cancel':
            # Never silently reopen contractual capacity from a canceled move
            # whose parent still bears posting evidence.
            if picking and (picking.state == 'done' or picking.sab_dispatch_booked_at
                            or picking.sab_dispatch_booked_by_id):
                invalid = True
            continue
        if (not picking or picking.sab_dispatch_order_id != production.order_id
                or picking.company_id != production.order_id.company_id
                or move.company_id != production.order_id.company_id
                or move.sab_dispatch_production_id != production
                or move.state != picking.state
                or not _cabinet_posting_evidence_is_consistent(picking)
                or move.location_id != picking.location_id
                or move.location_dest_id != picking.location_dest_id
                or move.product_uom != move.product_id.uom_id
                or move.returned_move_ids.filtered(lambda m: m.state != 'cancel') - active):
            invalid = True
        if not picking:
            continue
        if origin:
            if (origin not in active or origin.origin_returned_move_id or picking.return_id != origin.picking_id
                    or move.sab_dispatch_cabinet_label != origin.sab_dispatch_cabinet_label
                    or move.product_id != origin.product_id or move.location_id != origin.location_dest_id
                    or move.location_dest_id != origin.location_id):
                invalid = True
        elif picking.return_id or move.location_dest_id.usage != 'customer' or move.location_id.usage != 'internal':
            invalid = True
    entries = [(m.id, m.state, m.product_uom_qty, m.quantity,
                bool(m.picking_id and m.picking_id.state == 'done'
                     and _cabinet_posting_evidence_is_consistent(m.picking_id)),
                m.origin_returned_move_id.id) for m in moves]
    reserved, delivered, available, review = cabinet_history_totals(approved, entries)
    return reserved, delivered, 0 if invalid else available, review or invalid


def _cabinet_selection_totals(production, moves, release_state):
    """Preview selectable units without recording a dispatch approval."""
    approved = production.sab_dispatch_approved_quantity if release_state == 'released' else 0
    reserved, delivered, available, review = _cabinet_history_totals(production, moves, approved)
    if release_state == 'ready':
        # A first approval cannot legitimize pre-existing active movements.
        review = review or any(move.state != 'cancel' for move in moves)
        available = 0 if review else dispatch_quantity(production.sab_dispatch_ordered_quantity)
    return approved, reserved, delivered, available, review


def _cabinet_selection_display(ordered, release_state, finished, reserved, delivered,
                               available, history_review, unlinked_history, product_count):
    """Explain contract remainder and selectable release capacity separately."""
    count = dispatch_quantity(ordered)
    reason = False
    if unlinked_history:
        reason = _('Native Kundenbewegung ohne Verteilerzuordnung; Lieferhistorie prüfen.')
    elif history_review or delivered < 0 or reserved < 0 or (count and delivered + reserved > count):
        reason = _('Verknüpfte Lieferungen oder Rücknahmen sind nicht eindeutig; Lieferhistorie prüfen.')
    elif product_count > 1:
        reason = _('Mehrere Fertigprodukte sind diesem Verteiler zugeordnet; Produktzuordnung prüfen.')
    elif not count:
        reason = _('Beauftragte Schrankmenge ist keine positive ganze Stückzahl.')
    elif release_state == 'review':
        reason = _('Der aktuelle Verteilerumfang stimmt nicht mit der Auslieferungsfreigabe überein.')
    if reason:
        return {'review': True, 'review_reason': reason, 'available_quantity': 0,
                'open_quantity_display': _('Ungeklärt'), 'delivery_status': _('Prüfung erforderlich')}
    remaining = count - delivered
    if release_state == 'ready':
        status = _('Fertig – Freigabe ausstehend') if available else _('Auslieferungsfreigabe fehlt')
    elif release_state != 'released':
        status = _('Freigabevoraussetzungen fehlen') if finished else _('Fertigung nicht abgeschlossen')
    elif not remaining:
        status = _('Vollständig geliefert')
    elif not available:
        status = _('Offene Menge in Lieferentwürfen gebunden')
    else:
        status = _('Freigegeben – auswählbar')
    return {'review': False, 'review_reason': False,
            'available_quantity': available if release_state in ('ready', 'released') else 0,
            'open_quantity_display': str(remaining), 'delivery_status': status}


def _cabinet_unstarted_selection_values(cabinet, has_bom, history_review):
    """Keep every commissioned cabinet visible even before production exists."""
    display = _cabinet_selection_display(cabinet.quantity, 'unstarted', False,
        0, 0, 0, False, history_review, 0)
    if not display['review']:
        display['delivery_status'] = (_('Kein sichtbarer Fertigungsauftrag') if has_bom
                                      else _('Keine sichtbare Einzelstückliste'))
    return {'cabinet_line_id': cabinet.id, 'cabinet_name': cabinet.description,
        'ordered_quantity': cabinet.quantity, 'approved_quantity': 0,
        'reserved_quantity': 0, 'delivered_quantity': 0, **display}


def _posting_covers(moves):
    return bool(moves) and set(moves.ids).issubset(_POSTING.get())


def _cabinet_return_is_exact(move, picking):
    qty = dispatch_quantity(move.product_uom_qty)
    origin = move.origin_returned_move_id
    if (not qty or not origin or origin.state != 'done' or origin.picking_id != picking.return_id
            or not dispatch_quantity(origin.quantity) or qty > dispatch_quantity(origin.quantity)
            or move.product_id != origin.product_id
            or move.state != 'assigned' or move.picked or dispatch_quantity(move.quantity) != qty):
        return False
    total = 0
    for line in move.move_line_ids:
        count = dispatch_quantity(line.quantity)
        if (not count or line.picked or line.owner_id or line.lot_id or line.package_id or line.result_package_id
                or line.company_id != picking.company_id or line.move_id != move or line.picking_id != picking
                or line.product_id != move.product_id or line.product_uom_id != move.product_uom
                or line.location_id != picking.location_id or line.location_id.usage != 'customer'
                or line.location_dest_id != picking.location_dest_id):
            return False
        total += count
    return total == qty


def _cabinet_return_remaining(origin, exclude=None):
    """Remaining returnable whole pieces, including all outstanding corrections."""
    qty = dispatch_quantity(origin.quantity)
    original = origin.picking_id
    if (not qty or origin.state != 'done' or qty != dispatch_quantity(origin.product_uom_qty)
            or not original or original.state != 'done' or original.return_id
            or not _cabinet_posting_evidence_is_consistent(original)):
        raise ValueError('Keine eindeutig gebuchte ursprüngliche Lieferposition.')
    others = origin.sudo().returned_move_ids.filtered(lambda m: m.state != 'cancel')
    if exclude:
        others -= exclude.sudo()
    for move in others:
        picking = move.picking_id
        amount = dispatch_quantity(move.product_uom_qty)
        if (not amount or not picking or picking.return_id != original
                or picking.sab_dispatch_order_id != original.sab_dispatch_order_id
                or picking.company_id != original.company_id or move.company_id != origin.company_id
                or move.origin_returned_move_id != origin
                or move.sab_dispatch_production_id != origin.sab_dispatch_production_id
                or move.sab_dispatch_cabinet_label != origin.sab_dispatch_cabinet_label
                or move.product_id != origin.product_id or move.product_uom != origin.product_uom
                or move.location_id != origin.location_dest_id or move.location_dest_id != origin.location_id
                or move.state != picking.state):
            raise ValueError('Vorhandene Rücknahme ist nicht eindeutig zugeordnet.')
        if move.state == 'done':
            if (not _cabinet_posting_evidence_is_consistent(picking)
                    or dispatch_quantity(move.quantity) != amount):
                raise ValueError('Vorhandene Rücknahme ist nicht eindeutig gebucht.')
        elif (not _cabinet_posting_evidence_is_consistent(picking)
                or not _cabinet_return_is_exact(move, picking)):
            raise ValueError('Vorhandene offene Rücknahme ist nicht eindeutig vorbereitet.')
        qty -= amount
        if qty < 0:
            raise ValueError('Rücknahmen überschreiten die ursprüngliche Liefermenge.')
    return qty


def _reservation_covers(moves):
    return bool(moves) and set(moves.ids).issubset(_RESERVATION.get())


def _cancellation_covers(moves):
    return bool(moves) and set(moves.ids).issubset(_CANCELLATION.get())


def _cancellation_covers_lines(lines):
    return bool(lines) and all(
        line.move_id and line.move_id.id in _CANCELLATION.get()
        and line.move_id.state not in ('done', 'cancel')
        and line.picking_id == line.move_id.picking_id
        for line in lines
    )


def _cabinet_reservation_is_exact(move, picking):
    qty = dispatch_quantity(move.product_uom_qty)
    if not qty or move.state != 'assigned' or move.picked or dispatch_quantity(move.quantity) != qty:
        return False
    total = 0
    for line in move.move_line_ids:
        count = dispatch_quantity(line.quantity)
        if (not count or line.picked or line.owner_id or line.lot_id or line.package_id or line.result_package_id
                or line.company_id != picking.company_id or line.move_id != move or line.picking_id != picking
                or line.product_id != move.product_id or line.product_uom_id != move.product_uom
                or line.location_id.usage != 'internal' or line.location_id.company_id != picking.company_id
                or not line.location_id._child_of(picking.location_id)
                or line.location_dest_id != picking.location_dest_id):
            return False
        total += count
    return total == qty


def _has_unlinked_customer_delivery(env, order):
    """An order-related native customer move without cabinet identity needs review."""
    if not order:
        return False
    Move = env['stock.move'].sudo()
    references = []
    if order.name:
        references.extend([('origin', '=', order.name), ('picking_id.origin', '=', order.name)])
    if 'sale_line_id' in Move._fields:
        references.append(('sale_line_id.order_id', '=', order.id))
    if 'sale_id' in env['stock.picking']._fields:
        references.append(('picking_id.sale_id', '=', order.id))
    if not references:
        return False
    domain = [('company_id', '=', order.company_id.id), ('state', '!=', 'cancel'),
              ('sab_dispatch_production_id', '=', False),
              '|', ('location_id.usage', '=', 'customer'), ('location_dest_id.usage', '=', 'customer')]
    domain += ['|'] * (len(references) - 1) + references
    return bool(Move.search_count(domain, limit=1))


def _blocked():
    raise ValidationError(_("Dieser SAB-P-Lieferentwurf ist noch keine Lagerfreigabe. Drucken oder stornieren Sie ihn; die native Auslieferungsbuchung ist für diesen Entwurfsprozess noch gesperrt."))


class CompanyCabinetDelivery(models.Model):
    _inherit = 'res.company'

    sab_direct_dispatch_product_id = fields.Many2one('product.product',
        string='Interner Artikel für Direktlieferungen', readonly=True, copy=False,
        ondelete='restrict', groups='base.group_system')

    @api.model_create_multi
    def create(self, vals_list):
        field = 'sab_direct_dispatch_product_id'
        if any(vals.get(field) for vals in vals_list) or self.sudo().default_get([field]).get(field):
            raise ValidationError(_('Der interne Lieferartikel wird automatisch angelegt.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'sab_direct_dispatch_product_id' in vals:
            raise ValidationError(_('Der interne Lieferartikel darf nicht ausgetauscht werden.'))
        return super().write(vals)

    def _sab_direct_dispatch_product(self):
        """Only provision a fixed, non-stock item for the caller's active company."""
        self.ensure_one()
        if self != self.env.company or not self.env['project.project']._sab_has_cabinet_delivery_role():
            raise AccessError(_('Projektleitung und Lagerberechtigung der aktiven Firma sind erforderlich.'))
        company = self.with_context({}, allowed_company_ids=self.ids).sudo()
        if not company.sab_direct_dispatch_product_id:
            # Serialize first use without trusting a mutable item name or internal reference.
            self.env.cr.execute('SELECT id FROM res_company WHERE id = %s FOR UPDATE NOWAIT', [self.id])
            company.invalidate_recordset(['sab_direct_dispatch_product_id'])
            if not company.sab_direct_dispatch_product_id:
                product = company.env['product.product'].create({
                    'name': _('Direktlieferung Verteiler'), 'company_id': company.id,
                    'type': 'consu', 'is_storable': False, 'tracking': 'none',
                    'uom_id': self.env.ref('uom.product_uom_unit').id, 'list_price': 0.0,
                    'sale_ok': False, 'purchase_ok': False, 'sab_product_type': 'other',
                })
                super(CompanyCabinetDelivery, company).write({'sab_direct_dispatch_product_id': product.id})
        product = company.sab_direct_dispatch_product_id.with_env(self.env)
        product.check_access('read')
        return product


def _direct_dispatch_product_valid(company, product):
    """The protected company link alone must never permit a real stock movement."""
    return bool(product and product == company.sudo().sab_direct_dispatch_product_id
                and product.active and product.company_id == company and product.type == 'consu'
                and not product.is_storable and product.tracking == 'none'
                and product.uom_id == company.env.ref('uom.product_uom_unit')
                and not product.sale_ok and not product.purchase_ok
                and not product.sab_is_finished_switchboard and not product.sab_is_cabinet_product)


class ProductTemplateCabinetDelivery(models.Model):
    _inherit = 'product.template'

    sab_is_finished_switchboard = fields.Boolean(string='Fertige Schaltanlage (Lieferprodukt)', copy=False,
        help='Nur ausdrücklich dafür vorgesehene Fertigprodukte, keine Gehäuse oder Einzelbauteile.')


class StockPickingCabinetDelivery(models.Model):
    _inherit = 'stock.picking'

    sab_dispatch_order_id = fields.Many2one('sale.order', string='SAB-P Kundenauftrag (Lieferentwurf)',
        copy=False, readonly=True, index=True, ondelete='restrict')
    sab_direct_dispatch = fields.Boolean(string='Direktlieferung ohne Fertigproduktbestand',
        copy=False, readonly=True, default=False)
    sab_dispatch_project_id = fields.Many2one(related='sab_dispatch_order_id.sab_project_id', string='SAB-P Lieferprojekt')
    sab_dispatch_stock_overview = fields.Text(string='Fertigproduktbestand (Momentaufnahme)',
        compute='_compute_sab_dispatch_stock_overview', compute_sudo=False)
    sab_dispatch_cabinet_overview = fields.Char(string='Verteiler und Stückzahlen',
        compute='_compute_sab_dispatch_cabinet_overview', compute_sudo=False)
    sab_can_reserve_cabinets = fields.Boolean(compute='_compute_sab_can_reserve_cabinets')
    sab_dispatch_booked_at = fields.Datetime(string='SAB-P gebucht am', readonly=True, copy=False)
    sab_dispatch_booked_by_id = fields.Many2one('res.users', string='SAB-P gebucht durch', readonly=True, copy=False)
    sab_dispatch_document_address = fields.Text(readonly=True, copy=False)
    sab_dispatch_document_reference = fields.Char(readonly=True, copy=False)
    sab_dispatch_document_project = fields.Char(readonly=True, copy=False)
    sab_dispatch_document_order = fields.Char(readonly=True, copy=False)

    @api.depends('state', 'sab_dispatch_order_id', 'move_ids.state',
                 'move_ids.sab_dispatch_cabinet_label', 'move_ids.product_uom_qty', 'move_ids.quantity')
    def _compute_sab_dispatch_cabinet_overview(self):
        """Show the document's own cabinet labels, including on historical returns."""
        for picking in self:
            parts = []
            if picking.sab_dispatch_order_id:
                for move in picking.move_ids.sorted('id'):
                    if move.state == 'cancel' and picking.state != 'cancel':
                        continue
                    quantity = move.quantity if move.state == 'done' else move.product_uom_qty
                    parts.append('%s × %s' % (dispatch_quantity(quantity) or '?',
                                              move.sab_dispatch_cabinet_label or '?'))
            picking.sab_dispatch_cabinet_overview = ', '.join(parts) or False

    @api.depends_context('uid')
    def _compute_sab_can_reserve_cabinets(self):
        allowed = (self.env.user.has_group('project.group_project_manager')
                   and self.env.user.has_group('stock.group_stock_user'))
        for picking in self:
            picking.sab_can_reserve_cabinets = allowed

    @api.model_create_multi
    def create(self, vals_list):
        protected = {'sab_dispatch_order_id', 'sab_direct_dispatch', 'sab_dispatch_booked_at', 'sab_dispatch_booked_by_id',
                     'sab_dispatch_document_address', 'sab_dispatch_document_reference',
                     'sab_dispatch_document_project', 'sab_dispatch_document_order'}
        defaults = self.default_get(list(protected | {'return_id'}))
        if not _CREATION.get() and (any(set(v) & protected for v in vals_list)
                or any(defaults.get(key) for key in protected)
                or any(self.browse(v.get('return_id', defaults.get('return_id')) or []).sab_dispatch_order_id for v in vals_list)):
            raise ValidationError(_('Lieferentwürfe werden ausschließlich aus dem Projekt erstellt.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'sab_direct_dispatch' in vals:
            raise ValidationError(_('Der Lieferweg ist unveränderlich.'))
        metadata = {'sab_dispatch_booked_at', 'sab_dispatch_booked_by_id', 'sab_dispatch_document_address',
                    'sab_dispatch_document_reference', 'sab_dispatch_document_project', 'sab_dispatch_document_order'}
        if set(vals) & metadata and not (_POSTING.get() and _posting_covers(self.move_ids)):
            raise ValidationError(_('Buchungsnachweis darf nur durch die Auslieferungsbuchung gesetzt werden.'))
        if vals.get('return_id') and self.browse(vals['return_id']).sab_dispatch_order_id and not _CREATION.get():
            _blocked()
        if self.filtered('sab_dispatch_order_id') and set(vals) & {'owner_id', 'date_done'} and not (_POSTING.get() and _posting_covers(self.move_ids)):
            raise ValidationError(_('Lieferumfang und Buchungsdatum dürfen nicht direkt geändert werden.'))
        if not _CREATION.get() and ('sab_dispatch_order_id' in vals or (
                self.filtered('sab_dispatch_order_id') and set(vals) & {
                    'company_id', 'partner_id', 'picking_type_id', 'location_id', 'location_dest_id',
                    'move_ids', 'move_ids_without_package', 'move_line_ids', 'move_line_ids_without_package',
                    'origin', 'backorder_id', 'return_id', 'reference_ids', 'group_id'})):
            raise ValidationError(_('Lieferentwurf nicht umhängen oder verändern; bei Bedarf stornieren und neu erstellen.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered('sab_dispatch_order_id'):
            raise ValidationError(_('SAB-P-Lieferentwürfe werden storniert, nicht gelöscht.'))
        return super().unlink()

    def copy_data(self, default=None):
        if self.filtered('sab_dispatch_order_id'):
            _blocked()
        return super().copy_data(default)

    def action_confirm(self):
        if self.filtered('sab_dispatch_order_id'):
            _blocked()
        return super().action_confirm()

    def action_assign(self):
        if self.filtered('sab_dispatch_order_id'):
            _blocked()
        return super().action_assign()

    def button_validate(self):
        if self.filtered('sab_dispatch_order_id') and not (_POSTING.get() and _posting_covers(self.move_ids)):
            _blocked()
        return super().button_validate()

    def _action_done(self):
        if self.filtered('sab_dispatch_order_id') and not (_POSTING.get() and _posting_covers(self.move_ids)):
            _blocked()
        return super()._action_done()

    def _send_confirmation_email(self):
        return super(StockPickingCabinetDelivery, self.filtered(lambda p: not p.sab_dispatch_order_id))._send_confirmation_email()

    def sab_cabinet_draft_review_reason(self):
        """Recheck an existing draft before either print entry; never change stock."""
        self.ensure_one()
        self.check_access('read')
        order = self.sab_dispatch_order_id
        if self.return_id and order:
            return self._sab_cabinet_return_review_reason()
        if not order or self.state not in ('draft', 'assigned'):
            return _('Kein gültiger offener SAB-P-Lieferentwurf.')
        order.check_access('read')
        if (order.state not in ('sale', 'done') or order.sab_purchase_ntg_review
                or not order.sab_project_id or self.company_id != order.company_id
                or self.company_id != self.env.company or self.partner_id != order.partner_shipping_id):
            return _('Kundenauftrag oder Lieferadresse wurde geändert. Entwurf prüfen und gegebenenfalls neu erstellen.')
        destination = order.partner_shipping_id.with_company(order.company_id).property_stock_customer
        if (not _cabinet_delivery_type_eligible(self.picking_type_id, self.company_id)
                or self.location_id != self.picking_type_id.default_location_src_id
                or not destination or destination.usage != 'customer'
                or self.location_dest_id != destination):
            return _('Die native Auslieferungsroute ist nicht mehr gültig. Entwurf prüfen und gegebenenfalls neu erstellen.')
        if _has_unlinked_customer_delivery(self.env, order):
            return _('Native Kundenbewegungen ohne eindeutige Verteilerzuordnung vorhanden. Lieferhistorie prüfen.')
        if not self.move_ids or len(self.move_ids.sab_dispatch_production_id) != len(self.move_ids):
            return _('Lieferverteiler fehlen oder sind nicht eindeutig.')
        for move in self.move_ids:
            production, product = move.sab_dispatch_production_id, move.product_id
            production.check_access('read')
            product.check_access('read')
            if (production.order_id != order or production.project_id != order.sab_project_id
                    or dispatch_state(production) != 'released'
                    or move.sab_dispatch_cabinet_label != production.sab_dispatch_approved_cabinet_name
                    or move.state != self.state or (self.state == 'draft' and move.quantity)
                    or not dispatch_quantity(move.product_uom_qty)
                    or move.company_id != self.company_id or move.location_id != self.location_id
                    or move.location_dest_id != self.location_dest_id):
                return _('Verteilerfreigabe oder Lieferumfang ist nicht mehr gültig.')
            if self.sab_direct_dispatch:
                if (not _direct_dispatch_product_valid(self.company_id, product)
                        or move.product_uom != product.uom_id or production._sab_finished_output_move()
                        or ('sale_line_id' in move._fields and move.sale_line_id)):
                    return _('Direktlieferung nicht zulässig. Lieferartikel oder Einlagerung des Verteilers prüfen.')
            elif (not product.active or product.company_id != self.company_id or product.type != 'consu'
                    or not product.is_storable or product.tracking != 'none'
                    or product.uom_id != self.env.ref('uom.product_uom_unit') or move.product_uom != product.uom_id
                    or not product.product_tmpl_id.sab_is_finished_switchboard or product.product_tmpl_id.sab_is_cabinet_product):
                return _('Das ausgewählte Fertigprodukt ist nicht mehr für die Auslieferung geeignet.')
            material = (production.bom_id.line_ids.mapped('odoo_product_id')
                        | production.bom_id.line_ids.mapped('product_id.odoo_product_id'))
            if product in material or product == production.bom_id.cabinet_line_id.odoo_product_id:
                return _('Das ausgewählte Fertigprodukt ist inzwischen ein Materialartikel oder Gehäuse dieses Verteilers.')
            if (move.move_orig_ids or move.move_dest_ids or move.rule_id or move.origin_returned_move_id
                    or move.procure_method != 'make_to_stock'
                    or (move.location_final_id and move.location_final_id != destination)):
                return _('Nur direkte Fertigproduktbewegungen ohne Material- oder Beschaffungskette sind zulässig.')
            if self.state == 'assigned' and not _cabinet_reservation_is_exact(move, self):
                return _('Native Lagerreservierung ist nicht mehr vollständig und eindeutig.')
            history = self.env['stock.move'].sudo().search([('sab_dispatch_production_id', '=', production.id)])
            if (history.filtered(lambda m: m.state != 'cancel').product_id != product
                    or any(m.state != 'cancel' and m.picking_id.sab_direct_dispatch != self.sab_direct_dispatch
                           for m in history)
                    or _cabinet_history_totals(production, history, production.sab_dispatch_approved_quantity)[3]):
                return _('Liefermengen oder verknüpfte Lieferhistorie sind nicht mehr eindeutig.')
        return False

    def _sab_cabinet_stock_readiness(self):
        """Read firm-owned free stock once per product across this delivery draft."""
        self.ensure_one()
        if not self.env.user.has_group('stock.group_stock_user'):
            raise AccessError(_('Native Lagerberechtigung ist erforderlich.'))
        if self.sab_direct_dispatch:
            return []
        reason = self.sab_cabinet_draft_review_reason()
        if reason:
            raise ValidationError(reason)
        warehouse = self.picking_type_id.warehouse_id
        source = self.location_id
        source.check_access('read')
        if (not self.picking_type_id.active or self.picking_type_id.code != 'outgoing'
                or self.picking_type_id.company_id != self.company_id or not warehouse
                or warehouse.delivery_steps != 'ship_only' or source != warehouse.lot_stock_id
                or source != self.picking_type_id.default_location_src_id
                or source.company_id != self.company_id or source.usage != 'internal'):
            raise ValidationError(_('Das Auslieferungslager ist nicht mehr eindeutig gültig.'))
        demands = defaultdict(int)
        products = self.move_ids.product_id
        products.check_access('read')
        for move in self.move_ids:
            demands[move.product_id.id] += dispatch_quantity(move.product_uom_qty)
        return _cabinet_stock_readiness_rows(self.env, self.company_id, source, products, demands)

    @api.depends_context('uid', 'company')
    @api.depends('state', 'sab_dispatch_order_id', 'location_id', 'picking_type_id',
                 'move_ids.product_id', 'move_ids.product_uom_qty')
    def _compute_sab_dispatch_stock_overview(self):
        for picking in self:
            picking.sab_dispatch_stock_overview = False
            if not picking.sab_dispatch_order_id or picking.sab_direct_dispatch or picking.state != 'draft':
                continue
            try:
                rows = picking._sab_cabinet_stock_readiness()
                picking.sab_dispatch_stock_overview = _cabinet_stock_readiness_text(rows)
            except AccessError:
                picking.sab_dispatch_stock_overview = _('Keine Lagerleseberechtigung.')
            except ValidationError as exc:
                picking.sab_dispatch_stock_overview = str(exc)

    def action_sab_refresh_cabinet_stock(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('stock.group_stock_user'):
            raise AccessError(_('Native Lagerberechtigung ist erforderlich.'))
        if not self.sab_dispatch_order_id or self.state != 'draft':
            raise ValidationError(_('Kein gültiger offener SAB-P-Lieferentwurf.'))
        self.invalidate_recordset(['sab_dispatch_stock_overview'])
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_sab_reserve_cabinets(self):
        """Reserve the exact draft through native stock moves, atomically, without posting."""
        self.ensure_one()
        self.check_access('write')
        if self.sab_direct_dispatch:
            raise ValidationError(_('Bei Direktlieferungen ist keine Lagerreservierung erforderlich.'))
        if not (self.env.user.has_group('project.group_project_manager')
                and self.env.user.has_group('stock.group_stock_user')):
            raise AccessError(_('Projektleitung und native Lagerberechtigung sind erforderlich.'))
        # Do not accept caller-provided stock context flags for this operation.
        picking = self.with_context({}, allowed_company_ids=[self.env.company.id])
        env = picking.env
        env.flush_all()
        try:
            with env.cr.savepoint():
                moves = picking.move_ids
                order = picking.sab_dispatch_order_id
                if not order or picking.state not in ('draft', 'assigned') or not moves:
                    raise ValidationError(_('Kein gültiger offener SAB-P-Lieferentwurf.'))
                productions = moves.sab_dispatch_production_id
                products = moves.product_id
                productions.check_access('read')
                products.check_access('read')
                moves.check_access('write')
                lock_dispatch_rows(env.cr, 'sab_production_order', productions.ids)
                lock_dispatch_rows(env.cr, 'sale_order', order.ids)
                lock_dispatch_rows(env.cr, 'project_project', order.sab_project_id.ids)
                boms = productions.bom_id
                for table, records in [('sab_project_bom', boms),
                                       ('sab_offer_calculation_line', boms.cabinet_line_id),
                                       ('sab_production_step', productions.step_ids)]:
                    records.check_access('read')
                    lock_dispatch_rows(env.cr, table, records.ids)
                # Fixed table names and sorted database IDs only. Lock the actual
                # picking and moves, not an arbitrary supplied reservation scope.
                for table, records in [('product_product', products),
                                       ('product_template', products.product_tmpl_id),
                                       ('stock_picking', picking), ('stock_move', moves)]:
                    ids = tuple(sorted(records.ids))
                    if not ids:
                        raise ValidationError(_('Lieferumfang fehlt.'))
                    env.cr.execute(f'SELECT id FROM {table} WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [ids])
                    if tuple(row[0] for row in env.cr.fetchall()) != ids:
                        raise ValidationError(_('Lieferumfang wurde geändert.'))
                env.invalidate_all(flush=False)
                picking.check_access('write')
                if (set(picking.move_ids.ids) != set(moves.ids) or picking.sab_dispatch_order_id != order
                        or picking.move_ids.sab_dispatch_production_id != productions
                        or picking.move_ids.product_id != products):
                    raise ValidationError(_('Lieferumfang wurde geändert. Bitte neu öffnen.'))
                reason = picking.sab_cabinet_draft_review_reason()
                if reason:
                    raise ValidationError(reason)
                if picking.state == 'assigned':
                    return {'type': 'ir.actions.client', 'tag': 'reload'}
                destination = order.partner_shipping_id.with_company(order.company_id).property_stock_customer
                if not destination or destination.usage != 'customer' or destination != picking.location_dest_id:
                    raise ValidationError(_('Die native Kundenlieferadresse ist nicht mehr gültig.'))
                for move in moves:
                    production = move.sab_dispatch_production_id
                    material = (production.bom_id.line_ids.mapped('odoo_product_id')
                                | production.bom_id.line_ids.mapped('product_id.odoo_product_id'))
                    if (move.product_id in material or move.product_id == production.bom_id.cabinet_line_id.odoo_product_id
                            or move.move_orig_ids or move.move_dest_ids or move.rule_id or move.origin_returned_move_id
                            or move.procure_method != 'make_to_stock' or move.picked or move.move_line_ids
                            or (move.location_final_id and move.location_final_id != destination)):
                        raise ValidationError(_('Nur direkte Fertigproduktbewegungen ohne Material- oder Beschaffungskette sind zulässig.'))
                if any(row['shortage'] for row in picking._sab_cabinet_stock_readiness()):
                    raise ValidationError(_('Fertigproduktbestand reicht nicht für den gesamten Lieferentwurf.'))
                picking._sab_assign_cabinet_moves()
                productions._sab_register_delivery_draft_generation()
                return {'type': 'ir.actions.client', 'tag': 'reload'}
        except LockNotAvailable as exc:
            raise ValidationError(_('Lieferentwurf wird gleichzeitig bearbeitet. Bitte erneut öffnen.')) from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


    def _sab_assign_cabinet_moves(self):
        """Native move lines for the exact document, without merging cabinets or procurement."""
        self.ensure_one()
        moves = self.move_ids.with_context(bypass_entire_pack=True)
        token = _RESERVATION.set(frozenset(moves.ids))
        try:
            moves._action_confirm(merge=False, create_proc=False)
            moves._action_assign()
            self.env.flush_all()
            if (self.state != 'assigned' or set(self.move_ids.ids) != set(moves.ids)
                    or any(not _cabinet_reservation_is_exact(move, self) for move in moves)):
                raise ValidationError(_('Die Liefermengen konnten nicht eindeutig vorbereitet werden. Keine Menge wurde gebucht oder reserviert.'))
        finally:
            _RESERVATION.reset(token)

    def _sab_lock_cabinet_booking_scope(self):
        self.ensure_one()
        env = self.env
        env.flush_all()
        order = self.sab_dispatch_order_id
        pickings = self | self.return_id
        moves = pickings.move_ids
        productions = moves.sab_dispatch_production_id
        if not order or not moves or not productions:
            raise ValidationError(_('Lieferumfang fehlt.'))
        pickings.check_access('write')
        moves.check_access('write')
        productions.check_access('read')
        order.check_access('read')
        if self.company_id != env.company or order.company_id != env.company:
            raise AccessError(_('Nur Lieferungen der aktiven Firma sind zulässig.'))
        lock_dispatch_rows(env.cr, 'sab_production_order', productions.ids)
        lock_dispatch_rows(env.cr, 'sale_order', order.ids)
        lock_dispatch_rows(env.cr, 'project_project', order.sab_project_id.ids)
        boms = productions.bom_id
        for table, records in [('sab_project_bom', boms),
                               ('sab_offer_calculation_line', boms.cabinet_line_id),
                               ('sab_production_step', productions.step_ids)]:
            records.check_access('read')
            lock_dispatch_rows(env.cr, table, records.ids)
        for table, records in [('product_product', moves.product_id),
                               ('product_template', moves.product_id.product_tmpl_id),
                               ('stock_picking', pickings), ('stock_move', moves),
                               ('stock_move_line', moves.move_line_ids)]:
            ids = tuple(sorted(records.ids))
            if ids:
                env.cr.execute(f'SELECT id FROM {table} WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [ids])
                if tuple(row[0] for row in env.cr.fetchall()) != ids:
                    raise ValidationError(_('Lieferumfang wurde geändert.'))
        env.invalidate_all(flush=False)
        if self.sab_dispatch_order_id != order or set((self | self.return_id).move_ids.ids) != set(moves.ids):
            raise ValidationError(_('Lieferumfang wurde geändert. Bitte neu öffnen.'))

    def _sab_check_cabinet_booking_role(self):
        self.ensure_one()
        self.check_access('write')
        if not (self.env.user.has_group('project.group_project_manager')
                and self.env.user.has_group('stock.group_stock_user')):
            raise AccessError(_('Projektleitung und native Lagerberechtigung sind erforderlich.'))

    def _sab_cabinet_return_type(self):
        """A booking must have an explicit, direct reverse route into its own warehouse."""
        self.ensure_one()
        ptype = self.picking_type_id.return_picking_type_id
        if (not ptype or not ptype.active or ptype.code != 'incoming' or ptype.company_id != self.company_id
                or ptype.warehouse_id != self.picking_type_id.warehouse_id
                or ptype.default_location_dest_id != self.location_id
                or self.location_id.usage != 'internal' or self.location_id.company_id != self.company_id):
            raise ValidationError(_('Keine eindeutige native Rücknahmeroute ins ursprüngliche Lager vorhanden.'))
        ptype.check_access('read')
        return ptype

    def _sab_check_cabinet_outgoing_stock(self):
        expected = defaultdict(int)
        for line in self.move_line_ids:
            expected[(line.product_id.id, line.location_id.id)] += dispatch_quantity(line.quantity)
        for (product_id, location_id), qty in sorted(expected.items()):
            quants = self.env['stock.quant'].search([('company_id', '=', self.company_id.id), ('product_id', '=', product_id),
                ('location_id', '=', location_id), ('owner_id', '=', False), ('lot_id', '=', False), ('package_id', '=', False)])
            ids = tuple(sorted(quants.ids))
            if not ids:
                raise ValidationError(_('Physischer Fertigproduktbestand fehlt.'))
            self.env.cr.execute('SELECT id FROM stock_quant WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [ids])
            if tuple(row[0] for row in self.env.cr.fetchall()) != ids:
                raise ValidationError(_('Physischer Fertigproduktbestand wurde geändert.'))
            quants.invalidate_recordset(['quantity', 'reserved_quantity'], flush=False)
            quantity, reserved = sum(quants.mapped('quantity')), sum(quants.mapped('reserved_quantity'))
            if not math.isfinite(quantity) or not math.isfinite(reserved) or reserved < qty or quantity < reserved:
                raise ValidationError(_('Physischer Fertigproduktbestand deckt die Reservierungen nicht.'))

    def _sab_cabinet_return_review_reason(self):
        self.ensure_one()
        original = self.return_id
        if (not original or original.return_id or original.state != 'done'
                or not _cabinet_posting_evidence_is_consistent(original) or self.state != 'assigned'
                or not _cabinet_posting_evidence_is_consistent(self)
                or self.sab_dispatch_order_id != original.sab_dispatch_order_id
                or self.sab_direct_dispatch != original.sab_direct_dispatch
                or self.company_id != original.company_id or self.company_id != self.env.company
                or self.partner_id != original.partner_id or self.owner_id
                or self.location_id != original.location_dest_id or self.location_dest_id != original.location_id
                or self.picking_type_id.code != 'incoming' or not self.picking_type_id.active
                or self.picking_type_id.company_id != self.company_id
                or self.picking_type_id.warehouse_id != original.picking_type_id.warehouse_id
                or self.picking_type_id.default_location_dest_id != self.location_dest_id
                or self.location_dest_id.usage != 'internal'):
            return _('Die Rücknahme ist nicht eindeutig vorbereitet.')
        original.check_access('read')
        if (not self.move_ids or not set(self.move_ids.origin_returned_move_id.ids).issubset(set(original.move_ids.ids))
                or len(self.move_ids.origin_returned_move_id) != len(self.move_ids)):
            return _('Jede Rücknahmeposition muss genau einer ursprünglichen Lieferposition zugeordnet sein.')
        for move in self.move_ids:
            origin = move.origin_returned_move_id
            try:
                remaining = _cabinet_return_remaining(origin, exclude=move)
            except ValueError as exc:
                return str(exc)
            if (not dispatch_quantity(move.product_uom_qty) or move.product_uom_qty > remaining
                    or move.sab_dispatch_production_id != origin.sab_dispatch_production_id
                    or move.sab_dispatch_cabinet_label != origin.sab_dispatch_cabinet_label
                    or move.product_uom != origin.product_uom or move.product_id.tracking != 'none'
                    or move.product_id.company_id != self.company_id
                    or not self._sab_return_product_valid(move.product_id)
                    or move.move_orig_ids or move.move_dest_ids or move.rule_id
                    or not _cabinet_return_is_exact(move, self)):
                return _('Die Rücknahme stimmt nicht eindeutig mit der gebuchten Lieferung überein.')
        return False

    def _sab_return_product_valid(self, product):
        if self.sab_direct_dispatch:
            return _direct_dispatch_product_valid(self.company_id, product)
        return product.is_storable

    def action_sab_confirm_direct_delivery(self):
        """A printed document alone is never evidence of delivery."""
        return self._sab_book_cabinets(direct_delivery=True)

    def action_sab_book_cabinets(self):
        return self._sab_book_cabinets(direct_delivery=False)

    def _sab_book_cabinets(self, *, direct_delivery):
        """Post the exact prepared native delivery or selected reversal."""
        self._sab_check_cabinet_booking_role()
        picking = self.with_context({}, allowed_company_ids=[self.env.company.id])
        env = picking.env
        try:
            with env.cr.savepoint():
                picking._sab_lock_cabinet_booking_scope()
                if direct_delivery != bool(picking.sab_direct_dispatch and not picking.return_id):
                    raise ValidationError(_('Bitte die passende Bestätigung für den gewählten Lieferweg verwenden.'))
                if picking.state == 'done' and _cabinet_posting_evidence_is_consistent(picking):
                    return {'type': 'ir.actions.client', 'tag': 'reload'}
                if direct_delivery:
                    if (picking.state != 'draft' or picking.move_line_ids or picking.owner_id
                            or not _cabinet_posting_evidence_is_consistent(picking)
                            or any(move.picked for move in picking.move_ids)):
                        raise ValidationError(_('Nur ein offener Direktlieferschein kann bestätigt werden.'))
                    reason = picking.sab_cabinet_draft_review_reason()
                    if reason:
                        raise ValidationError(reason)
                    picking._sab_assign_cabinet_moves()
                if picking.state != 'assigned' or picking.sab_dispatch_booked_at or picking.owner_id:
                    raise ValidationError(_('Nur vollständig vorbereitete Lieferungen oder Rücknahmen sind buchbar.'))
                reason = picking.sab_cabinet_draft_review_reason()
                if reason:
                    raise ValidationError(reason)
                moves, order = picking.move_ids, picking.sab_dispatch_order_id
                if not picking.return_id:
                    warehouse = picking.picking_type_id.warehouse_id
                    destination = order.partner_shipping_id.with_company(order.company_id).property_stock_customer
                    if (not picking.picking_type_id.active or picking.picking_type_id.code != 'outgoing'
                            or picking.picking_type_id.company_id != picking.company_id or not warehouse
                            or warehouse.delivery_steps != 'ship_only' or picking.location_id != warehouse.lot_stock_id
                            or picking.location_id != picking.picking_type_id.default_location_src_id
                            or picking.location_id.company_id != picking.company_id or destination != picking.location_dest_id
                            or destination.usage != 'customer'):
                        raise ValidationError(_('Die native Auslieferungsroute ist nicht mehr gültig.'))
                    for move in moves:
                        production = move.sab_dispatch_production_id
                        material = (production.bom_id.line_ids.mapped('odoo_product_id')
                                    | production.bom_id.line_ids.mapped('product_id.odoo_product_id'))
                        if (move.product_id in material or move.product_id == production.bom_id.cabinet_line_id.odoo_product_id
                                or move.move_orig_ids or move.move_dest_ids or move.rule_id or move.origin_returned_move_id
                                or move.procure_method != 'make_to_stock' or not _cabinet_reservation_is_exact(move, picking)):
                            raise ValidationError(_('Nur eindeutige vollständig reservierte Fertigprodukte sind buchbar.'))
                    picking._sab_cabinet_return_type()
                    if not direct_delivery:
                        picking._sab_check_cabinet_outgoing_stock()
                expected = {m.id: dispatch_quantity(m.product_uom_qty) for m in moves}
                token = _POSTING.set(frozenset(moves.ids))
                try:
                    picking.button_validate()
                    env.flush_all()
                    if (picking.state != 'done' or not picking.date_done or set(picking.move_ids.ids) != set(expected)
                            or any(m.state != 'done' or dispatch_quantity(m.quantity) != expected[m.id]
                                   or m.move_dest_ids for m in picking.move_ids)
                            or env['stock.picking'].sudo().search_count([('backorder_id', '=', picking.id)])):
                        raise ValidationError(_('Native Buchung war nicht vollständig. Es wurde nichts gebucht.'))
                    picking.write({'sab_dispatch_booked_at': picking.date_done,
                        'sab_dispatch_booked_by_id': env.user.id,
                        'sab_dispatch_document_address': (picking.partner_id.name or '') + '\n' + picking.partner_id._display_address(),
                        'sab_dispatch_document_reference': order.client_order_ref or '',
                        'sab_dispatch_document_project': (order.sab_project_id.sab_project_reference or '') + ' ' + order.sab_project_id.name,
                        'sab_dispatch_document_order': order.name})
                finally:
                    _POSTING.reset(token)
                moves.sab_dispatch_production_id._sab_register_delivery_draft_generation()
                return {'type': 'ir.actions.client', 'tag': 'reload'}
        except LockNotAvailable as exc:
            raise ValidationError(_('Lieferung wird gleichzeitig bearbeitet. Bitte erneut öffnen.')) from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def action_sab_prepare_cabinet_return(self):
        """Prepare all remaining quantities, preserving the existing full-return action."""
        return self._sab_prepare_cabinet_return()

    def action_sab_view_cabinet_returns(self):
        """Show only returns linked to this original delivery, including cancellations."""
        self.ensure_one()
        self.check_access('read')
        if (not self.sab_dispatch_order_id or self.company_id != self.env.company
                or self.return_id or self.state != 'done'):
            raise ValidationError(_('Nur gebuchte SAB-P-Auslieferungen besitzen eine Rücknahmehistorie.'))
        action = self.sab_dispatch_order_id.action_sab_view_order_cabinet_documents()
        action['domain'].append(('return_id', '=', self.id))
        action['name'] = _('Rücknahmen zu %s') % self.name
        return action

    def action_sab_open_original_cabinet_delivery(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('stock.group_stock_user'):
            raise AccessError(_('Native Lagerberechtigung ist erforderlich.'))
        original = self.return_id
        if (not original or not self.sab_dispatch_order_id or self.company_id != self.env.company):
            raise ValidationError(_('Keine eindeutige ursprüngliche SAB-P-Auslieferung vorhanden.'))
        original.check_access('read')
        self.sab_dispatch_order_id.check_access('read')
        if (original.return_id or original.state != 'done' or original.company_id != self.company_id
                or original.sab_dispatch_order_id != self.sab_dispatch_order_id):
            raise ValidationError(_('Keine eindeutige ursprüngliche SAB-P-Auslieferung vorhanden.'))
        return self._sab_open_cabinet_picking(original)

    def action_sab_open_partial_cabinet_return(self):
        self._sab_check_cabinet_booking_role()
        if (not self.sab_dispatch_order_id or self.company_id != self.env.company
                or self.state != 'done' or self.return_id or not _cabinet_posting_evidence_is_consistent(self)):
            raise ValidationError(_('Nur gebuchte SAB-P-Auslieferungen können zurückgenommen werden.'))
        commands = []
        has_remaining = False
        try:
            for move in self.move_ids:
                remaining = _cabinet_return_remaining(move)
                has_remaining = has_remaining or remaining > 0
                commands.append(Command.create({'origin_move_id': move.id, 'remaining_quantity': remaining}))
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if (not has_remaining or self.env['stock.picking'].sudo().search_count([
                ('return_id', '=', self.id), ('state', 'not in', ('done', 'cancel'))], limit=1)):
            # Existing returns must be booked or canceled before a new one is possible.
            # Do not open an empty or unusable quantity dialog.
            return self.action_sab_view_cabinet_returns()
        wizard = self.env['sab.cabinet.return.wizard'].with_context({}, allowed_company_ids=[self.company_id.id]).create({
            'original_id': self.id, 'line_ids': commands})
        return {'type': 'ir.actions.act_window', 'name': _('Teilrücknahme vorbereiten'),
                'res_model': wizard._name, 'view_mode': 'form', 'res_id': wizard.id, 'target': 'new'}

    def _sab_prepare_cabinet_return(self, selected=None):
        """Create a native reverse picking for explicit quantities or all remaining pieces."""
        self._sab_check_cabinet_booking_role()
        original = self.with_context({}, allowed_company_ids=[self.env.company.id])
        env = original.env
        try:
            with env.cr.savepoint():
                original._sab_lock_cabinet_booking_scope()
                if (original.state != 'done' or original.return_id
                        or not _cabinet_posting_evidence_is_consistent(original) or not original.move_ids):
                    raise ValidationError(_('Nur eine nachweislich gebuchte SAB-P-Auslieferung kann zurückgenommen werden.'))
                active = env['stock.picking'].sudo().search([('return_id', '=', original.id), ('state', '!=', 'cancel')], order='id')
                if any(p.sab_dispatch_order_id != original.sab_dispatch_order_id or not p.move_ids
                       or set(p.move_ids.origin_returned_move_id.ids) - set(original.move_ids.ids)
                       or len(p.move_ids.origin_returned_move_id) != len(p.move_ids) for p in active):
                    raise ValidationError(_('Vorhandene Rücknahmen müssen geprüft werden.'))
                pending = active.filtered(lambda p: p.state != 'done')
                if pending:
                    if selected is not None or len(pending) != 1:
                        raise ValidationError(_('Es besteht bereits eine offene Rücknahme. Erst buchen oder stornieren.'))
                    picking = env['stock.picking'].browse(pending.id)
                    picking.check_access('read')
                    return original._sab_open_cabinet_picking(picking)
                remaining = {m.id: _cabinet_return_remaining(m) for m in original.move_ids}
                if selected is None:
                    selected = {mid: qty for mid, qty in remaining.items() if qty}
                    if not selected and active:
                        picking = env['stock.picking'].browse(active[-1].id)
                        picking.check_access('read')
                        return original._sab_open_cabinet_picking(picking)
                if (not selected or set(selected) - set(remaining)
                        or any(not dispatch_quantity(qty) or qty > remaining[mid] for mid, qty in selected.items())):
                    raise ValidationError(_('Rücknahmemenge übersteigt den noch offenen Umfang oder fehlt. Bitte neu öffnen.'))
                ptype = original._sab_cabinet_return_type()
                commands = []
                for move in original.move_ids.filtered(lambda m: m.id in selected):
                    if (move.product_id.tracking != 'none' or not original._sab_return_product_valid(move.product_id)
                            or move.product_id.company_id != original.company_id or move.move_orig_ids or move.move_dest_ids):
                        raise ValidationError(_('Nur eindeutig gebuchte Fertigprodukte können zurückgenommen werden.'))
                    vals = {'product_id': move.product_id.id, 'product_uom_qty': selected[move.id], 'product_uom': move.product_uom.id,
                        'company_id': original.company_id.id, 'location_id': original.location_dest_id.id,
                        'location_dest_id': original.location_id.id, 'origin_returned_move_id': move.id,
                        'sab_dispatch_production_id': move.sab_dispatch_production_id.id,
                        'sab_dispatch_cabinet_label': move.sab_dispatch_cabinet_label,
                        'description_picking': move.sab_dispatch_cabinet_label, 'procure_method': 'make_to_stock'}
                    if 'name' in env['stock.move']._fields:
                        vals['name'] = move.sab_dispatch_cabinet_label
                    commands.append(Command.create(vals))
                token = _CREATION.set(True)
                try:
                    picking = env['stock.picking'].create({'company_id': original.company_id.id,
                        'sab_direct_dispatch': original.sab_direct_dispatch,
                        'partner_id': original.partner_id.id, 'picking_type_id': ptype.id,
                        'location_id': original.location_dest_id.id, 'location_dest_id': original.location_id.id,
                        'origin': _('Rücknahme von %s') % original.name, 'return_id': original.id,
                        'sab_dispatch_order_id': original.sab_dispatch_order_id.id, 'move_ids': commands})
                finally:
                    _CREATION.reset(token)
                token = _RESERVATION.set(frozenset(picking.move_ids.ids))
                try:
                    picking.move_ids.with_context(bypass_entire_pack=True)._action_confirm(merge=False, create_proc=False)
                    picking.move_ids.with_context(bypass_entire_pack=True)._action_assign()
                    env.flush_all()
                    reason = picking._sab_cabinet_return_review_reason()
                    if reason:
                        raise ValidationError(reason)
                finally:
                    _RESERVATION.reset(token)
                original.move_ids.sab_dispatch_production_id._sab_register_delivery_draft_generation()
                return original._sab_open_cabinet_picking(picking)
        except LockNotAvailable as exc:
            raise ValidationError(_('Lieferung wird gleichzeitig bearbeitet. Bitte erneut öffnen.')) from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def _sab_open_cabinet_picking(self, picking):
        return {'type': 'ir.actions.act_window', 'name': _('SAB-P Lieferung / Rücknahme'), 'res_model': 'stock.picking',
            'view_mode': 'form', 'views': [(self.env.ref('sab_project.view_sab_cabinet_delivery_picking_form').id, 'form')],
            'res_id': picking.id, 'target': 'current'}

    def sab_cabinet_report_review_reason(self):
        self.ensure_one()
        if self.state != 'done':
            return self.sab_cabinet_draft_review_reason()
        self.check_access('read')
        if (not self.sab_dispatch_order_id or not _cabinet_posting_evidence_is_consistent(self)
                or not self.sab_dispatch_document_order or not self.move_ids
                or any(m.state != 'done' or not dispatch_quantity(m.quantity)
                       or dispatch_quantity(m.quantity) != dispatch_quantity(m.product_uom_qty) for m in self.move_ids)):
            return _('Kein nachgewiesen vollständig gebuchter SAB-P-Lieferschein.')
        return False

    def action_sab_print_cabinet_delivery_draft(self):
        self.ensure_one()
        reason = self.sab_cabinet_report_review_reason()
        if reason:
            raise ValidationError(reason)
        return self.env.ref('sab_project.action_report_sab_cabinet_delivery_draft').report_action(self)


class StockQuantCabinetReservation(models.Model):
    _inherit = 'stock.quant'

    def _get_gather_domain(self, product_id, location_id, lot_id=None, package_id=None, owner_id=None, strict=False):
        domain = super()._get_gather_domain(product_id, location_id, lot_id, package_id, owner_id, strict)
        scope = _CABINET_QUANT_SCOPE.get()
        if (scope and not strict and scope[0] is self.env.cr and scope[1] == self.env.uid
                and scope[3:] == (product_id.id, location_id.id)):
            domain &= Domain(_cabinet_quant_eligibility(scope[2]))
        return domain


class StockMoveCabinetDelivery(models.Model):
    _inherit = 'stock.move'

    sab_dispatch_production_id = fields.Many2one('sab.production.order', string='SAB-P Lieferverteiler',
        readonly=True, copy=False, index=True, ondelete='restrict')
    sab_dispatch_cabinet_label = fields.Char(string='Verteilerbezeichnung (Lieferentwurf)', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if not _CREATION.get():
            defaults = self.default_get(['picking_id', 'sab_dispatch_production_id', 'sab_dispatch_cabinet_label', 'origin_returned_move_id'])
            for vals in vals_list:
                picking = self.env['stock.picking'].browse(vals.get('picking_id', defaults.get('picking_id')) or [])
                origin = self.browse(vals.get('origin_returned_move_id', defaults.get('origin_returned_move_id')) or [])
                if (origin.sab_dispatch_production_id or picking.sab_dispatch_order_id or 'sab_dispatch_production_id' in vals
                        or 'sab_dispatch_cabinet_label' in vals or defaults.get('sab_dispatch_production_id')
                        or defaults.get('sab_dispatch_cabinet_label')):
                    raise ValidationError(_('Keine manuelle Position in einem SAB-P-Lieferentwurf.'))
        return super().create(vals_list)

    def write(self, vals):
        if not _CREATION.get():
            target = self.env['stock.picking'].browse(vals.get('picking_id') or [])
            if ('sab_dispatch_production_id' in vals or 'sab_dispatch_cabinet_label' in vals
                    or target.sab_dispatch_order_id
                    or (vals.get('origin_returned_move_id') and self.browse(vals['origin_returned_move_id']).sab_dispatch_production_id)):
                raise ValidationError(_('Lieferverteiler und Lieferentwurf dürfen nicht direkt zugeordnet werden.'))
            if self.filtered(lambda m: m.sab_dispatch_production_id or m.picking_id.sab_dispatch_order_id):
                protected = {'picking_id', 'product_id', 'product_uom', 'product_uom_qty', 'quantity', 'picked',
                    'company_id', 'location_id', 'location_dest_id', 'location_final_id', 'move_line_ids',
                    'origin_returned_move_id', 'move_orig_ids', 'move_dest_ids', 'propagate_cancel',
                    'rule_id', 'procure_method', 'picking_type_id', 'is_inventory', 'scrapped', 'reference_ids'}
                if 'sale_line_id' in vals and self.picking_id.filtered('sab_direct_dispatch'):
                    protected.add('sale_line_id')
                reserving = bool(_RESERVATION.get()) and _reservation_covers(self)
                cancelling = _cancellation_covers(self)
                posting = bool(_POSTING.get()) and _posting_covers(self)
                if posting and vals.get('picked') is True:
                    protected.discard('picked')
                # Odoo _push_apply writes an empty unlink-command list even for a terminal move.
                # This is not a permission to alter the movement graph.
                if (posting and set(vals) == {'move_dest_ids'} and vals['move_dest_ids'] == []
                        and not any(m.move_dest_ids for m in self)):
                    protected.discard('move_dest_ids')
                if reserving:
                    protected -= {'quantity', 'move_line_ids'}
                if cancelling:
                    protected -= {'move_orig_ids', 'procure_method'}
                    # Native _action_cancel clears the picked flag before cancelling.
                    if vals.get('picked') is False:
                        protected.discard('picked')
                permitted_states = {'done'} if posting else set()
                if reserving:
                    permitted_states.update(('confirmed', 'partially_available', 'assigned'))
                if cancelling:
                    permitted_states.update(('confirmed', 'partially_available', 'waiting', 'cancel'))
                if set(vals) & protected or ('state' in vals and vals['state'] not in permitted_states):
                    raise ValidationError(_('Lieferentwurf nicht bearbeiten; bei Bedarf stornieren und neu erstellen.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda m: m.sab_dispatch_production_id or m.picking_id.sab_dispatch_order_id):
            raise ValidationError(_('Positionen eines SAB-P-Lieferentwurfs dürfen nicht gelöscht werden.'))
        return super().unlink()

    def copy_data(self, default=None):
        if self.filtered(lambda m: m.sab_dispatch_production_id or m.picking_id.sab_dispatch_order_id):
            _blocked()
        return super().copy_data(default)

    def _search_picking_for_assignation_domain(self):
        return list(super()._search_picking_for_assignation_domain()) + [('sab_dispatch_order_id', '=', False)]

    def _action_confirm(self, merge=True, merge_into=False, create_proc=True):
        if self.filtered('sab_dispatch_production_id'):
            if not _reservation_covers(self) or merge_into:
                _blocked()
            merge, create_proc = False, False
        return super()._action_confirm(merge=merge, merge_into=merge_into, create_proc=create_proc)

    def _update_reserved_quantity_vals(self, need, location_id, lot_id=None, package_id=None, owner_id=None, strict=True):
        self.ensure_one()
        if (strict or self.id not in _RESERVATION.get() or not self.sab_dispatch_production_id
                or self.origin_returned_move_id or location_id != self.location_id):
            return super()._update_reserved_quantity_vals(need, location_id, lot_id, package_id, owner_id, strict)
        # Scope the non-strict native quant search to this exact protected move.
        # Strict quant updates, ordinary moves and returns retain native behavior.
        token = _CABINET_QUANT_SCOPE.set((self.env.cr, self.env.uid, self.company_id.id,
                                          self.product_id.id, location_id.id))
        try:
            return super()._update_reserved_quantity_vals(need, location_id, lot_id, package_id, owner_id, strict)
        finally:
            _CABINET_QUANT_SCOPE.reset(token)

    def _action_assign(self, *args, **kwargs):
        if self.filtered('sab_dispatch_production_id') and not _reservation_covers(self):
            _blocked()
        return super()._action_assign(*args, **kwargs)

    def _action_done(self, *args, **kwargs):
        if self.filtered('sab_dispatch_production_id') and not (_POSTING.get() and _posting_covers(self)):
            _blocked()
        return super()._action_done(*args, **kwargs)

    def _action_cancel(self, *args, **kwargs):
        token = _CANCELLATION.set(frozenset(self.ids))
        try:
            return super()._action_cancel(*args, **kwargs)
        finally:
            _CANCELLATION.reset(token)


class StockMoveLineCabinetDelivery(models.Model):
    _inherit = 'stock.move.line'

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(['move_id', 'picking_id'])
        for vals in vals_list:
            move = self.env['stock.move'].browse(vals.get('move_id', defaults.get('move_id')) or [])
            picking = self.env['stock.picking'].browse(vals.get('picking_id', defaults.get('picking_id')) or [])
            if move.sab_dispatch_production_id or move.picking_id.sab_dispatch_order_id or picking.sab_dispatch_order_id:
                if not _reservation_covers(move) or (picking and picking != move.picking_id):
                    _blocked()
        return super().create(vals_list)

    def write(self, vals):
        move = self.env['stock.move'].browse(vals.get('move_id') or [])
        picking = self.env['stock.picking'].browse(vals.get('picking_id') or [])
        if (move.sab_dispatch_production_id or move.picking_id.sab_dispatch_order_id or picking.sab_dispatch_order_id
                or self.filtered(lambda line: line.move_id.sab_dispatch_production_id or line.picking_id.sab_dispatch_order_id)):
            # Native _inverse_picked clears the flag on reserved lines during cancellation.
            clearing_for_cancel = (set(vals) == {'picked'} and vals['picked'] is False
                                   and _cancellation_covers_lines(self))
            posting = (bool(_POSTING.get()) and _posting_covers(self.move_id)
                       and (set(vals) == {'date'} or (set(vals) == {'picked'} and vals['picked'] is True)))
            if not clearing_for_cancel and not posting and (not _reservation_covers(self.move_id) or 'move_id' in vals or 'picking_id' in vals):
                _blocked()
        return super().write(vals)

    def unlink(self):
        if (self.filtered(lambda line: line.move_id.sab_dispatch_production_id or line.picking_id.sab_dispatch_order_id)
                and not _cancellation_covers_lines(self) and not _reservation_covers(self.move_id)):
            _blocked()
        return super().unlink()


class SabCabinetDeliveryWizard(models.TransientModel):
    _name = 'sab.cabinet.delivery.wizard'
    _description = 'SAB-P Lieferentwurf aus Projekt'

    project_id = fields.Many2one('project.project', required=True, readonly=True)
    order_id = fields.Many2one('sale.order', string='Kundenauftrag')
    order_fixed = fields.Boolean(string='Fester Kundenauftrag', readonly=True, copy=False)
    production_fixed_id = fields.Many2one('sab.production.order', string='Fester Fertigungsauftrag',
        readonly=True, copy=False, ondelete='cascade')
    reload_notice = fields.Text(string='Auswahlprüfung', readonly=True)
    company_id = fields.Many2one(related='order_id.company_id')
    picking_type_id = fields.Many2one('stock.picking.type', string='Auslieferung aus Lager')
    eligible_picking_type_ids = fields.Many2many(
        'stock.picking.type', compute='_compute_eligible_delivery_picking_types',
        compute_sudo=False, string='Zulässige direkte Auslieferungslager')
    line_ids = fields.One2many('sab.cabinet.delivery.wizard.line', 'wizard_id', string='Verteiler')
    has_ready_selection = fields.Boolean(compute='_compute_has_ready_selection', compute_sudo=False)
    selected_stock_overview = fields.Text(string='Fertigproduktbestand der Auswahl', compute='_compute_selected_stock_overview', compute_sudo=False)
    picking_id = fields.Many2one('stock.picking', readonly=True, copy=False)

    @api.depends('picking_id', 'line_ids.quantity', 'line_ids.available_quantity', 'line_ids.approved_quantity')
    def _compute_has_ready_selection(self):
        # Use the visible selection, including unsaved edits in the inline list.
        # The actual approval is checked separately on locked production rows.
        for wizard in self:
            wizard.has_ready_selection = not wizard.picking_id and any(
                line.quantity > 0 and line.available_quantity > 0 and not line.approved_quantity
                for line in wizard.line_ids)

    @api.model_create_multi
    def create(self, vals_list):
        if any('picking_id' in vals for vals in vals_list) or self.default_get(['picking_id']).get('picking_id'):
            raise ValidationError(_('Lieferentwurf kann nicht vorgegeben werden.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'picking_id' in vals:
            raise ValidationError(_('Lieferentwurf kann nicht geändert werden.'))
        for wizard in self:
            if 'production_fixed_id' in vals and (vals['production_fixed_id'] or False) != (wizard.production_fixed_id.id or False):
                raise ValidationError(_('Der feste Verteiler kann nicht geändert werden.'))
            if ('project_id' in vals and vals['project_id'] != wizard.project_id.id
                    or 'order_fixed' in vals and bool(vals['order_fixed']) != wizard.order_fixed):
                raise ValidationError(_('Projekt und Auftragsbindung des Lieferdialogs können nicht geändert werden.'))
            if ('order_id' in vals and vals['order_id'] != wizard.order_id.id
                    and (wizard.order_fixed or wizard.picking_id)):
                raise ValidationError(_('Der Kundenauftrag ist in diesem Lieferdialog fest vorgegeben.'))
        return super().write(vals)

    def _check_scope(self):
        self.ensure_one()
        if not (self.env.user.has_group('project.group_project_manager') and self.env.user.has_group('stock.group_stock_user')):
            raise AccessError(_('Projektleitung und native Lagerberechtigung sind erforderlich.'))
        self.project_id.check_access('read')
        self.order_id.check_access('read')
        if (not self.order_id or self.order_id.sab_project_id != self.project_id
                or self.order_id.company_id != self.env.company or self.order_id.state not in ('sale', 'done')
                or self.order_id.sab_purchase_ntg_review):
            raise ValidationError(_('Nur ein verbindlicher Kundenauftrag dieses Projekts und der aktiven Firma ist zulässig.'))

        fixed = self.production_fixed_id
        if fixed:
            fixed.check_access('read')
            if (not self.order_fixed or fixed.order_id != self.order_id or fixed.project_id != self.project_id
                    or fixed.bom_id.bom_scope != 'cabinet'
                    or fixed.bom_id.cabinet_line_id.order_id != self.order_id):
                raise ValidationError(_('Der feste Verteiler gehört nicht zum gewählten Kundenauftrag.'))
            if self.line_ids.filtered(lambda line: line.production_id != fixed
                                      or line.cabinet_line_id != fixed.bom_id.cabinet_line_id):
                raise ValidationError(_('In diesem Lieferdialog ist ausschließlich der feste Verteiler zulässig.'))

    def _has_unlinked_customer_delivery(self):
        self.ensure_one()
        return _has_unlinked_customer_delivery(self.env, self.order_id)

    def _line_commands(self):
        if not self.order_id:
            return [Command.clear()]
        self._check_scope()
        domain = [('order_id', '=', self.order_id.id), ('project_id', '=', self.project_id.id),
                  ('bom_id.bom_scope', '=', 'cabinet')]
        if self.production_fixed_id:
            domain.append(('id', '=', self.production_fixed_id.id))
        productions = self.env['sab.production.order'].search(domain, order='id')
        result = [Command.clear()]
        history_review = self._has_unlinked_customer_delivery()
        direct_eligible = _cabinet_delivery_type_eligible(self.order_id.warehouse_id.out_type_id, self.order_id.company_id)
        for production in productions:
            moves = self.env['stock.move'].sudo().search([('sab_dispatch_production_id', '=', production.id)])
            release_state = dispatch_state(production)
            approved, reserved, delivered, available, review = _cabinet_selection_totals(
                production, moves, release_state)
            products = moves.filtered(lambda m: m.state != 'cancel').product_id
            stocked = bool(_cabinet_stock_route_jobs(production, moves))
            direct = bool(moves.filtered(lambda m: m.state != 'cancel' and m.picking_id.sab_direct_dispatch))
            review = review or (stocked and direct)
            display = _cabinet_selection_display(
                production.sab_dispatch_ordered_quantity, release_state,
                production.state == 'done' and bool(production.finished_at),
                reserved, delivered, available, review, history_review, len(products))
            route, direct_qty = _cabinet_delivery_route_snapshot(
                release_state, stocked, direct, approved, available, display['review'], direct_eligible)
            display.update(delivery_route=route, direct_available_quantity=direct_qty)
            if (available and not display['review']
                    and not self._eligible_finished_products(production)):
                if direct_qty:
                    display['delivery_status'] = _('Freigegeben – Direktlieferung möglich')
                else:
                    display['delivery_status'] = (_('Freigegeben · Fertigprodukt fehlt') if release_state == 'released'
                                                  else _('Freigabe und Fertigprodukt offen'))
            result.append(Command.create({'production_id': production.id,
                'cabinet_line_id': production.bom_id.cabinet_line_id.id,
                'cabinet_name': production.sab_dispatch_cabinet_name,
                'ordered_quantity': production.sab_dispatch_ordered_quantity, 'approved_quantity': approved,
                'reserved_quantity': reserved, 'delivered_quantity': delivered, **display,
                'product_id': products.id if len(products) == 1 and not direct else False}))
        if self.production_fixed_id:
            return result
        # The commissioned cabinet headers remain the source even if the
        # BOM or production order has not yet been created.
        cabinets = self.order_id.sab_calculation_line_ids.filtered(lambda line: line.line_type == 'cabinet')
        cabinets.check_access('read')
        visible_boms = self.order_id.sab_bom_ids.filtered(lambda bom: bom.bom_scope == 'cabinet')
        visible_boms.check_access('read')
        represented = productions.bom_id.cabinet_line_id
        bom_cabinets = visible_boms.cabinet_line_id
        for cabinet in (cabinets - represented).sorted(key=lambda line: (line.sequence, line.id)):
            result.append(Command.create(_cabinet_unstarted_selection_values(
                cabinet, cabinet in bom_cabinets, history_review)))
        return result

    def _eligible_delivery_picking_types(self):
        self.ensure_one()
        PickingType = self.env['stock.picking.type']
        order = self.order_id
        if (not order or order.company_id != self.env.company
                or order.sab_project_id != self.project_id
                or order.state not in ('sale', 'done') or order.sab_purchase_ntg_review):
            return PickingType
        return PickingType.search([
            ('active', '=', True), ('company_id', '=', order.company_id.id),
            ('code', '=', 'outgoing'), ('warehouse_id.delivery_steps', '=', 'ship_only'),
        ]).filtered(lambda picking_type: _cabinet_delivery_type_eligible(picking_type, order.company_id))

    def _sab_select_delivery_picking_type(self, *, preserve=False):
        self.ensure_one()
        eligible = self._eligible_delivery_picking_types()
        if preserve and self.picking_type_id:
            if self.picking_type_id not in eligible:
                self.picking_type_id = False
            return
        self.picking_type_id = eligible if len(eligible) == 1 else False

    @api.depends_context('uid', 'company')
    @api.depends('order_id', 'order_id.company_id', 'order_id.state',
                 'order_id.sab_project_id', 'order_id.sab_purchase_ntg_review', 'project_id')
    def _compute_eligible_delivery_picking_types(self):
        for wizard in self:
            wizard.eligible_picking_type_ids = wizard._eligible_delivery_picking_types()

    @api.onchange('order_id')
    def _onchange_order_id(self):
        self.reload_notice = False
        self._sab_select_delivery_picking_type()
        self.line_ids = self._line_commands()

    def action_reload_cabinets(self):
        self.ensure_one()
        self.check_access('write')
        self._check_scope()
        if self.picking_id:
            return self._open_picking()
        selections = [(line.production_id.id, line.cabinet_line_id.id,
                       line.product_id, line.quantity, line.cabinet_name)
                      for line in self.line_ids
                      if line.quantity or (line.product_id and line.available_quantity > 0)]
        self._sab_select_delivery_picking_type(preserve=True)
        self.line_ids = self._line_commands()
        discarded = []
        seen = set()
        for production_id, cabinet_id, product, quantity, name in selections:
            key = (production_id, cabinet_id)
            if key in seen:
                continue
            seen.add(key)
            matches = self.line_ids.filtered(lambda line: production_id and cabinet_id
                and line.production_id.id == production_id and line.cabinet_line_id.id == cabinet_id)
            if (sum((p, c) == key for p, c, *_rest in selections) != 1
                    or len(matches) != 1 or matches.review or not product
                    or product not in matches.eligible_product_ids
                    or (quantity and (not dispatch_quantity(quantity) or quantity > matches.available_quantity))):
                discarded.append(name or _('Unbekannter Verteiler'))
                continue
            matches.write({'product_id': product.id, 'quantity': quantity})
        self.reload_notice = (_('Auswahl nicht mehr zulässig, bitte neu wählen: %s') % ', '.join(discarded)
                              if discarded else False)
        return self._open()

    def action_sab_reload_direct_quantities(self):
        """Refresh only the chosen direct-delivery rows, without a stock selection."""
        self.ensure_one()
        self.check_access('write')
        self._check_scope()
        if self.picking_id:
            return self._open_picking()
        selections = [(line.production_id.id, line.cabinet_line_id.id, line.quantity, line.cabinet_name)
                      for line in self.line_ids]
        rows = [command[2] for command in self._line_commands() if command[0] == 0]
        refreshed, reset = _cabinet_direct_reload_values(rows, selections)
        self.line_ids = [Command.clear(), *(Command.create(row) for row in refreshed)]
        self.reload_notice = (_('Nicht mehr direkt auswählbar oder Menge zurückgesetzt: %s. Bitte die Mengen erneut prüfen.')
                              % ', '.join(reset) if reset else False)
        return dict(self._open(), name=_('Direktlieferschein – Liefermengen wählen'),
                    views=[(self.env.ref('sab_project.view_sab_direct_delivery_quantities_form').id, 'form')])

    def _sab_direct_delivery_candidates(self):
        """Shared, read-only preflight for all direct quantity-selection entries."""
        self.ensure_one()
        self._check_scope()
        order = self.order_id
        if not _cabinet_delivery_type_eligible(order.warehouse_id.out_type_id, order.company_id):
            raise ValidationError(_('Das Auftragslager benötigt eine direkte einstufige Kundenauslieferung.'))
        candidates = self.line_ids.filtered(lambda line: line.production_id and
            line.approved_quantity > 0 and line.available_quantity > 0 and not line.review)
        jobs = candidates.production_id
        if jobs:
            moves = self.env['stock.move'].sudo().search([
                ('sab_dispatch_production_id', 'in', jobs.ids), ('state', '!=', 'cancel')])
            stocked = _cabinet_stock_route_jobs(jobs, moves)
            candidates = candidates.filtered(lambda line: line.production_id not in stocked)
        return candidates

    def action_sab_open_direct_quantities(self):
        """Switch from the project/order overview to an explicit direct-delivery selection."""
        self.ensure_one()
        self.check_access('write')
        self._check_scope()
        if self.picking_id:
            return self._open_picking()
        order = self.order_id
        if not _cabinet_delivery_type_eligible(order.warehouse_id.out_type_id, order.company_id):
            raise ValidationError(_('Das Auftragslager benötigt eine direkte einstufige Kundenauslieferung.'))
        # A fresh, order-bound wizard leaves the previous warehouse selection untouched.
        action = self.project_id._sab_open_cabinet_delivery_wizard(
            order=order, production=self.production_fixed_id or None)
        wizard = self.env[self._name].browse(action['res_id'])
        candidates = wizard._sab_direct_delivery_candidates()
        if not candidates:
            raise ValidationError(_('Keine freigegebenen offenen Verteiler für einen Direktlieferschein vorhanden. Lager- und bestehende Lieferbelege bitte separat öffnen.'))
        (wizard.line_ids - candidates).unlink()
        # Opening the dialog neither selects quantities nor creates a delivery.
        candidates.write({'quantity': 0})
        return dict(action, name=_('Direktlieferschein – Liefermengen wählen'),
                    views=[(self.env.ref('sab_project.view_sab_direct_delivery_quantities_form').id, 'form')])

    def action_sab_open_full_order(self):
        self.ensure_one()
        self.check_access('read')
        self._check_scope()
        if not self.production_fixed_id or self.picking_id:
            raise ValidationError(_('Nur eine noch nicht gebuchte Verteiler-Auswahl kann erweitert werden.'))
        return self.order_id.action_sab_create_order_cabinet_delivery()

    def _open(self):
        return {'type': 'ir.actions.act_window', 'name': _('Lieferschein erstellen (Entwurf)'),
            'res_model': self._name, 'view_mode': 'form',
            'views': [(self.env.ref('sab_project.view_sab_cabinet_delivery_wizard_form').id, 'form')],
            'res_id': self.id, 'target': 'new'}

    def _open_picking(self):
        self.ensure_one()
        self.picking_id.check_access('read')
        if (self.picking_id.sab_dispatch_order_id != self.order_id
                or self.picking_id.sab_dispatch_project_id != self.project_id
                or self.picking_id.company_id != self.env.company
                or (self.production_fixed_id and self.picking_id.move_ids.sab_dispatch_production_id != self.production_fixed_id)):
            raise ValidationError(_('Der vorhandene Lieferentwurf gehört nicht zum gewählten Auftrag, Projekt und Verteiler.'))
        return {'type': 'ir.actions.act_window', 'name': _('SAB-P Lieferentwurf'), 'res_model': 'stock.picking',
            'view_mode': 'form', 'views': [(self.env.ref('sab_project.view_sab_cabinet_delivery_picking_form').id, 'form')],
            'res_id': self.picking_id.id, 'target': 'current'}

    def _sab_selected_stock_readiness(self):
        """Preview the complete selected delivery, not each cabinet separately."""
        self.ensure_one()
        self._check_scope()
        ptype = self.picking_type_id
        ptype.check_access('read')
        if not _cabinet_delivery_type_eligible(ptype, self.company_id):
            raise ValidationError(_('Bitte ein zulässiges direktes Auslieferungslager wählen.'))
        selected = self.line_ids.filtered(lambda line: line.quantity != 0)
        if not selected:
            return []
        if self._has_unlinked_customer_delivery():
            raise ValidationError(_('Native Kundenbewegungen ohne eindeutige Verteilerzuordnung vorhanden. Lieferhistorie prüfen.'))
        demands = defaultdict(int)
        products = self.env['product.product']
        seen = set()
        for line in selected:
            quantity = dispatch_quantity(line.quantity)
            production, product = line.production_id, line.product_id
            if (not quantity or not production or not product or line.review
                    or line.cabinet_line_id != production.bom_id.cabinet_line_id
                    or production.id in seen or quantity > line.available_quantity
                    or product not in self._eligible_finished_products(production)):
                raise ValidationError(_('Bitte gültige fertiggestellte Verteiler, Fertigprodukte und Liefermengen wählen.'))
            moves = self.env['stock.move'].sudo().search([('sab_dispatch_production_id', '=', production.id)])
            available, review = _cabinet_selection_totals(production, moves, dispatch_state(production))[3:]
            if review or quantity > available:
                raise ValidationError(_('Liefermenge übersteigt den noch verfügbaren Freigabeumfang. Bitte neu öffnen.'))
            seen.add(production.id)
            demands[product.id] += quantity
            products |= product
        return _cabinet_stock_readiness_rows(self.env, self.company_id,
            ptype.default_location_src_id, products, demands)

    @api.depends_context('uid', 'company')
    @api.depends('order_id', 'project_id', 'picking_type_id', 'picking_id',
                 'line_ids.product_id', 'line_ids.quantity', 'line_ids.available_quantity', 'line_ids.review')
    def _compute_selected_stock_overview(self):
        for wizard in self:
            wizard.selected_stock_overview = False
            if not wizard.order_id or not wizard.picking_type_id or wizard.picking_id:
                continue
            if not any(wizard.line_ids.mapped('quantity')):
                continue
            try:
                wizard.selected_stock_overview = _cabinet_stock_readiness_text(wizard._sab_selected_stock_readiness())
            except AccessError:
                wizard.selected_stock_overview = _('Keine Lagerleseberechtigung.')
            except ValidationError as exc:
                wizard.selected_stock_overview = str(exc)

    def _eligible_finished_products(self, production):
        """Only finished cabinets of this order can be prepared for delivery."""
        self.ensure_one()
        Product = self.env['product.product']
        order = self.order_id
        if (not production or not order or not self.project_id
                or order.company_id != self.env.company or order.sab_project_id != self.project_id
                or order.state not in ('sale', 'done') or order.sab_purchase_ntg_review
                or not self.env.user.has_group('project.group_project_manager')
                or not self.env.user.has_group('stock.group_stock_user')):
            return Product
        self.project_id.check_access('read')
        order.check_access('read')
        production.check_access('read')
        if (production.order_id != order or production.project_id != self.project_id
                or (self.production_fixed_id and production != self.production_fixed_id)
                or dispatch_state(production) not in ('ready', 'released')):
            return Product
        material = production.bom_id.line_ids.mapped('odoo_product_id') | production.bom_id.line_ids.mapped('product_id.odoo_product_id')
        fixed = self.env['stock.move'].sudo().search([
            ('sab_dispatch_production_id', '=', production.id), ('state', '!=', 'cancel'),
        ]).product_id
        domain = _cabinet_finished_product_domain(order.company_id, self.env.ref('uom.product_uom_unit'),
            material, production.bom_id.cabinet_line_id.odoo_product_id, fixed)
        return Product.search(domain)

    def _check_finished_product(self, production, product, moves):
        product.check_access('read')
        material = production.bom_id.line_ids.mapped('odoo_product_id') | production.bom_id.line_ids.mapped('product_id.odoo_product_id')
        if (not product or not product.active or product.company_id != self.company_id or product.type != 'consu'
                or not product.is_storable or product.tracking != 'none' or product.uom_id != self.env.ref('uom.product_uom_unit')
                or not product.product_tmpl_id.sab_is_finished_switchboard or product.product_tmpl_id.sab_is_cabinet_product
                or product == production.bom_id.cabinet_line_id.odoo_product_id or product in material):
            raise ValidationError(_('Wählen Sie ein ausdrücklich gekennzeichnetes, firmeneigenes Fertigprodukt in Stück, kein Gehäuse oder Einzelbauteil.'))
        active_moves = moves.filtered(lambda m: m.state != 'cancel')
        if active_moves and active_moves.product_id != product:
            raise ValidationError(_('Das Fertigprodukt des Verteilers ist bereits durch einen Lieferentwurf festgelegt.'))

    def action_create_delivery_draft(self):
        return self._sab_create_delivery_draft(release_ready=False)

    def action_sab_release_and_prepare_delivery(self):
        """Explicitly approve selected finished cabinets and prepare one unreserved draft."""
        return self._sab_create_delivery_draft(release_ready=True)

    def action_sab_create_direct_delivery_draft(self):
        """Confirm quantities, not the physical delivery; use the existing locked path."""
        return self.with_context({}, allowed_company_ids=[self.env.company.id])._sab_create_delivery_draft(
            release_ready=False, direct=True)

    def _sab_create_delivery_draft(self, *, release_ready, direct=False):
        self.ensure_one()
        self.check_access('write')
        self._check_scope()
        env = self.env
        env.flush_all()
        try:
            with env.cr.savepoint():
                env.cr.execute('SELECT id FROM sab_cabinet_delivery_wizard WHERE id = %s FOR UPDATE NOWAIT', [self.id])
                if not env.cr.fetchone():
                    raise ValidationError(_('Lieferdialog wurde gelöscht.'))
                env.cr.execute('SELECT id FROM sab_cabinet_delivery_wizard_line WHERE wizard_id = %s ORDER BY id FOR UPDATE NOWAIT', [self.id])
                env.cr.fetchall()
                env.invalidate_all(flush=False)
                self.check_access('write')
                self._check_scope()
                if self.picking_id:
                    return self._open_picking()
                selected = self.line_ids.filtered(lambda line: line.quantity != 0)
                if any(not line.production_id for line in selected):
                    raise ValidationError(_('Nur Verteiler mit zugehörigem Fertigungsauftrag sind auswählbar.'))
                if not selected or any(not dispatch_quantity(line.quantity) or (not direct and not line.product_id)
                                       for line in selected):
                    raise ValidationError(_('Wählen Sie positive ganze Liefermengen und bei Lagerlieferung Fertigprodukte.'))
                if direct:
                    self.picking_type_id = self.order_id.warehouse_id.out_type_id
                    if not _cabinet_delivery_type_eligible(self.picking_type_id, self.order_id.company_id):
                        raise ValidationError(_('Das Auftragslager benötigt eine direkte einstufige Kundenauslieferung.'))
                    selected.write({'product_id': self.order_id.company_id._sab_direct_dispatch_product().id})
                    # First use provisions the company item and writes wizard lines here,
                    # after the initial flush. Persist both before invalidating ORM caches.
                    env.flush_all()
                productions, products = selected.production_id, selected.product_id
                if len(productions) != len(selected):
                    raise ValidationError(_('Jeder Verteiler darf nur einmal gewählt werden.'))
                productions.check_access('read')
                products.check_access('read')
                lock_dispatch_rows(env.cr, 'sab_production_order', productions.ids)
                lock_dispatch_rows(env.cr, 'sale_order', self.order_id.ids)
                lock_dispatch_rows(env.cr, 'project_project', self.project_id.ids)
                env.invalidate_all(flush=False)
                boms, steps = productions.bom_id, productions.step_ids
                for table, records in [('sab_project_bom', boms), ('sab_offer_calculation_line', boms.cabinet_line_id), ('sab_production_step', steps)]:
                    records.check_access('read')
                    lock_dispatch_rows(env.cr, table, records.ids)
                env.cr.execute('SELECT id FROM product_product WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [tuple(products.ids)])
                if set(row[0] for row in env.cr.fetchall()) != set(products.ids):
                    raise ValidationError(_('Fertigprodukt fehlt.'))
                templates = products.product_tmpl_id
                env.cr.execute('SELECT id FROM product_template WHERE id IN %s ORDER BY id FOR UPDATE NOWAIT', [tuple(templates.ids)])
                if set(row[0] for row in env.cr.fetchall()) != set(templates.ids):
                    raise ValidationError(_('Fertigprodukt-Stammdaten fehlen.'))
                env.invalidate_all(flush=False)
                self._check_scope()
                order, ptype = self.order_id, self.picking_type_id
                ptype.check_access('read')
                source = ptype.default_location_src_id
                destination = order.partner_shipping_id.with_company(order.company_id).property_stock_customer
                if (not _cabinet_delivery_type_eligible(ptype, order.company_id)
                        or not destination or destination.usage != 'customer'):
                    raise ValidationError(_('Nur eine direkte einstufige Kundenauslieferung aus dem Lager der aktiven Firma ist zulässig.'))
                if self._has_unlinked_customer_delivery():
                    raise ValidationError(_('Native Kundenbewegungen ohne eindeutige Verteilerzuordnung vorhanden. Lieferhistorie vor einem neuen Entwurf prüfen.'))
                commands = []
                for line in selected:
                    production, product = line.production_id, line.product_id
                    production.check_access('read')
                    if (production.order_id != order or production.project_id != self.project_id
                            or line.cabinet_line_id != production.bom_id.cabinet_line_id):
                        raise ValidationError(_('Der gewählte Verteiler gehört nicht zum Kundenauftrag. Bitte neu laden.'))
                    state = dispatch_state(production)
                    if state != 'released' and not (not direct and release_ready and state == 'ready'):
                        raise ValidationError(_('Der gewählte Verteiler ist nicht zur Auslieferung freigegeben.'))
                    moves = env['stock.move'].sudo().search([('sab_dispatch_production_id', '=', production.id)])
                    if direct:
                        if production._sab_finished_output_move():
                            raise ValidationError(_('Dieser Verteiler ist bereits eingelagert. Bitte den Lagerlieferschein verwenden.'))
                        if not _direct_dispatch_product_valid(order.company_id, product):
                            raise ValidationError(_('Der interne Lieferartikel ist nicht für die Direktlieferung geeignet.'))
                        if any(m.state != 'cancel' and (not m.picking_id.sab_direct_dispatch
                                                       or m.product_id != product) for m in moves):
                            raise ValidationError(_('Für diesen Verteiler besteht bereits ein anderer Lieferweg.'))
                    else:
                        self._check_finished_product(production, product, moves)
                    available, review = _cabinet_selection_totals(production, moves, state)[3:]
                    if review or line.quantity > available:
                        raise ValidationError(_('Liefermenge übersteigt den noch verfügbaren Freigabeumfang. Bitte neu öffnen.'))
                    if state == 'ready':
                        if (line.ordered_quantity != production.sab_dispatch_ordered_quantity
                                or line.cabinet_name != production.sab_dispatch_cabinet_name):
                            raise ValidationError(_('Der freizugebende Verteiler hat sich geändert. Bitte neu laden.'))
                        production.action_sab_release_for_dispatch()
                        if (dispatch_state(production) != 'released'
                                or production.sab_dispatch_approved_quantity != line.ordered_quantity):
                            raise ValidationError(_('Die Auslieferungsfreigabe konnte nicht bestätigt werden.'))
                    label = production.sab_dispatch_approved_cabinet_name
                    vals = {'product_id': product.id, 'product_uom_qty': line.quantity, 'product_uom': product.uom_id.id,
                        'company_id': order.company_id.id, 'location_id': source.id, 'location_dest_id': destination.id,
                        'sab_dispatch_production_id': production.id, 'sab_dispatch_cabinet_label': label,
                        'description_picking': label, 'origin': order.name}
                    if 'name' in env['stock.move']._fields:
                        vals['name'] = label
                    commands.append(Command.create(vals))
                token = _CREATION.set(True)
                try:
                    picking = env['stock.picking'].with_context({}, allowed_company_ids=[order.company_id.id]).create({'company_id': order.company_id.id, 'partner_id': order.partner_shipping_id.id,
                        'sab_direct_dispatch': direct,
                        'picking_type_id': ptype.id, 'location_id': source.id, 'location_dest_id': destination.id,
                        'origin': order.name, 'sab_dispatch_order_id': order.id, 'move_ids': commands})
                finally:
                    _CREATION.reset(token)
                if picking.state != 'draft' or len(picking.move_ids) != len(commands) or any(m.state != 'draft' or m.quantity for m in picking.move_ids):
                    raise ValidationError(_('Lieferentwurf wurde nicht ohne Buchung erzeugt.'))
                if direct:
                    reason = picking.sab_cabinet_draft_review_reason()
                    if reason:
                        raise ValidationError(reason)
                # Write a protected generation counter on each locked production so
                # repeatable-read transactions cannot allocate from an old snapshot.
                productions._sab_register_delivery_draft_generation()
                super(SabCabinetDeliveryWizard, self).write({'picking_id': picking.id})
                return self._open_picking()
        except LockNotAvailable as exc:
            raise ValidationError(_('Lieferentwurf wird gleichzeitig bearbeitet. Bitte erneut öffnen.')) from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


    def action_create_and_reserve_delivery(self):
        """Explicitly create and reserve together; never post the delivery."""
        self.ensure_one()
        self.check_access('write')
        self._check_scope()
        # A failed reservation must not leave a new draft consuming the
        # approved cabinet quantity. Existing drafts remain unchanged.
        with self.env.cr.savepoint():
            self.action_create_delivery_draft()
            self.picking_id.action_sab_reserve_cabinets()
            return self._open_picking()


class SabCabinetDeliveryWizardLine(models.TransientModel):
    _name = 'sab.cabinet.delivery.wizard.line'
    _description = 'SAB-P Lieferentwurf Verteiler'

    wizard_id = fields.Many2one('sab.cabinet.delivery.wizard', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='wizard_id.company_id')
    production_id = fields.Many2one('sab.production.order', readonly=True)
    cabinet_line_id = fields.Many2one('sab.offer.calculation.line', readonly=True)
    cabinet_name = fields.Char(readonly=True)
    ordered_quantity = fields.Float(string='Beauftragt', readonly=True)
    approved_quantity = fields.Integer(string='Freigegeben', readonly=True)
    reserved_quantity = fields.Integer(string='Entwürfe / reserviert', readonly=True)
    delivered_quantity = fields.Integer(string='Gebucht (verknüpft)', readonly=True)
    available_quantity = fields.Integer(string='Noch auswählbar', readonly=True)
    open_quantity_display = fields.Char(string='Offen (Stück)', readonly=True)
    delivery_status = fields.Char(string='Lieferstatus', readonly=True)
    delivery_route = fields.Char(string='Lieferweg', readonly=True)
    direct_available_quantity = fields.Integer(string='Direkt auswählbar', readonly=True)
    review = fields.Boolean(string='Prüfung erforderlich', readonly=True)
    review_reason = fields.Char(string='Prüfhinweis', readonly=True)
    product_id = fields.Many2one('product.product', string='Fertige Schaltanlage (Produkt)')
    quantity = fields.Float(string='Jetzt vorbereiten', default=0)
    eligible_product_ids = fields.Many2many('product.product', compute='_compute_eligible_product_ids',
                                           compute_sudo=False, string='Zulässige Fertigprodukte')
    product_selection_hint = fields.Char(compute='_compute_eligible_product_ids',
                                         compute_sudo=False, string='Produktauswahl')


    def action_sab_select_direct_quantities(self):
        """Open the existing exact direct selection for this overview row."""
        self.ensure_one()
        self.check_access('read')
        wizard, production = self.wizard_id, self.production_id
        wizard.check_access('read')
        wizard._check_scope()
        if (wizard.picking_id or not production or production.order_id != wizard.order_id
                or production.project_id != wizard.project_id
                or production.bom_id.cabinet_line_id != self.cabinet_line_id):
            raise ValidationError(_('Bitte einen Verteiler des aktuellen Lieferdialogs auswählen.'))
        return production.action_sab_prepare_direct_delivery_quantities()

    def action_sab_view_finished_stock(self):
        """Inspect the same native stock scope as the reservation preview, without writing stock."""
        self.ensure_one()
        self.check_access('read')
        wizard, product = self.wizard_id, self.product_id
        wizard.check_access('read')
        wizard._check_scope()
        ptype = wizard.picking_type_id
        ptype.check_access('read')
        if not _cabinet_delivery_type_eligible(ptype, wizard.company_id):
            raise ValidationError(_('Bitte ein zulässiges direktes Auslieferungslager wählen.'))
        if (wizard.picking_id or self.review or not product or wizard._has_unlinked_customer_delivery()
                or product not in wizard._eligible_finished_products(self.production_id)):
            raise ValidationError(_('Bitte einen gültigen fertiggestellten Verteiler und dessen Fertigprodukt wählen.'))
        source = ptype.default_location_src_id
        product.check_access('read')
        source.check_access('read')
        self.env['stock.quant'].with_context({}, allowed_company_ids=[wizard.company_id.id]).check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Fertigproduktbestand – %s') % product.display_name,
                'res_model': 'stock.quant', 'view_mode': 'list', 'target': 'current',
                'views': [(self.env.ref('sab_project.view_sab_cabinet_finished_quant_list').id, 'list')],
                'domain': [('product_id', '=', product.id), ('location_id', 'child_of', source.id),
                           *_cabinet_quant_eligibility(wizard.company_id.id)],
                'context': {'allowed_company_ids': [wizard.company_id.id], 'inventory_mode': False,
                            'create': False, 'edit': False, 'delete': False}}

    def action_sab_open_cabinet_source(self):
        """Open the real upstream work item without creating or releasing anything."""
        self.ensure_one()
        self.check_access('read')
        wizard, cabinet, production = self.wizard_id, self.cabinet_line_id, self.production_id
        wizard.check_access('read')
        wizard._check_scope()
        cabinet.check_access('read')
        if not cabinet or cabinet.order_id != wizard.order_id or cabinet.line_type != 'cabinet':
            raise ValidationError(_('Verteiler gehört nicht zum gewählten Kundenauftrag.'))
        if production:
            production.check_access('read')
            if (production.order_id != wizard.order_id or production.project_id != wizard.project_id
                    or production.bom_id.bom_scope != 'cabinet' or production.bom_id.cabinet_line_id != cabinet):
                raise ValidationError(_('Fertigungsauftrag gehört nicht zum gewählten Verteiler.'))
            model, view, record = 'sab.production.order', 'sab_project.view_sab_production_order_form', production
        else:
            domain = [('order_id', '=', wizard.order_id.id), ('project_id', '=', wizard.project_id.id),
                      ('bom_scope', '=', 'cabinet'), ('cabinet_line_id', '=', cabinet.id)]
            boms = self.env['sab.project.bom'].search(domain, limit=2)
            if len(boms) > 1:
                return {'type': 'ir.actions.act_window', 'name': _('Einzelstücklisten – %s') % cabinet.description,
                        'res_model': 'sab.project.bom', 'view_mode': 'list,form', 'target': 'current',
                        'views': [(self.env.ref('sab_project.view_sab_project_bom_list').id, 'list'),
                                  (self.env.ref('sab_project.view_sab_project_bom_form').id, 'form')],
                        'domain': domain, 'context': {'create': False}}
            if boms:
                model, view, record = 'sab.project.bom', 'sab_project.view_sab_project_bom_form', boms
            else:
                model, view, record = 'sale.order', False, wizard.order_id
        record.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Verteiler – %s') % cabinet.description,
                'res_model': model, 'res_id': record.id, 'view_mode': 'form', 'target': 'current',
                'views': [(self.env.ref(view).id if view else False, 'form')],
                'context': {'create': False}}

    def action_sab_view_cabinet_documents(self):
        """Find the exact drafts, deliveries and returns behind this row, including canceled ones."""
        self.ensure_one()
        self.check_access('read')
        wizard, production = self.wizard_id, self.production_id
        wizard.check_access('read')
        wizard._check_scope()
        if not production:
            raise ValidationError(_('Für diesen Verteiler ist kein Fertigungsauftrag vorhanden.'))
        production.check_access('read')
        if (production.order_id != wizard.order_id or production.project_id != wizard.project_id
                or production.bom_id.bom_scope != 'cabinet'):
            raise ValidationError(_('Der Verteiler gehört nicht zum gewählten Kundenauftrag.'))
        action = wizard.order_id.action_sab_view_order_cabinet_documents()
        action['domain'].append(('move_ids.sab_dispatch_production_id', '=', production.id))
        action['name'] = _('Lieferscheine / Rücknahmen – %s') % production.display_name
        # Keep the project's normal window action. Odoo 19 suppresses opening
        # list rows in a modal and would leave the underlying picking unreachable.
        return action

    @api.depends_context('uid', 'company')
    @api.depends('wizard_id.order_id', 'wizard_id.project_id', 'production_id',
                 'available_quantity', 'direct_available_quantity', 'review', 'product_id')
    def _compute_eligible_product_ids(self):
        for line in self:
            candidates = self.env['product.product']
            hint = False
            if line.wizard_id and line.available_quantity > 0 and not line.review:
                candidates = line.wizard_id._eligible_finished_products(line.production_id)
                if not candidates:
                    hint = (_('Direktlieferung benötigt kein Fertigprodukt. Für Lagerlieferung zuerst die Produktzuordnung prüfen.')
                            if line.direct_available_quantity else
                            _('Kein zulässiges Fertigprodukt. Über „Arbeitsstand“ offene Buchungen und Produktzuordnung prüfen. Danach Verteiler neu laden.'))
                elif line.product_id and line.product_id not in candidates:
                    hint = _('Das gewählte Fertigprodukt ist nicht mehr zulässig. Bitte neu auswählen.')
            line.eligible_product_ids = candidates
            line.product_selection_hint = hint


class SabCabinetReturnWizard(models.TransientModel):
    _name = 'sab.cabinet.return.wizard'
    _description = 'SAB-P Teilrücknahme aus Lieferschein'

    original_id = fields.Many2one('stock.picking', required=True, readonly=True)
    line_ids = fields.One2many('sab.cabinet.return.wizard.line', 'wizard_id')
    picking_id = fields.Many2one('stock.picking', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if any('picking_id' in vals for vals in vals_list) or self.default_get(['picking_id']).get('picking_id'):
            raise ValidationError(_('Rücknahme kann nicht vorgegeben werden.'))
        records = super().create(vals_list)
        records._check_return_original()
        return records

    def _check_return_original(self):
        for wizard in self:
            original = wizard.original_id
            original._sab_check_cabinet_booking_role()
            if original.company_id != wizard.env.company or not original.sab_dispatch_order_id:
                raise AccessError(_('Nur SAB-P-Lieferungen der aktiven Firma sind zulässig.'))
            if (original.state != 'done' or original.return_id or not original.sab_dispatch_booked_at
                    or not original.sab_dispatch_booked_by_id):
                raise ValidationError(_('Nur gebuchte SAB-P-Auslieferungen können zurückgenommen werden.'))

    def write(self, vals):
        if set(vals) & {'original_id', 'picking_id'}:
            raise ValidationError(_('Ursprünglicher Lieferschein und Rücknahme dürfen nicht geändert werden.'))
        return super().write(vals)

    def action_prepare_return(self):
        self.ensure_one()
        self.check_access('write')
        env = self.env
        env.flush_all()
        try:
            with env.cr.savepoint():
                env.cr.execute('SELECT id FROM sab_cabinet_return_wizard WHERE id = %s FOR UPDATE NOWAIT', [self.id])
                if not env.cr.fetchone():
                    raise ValidationError(_('Rücknahmedialog wurde gelöscht.'))
                env.cr.execute('SELECT id FROM sab_cabinet_return_wizard_line WHERE wizard_id = %s ORDER BY id FOR UPDATE NOWAIT', [self.id])
                env.cr.fetchall()
                env.invalidate_all(flush=False)
                self.check_access('write')
                self._check_return_original()
                original = self.original_id
                if self.picking_id:
                    self.picking_id.check_access('read')
                    return original._sab_open_cabinet_picking(self.picking_id)
                lines = self.line_ids.filtered(lambda line: line.quantity != 0)
                if (not lines or len(lines.origin_move_id) != len(lines)
                        or any(not dispatch_quantity(line.quantity) for line in lines)):
                    raise ValidationError(_('Wählen Sie eindeutige positive ganze Rücknahmemengen.'))
                action = original._sab_prepare_cabinet_return({line.origin_move_id.id: line.quantity for line in lines})
                super(SabCabinetReturnWizard, self).write({'picking_id': action['res_id']})
                return action
        except LockNotAvailable as exc:
            raise ValidationError(_('Rücknahmedialog wird gleichzeitig bearbeitet. Bitte erneut öffnen.')) from exc


class SabCabinetReturnWizardLine(models.TransientModel):
    _name = 'sab.cabinet.return.wizard.line'
    _description = 'SAB-P Teilrücknahme Lieferposition'

    wizard_id = fields.Many2one('sab.cabinet.return.wizard', required=True, ondelete='cascade')
    origin_move_id = fields.Many2one('stock.move', required=True, readonly=True)
    cabinet_label = fields.Char(related='origin_move_id.sab_dispatch_cabinet_label', readonly=True, compute_sudo=False)
    delivered_quantity = fields.Float(related='origin_move_id.quantity', readonly=True, compute_sudo=False)
    remaining_quantity = fields.Integer(string='Noch rücknehmbar', readonly=True)
    quantity = fields.Float(string='Jetzt zurücknehmen', default=0)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._check_return_line_origin()
        return records

    def _check_return_line_origin(self):
        for line in self:
            line.wizard_id._check_return_original()
            line.origin_move_id.check_access('read')
            if line.origin_move_id.picking_id != line.wizard_id.original_id:
                raise ValidationError(_('Rücknahmeposition gehört nicht zum ursprünglichen Lieferschein.'))

    def write(self, vals):
        for key in ('wizard_id', 'origin_move_id', 'remaining_quantity'):
            if key in vals and any((record[key].id if key != 'remaining_quantity' else record[key]) != vals[key]
                                   for record in self):
                raise ValidationError(_('Ursprüngliche Rücknahmeposition und angezeigte Restmenge dürfen nicht geändert werden.'))
        self._check_return_line_origin()
        return super().write(vals)


class ProductionOrderCabinetDelivery(models.Model):
    _inherit = 'sab.production.order'

    sab_can_open_dispatch = fields.Boolean(compute='_compute_sab_can_open_dispatch', compute_sudo=False)

    @api.depends_context('uid')
    def _compute_sab_can_open_dispatch(self):
        allowed = self.env['project.project']._sab_has_cabinet_delivery_role()
        for production in self:
            production.sab_can_open_dispatch = allowed

    def _sab_check_dispatch_navigation(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env['project.project']._sab_has_cabinet_delivery_role():
            raise AccessError(_('Projektleitung und native Lagerberechtigung sind erforderlich.'))
        order, project, bom = self.order_id, self.project_id, self.bom_id
        if (not order or not project or bom.bom_scope != 'cabinet'
                or bom.cabinet_line_id.order_id != order or order.sab_project_id != project
                or order.company_id != self.env.company):
            raise ValidationError(_('Nur ein Verteiler eines Kundenauftrags der aktiven Firma ist zulässig.'))
        for record in (order, project, bom, bom.cabinet_line_id):
            record.check_access('read')
        return order

    def action_sab_prepare_direct_delivery_quantities(self):
        """Show editable quantities before creating a direct delivery draft."""
        if not self or len(self.ids) != len(set(self.ids)):
            raise ValidationError(_('Bitte jeden freigegebenen Verteiler genau einmal auswählen.'))
        jobs = self.with_context({}, allowed_company_ids=[self.env.company.id])
        order = jobs[0]._sab_check_dispatch_navigation()
        for job in jobs:
            if job._sab_check_dispatch_navigation() != order or dispatch_state(job) != 'released':
                raise ValidationError(_('Nur zur Auslieferung freigegebene Verteiler desselben Auftrags auswählen.'))
        action = order.action_sab_create_order_cabinet_delivery()
        wizard = jobs.env['sab.cabinet.delivery.wizard'].browse(action['res_id'])
        selected = wizard._sab_direct_delivery_candidates().filtered(lambda line: line.production_id in jobs)
        if len(selected) != len(jobs) or selected.production_id != jobs:
            raise ValidationError(_('Die Auswahl enthält Verteiler ohne offene Direktliefermenge oder mit festgelegtem Lagerlieferweg. Bitte getrennt auswählen.'))
        for line in selected:
            if line.review or not line.available_quantity or not line.approved_quantity:
                raise ValidationError(_('Die gewünschte Liefermenge ist für %s nicht mehr offen.') % line.cabinet_name)
            line.quantity = line.available_quantity
        (wizard.line_ids - selected).unlink()
        return dict(action, name=_('Direktlieferschein – Liefermengen wählen'),
                    views=[(jobs.env.ref('sab_project.view_sab_direct_delivery_quantities_form').id, 'form')])

    def action_sab_direct_delivery(self, quantities=None):
        """One printable document per selection. Default to the full open quantity of each job."""
        if not self or len(self.ids) != len(set(self.ids)):
            raise ValidationError(_('Bitte jeden freigegebenen Verteiler genau einmal auswählen.'))
        jobs = self.with_context({}, allowed_company_ids=[self.env.company.id])
        order = jobs[0]._sab_check_dispatch_navigation()
        for job in jobs:
            if job._sab_check_dispatch_navigation() != order or dispatch_state(job) != 'released':
                raise ValidationError(_('Nur zur Auslieferung freigegebene Verteiler desselben Auftrags auswählen.'))
        if quantities is not None:
            # JSON object keys arrive as strings. Never accept duplicate or unknown job IDs.
            if (not isinstance(quantities, dict) or len(quantities) != len(jobs)
                    or set(map(str, quantities)) != set(map(str, jobs.ids))
                    or not all(dispatch_quantity(qty) for qty in quantities.values())):
                raise ValidationError(_('Bitte für jeden gewählten Verteiler eine positive ganze Stückzahl angeben.'))
            quantities = {int(key): int(qty) for key, qty in quantities.items()}
        try:
            with jobs.env.cr.savepoint():
                action = order.action_sab_create_order_cabinet_delivery()
                wizard = jobs.env['sab.cabinet.delivery.wizard'].browse(action['res_id'])
                selected = wizard._sab_direct_delivery_candidates().filtered(lambda line: line.production_id in jobs)
                if (len(selected) != len(jobs) or selected.production_id != jobs
                        or any((wizard.line_ids - selected).mapped('quantity'))):
                    raise ValidationError(_('Die Auswahl enthält Verteiler ohne offene Direktliefermenge oder mit festgelegtem Lagerlieferweg. Bitte getrennt auswählen.'))
                for line in selected:
                    quantity = quantities[line.production_id.id] if quantities else line.available_quantity
                    if line.review or not quantity or quantity > line.available_quantity:
                        raise ValidationError(_('Die gewünschte Liefermenge ist für %s nicht mehr offen.') % line.cabinet_name)
                    line.quantity = quantity
                return wizard.action_sab_create_direct_delivery_draft()
        except LockNotAvailable as exc:
            raise ValidationError(_('Der interne Lieferartikel wird gerade vorbereitet. Bitte erneut öffnen.')) from exc

    def action_sab_view_dispatch_material(self):
        """Current allocated material of this cabinet, without purchase or stock writes."""
        order = self._sab_check_dispatch_navigation()
        self.env['sab.purchase.requirement'].check_access('read')
        packages = self.bom_id.sudo().sab_source_package_ids.filtered(
            lambda bom: bom.bom_scope == 'procurement' and bom.state == 'released'
            and bom.purchase_release_state == 'released').with_env(self.env)
        packages.check_access('read')
        return {'type': 'ir.actions.act_window',
                'name': _('Materialbereitstellung – %s') % self.display_name,
                'res_model': 'sab.purchase.requirement', 'view_mode': 'list', 'target': 'current',
                'views': [(self.env.ref('sab_project.view_sab_production_material_readonly_list').id, 'list')],
                'domain': [('project_id', '=', self.project_id.id), ('order_id', '=', order.id),
                           ('source_cabinet_bom_id', '=', self.bom_id.id), ('bom_id', 'in', packages.ids),
                           ('bom_id.bom_scope', '=', 'procurement'), ('bom_id.state', '=', 'released'),
                           ('bom_id.purchase_release_state', '=', 'released'),
                           ('state', '!=', 'cancel'), ('optional', '=', False),
                           ('bom_line_id.sab_material_removed', '=', False)],
                'context': {'allowed_company_ids': [order.company_id.id],
                            'create': False, 'edit': False, 'delete': False}}

    def action_sab_view_dispatch_commissioning(self):
        """Show exact native movements, not all lines of a shared picking."""
        order = self._sab_check_dispatch_navigation()
        self.env['stock.move'].check_access('read')
        return {'type': 'ir.actions.act_window',
                'name': _('Kommissionierbewegungen – %s') % self.display_name,
                'res_model': 'stock.move', 'view_mode': 'list', 'target': 'current',
                'views': [(self.env.ref('sab_project.view_sab_production_commission_readonly_list').id, 'list')],
                'domain': [('company_id', '=', order.company_id.id),
                           ('sab_project_id', '=', self.project_id.id),
                           ('sab_source_cabinet_bom_id', '=', self.bom_id.id),
                           ('picking_id.sab_is_suite_commissioning', '=', True)],
                'context': {'allowed_company_ids': [order.company_id.id],
                            'create': False, 'edit': False, 'delete': False}}

    def action_sab_prepare_cabinet_delivery(self):
        order = self._sab_check_dispatch_navigation()
        return self.project_id._sab_open_cabinet_delivery_wizard(order=order, production=self)

    def action_sab_view_dispatch_documents(self):
        order = self._sab_check_dispatch_navigation()
        action = order.action_sab_view_order_cabinet_documents()
        action['domain'].append(('move_ids.sab_dispatch_production_id', '=', self.id))
        action['name'] = _('Lieferscheine / Rücknahmen – %s') % self.display_name
        return action


class SaleOrderCabinetDelivery(models.Model):
    _inherit = 'sale.order'

    sab_can_create_order_cabinet_delivery = fields.Boolean(
        compute='_compute_sab_can_create_order_cabinet_delivery', compute_sudo=False)

    @api.depends('sab_project_id', 'company_id', 'state', 'sab_purchase_ntg_review')
    @api.depends_context('uid', 'company')
    def _compute_sab_can_create_order_cabinet_delivery(self):
        allowed = self.env['project.project']._sab_has_cabinet_delivery_role()
        for order in self:
            order.sab_can_create_order_cabinet_delivery = bool(
                allowed and order.sab_project_id and order.company_id == self.env.company
                and order.state in ('sale', 'done') and not order.sab_purchase_ntg_review)

    def action_sab_create_order_cabinet_delivery(self):
        self.ensure_one()
        self.check_access('read')
        if not self.sab_project_id:
            raise ValidationError(_('Kein SAB-P-Projekt zugeordnet.'))
        return self.sab_project_id._sab_open_cabinet_delivery_wizard(order=self)

    def action_sab_view_order_cabinet_documents(self):
        """Use the project's protected picking views, scoped to this specific order."""
        self.ensure_one()
        self.check_access('read')
        if not self.sab_project_id or self.company_id != self.env.company:
            raise AccessError(_('Nur SAB-P-Aufträge der aktiven Firma sind zulässig.'))
        action = self.sab_project_id.action_sab_view_cabinet_delivery_drafts()
        action['domain'].append(('sab_dispatch_order_id', '=', self.id))
        action['name'] = _('Lieferscheine / Rücknahmen – %s') % self.name
        return action


class ProjectCabinetDelivery(models.Model):
    _inherit = 'project.project'

    sab_can_create_cabinet_delivery = fields.Boolean(compute='_compute_sab_can_create_cabinet_delivery')

    def _sab_has_cabinet_delivery_role(self):
        return (self.env.user.has_group('project.group_project_manager')
                and self.env.user.has_group('stock.group_stock_user'))

    @api.depends_context('uid')
    def _compute_sab_can_create_cabinet_delivery(self):
        allowed = self._sab_has_cabinet_delivery_role()
        for project in self:
            project.sab_can_create_cabinet_delivery = allowed

    def action_sab_create_cabinet_delivery_draft(self):
        return self._sab_open_cabinet_delivery_wizard()

    def _sab_open_cabinet_delivery_wizard(self, order=None, production=None):
        self.ensure_one()
        self.check_access('read')
        if not self._sab_has_cabinet_delivery_role():
            raise AccessError(_('Projektleitung und native Lagerberechtigung sind erforderlich.'))
        fixed_order = order is not None
        if fixed_order:
            order.ensure_one()
            order.check_access('read')
            if (order.sab_project_id != self or order.company_id != self.env.company
                    or order.state not in ('sale', 'done') or order.sab_purchase_ntg_review):
                raise ValidationError(_('Nur ein verbindlicher Kundenauftrag dieses Projekts und der aktiven Firma ist zulässig.'))
        else:
            orders = self.env['sale.order'].search([('sab_project_id', '=', self.id), ('company_id', '=', self.env.company.id),
                ('state', 'in', ('sale', 'done')), ('sab_purchase_ntg_review', '=', False)], limit=2)
            if not orders:
                raise ValidationError(_('Kein verbindlicher Kundenauftrag für dieses Projekt vorhanden.'))
            order = orders if len(orders) == 1 else self.env['sale.order']
        if production is not None:
            production.ensure_one()
            production.check_access('read')
            if (not fixed_order or production.order_id != order or production.project_id != self
                    or production.bom_id.bom_scope != 'cabinet'
                    or production.bom_id.cabinet_line_id.order_id != order
                    or dispatch_state(production) not in ('ready', 'released')):
                raise ValidationError(_('Nur ein fertiggestellter und freigabefähiger oder bereits freigegebener Verteiler dieses Kundenauftrags ist zulässig.'))
        wizard = self.env['sab.cabinet.delivery.wizard'].with_context({}, allowed_company_ids=[self.env.company.id]).create({
            'project_id': self.id, 'order_id': order.id if order else False, 'order_fixed': fixed_order,
            'production_fixed_id': production.id if production else False})
        if wizard.order_id:
            wizard._sab_select_delivery_picking_type()
            wizard.line_ids = wizard._line_commands()
        return wizard._open()

    def action_sab_view_cabinet_delivery_drafts(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('stock.group_stock_user'):
            raise AccessError(_('Native Lagerberechtigung ist erforderlich.'))
        search_view = self.env.ref('sab_project.view_sab_cabinet_delivery_picking_search')
        return {'type': 'ir.actions.act_window', 'name': _('SAB-P Lieferscheine / Rücknahmen'), 'res_model': 'stock.picking',
            'view_mode': 'list,form', 'views': [(self.env.ref('sab_project.view_sab_cabinet_delivery_picking_list').id, 'list'),
                (self.env.ref('sab_project.view_sab_cabinet_delivery_picking_form').id, 'form')],
            'search_view_id': (search_view.id, search_view.name),
            'domain': [('sab_dispatch_order_id.sab_project_id', '=', self.id),
                ('company_id', '=', self.env.company.id)], 'context': {'create': False}, 'target': 'current'}
