"""Enter quantities against one simple native incoming picking, then validate it."""
from decimal import InvalidOperation
from math import fsum, isfinite

from markupsafe import Markup
from psycopg2.errors import LockNotAvailable
from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_round
from odoo.tools.misc import formatLang
from ..models.sab_purchase_signal_locking import lock_rows
from ..models.sab_odoo_purchase_project_status import (
    _entry_stock_quantities, _check_entry_unit, _entry_rounded_quantity,
)
from .sab_receipt_move_distribution import (_entry_grid_quantity, _entry_move_distribution,
                                            receipt_allocation_preview, format_receipt_preview)
from .sab_receipt_entry_grouping import receipt_groups, distribute_group_deliveries
from .sab_receipt_entry_transfer import transfer_group_entries
from .sab_receipt_skip_history import normalize_skip_history, undo_skip_selection
from .sab_receipt_commercial_signature import receipt_commercial_signature
from .sab_receipt_entry_guard import (create_reviewed_entry, assert_review_creation,
                                      assert_header_edit, assert_line_edit,
                                      receipt_document_values, receipt_rejection_values)


def _checked_entry_quantities(rows, entries, *, confirmed_overdelivery_ids=()):
    """Rows: (line id, open quantity, unit rounding); entries: (line id, qty)."""
    limits = {key: (_entry_grid_quantity(open_qty, rounding), rounding)
              for key, open_qty, rounding in rows}
    if len(limits) != len(rows) or len(entries) != len(limits):
        raise ValueError('Die Bestellpositionen sind nicht vollständig oder doppelt vorhanden.')
    confirmed = set(confirmed_overdelivery_ids)
    if not confirmed <= limits.keys():
        raise ValueError('Ungültige Überlieferungsbestätigung.')
    result = {}
    for key, raw in entries:
        if key not in limits or key in result:
            raise ValueError('Ungültige oder doppelte Bestellposition.')
        limit, rounding = limits[key]
        qty = _entry_grid_quantity(raw, rounding)
        if limit == 0 and qty > 0:
            raise ValueError('Vollständig gelieferte Positionen sind gesperrt.')
        if qty > limit and key not in confirmed:
            raise ValueError('Überlieferung muss je betroffener Position ausdrücklich bestätigt werden.')
        result[key] = float(qty)
    if not any(result.values()):
        raise ValueError('Bitte mindestens eine positive Liefermenge eingeben.')
    return result


def _entry_quantities_and_kind(rows, entries, *, confirmed_overdelivery_ids=()):
    """Validate exactly the open rows; retain closed rows only for postchecks."""
    normalized = [(key, _entry_grid_quantity(qty, rounding), rounding)
                  for key, qty, rounding in rows]
    if len({key for key, qty, rounding in normalized}) != len(normalized):
        raise ValueError('Die Bestellpositionen sind doppelt vorhanden.')
    open_rows = [row for row in normalized if row[1] > 0]
    quantities = _checked_entry_quantities(
        open_rows, entries, confirmed_overdelivery_ids=confirmed_overdelivery_ids,
    )
    kind = 'full' if all(_entry_grid_quantity(quantities[key], rounding) >= qty
                         for key, qty, rounding in open_rows) else 'partial'
    return {key: quantities.get(key, 0.0) for key, qty, rounding in normalized}, kind


def _entry_overdelivery_quantity(raw, open_qty, rounding):
    """Use the same grid for the visible excess and the booking buttons."""
    try:
        return float(max(_entry_grid_quantity(raw, rounding)
                         - _entry_grid_quantity(open_qty, rounding), 0))
    except ValueError:
        # The booking-kind field separately marks invalid quantities and
        # disables both booking actions until they are corrected.
        return 0.0


class _DetailedReceiptRequired(ValidationError):
    """Only these cases can safely switch to Odoo's detailed transfer view."""


class StockPickingReceiptEntry(models.Model):
    _inherit = 'stock.picking'

    sab_receipt_articles_html = fields.Html(
        string='Wareneingang nach Artikel', compute='_compute_sab_receipt_articles',
        compute_sudo=False, sanitize=True,
    )
    sab_receipt_detail_articles_html = fields.Html(
        string='Artikelübersicht der Einzelbewegungen', compute='_compute_sab_receipt_articles',
        compute_sudo=False, sanitize=True,
    )

    sab_receipt_workspace_readonly = fields.Boolean(
        string='Wareneingang nur anzeigen', compute='_compute_sab_receipt_workspace_readonly',
        compute_sudo=False,
    )

    def _sab_receipt_article_groups(self):
        """One picking only. Keep the saved allocations and exact movement units intact."""
        self.ensure_one()
        if (not self.sab_is_suite_receipt or self.picking_type_code != 'incoming'
                or self.return_id or self.state in ('draft', 'cancel')):
            return {}
        moves = self.move_ids.filtered(lambda m: m.state != 'cancel')
        if any(m.origin_returned_move_id or not m.product_id or not m.product_uom for m in moves):
            return {}
        return moves.grouped(lambda m: (m.product_id, m.product_uom))

    @api.depends_context('lang', 'uid', 'company', 'sab_receipt_show_moves')
    @api.depends('sab_is_suite_receipt', 'picking_type_code', 'return_id', 'state',
                 'move_ids.state', 'move_ids.origin_returned_move_id', 'move_ids.product_id',
                 'move_ids.product_id.default_code', 'move_ids.product_id.sab_manufacturer_article_number',
                 'move_ids.product_id.sab_datanorm_number', 'move_ids.product_uom', 'move_ids.quantity',
                 'move_ids.product_uom_qty', 'move_ids.sab_project_id', 'move_ids.sab_source_cabinet_bom_id')
    def _compute_sab_receipt_articles(self):
        # In the native editor a separate tab lets users check the totals
        # without saving an unfinished delivery note or hiding operations.
        output = ('sab_receipt_detail_articles_html' if self.env.context.get('sab_receipt_show_moves')
                  else 'sab_receipt_articles_html')
        for picking in self:
            picking.sab_receipt_articles_html = False
            picking.sab_receipt_detail_articles_html = False
            groups = picking._sab_receipt_article_groups()
            if not any(len(moves) > 1 for moves in groups.values()):
                continue
            can_read_sources = (picking.move_ids.sab_project_id.has_access('read')
                                and picking.move_ids.sab_source_cabinet_bom_id.has_access('read'))
            rows = []
            for (product, unit), moves in groups.items():
                number = product.default_code or product.sab_manufacturer_article_number or product.sab_datanorm_number
                label = product.with_context(display_default_code=False).display_name
                article = Markup('<strong>%s</strong><br/>%s') % (number, label) if number else label
                assignments = 'Zuordnungen nicht vollständig einsehbar'
                if can_read_sources:
                    assignments = Markup('<br/>').join(dict.fromkeys(
                        ' / '.join(filter(None, (m.sab_project_id.display_name,
                                                m.sab_source_cabinet_bom_id.display_name))) or 'Ohne Projekt'
                        for m in moves
                    ))
                demand = fsum(moves.mapped('product_uom_qty'))
                quantity = fsum(moves.mapped('quantity'))
                rows.append(Markup(
                    '<tr><td>%s</td><td>%s</td><td class="text-end">%s</td>'
                    '<td class="text-end"><strong>%s</strong></td><td>%s</td></tr>'
                ) % (article, assignments,
                     formatLang(self.env, demand, dp='Product Unit of Measure'),
                     formatLang(self.env, quantity, dp='Product Unit of Measure'), unit.display_name))
            picking[output] = Markup(
                '<div class="table-responsive"><table class="table table-sm table-striped">'
                '<thead><tr><th>Artikel</th><th>Projekt / Verteiler</th><th class="text-end">Bedarf</th>'
                '<th class="text-end">%s</th><th>Einheit</th></tr></thead><tbody>%s</tbody></table></div>'
            ) % ('Gebucht' if picking.state == 'done' else 'Menge', Markup('').join(rows))

    def _sab_receipt_workspace_is_readonly(self):
        """Navigation hint only; the existing booking guard is authoritative."""
        self.ensure_one()
        if (not self.sab_is_suite_receipt or self.picking_type_id.code != 'incoming'
                or self.return_id or self.state in ('done', 'cancel')):
            return False
        return not (self.company_id == self.env.company
                    and self.sab_receipt_dispatch_ready
                    and (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                         or self.env.user.has_group('sab_project.group_sab_warehouse'))
                    and self.has_access('write'))

    @api.depends_context('uid', 'company')
    @api.depends('sab_is_suite_receipt', 'picking_type_id.code', 'return_id', 'state',
                 'company_id', 'sab_receipt_dispatch_ready')
    def _compute_sab_receipt_workspace_readonly(self):
        for picking in self:
            picking.sab_receipt_workspace_readonly = picking._sab_receipt_workspace_is_readonly()

    def action_sab_open_receipt_workspace(self):
        """Open the receipt from its list even when the booking is not allowed."""
        self.ensure_one()
        self.check_access('read')
        if self._sab_receipt_workspace_is_readonly():
            return self._sab_receipt_form(details=False)
        action = self.action_sab_open_grouped_receipt()
        # Only the list entry starts with an overview on a native fallback.
        # Opening individual movements must always lead directly to the editor.
        if (action.get('context', {}).get('sab_receipt_show_moves')
                and any(len(moves) > 1 for moves in self._sab_receipt_article_groups().values())):
            action = self._sab_receipt_form(details=False)
            action['context']['sab_receipt_native_entry'] = True
        return action

    def _sab_receipt_form(self, *, details):
        self.ensure_one()
        self.check_access('read')
        context = {'create': False, 'sab_receipt_show_moves': details}
        if self._sab_receipt_workspace_is_readonly():
            context.update(edit=False, delete=False)
        return {'type': 'ir.actions.act_window', 'name': 'Wareneingang · Details' if details else 'Wareneingang',
                'res_model': self._name, 'view_mode': 'form', 'res_id': self.id,
                'views': [(self.env.ref('stock.view_picking_form').id, 'form')],
                'target': 'current', 'context': context}

    def action_sab_receipt_details(self):
        return self._sab_receipt_form(details=True)

    def action_sab_open_grouped_receipt(self):
        """Open the exact receipt selected in Lager, never another PO or backorder."""
        self.ensure_one()
        self.check_access('read')
        if self.state == 'done':
            return self._sab_receipt_form(details=False)
        if (self.state == 'cancel' or not self.sab_is_suite_receipt
                or self.picking_type_id.code != 'incoming' or self.return_id):
            return self.action_sab_receipt_details()
        self.check_access('write')
        if self.company_id != self.env.company:
            raise ValidationError('Bitte zuerst die Firma des Wareneingangs auswählen.')
        self._sab_check_receipt_booking_role()
        moves = self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        orders = moves.purchase_line_id.order_id
        if (len(orders) != 1 or not orders.sab_is_suite_order
                or any(not move.purchase_line_id for move in moves)):
            return self.action_sab_receipt_details()
        orders._sab_check_receipt_access()
        try:
            return orders._sab_open_receipt_entry(True, expected_picking=self)
        except _DetailedReceiptRequired:
            return self.action_sab_receipt_details()


class PurchaseOrderReceiptEntry(models.Model):
    _inherit = 'purchase.order'

    def _sab_receipt_entry_data(self):
        self.ensure_one()
        self.check_access('read')
        if not self.sab_is_suite_order or self.state != 'purchase' or self.company_id != self.env.company:
            raise ValidationError('Nur bestätigte SAB-P-Bestellungen der aktiven Firma sind zulässig.')
        pickings = self.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        if len(pickings) != 1:
            raise _DetailedReceiptRequired('Genau ein offener Wareneingang erforderlich. Fehlende Eingänge zuerst wiederherstellen oder native Eingänge separat bearbeiten.')
        picking = pickings
        picking.check_access('write')
        picking._sab_check_receipt_booking_role()
        warehouse = self.picking_type_id.warehouse_id
        source = self.partner_id.property_stock_supplier
        dest = self.picking_type_id.default_location_dest_id
        if (not warehouse or warehouse.reception_steps != 'one_step' or self.dest_address_id
                or picking.picking_type_id != self.picking_type_id or picking.picking_type_id.code != 'incoming'
                or picking.company_id != self.company_id or not picking.sab_is_suite_receipt or picking.return_id
                or picking.sab_supplier_delivery_note_number
                or picking.with_context(bin_size=True).sab_supplier_delivery_note_file
                or picking.sab_supplier_receipt_discrepancy or source.usage != 'supplier'
                or dest != warehouse.lot_stock_id):
            raise _DetailedReceiptRequired('Nur ein noch nicht erfasster direkter Lieferanteneingang ist für die Sammelerfassung geeignet. Bitte sonst den nativen Wareneingang öffnen.')
        rows = []
        snapshot = []
        active_moves = self.env['stock.move']
        lines = self._sab_receipt_stock_lines().sorted('id')
        lines.check_access('read')
        for line in lines:
            line.move_ids.check_access('read')
            uom, ordered_qty, received_qty = _entry_stock_quantities(line)
            open_qty = max(float_round(ordered_qty - received_qty, precision_rounding=uom.rounding), 0.0)
            moves = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')).sorted('id')
            if uom.compare(open_qty, 0) > 0:
                if not moves:
                    raise ValidationError('Fehlende Restbewegung: bitte zunächst native Eingänge prüfen.')
                if line.sab_material_allocation_grouped:
                    if line._sab_grouped_receipt_gaps():
                        raise ValidationError('Teilmenge fehlt. Bitte zuerst den Restwareneingang wiederherstellen.')
                    # A split can give a project backorder a new ID after the
                    # stock move. Use the same source priority on every delivery.
                    rank = {row.requirement_id.id: row.id for row in line._sab_allocation_rows()}
                    moves = moves.sorted(lambda move: (not move.sab_purchase_requirement_id,
                                                       rank[move.sab_purchase_requirement_id.id], move.id))
                demands = []
                for move in moves:
                    _check_entry_unit(move.product_uom, uom)
                    demand = _entry_rounded_quantity(
                        move.product_uom._compute_quantity(move.product_uom_qty, uom, round=False), uom,
                    )
                    if (move.picking_id != picking or move.company_id != self.company_id
                            or move.product_id != line.product_id
                            or move.location_id != source or move.location_dest_id != dest
                            or move.origin_returned_move_id or move.move_orig_ids or move.move_dest_ids
                            or move.picked or move.product_id.tracking != 'none'
                            or any(ml.picked or ml.lot_id or ml.lot_name or ml.package_id
                                   or ml.result_package_id or ml.owner_id for ml in move.move_line_ids)):
                        raise _DetailedReceiptRequired('Abweichende Einheit, erfasste Mengen, Seriennummern oder komplexer Lagerweg: bitte nativen Wareneingang verwenden.')
                    move.check_access('write')
                    # The same rule applies to one move and to every split.
                    # A missing allocation must never become free stock.
                    move._sab_check_direct_purchase_assignment()
                    demands.append((move.id, demand))
                try:
                    _entry_move_distribution(demands, 0, open_qty, uom.rounding)
                except ValueError as exc:
                    raise ValidationError(str(exc)) from exc
                active_moves |= moves
            else:
                if moves:
                    raise ValidationError('Vollständig gelieferte Position besitzt noch offene Bewegungen. Bitte nativ prüfen.')
                open_qty = 0.0
                moves = self.env['stock.move']
            rows.append((line, moves, open_qty, uom, ordered_qty, received_qty))
            try:
                commercial_signature = receipt_commercial_signature(line)
            except ValueError as exc:
                raise ValidationError('Ungültige Bestellkonditionen oder Materialzuordnung.') from exc
            snapshot.append([line.id, line.product_id.id, uom.id, uom.rounding, uom.factor,
                             commercial_signature,
                             line.product_uom_id.id, line.product_uom_id.factor,
                             line.product_qty, line.qty_received, ordered_qty, received_qty, open_qty,
                             line.sab_purchase_requirement_id.id,
                             [[m.id, m.state, m.product_uom.id, m.product_uom.factor,
                               m.product_uom_qty, m.quantity,
                               m.sab_purchase_requirement_id.id, m.sab_project_id.id,
                               m.sab_procurement_bom_id.id, m.sab_source_cabinet_bom_id.id,
                               [[ml.id, ml.quantity, ml.picked] for ml in m.move_line_ids.sorted('id')]]
                              for m in moves],
                             [[m.id, m.state, m.quantity, m.product_uom.id, m.product_uom.factor,
                               m.origin_returned_move_id.id, m.to_refund]
                              for m in line.move_ids.sorted('id')]])
        if not active_moves or active_moves != picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            raise ValidationError('Offener Eingang enthält fremde oder keine buchbaren Bewegungen.')
        return picking, rows, snapshot

    def action_sab_receipt_entry(self):
        return self._sab_open_receipt_entry(True)

    def _sab_open_receipt_entry(self, combine, *, source_entry=None, expected_picking=None):
        picking, rows, snapshot = self._sab_receipt_entry_data()
        if expected_picking is not None and picking != expected_picking:
            raise ValidationError('Wareneingang hat sich geändert. Bitte die Liste neu laden.')
        carried = {}
        document = {}
        try:
            groups = receipt_groups(rows, combine)
            if source_entry is not None:
                source_entry.ensure_one()
                source_entry.check_access('write')
                if (source_entry.order_id != self or source_entry.picking_id != picking
                        or source_entry.snapshot != snapshot):
                    raise ValidationError('Wareneingang wurde zwischenzeitlich geändert. Bitte neu öffnen.')
                old_groups = source_entry._sab_checked_groups(rows)
                carried = transfer_group_entries(
                    rows, old_groups, groups,
                    {row.purchase_line_id.id: (row.delivery_qty, row.is_skipped, row.previous_delivery_qty)
                     for row in source_entry.line_ids},
                )
                document = {'delivery_note': source_entry.delivery_note,
                            'delivery_date': source_entry.delivery_date,
                            'delivery_file': source_entry.with_context(bin_size=False).delivery_file,
                            'delivery_filename': source_entry.delivery_filename,
                            'discrepancy_note': source_entry.discrepancy_note}
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        def entry_state(group):
            delivery, skipped, previous = carried.get(
                group.leader.id, (group.opened, False, 0.0),
            )
            return {'delivery_qty': delivery, 'is_skipped': skipped,
                    'previous_delivery_qty': previous, 'confirm_overdelivery': False}

        def allocation_parts(group):
            parts = []
            for line, moves, opened, uom, ordered, received in group.members:
                if not moves:
                    continue
                entries = []
                for move in moves:
                    requirement = (move.sab_purchase_requirement_id if line.sab_material_allocation_grouped
                                   else line.sab_purchase_requirement_id)
                    if requirement:
                        label = (requirement.project_id.sab_project_reference
                                 or requirement.project_id.display_name)
                        cabinet = requirement.source_cabinet_bom_id.name
                        label = ' / '.join(filter(None, (label, cabinet)))
                    else:
                        label = 'Lager' if line.sab_material_allocation_grouped or line.sab_free_stock_article_id else 'Bestellposition'
                    quantity = _entry_rounded_quantity(
                        move.product_uom._compute_quantity(move.product_uom_qty, uom, round=False), uom,
                    )
                    entries.append([f'{label} [{line.id}]', quantity])
                parts.append([line.id, entries])
            return parts

        allocations = {group.leader.id: allocation_parts(group) for group in groups}

        def assignment_label(group):
            return '; '.join(f'{label}: {remaining:g}' for label, _, remaining in
                             receipt_allocation_preview(allocations[group.leader.id], 0,
                                                        group.opened, group.uom.rounding))

        wizard = create_reviewed_entry(self.env['sab.receipt.entry'], {
            'order_id': self.id, 'picking_id': picking.id, 'snapshot': snapshot,
            'group_compatible': combine,
            **document,
            'line_ids': [Command.create({
                'purchase_line_id': group.leader.id, 'product_id': group.leader.product_id.id,
                'member_line_ids': group.member_ids, 'open_member_count': group.open_count,
                'allocation_label': assignment_label(group),
                'allocation_parts': allocations[group.leader.id],
                'uom_id': group.uom.id, 'ordered_qty': group.ordered,
                'received_qty': group.received, 'open_qty': group.opened,
                'is_open': True, **entry_state(group),
            }) for group in groups],
        })
        if source_entry is not None:
            wizard._sab_set_skip_history(source_entry._sab_normalized_skip_history())
        return {'type': 'ir.actions.act_window', 'name': 'Wareneingang buchen',
                'res_model': wizard._name, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_receipt_entry_form').id, 'form')],
                'res_id': wizard.id, 'target': 'new'}


class PurchaseOrderLineReceiptEntry(models.Model):
    _inherit = 'purchase.order.line'

    def action_sab_receipt_entry(self):
        order = self._sab_check_receipt_overview_action()
        return order.action_sab_receipt_entry()


class SabReceiptEntry(models.TransientModel):
    _name = 'sab.receipt.entry'
    _description = 'SAB-P Liefermengen erfassen'

    order_id = fields.Many2one('purchase.order', required=True, readonly=True, ondelete='cascade')
    picking_id = fields.Many2one('stock.picking', required=True, readonly=True, ondelete='cascade')
    snapshot = fields.Json(required=True, readonly=True)
    group_compatible = fields.Boolean(default=True, readonly=True)
    superseded = fields.Boolean(default=False, readonly=True, copy=False)
    skip_history = fields.Json(readonly=True, copy=False, default=list)
    can_undo_skip = fields.Boolean(compute='_compute_can_undo_skip')
    skipped_count = fields.Integer(string='Zurückgestellte Positionen', compute='_compute_can_undo_skip')
    delivery_note = fields.Char(string='Lieferanten-Lieferscheinnummer')
    delivery_date = fields.Date(string='Lieferscheindatum', required=True, default=fields.Date.context_today)
    delivery_file = fields.Binary(string='Lieferschein / Scan', attachment=False, copy=False)
    delivery_filename = fields.Char(copy=False)
    discrepancy_note = fields.Text(string='Interne Lieferabweichung / beschädigte oder falsche Ware', copy=False)
    line_ids = fields.One2many('sab.receipt.entry.line', 'wizard_id', string='Liefermengen')

    booking_kind = fields.Selection(
        [('invalid', 'Liefermengen prüfen'), ('partial', 'Teilwareneingang'),
         ('full', 'Kompletter Wareneingang')], compute='_compute_booking_kind',
    )

    def _sab_delivery_entries(self):
        entries = []
        for row in self.line_ids:
            if row.is_skipped and row.delivery_qty != 0:
                raise ValueError('Zurückgestellte Position muss Liefermenge 0 haben.')
            entries.append((row.purchase_line_id.id, row.delivery_qty))
        return entries

    @api.depends('superseded', 'line_ids', 'line_ids.purchase_line_id', 'line_ids.open_qty',
                 'line_ids.is_skipped',
                 'line_ids.delivery_qty', 'line_ids.uom_id.rounding',
                 'line_ids.confirm_overdelivery', 'line_ids.open_member_count', 'line_ids.allocation_parts')
    def _compute_booking_kind(self):
        for wizard in self:
            if wizard.superseded:
                wizard.booking_kind = 'invalid'
                continue
            try:
                if any(row.open_member_count > 1 and
                       _entry_grid_quantity(row.delivery_qty, row.uom_id.rounding) >
                       _entry_grid_quantity(row.open_qty, row.uom_id.rounding)
                       for row in wizard.line_ids):
                    raise ValueError('Überlieferung bitte den Einzelpositionen zuordnen.')
                for row in wizard.line_ids:
                    receipt_allocation_preview(row.allocation_parts or [], row.delivery_qty,
                                               row.open_qty, row.uom_id.rounding)
                _, kind = _entry_quantities_and_kind(
                    [(row.purchase_line_id.id, row.open_qty, row.uom_id.rounding or 0.0)
                     for row in wizard.line_ids],
                    wizard._sab_delivery_entries(),
                    confirmed_overdelivery_ids=[row.purchase_line_id.id for row in wizard.line_ids
                                                if row.confirm_overdelivery],
                )
            except (ValueError, InvalidOperation, TypeError):
                kind = 'invalid'
            wizard.booking_kind = kind

    def _sab_checked_groups(self, rows):
        groups = receipt_groups(rows, self.group_compatible)
        expected = {group.leader.id: group for group in groups}
        if (len(self.line_ids) != len(expected)
                or set(self.line_ids.mapped('purchase_line_id').ids) != set(expected)):
            raise ValidationError('Bestellpositionen wurden verändert. Bitte neu öffnen.')
        for entry in self.line_ids:
            group = expected[entry.purchase_line_id.id]
            unit = group.uom
            if (entry.product_id != group.leader.product_id or entry.uom_id != unit
                    or not entry.is_open or entry.member_line_ids != group.member_ids
                    or entry.open_member_count != group.open_count
                    or any(_entry_grid_quantity(actual, unit.rounding) !=
                           _entry_grid_quantity(wanted, unit.rounding)
                           for actual, wanted in ((entry.ordered_qty, group.ordered),
                           (entry.received_qty, group.received), (entry.open_qty, group.opened)))):
                raise ValidationError('Artikel, Einheit oder Bestellzuordnung des Dialogs wurden verändert. Bitte neu öffnen.')
        return groups

    @api.model_create_multi
    def create(self, vals_list):
        try:
            assert_review_creation(self)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if any({'superseded', 'skip_history'}.intersection(vals) for vals in vals_list):
            raise ValidationError('Dialogstatus wird ausschließlich serverseitig gesetzt.')
        return super().create([dict(vals, superseded=False, skip_history=[]) for vals in vals_list])

    def write(self, vals):
        try:
            if 'line_ids' in vals:
                self.ensure_one()
            assert_header_edit(vals, self.line_ids.ids if 'line_ids' in vals else ())
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return super().write(vals)

    def _sab_lock_current_entry(self):
        self.ensure_one()
        self.check_access('write')
        env = self.env
        env.flush_all()
        try:
            with env.cr.savepoint(flush=False):
                lock_rows(env.cr, 'sab_receipt_entry', self.ids)
                env.invalidate_all(flush=False)
                self.check_access('write')
                if self.superseded:
                    raise ValidationError('Dieser Wareneingangsdialog wurde bereits ersetzt oder gebucht. Bitte aktuellen Dialog verwenden.')
                lock_rows(env.cr, 'sab_receipt_entry_line', self.line_ids.ids)
                env.invalidate_all(flush=False)
        except LockNotAvailable as exc:
            raise ValidationError('Wareneingangsdialog wird gleichzeitig bearbeitet. Bitte erneut öffnen.') from exc
        except ValueError as exc:
            raise ValidationError('Wareneingangsdialog ist nicht mehr vollständig vorhanden. Bitte erneut öffnen.') from exc

    def _sab_retire_entry(self):
        # Only called under the dialog lock after successful switch or booking.
        return super(SabReceiptEntry, self).write({'superseded': True})

    def _sab_switch_view(self, combine):
        self.ensure_one()
        with self.env.cr.savepoint():
            self._sab_lock_current_entry()
            action = self.order_id._sab_open_receipt_entry(combine, source_entry=self)
            self._sab_retire_entry()
            return action

    def action_show_individual(self):
        return self._sab_switch_view(False)

    def action_show_grouped(self):
        return self._sab_switch_view(True)

    def _sab_reset_entry_quantities(self, use_open_quantities):
        """Change only this transient review, never a native stock move."""
        self.ensure_one()
        self._sab_lock_current_entry()
        picking, rows, snapshot = self.order_id._sab_receipt_entry_data()
        if picking.id != self.picking_id.id or snapshot != self.snapshot:
            raise ValidationError('Wareneingang wurde zwischenzeitlich geändert. Bitte neu öffnen.')
        try:
            groups = self._sab_checked_groups(rows)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        opened = {group.leader.id: group.opened for group in groups}
        for row in self.line_ids:
            row.write({'delivery_qty': opened[row.purchase_line_id.id] if use_open_quantities else 0.0,
                       'confirm_overdelivery': False,
                       'is_skipped': False, 'previous_delivery_qty': 0.0})
        self._sab_set_skip_history([])
        return self._sab_reopen()

    def action_restore_all(self):
        return self._sab_reset_entry_quantities(True)

    def action_clear_delivery_quantities(self):
        return self._sab_reset_entry_quantities(False)

    def action_restore_skipped(self):
        """Restore only deferred entries, retaining other entered quantities."""
        self.ensure_one()
        with self.env.cr.savepoint():
            self._sab_lock_current_entry()
            picking, rows, snapshot = self.order_id._sab_receipt_entry_data()
            if picking.id != self.picking_id.id or snapshot != self.snapshot:
                raise ValidationError('Wareneingang wurde zwischenzeitlich geändert. Bitte neu öffnen.')
            try:
                self._sab_checked_groups(rows)
                skipped = self.line_ids.filtered(lambda row: row.is_open and row.is_skipped)
                restore = [(row, float(_entry_grid_quantity(row.previous_delivery_qty, row.uom_id.rounding)))
                           for row in skipped]
                if any(row.delivery_qty != 0 for row in skipped):
                    raise ValueError('Zurückgestellte Position muss Liefermenge 0 haben.')
            except (ValueError, InvalidOperation, TypeError) as exc:
                raise ValidationError(str(exc)) from exc
            for row, quantity in restore:
                row.write({'is_skipped': False, 'delivery_qty': quantity,
                           'previous_delivery_qty': 0.0, 'confirm_overdelivery': False})
            self._sab_set_skip_history([])
            return self._sab_reopen()

    def _sab_set_skip_history(self, history):
        # Server-owned UI history: called only under the dialog/line locks.
        return super(SabReceiptEntry, self).write({'skip_history': history})

    def _sab_skipped_native_members(self):
        self.ensure_one()
        return {row.id: [part[0] for part in row.allocation_parts or []]
                for row in self.line_ids if row.is_open and row.is_skipped}

    def _sab_normalized_skip_history(self):
        return normalize_skip_history(self.skip_history, self._sab_skipped_native_members())

    @api.depends('superseded', 'skip_history', 'line_ids.is_skipped', 'line_ids.is_open',
                 'line_ids.allocation_parts')
    def _compute_can_undo_skip(self):
        for wizard in self:
            wizard.can_undo_skip = not wizard.superseded and bool(wizard._sab_normalized_skip_history())
            wizard.skipped_count = len(wizard.line_ids.filtered(lambda row: row.is_open and row.is_skipped))

    def action_undo_last_skip(self):
        self.ensure_one()
        with self.env.cr.savepoint():
            self._sab_lock_current_entry()
            picking, rows, snapshot = self.order_id._sab_receipt_entry_data()
            if picking.id != self.picking_id.id or snapshot != self.snapshot:
                raise ValidationError('Wareneingang wurde zwischenzeitlich geändert. Bitte neu öffnen.')
            try:
                self._sab_checked_groups(rows)
                selected, split = undo_skip_selection(self.skip_history, self._sab_skipped_native_members())
                if not selected:
                    raise ValidationError('Keine Rückstellung vorhanden. Einzelne Positionen können direkt wiederhergestellt werden.')
                if split:
                    if not self.group_compatible:
                        raise ValidationError('Rückstellung nicht eindeutig. Bitte Einzelpositionen prüfen.')
                    # A grouped row may contain two separately deferred lines.
                    # Split without redistributing any of the entered quantities.
                    action = self._sab_switch_view(False)
                    replacement = self.browse(action['res_id'])
                    return replacement.action_undo_last_skip()
                restore = [(row, float(_entry_grid_quantity(row.previous_delivery_qty, row.uom_id.rounding)))
                           for row in self.line_ids.browse(selected)]
                if any(row.delivery_qty != 0 for row, quantity in restore):
                    raise ValueError('Zurückgestellte Position muss Liefermenge 0 haben.')
            except (ValueError, InvalidOperation, TypeError) as exc:
                raise ValidationError(str(exc)) from exc
            for row, quantity in restore:
                row.write({'is_skipped': False, 'delivery_qty': quantity,
                           'previous_delivery_qty': 0.0, 'confirm_overdelivery': False})
            self._sab_set_skip_history(self._sab_normalized_skip_history())
            return self._sab_reopen()

    def _sab_reopen(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': 'Wareneingang buchen',
                'res_model': self._name, 'view_mode': 'form',
                'views': [(self.env.ref('sab_project.view_sab_receipt_entry_form').id, 'form')],
                'res_id': self.id, 'target': 'new'}

    def _sab_log_rejected_delivery(self, picking):
        # Called only from the locked, validated receipt snapshot below.
        values = receipt_rejection_values(
            self._sab_delivery_entries(), self.delivery_note, self.delivery_date,
            self.with_context(bin_size=False).delivery_file,
            self.delivery_filename, self.discrepancy_note,
        )
        picking.check_access('write')
        picking._sab_check_receipt_booking_role()
        attachments = []
        if values.get('sab_supplier_delivery_note_file'):
            attachment = picking.env['ir.attachment'].create({
                'name': values['sab_supplier_delivery_note_filename'],
                'type': 'binary', 'datas': values['sab_supplier_delivery_note_file'],
                'res_model': 'stock.picking', 'res_id': picking.id,
                'company_id': picking.company_id.id, 'public': False,
            })
            attachments.append(Command.link(attachment.id))
        # Native private note logging does not notify recipients. It requires
        # explicit document access above, and keeps the failed delivery's scan
        # separate from the metadata of the next actual receipt.
        picking._message_log(
            subject='Lieferung vollständig abgelehnt',
            body='Lieferung vollständig abgelehnt (keine Lagerbuchung). '
                 f"Lieferschein: {values['sab_supplier_delivery_note_number']}; "
                 f"Datum: {values['sab_supplier_delivery_note_date']}; "
                 f"Grund: {values['sab_supplier_receipt_discrepancy']}. "
                 'Alle offenen Bestellmengen bleiben bestehen.',
            message_type='comment', attachment_ids=attachments,
        )
        self._sab_retire_entry()
        return {'type': 'ir.actions.act_window_close'}

    def action_record_rejected_delivery(self):
        return self._sab_book(expected_kind='rejected')

    def action_book(self):
        return self._sab_book()

    def action_book_full(self):
        return self._sab_book(expected_kind='full')

    def action_book_partial(self):
        return self._sab_book(expected_kind='partial')

    def _sab_book(self, expected_kind=None):
        self.ensure_one()
        self.check_access('write')
        order = self.order_id.with_context({'allowed_company_ids': [self.env.company.id]})
        env = order.env
        env.flush_all()
        try:
            with env.cr.savepoint():
                self._sab_lock_current_entry()
                if self.order_id.id != order.id:
                    raise ValidationError('Bestellzuordnung wurde zwischenzeitlich geändert. Bitte neu öffnen.')
                if not (self.delivery_note or '').strip() or not self.delivery_date:
                    raise ValidationError('Bitte Lieferscheinnummer und Datum angeben.')
                order.check_access('read')
                order._sab_check_receipt_access()
                lock_rows(env.cr, 'purchase_order', order.ids)
                env.invalidate_all(flush=False)
                lock_rows(env.cr, 'purchase_order_line', order.order_line.ids)
                picking, rows, snapshot = order._sab_receipt_entry_data()
                history_moves = order.order_line.move_ids | picking.move_ids
                lock_rows(env.cr, 'stock_picking', (history_moves.picking_id | picking).ids)
                lock_rows(env.cr, 'stock_move', history_moves.ids)
                lock_rows(env.cr, 'stock_move_line', history_moves.move_line_ids.ids)
                env.invalidate_all(flush=False)
                current, rows, current_snapshot = order._sab_receipt_entry_data()
                if current != picking or current.id != self.picking_id.id or current_snapshot != snapshot or current_snapshot != self.snapshot:
                    raise ValidationError('Wareneingang wurde zwischenzeitlich geändert. Bitte neu öffnen.')
                # Reconstruct the exact group membership from locked native rows.
                # Never trust a client-supplied group, unit or allocation.
                groups = self._sab_checked_groups(rows)
                if expected_kind == 'rejected':
                    return self._sab_log_rejected_delivery(current)
                group_quantities, kind = _entry_quantities_and_kind(
                    [(group.leader.id, group.opened, group.uom.rounding) for group in groups],
                    self._sab_delivery_entries(),
                    confirmed_overdelivery_ids=[row.purchase_line_id.id for row in self.line_ids
                                                if row.confirm_overdelivery],
                )
                quantities = distribute_group_deliveries(rows, groups, group_quantities)
                if expected_kind and kind != expected_kind:
                    raise ValidationError('Die Liefermengen passen nicht zur gewählten Voll-/Teilbuchung.')
                old_received = {line.id: received_qty for line, move, open_qty, uom, ordered_qty, received_qty in rows}
                # Compare only the immutable ids, never expose accounting data to warehouse users.
                old_invoices = set(order.sudo().invoice_ids.ids)
                old_ordered = {line.id: line.product_qty for line in order.order_line}
                excess = [(line, quantities[line.id], open_qty, uom)
                          for line, move, open_qty, uom, ordered_qty, received_qty in rows
                          if uom.compare(quantities[line.id], open_qty) > 0]
                move_deliveries = []
                for line, moves, open_qty, uom, ordered_qty, received_qty in rows:
                    if not moves:
                        continue
                    demands = [
                        (index, _entry_rounded_quantity(
                            move.product_uom._compute_quantity(move.product_uom_qty, uom, round=False), uom,
                        )) for index, move in enumerate(moves)
                    ]
                    distribution = _entry_move_distribution(
                        demands, quantities[line.id], open_qty, uom.rounding,
                    )
                    for index, move in enumerate(moves):
                        move_deliveries.append((move, uom._compute_quantity(
                            distribution[index], move.product_uom, round=False,
                        )))
                document_values = receipt_document_values(
                    self.delivery_note, self.delivery_date,
                    self.with_context(bin_size=False).delivery_file,
                    self.delivery_filename, self.discrepancy_note,
                )
                # All rows must validate before touching any native movement.
                for move, delivery in move_deliveries:
                    move.quantity = delivery
                current.write(document_values)
                current.button_validate()
                env.flush_all()
                env.invalidate_all(flush=False)
                if current.state != 'done' or set(order.sudo().invoice_ids.ids) != old_invoices:
                    raise ValidationError('Native Buchung benötigt weitere Eingaben oder erzeugte eine Rechnung. Keine Änderung gespeichert; bitte nativen Eingang verwenden.')
                if {line.id: line.product_qty for line in order.order_line} != old_ordered:
                    raise ValidationError('Die Wareneingangsbuchung darf die bestellten Mengen nicht ändern.')
                for line, move, open_qty, uom, ordered_qty, received_qty in rows:
                    current_uom, current_ordered, current_received = _entry_stock_quantities(line)
                    if (current_uom != uom or uom.compare(current_ordered, ordered_qty) != 0
                            or uom.compare(current_received, old_received[line.id] + quantities[line.id]) != 0):
                        raise ValidationError('Gebuchte Menge stimmt nicht mit der Eingabe überein.')
                    active = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
                    remaining = 0.0
                    for rest in active:
                        _check_entry_unit(rest.product_uom, uom)
                        remaining += rest.product_uom._compute_quantity(rest.product_uom_qty, uom, round=False)
                    remaining = _entry_rounded_quantity(remaining, uom)
                    if uom.compare(remaining, max(current_ordered - current_received, 0.0)) != 0:
                        raise ValidationError('Offene Restmenge wurde nicht vollständig erhalten.')
                if excess:
                    details = '; '.join(
                        f'{line.product_id.display_name}: offen {open_qty:g}, geliefert {qty:g}, '
                        f'Übermenge {qty - open_qty:g} {uom.name}'
                        for line, qty, open_qty, uom in excess
                    )
                    current.with_context(mail_notify_force_send=False).message_post(
                        body='Überlieferung bestätigt: ' + details,
                        subtype_xmlid='mail.mt_note', message_type='comment',
                    )
                self._sab_retire_entry()
                return {'type': 'ir.actions.act_window_close'}
        except LockNotAvailable as exc:
            raise ValidationError('Bestellung oder Wareneingang wird gleichzeitig bearbeitet. Bitte erneut öffnen.') from exc
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


class SabReceiptEntryLine(models.TransientModel):
    _name = 'sab.receipt.entry.line'
    _description = 'SAB-P Liefermenge je Bestellposition'

    wizard_id = fields.Many2one('sab.receipt.entry', required=True, ondelete='cascade')
    purchase_line_id = fields.Many2one('purchase.order.line', required=True, readonly=True, ondelete='cascade')
    member_line_ids = fields.Json(readonly=True)
    open_member_count = fields.Integer(string='Offene Bestellpos.', readonly=True)
    allocation_label = fields.Char(string='Interne Zuordnung / offen', readonly=True)
    allocation_parts = fields.Json(readonly=True)
    allocation_preview = fields.Char(string='Jetzt zugeordnet / Rest danach',
                                     compute='_compute_allocation_preview')
    product_id = fields.Many2one('product.product', readonly=True)
    uom_id = fields.Many2one('uom.uom', readonly=True)
    ordered_qty = fields.Float(string='Bestellt', digits='Product Unit', readonly=True)
    received_qty = fields.Float(string='Bereits erhalten (netto)', digits='Product Unit', readonly=True)
    open_qty = fields.Float(string='Offene Menge', digits='Product Unit', readonly=True)
    status = fields.Selection([('open', 'Offen'), ('partial', 'Teilgeliefert'), ('skipped', 'Zurückgestellt')],
                              string='Lieferstatus', compute='_compute_entry_status')
    is_open = fields.Boolean(readonly=True)
    delivery_qty = fields.Float(string='Jetzt geliefert', digits='Product Unit')
    overdelivery_qty = fields.Float(string='Übermenge', digits='Product Unit', compute='_compute_overdelivery_qty')
    confirm_overdelivery = fields.Boolean(string='Überlieferung bestätigen', default=False)

    is_skipped = fields.Boolean(string='Nicht geliefert', readonly=True, default=False)
    previous_delivery_qty = fields.Float(string='Vorherige Liefermenge', digits='Product Unit', readonly=True)

    def action_skip_delivery(self):
        self.ensure_one()
        self.check_access('write')
        self.wizard_id._sab_lock_current_entry()
        if not self.is_open:
            raise ValidationError('Nur offene Bestellpositionen können zurückgestellt werden.')
        if not self.is_skipped:
            self.write({'is_skipped': True, 'previous_delivery_qty': self.delivery_qty,
                        'delivery_qty': 0.0, 'confirm_overdelivery': False})
            history = self.wizard_id._sab_normalized_skip_history()
            members = self.wizard_id._sab_skipped_native_members()
            self.wizard_id._sab_set_skip_history(
                normalize_skip_history(history + [members[self.id]], members))
        return self.wizard_id._sab_reopen()

    def action_restore_delivery(self):
        self.ensure_one()
        self.check_access('write')
        self.wizard_id._sab_lock_current_entry()
        if not self.is_open:
            raise ValidationError('Nur offene Bestellpositionen können wiederhergestellt werden.')
        if self.is_skipped:
            self.write({'is_skipped': False, 'delivery_qty': self.previous_delivery_qty,
                        'previous_delivery_qty': 0.0, 'confirm_overdelivery': False})
            self.wizard_id._sab_set_skip_history(self.wizard_id._sab_normalized_skip_history())
        return self.wizard_id._sab_reopen()

    @api.model_create_multi
    def create(self, vals_list):
        try:
            assert_review_creation(self)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return super().create(vals_list)

    def write(self, vals):
        try:
            assert_line_edit(vals)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        # An onchange is not executed by ORM/RPC callers. Identity fields
        # are immutable; a new explicit confirmation in the same quantity
        # write remains valid.
        if 'delivery_qty' in vals and 'confirm_overdelivery' not in vals:
            vals = dict(vals, confirm_overdelivery=False)
        return super().write(vals)

    @api.depends('allocation_parts', 'delivery_qty', 'open_qty', 'uom_id.rounding',
                 'is_open', 'is_skipped', 'wizard_id.superseded')
    def _compute_allocation_preview(self):
        for row in self:
            if row.wizard_id.superseded or not row.is_open:
                row.allocation_preview = 'Dialog nicht mehr aktiv'
                continue
            try:
                if row.is_skipped and row.delivery_qty:
                    raise ValueError('Zurückgestellte Position muss Liefermenge 0 haben.')
                row.allocation_preview = format_receipt_preview(
                    row.allocation_parts or [], row.delivery_qty, row.open_qty, row.uom_id.rounding,
                )
            except (ValueError, InvalidOperation, TypeError) as exc:
                row.allocation_preview = 'Zuordnung prüfen: ' + str(exc)

    @api.depends('received_qty', 'is_skipped')
    def _compute_entry_status(self):
        for row in self:
            row.status = 'skipped' if row.is_skipped else ('partial' if row.received_qty > 0 else 'open')

    @api.depends('delivery_qty', 'open_qty', 'uom_id.rounding')
    def _compute_overdelivery_qty(self):
        for row in self:
            row.overdelivery_qty = _entry_overdelivery_quantity(
                row.delivery_qty, row.open_qty, row.uom_id.rounding or 0.0,
            )

    @api.onchange('delivery_qty')
    def _onchange_delivery_qty_overdelivery(self):
        self.confirm_overdelivery = False
