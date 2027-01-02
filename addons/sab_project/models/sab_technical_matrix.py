"""One quantity grid over the actual cabinet BOMs, then explicit cost review."""
from collections import Counter, defaultdict
import re

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.fields import Command

from .sab_bom_material_control import _engineer, _service
from .sab_bom_material_technical_audit import _technical_edit
from .sab_material_logic import fingerprint, material_key, totals
from .sab_material_matrix import matrix_data
from .sab_material_matrix_add import _matrix_add_unit, _matrix_add_suggested_price
from .sab_sale_order_bom_navigation import _order_matrix_cabinets
from .sab_technical_matrix_diff import (
    allocation_label, cabinet_review, cost_notice, technical_decisions, valid_ids, validate_edits,
)


def _number(product):
    if product._name == 'product.product':
        return product.default_code or product.sab_manufacturer_article_number or product.sab_datanorm_number or ''
    return product.manufacturer_article_number or product.datanorm_number or ''


def _supplier_hint(product, company):
    """Only show a unique, valid catalogue preference as a *suggestion*."""
    if product._name != 'product.product':
        return ''
    today = fields.Date.context_today(product)
    suppliers = product.sab_supplier_product_ids.filtered(lambda link:
        link.preferred and link.active and link.supplier_id.active
        and (not link.valid_from or link.valid_from <= today)
        and (not link.valid_until or link.valid_until >= today)
        and (not link.supplier_id.partner_id.company_id or link.supplier_id.partner_id.company_id == company)
    ).mapped('supplier_id')
    return _('%s (Vorschlag)') % suppliers.name if len(suppliers) == 1 else ''


def _article(product, unit, optional, key, company):
    return {'key': key, 'name': product.with_context(display_default_code=False).display_name,
            'number': _number(product), 'supplier': _supplier_hint(product, company),
            'unit': unit, 'optional': optional,
            'can_add': (bool(unit) and _matrix_add_unit(product.env, product, company) == unit
                        if product._name == 'product.product' else bool(product.active))}


class TechnicalOrderMatrix(models.Model):
    _inherit = 'sale.order'

    def action_sab_open_technical_matrix(self):
        self.ensure_one()
        self.check_access('read')
        return self.sab_matrix_cabinet_ids.action_sab_open_technical_matrix()


class TechnicalMatrix(models.Model):
    _inherit = 'sab.project.bom'

    sab_technical_summary = fields.Html(
        string='Materialmatrix', compute='_compute_technical_summary', compute_sudo=False, sanitize=True)

    sab_overview_children = fields.Json(
        string='Einzelstücklisten', compute='_compute_sab_overview_children', compute_sudo=False)
    sab_overview_has_total = fields.Boolean(
        compute='_compute_sab_overview_has_total', search='_search_sab_overview_has_total', compute_sudo=False)

    def _sab_visible_total_orders(self):
        # A purchase approver can read BOMs without reading sales orders.
        # Never traverse order_id.sab_bom_ids in a queue search domain.
        return self.search([('bom_scope', '=', 'total'), ('state', '!=', 'cancel')]).order_id.ids

    @api.depends('order_id', 'order_id.sab_bom_ids.state', 'order_id.sab_bom_ids.bom_scope')
    def _compute_sab_overview_has_total(self):
        orders = set(self._sab_visible_total_orders())
        for bom in self:
            bom.sab_overview_has_total = bom.order_id.id in orders

    @api.model
    def _search_sab_overview_has_total(self, operator, value):
        if operator not in ('in', 'not in', '=', '!='):
            return NotImplemented
        allowed = set(value) if operator in ('in', 'not in') else {value}
        if operator in ('!=', 'not in'):
            allowed = {False, True} - allowed
        if not allowed or allowed == {False, True}:
            return [] if allowed else [('id', 'in', [])]
        return [('order_id', 'in' if True in allowed else 'not in', self._sab_visible_total_orders())]

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('bom_scope', 'order_id', 'project_id', 'source_cabinet_bom_ids',
                 'order_id.sab_bom_ids.name', 'order_id.sab_bom_ids.state',
                 'order_id.sab_bom_ids.sab_engineering_status', 'order_id.sab_bom_ids.sab_cabinet_first')
    def _compute_sab_overview_children(self):
        # Resolve membership before pagination and never infer it from project names.
        packages = self.filtered(lambda bom: bom.bom_scope == 'procurement')
        totals = self.filtered(lambda bom: bom.bom_scope == 'total')
        for bom in self:
            bom.sab_overview_children = []
        if not packages and not totals:
            return
        domain = [('id', 'in', packages.source_cabinet_bom_ids.ids)]
        if totals:
            domain = ['|', *domain, '&', ('order_id', 'in', totals.order_id.ids), ('sab_cabinet_first', '=', False)]
        cabinets = self.search([('bom_scope', '=', 'cabinet'), ('state', '!=', 'cancel'), *domain], order='id')
        labels = dict(self._fields['sab_engineering_status']._description_selection(self.env))
        by_order = defaultdict(list)
        for cabinet in cabinets:
            by_order[cabinet.order_id.id, cabinet.project_id.id].append(cabinet)
        for bom in packages | totals:
            members = set(bom.source_cabinet_bom_ids.ids)
            bom.sab_overview_children = [
                {'id': child.id, 'name': child.name, 'status': labels.get(child.sab_engineering_status, '')}
                for child in by_order[bom.order_id.id, bom.project_id.id]
                if (child.id in members if bom.bom_scope == 'procurement' else not child.sab_cabinet_first)
            ]

    @api.model
    def _sab_technical_views(self):
        return [(self.env.ref('sab_project.view_sab_technical_queue').id, 'list'),
                (self.env.ref('sab_project.view_sab_technical_bom_form').id, 'form')]

    def action_sab_technical_lists(self):
        self._sab_grid_scope()
        return {'type': 'ir.actions.act_window', 'name': _('Einzelstücklisten'),
                'res_model': self._name, 'view_mode': 'list,form', 'views': self._sab_technical_views(),
                'domain': [('id', 'in', self.ids)], 'context': {'create': False}, 'target': 'current'}

    @api.depends_context('uid', 'company', 'lang')
    @api.depends('bom_scope', 'name', 'cabinet_line_id.description', 'source_cabinet_bom_ids.name',
                 'source_cabinet_bom_ids.cabinet_line_id.description', 'line_ids.source_cabinet_bom_id',
                 'line_ids.quantity', 'line_ids.unit', 'line_ids.optional', 'line_ids.sab_material_removed',
                 'line_ids.odoo_product_id', 'line_ids.product_id', 'line_ids.product_id.odoo_product_id',
                 'line_ids.odoo_product_id.default_code', 'line_ids.sequence')
    def _compute_technical_summary(self):
        for bom in self:
            try:
                bom.sab_technical_summary = bom._sab_render_technical_summary()
            except ValueError as exc:
                bom.sab_technical_summary = Markup('<p class="text-warning">%s</p>') % str(exc)

    def _sab_render_technical_summary(self):
        """Only live quantities for this BOM. Never pull reference-only articles into the shop list."""
        self.ensure_one()
        self.check_access('read')
        cabinets = self if self.bom_scope == 'cabinet' else self.source_cabinet_bom_ids.sorted('id')
        cabinets.check_access('read')
        self.line_ids.check_access('read')
        columns = [(b.id, b.cabinet_line_id.description or b.name) for b in cabinets]
        names = Counter(label for _, label in columns)
        materials, articles = [], {}
        for line in self.line_ids.sorted(lambda item: (item.sequence, item.id)):
            if line.sab_material_removed or not line.quantity:
                continue
            product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
            if not product:
                continue
            entry = {'id': line.id, 'product_id': line.product_id.id,
                     'odoo_product_id': product.id if product._name == 'product.product' else False,
                     'quantity': line.quantity, 'unit': line.unit, 'optional': line.optional,
                     'cabinet_id': self.id if self.bom_scope == 'cabinet' else line.source_cabinet_bom_id.id}
            articles[material_key(entry)] = product
            materials.append(entry)
        rows = matrix_data(columns, materials)
        if not rows:
            return Markup('<p class="text-muted">%s</p>') % _('Noch kein Material zugeordnet.')
        headers = ['Pos.', 'Artikel', 'Artikelnummer', 'Einheit', 'Gesamtmenge']
        headers.extend(label if names[label] == 1 else '%s (#%s)' % (label, cid) for cid, label in columns)
        unassigned = any(row['unassigned'] for row in rows) and bool(columns)
        if unassigned:
            headers.append('Nicht zugeordnet')
        units = {'pcs': 'Stk.', 'flat': 'pauschal'}

        def qty(value):
            return format(value.normalize(), 'f').replace('.', ',') if value else '–'

        body = []
        for pos, row in enumerate(rows, 1):
            product = articles[row['key']]
            label = product.with_context(display_default_code=False).display_name
            if row['optional']:
                label += ' (optional)'
            cells = [pos, label, _number(product) or '–', units.get(row['unit'], row['unit']), qty(row['quantity'])]
            cells.extend(qty(row['quantities'][cid]) for cid, _ in columns)
            if unassigned:
                cells.append(qty(row['unassigned']))
            body.append(Markup('<tr>%s</tr>') % Markup('').join(Markup('<td>%s</td>') % v for v in cells))
        return Markup('<div class="table-responsive sab_material_matrix_scroll">'
                      '<table class="table table-sm sab_material_matrix_table sab_technical_summary">'
                      '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>') % (
                          Markup('').join(Markup('<th>%s</th>') % h for h in headers), Markup('').join(body))

    def _sab_grid_scope(self, lock=False):
        _engineer(self.env)
        if not valid_ids(self.ids) or len(self.exists()) != len(self):
            raise ValidationError(_('Bitte die aktuellen Einzelstücklisten auswählen.'))
        self.check_access('read')
        order = self.order_id
        if len(order) != 1:
            raise ValidationError(_('Bitte nur Verteiler desselben Auftrags auswählen.'))
        order.check_access('read')
        if lock:
            order._sab_lock_bom_order()
            order.invalidate_recordset(['state', 'sab_bom_ids', 'sab_matrix_cabinet_ids'])
        if order.state not in ('sale', 'done') or order.company_id not in self.env.companies:
            raise ValidationError(_('Die technische Matrix benötigt einen bestätigten Auftrag einer aktiven Firma.'))
        cabinets = _order_matrix_cabinets(order, order.sab_project_id, order.company_id)
        if self - cabinets:
            raise ValidationError(_('Die Auswahl enthält eine auftragsfremde oder nicht aktive Einzelstückliste.'))
        if lock:
            self._sab_lock_technical_boms()
            self.invalidate_recordset(['line_ids', 'sab_material_revision', 'sab_material_baseline_known',
                                       'sab_technical_draft_usage'])
            self.line_ids.invalidate_recordset()
        self.line_ids.check_access('read')
        editable = self.filtered(lambda bom: bom.state == 'draft' and not bom.sab_handover_package_id)
        editable.check_access('write')
        return order, editable

    def action_sab_open_technical_matrix(self):
        self._sab_grid_scope()
        return {'type': 'ir.actions.client', 'tag': 'sab_project.technical_matrix',
                'name': _('Einzelstücklisten – technisch bearbeiten'),
                'params': {'bom_ids': self.ids},
                'target': 'current'}

    def action_sab_open_package_matrix(self):
        self.ensure_one()
        self.check_access('read')
        if self.bom_scope != 'procurement' or not self.sab_cabinet_first:
            raise ValidationError(_('Bitte eine Gesamtstückliste mit Einzelstücklisten auswählen.'))
        return self.source_cabinet_bom_ids.action_sab_open_technical_matrix()

    def _sab_grid_state(self, version=None, *, lock=False):
        order, editable = self._sab_grid_scope(lock=lock)
        boms = self.sorted(key=lambda b: (b.cabinet_line_id.sequence, b.id))
        raw = {b.id: b.cabinet_line_id.description or b.name for b in boms}
        counts = Counter(raw.values())
        names = {cid: name if counts[name] == 1 else '%s (#%s)' % (name, cid)
                 for cid, name in raw.items()}
        snapshots = {bom.id: bom._sab_material_rows() for bom in boms}
        current = fingerprint([{
            'id': b.id, 'order': order.id, 'company': order.company_id.id,
            'revision': b.sab_material_revision, 'state': b.state, 'name': names[b.id],
            'package': b.sab_handover_package_id.id, 'rows': snapshots[b.id],
            'usage': b.sab_technical_draft_usage,
            'handover': b.sab_handover_package_id.purchase_release_state,
            'package_revision': b.sab_handover_package_id.sab_material_revision,
        } for b in boms])
        if lock and version != current:
            raise ValidationError(_('Die Stücklisten wurden inzwischen geändert. Bitte die Matrix neu öffnen und erneut prüfen.'))
        return order.company_id, boms, editable, names, snapshots, current

    def _sab_visible_handovers(self):
        """One choice per complete package, never include an unseen cabinet."""
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')
                or self.env.user.has_group('sab_project.group_sab_purchase_approver')):
            return self.browse()
        return self.sab_handover_package_id.filtered(lambda p:
            p.sab_cabinet_first and p.bom_scope == 'procurement' and p.state == 'released'
            and p.order_id == self.order_id and p.purchase_release_state == 'not_released'
            and p.source_cabinet_bom_ids
            and p.source_cabinet_bom_ids == self.filtered(lambda c:
                c.sab_handover_package_id == p and c.state == 'released'))

    def action_sab_technical_handover(self, version, package_id):
        _company, boms, *_unused = self._sab_grid_state(version, lock=True)
        if type(package_id) is not int or package_id not in boms._sab_visible_handovers().ids:
            raise ValidationError(_('Bitte die vollständige, noch offene Gesamtstückliste mit Freigaberecht öffnen.'))
        package = self.browse(package_id)
        package._sab_lock_technical_boms()
        package.invalidate_recordset(['purchase_release_state', 'line_ids'])
        if package.purchase_release_state != 'not_released':
            raise ValidationError(_('Diese Gesamtstückliste ist nicht mehr offen.'))
        package._sab_assert_material_ready()
        action = package.with_context({
            k: v for k, v in self.env.context.items() if not k.startswith('default_')
        }).action_review_purchase_costs()
        action.update(name=_('%s jetzt an den Einkauf übergeben?') % package.procurement_reference,
                      context={'sab_matrix_handover': True})
        return action

    def _sab_handover_correction_block(self, *, lock=False):
        """Check the whole handed-over package. Reading it does not start purchasing."""
        self.ensure_one()
        self.check_access('read')
        if (self.bom_scope != 'procurement' or not self.sab_cabinet_first or self.state != 'released'
                or self.purchase_release_state != 'released' or not self.sab_handed_over
                or not self.sab_material_handover_known or not self.purchase_released_at
                or not self.purchase_released_by_id or self.order_id.company_id != self.env.company):
            return _('Die Einkaufsübergabe ist nicht eindeutig. Bitte die Zuordnung und die aktive Firma prüfen.')
        if self.sab_material_revision != self.sab_technical_package_revision:
            return _('Die Gesamtstückliste wurde bereits bearbeitet. Bitte Änderungen mit dem Einkauf abstimmen.')
        # Return only a reason, never records from purchasing or stock.
        package = self.with_context({}, allowed_company_ids=[self.env.company.id]).sudo()
        cabinets = package.source_cabinet_bom_ids
        if not cabinets or any(c.sab_handover_package_id != package or c.order_id != package.order_id
                               or c.project_id != package.project_id or c.state != 'released'
                               or c.bom_scope != 'cabinet' for c in cabinets):
            return _('Die Zuordnung zur Gesamtstückliste stimmt nicht mehr.')
        reqs = package.purchase_requirement_ids
        if lock:
            reqs._sab_lock_material_ordering()
        if (package.sab_prepick_state not in (False, 'none') or package.picking_state != 'not_assigned'
                or reqs.sab_commission_batch_id or any(r.sab_prepick_line_state not in (False, 'none') for r in reqs)
                or (package | cabinets)._sab_production_blocked_bom_ids(lock=lock)):
            return _('Für diese Gesamtstückliste läuft bereits die Kommissionierung oder Fertigung.')
        if (any(r.state not in ('open', 'cancel') or r.purchase_order_line_id or r.odoo_purchase_line_id
                or r.stock_movement_id for r in reqs)
                or any(m.movement_type not in ('reserve', 'release') for m in reqs.stock_movement_ids)
                or package.env['stock.move'].search_count([
                    ('sab_purchase_requirement_id', 'in', reqs.ids), ('state', '!=', 'cancel')])):
            return _('Für diese Gesamtstückliste bestehen bereits Bestellungen oder Lagerbuchungen.')
        if package._sab_worklist_scope_issue_ids() or any(
                r.bom_line_id.bom_id != package or r.bom_line_id.source_cabinet_bom_id not in cabinets
                or r.quantity_to_order_manual or r.include_minimum_stock_replenishment
                or r.supplier_product_id != r.bom_line_id.supplier_product_id
                or r.unit_purchase_price != r.bom_line_id.unit_purchase_price
                or (r.note or '') != (r.bom_line_id.note or '')
                or (r.state == 'cancel') != bool(r.bom_line_id.sab_material_removed or r.optional)
                for r in reqs):
            return _('Der Einkaufsbedarf wurde bereits geändert. Bitte Rücksprache mit dem Einkauf halten.')
        return False

    def _sab_grid_correction_blocks(self):
        candidates = self.filtered(lambda b: b.state == 'released' and b.sab_cabinet_first)
        packages = candidates.sab_handover_package_id.filtered(lambda p: p.purchase_release_state == 'released')
        reasons = {p.id: p._sab_handover_correction_block() for p in packages}
        production = candidates._sab_production_blocked_bom_ids()
        blocks = {}
        for cabinet in candidates:
            package = cabinet.sab_handover_package_id
            if cabinet.id in production:
                blocks[cabinet.id] = _('Für diesen Verteiler ist die Fertigung bereits in Bearbeitung oder separat beauftragt.')
            elif package.id in reasons:
                blocks[cabinet.id] = reasons[package.id]
            elif cabinet.sab_handed_over or (package and package.purchase_release_state != 'not_released'):
                blocks[cabinet.id] = _('Bitte die Übergabe an den Einkauf prüfen.')
            else:
                blocks[cabinet.id] = False
        return blocks

    def _sab_grid_quoted_keys(self):
        self.ensure_one()
        return {material_key(r) for r in self.sab_material_baseline or [] if not r.get('removed')}

    def action_sab_technical_grid(self):
        company, boms, editable, names, snapshots, version = self._sab_grid_state()
        blocks = boms._sab_grid_correction_blocks()
        quoted = {b.id: b._sab_grid_quoted_keys() for b in boms}
        columns = [{'id': b.id, 'name': names[b.id], 'editable': b in editable,
                    'quotedKeys': sorted(quoted[b.id]) if (b.sab_material_baseline_known if b in editable
                                                          else b.sab_handover_package_id) else None,
                    'correctable': b.id in blocks and not blocks[b.id],
                    'correctionBlockedReason': blocks.get(b.id) or '',
                    'state': b.state,
                    'purchaseReleased': b.sab_handover_package_id.purchase_release_state == 'released',
                    'packageReference': b.sab_handover_package_id.procurement_reference or ''}
                   for b in boms]
        rows = {}
        suppliers = defaultdict(set)
        lines = {line.id: line for line in boms.line_ids}
        for bom in boms:
            for entry in snapshots[bom.id]:
                if entry.get('removed'):
                    continue
                try:
                    key = material_key(entry)
                except ValueError as exc:
                    raise ValidationError(str(exc)) from exc
                line = lines[entry['id']]
                if key not in rows:
                    product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
                    rows[key] = dict(_article(product, line.unit, line.optional, key, company), cells={})
                supplier = line.supplier_product_id.supplier_id
                suppliers[key].add(supplier.name if supplier else '')
                ask = (bom in editable and bom.sab_material_baseline_known and key not in quoted[bom.id]
                       and bool(entry.get('odoo_product_id')) and not line.optional)
                usage = (bom.sab_technical_draft_usage or {}).get(f'{line.id}/{key}') if ask else None
                rows[key]['cells'].setdefault(str(bom.id), []).append({
                    'needs_usage': ask, 'usage': usage or '',
                    'id': line.id, 'qty': line.quantity, 'label': allocation_label(entry)})
        for key, values in suppliers.items():
            if values - {''}:
                rows[key]['supplier'] = ', '.join(sorted(values - {''})) + (_(' / offen') if '' in values else '')
        pending = [{'id': p.id, 'reference': p.procurement_reference,
                    'cabinets': [names[c.id] for c in p.source_cabinet_bom_ids]}
                   for p in boms._sab_visible_handovers()]
        return {'columns': columns, 'rows': list(rows.values()), 'version': version,
                'pending_packages': pending,
                'order_name': boms.order_id.sab_offer_reference or boms.order_id.name}

    def action_sab_technical_search(self, query):
        order, editable = self._sab_grid_scope()
        if not isinstance(query, str) or not query.strip():
            return []
        if not editable and all(self._sab_grid_correction_blocks().values()):
            return []
        term = query.strip()[:120]
        company = order.company_id
        uoms = [self.env.ref('uom.product_uom_' + suffix).id for suffix in ('unit', 'meter', 'kgm')]
        products = self.env['product.product'].search([
            ('active', '=', True), ('type', '!=', 'service'), ('sab_is_montage_time', '=', False),
            ('company_id', 'in', [False, company.id]), ('uom_id', 'in', uoms),
            '|', '|', '|', '|', ('default_code', 'ilike', term), ('name', 'ilike', term),
            ('sab_manufacturer_article_number', 'ilike', term), ('sab_datanorm_number', 'ilike', term),
            ('sab_supplier_product_ids.supplier_article_number', 'ilike', term),
        ], limit=40, order='default_code, id')
        result = []
        for product in products:
            unit = _matrix_add_unit(self.env, product, company)
            if unit:
                key = material_key({'odoo_product_id': product.id, 'unit': unit})
                result.append(_article(product, unit, False, key, company))
        return result

    def _sab_grid_add_values(self, key, available, company):
        # No client-supplied EK, supplier, LV, BMK or source identity.
        match = re.fullmatch(r'(odoo|sab):([1-9][0-9]{0,9}):(pcs|kg|m|min|h|flat):([01])', key)
        if not match or (key not in available and (match[1] != 'odoo' or match[4] != '0')):
            raise ValidationError(_('Bitte einen gültigen Materialartikel auswählen.'))
        native = match[1] == 'odoo'
        product = self.env['product.product' if native else 'sab.product'].browse(int(match[2])).exists()
        if not product:
            raise ValidationError(_('Der Artikel ist nicht mehr verfügbar.'))
        product.check_access('read')
        if (not product.active or (native and _matrix_add_unit(self.env, product, company) != match[3])
                or (not native and product.odoo_product_id)):
            raise ValidationError(_('Artikel, Unternehmen oder Mengeneinheit haben sich geändert. Bitte erneut auswählen.'))
        return {'odoo_product_id': product.id if native else False, 'product_id': False if native else product.id,
                'unit': match[3], 'optional': match[4] == '1', 'supplier_product_id': False,
                'unit_purchase_price': (_matrix_add_suggested_price(self.env, product, company)
                                        if native else product.calculated_purchase_price)}

    def action_sab_technical_save(self, version, changes):
        company, boms, editable, _names, snapshots, _version = self._sab_grid_state(version, lock=True)
        # A saved choice is only a suggestion for the release dialog. It cannot
        # create an offer, classify a released line or alter a purchase order.
        if not isinstance(changes, list) or not all(isinstance(item, dict) for item in changes):
            raise ValidationError(_('Ungültige Mengenänderung.'))
        changes = [dict(item) for item in changes]
        choices = [item.pop('usage', None) for item in changes]
        try:
            validate_edits(changes, set(editable.ids), snapshots)
            available = {material_key(r) for rows in snapshots.values() for r in rows if not r.get('removed')}
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        lines = {line.id: line for line in editable.line_ids}
        sequences = {b.id: max(b.line_ids.mapped('sequence'), default=0) for b in editable}
        quoted = {b.id: b._sab_grid_quoted_keys() for b in editable}
        drafts = {b.id: dict(b.sab_technical_draft_usage or {}) for b in editable}
        new_usages = []
        creates, updates, removals, additions = [], [], [], {}
        for change, usage in zip(changes, choices):
            cid, key, line_id, qty = (change[k] for k in ('bom_id', 'key', 'line_id', 'qty'))
            if usage is not None:
                if (usage not in ('project_ntg', 'project_internal') or not qty or key in quoted[cid]
                        or not (key.startswith('odoo:') and key.endswith(':0'))
                        or not self.browse(cid).sab_material_baseline_known):
                    raise ValidationError(_('Die Verwendung passt nicht zum neuen Artikel dieses Verteilers.'))
                if line_id:
                    drafts[cid][f'{line_id}/{key}'] = usage
            if not line_id:
                if key not in additions:
                    additions[key] = self._sab_grid_add_values(key, available, company)
                sequences[cid] += 10
                creates.append(dict(additions[key], bom_id=cid, quantity=qty, sequence=sequences[cid]))
                new_usages.append((cid, key, usage))
            elif not qty:
                removals.append(line_id)
                drafts[cid].pop(f'{line_id}/{key}', None)
            elif qty != lines[line_id].quantity:
                updates.append((lines[line_id], qty))

        targets = boms.browse(sorted({change['bom_id'] for change in changes}))
        # Do not let a form's default_* context inject links or price fields.
        Line = self.env['sab.project.bom.line'].with_context({
            k: v for k, v in self.env.context.items() if not k.startswith('default_')})
        with _technical_edit(self.env, targets, _('Technik: Mengenmatrix bearbeitet')):
            for line, qty in updates:
                line.write({'quantity': qty})
            if removals:
                Line.browse(removals).unlink()
            if creates:
                created = Line.create(creates)
                created._sab_validate_material_values()
                for line, (cid, key, usage) in zip(created, new_usages):
                    if usage:
                        drafts[cid][f'{line.id}/{key}'] = usage
            for bom in targets:
                if drafts[bom.id] != (bom.sab_technical_draft_usage or {}):
                    bom._sab_material_metadata({'sab_technical_draft_usage': drafts[bom.id]})
        notice = cost_notice([r for b in targets for r in snapshots[b.id]],
                             [r for b in targets for r in b._sab_material_rows()], company.currency_id.name)
        return dict(self.action_sab_technical_grid(), cost_notice=notice)

    def _sab_grid_review_values(self, names, snapshots):
        numbers = {}
        for line in self.line_ids:
            product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
            numbers[material_key(line._sab_material_row())] = _number(product)
        results = []
        for b in self:
            review = cabinet_review(b.id, names[b.id],
                                    b.sab_material_baseline if b.sab_material_baseline_known else None,
                                    snapshots[b.id], numbers,
                                    linked_ids=set(b.line_ids.filtered(lambda line: line._sab_quantity_eligible()).ids))
            for item in review['changes']:
                if item.get('decision_kind') == 'new':
                    identity = f"{item['decision_key']}/{item['material_key']}"
                    item['usage'] = (b.sab_technical_draft_usage or {}).get(identity, '')
            results.append(review)
        return results

    def _sab_apply_technical_decisions(self, plan, new_ids=None):
        """Under the order/BOM locks, on the released package and its exact sources."""
        if not plan:
            return ''
        self.ensure_one()
        self.check_access('write')
        lines = {(row.source_cabinet_bom_id.id, row.source_cabinet_line_id.id): row
                 for row in self.line_ids if not row.sab_material_removed}
        labels = {'project_internal': _('Intern · nicht weiterberechnen'),
                  'project_quantity': _('Massenmehrung zum bisherigen Preis ohne NTG-Aufschlag'),
                  'project_ntg': _('Neuer Artikel zur Nachtragskalkulation')}
        notes = []
        extra = self.env['sab.native.stock.extra']
        with _service():
            for (cid, lid), (usage, qty, kind) in plan.items():
                line = lines.get((cid, (new_ids or {}).get(lid, lid)))
                if not line or line.quantity < qty or line.optional:
                    raise ValidationError(_('Die geprüfte Materialzuordnung hat sich geändert.'))
                if usage == 'project_quantity':
                    self._sab_add_offer_quantity(line, qty)
                elif kind == 'new':
                    if qty != line.quantity:
                        raise ValidationError(_('Nur vollständig neue Artikel dürfen als Nachtrag erfasst werden.'))
                    revision = extra._sab_purchase_ntg_review_for_extra(
                        self, line.source_cabinet_bom_id, self.order_id) if usage == 'project_ntg' else False
                    line._sab_mark_technical_extra('ntg' if usage == 'project_ntg' else 'internal', revision)
                notes.append(_('Verteiler %(cab)s · Position %(line)s · +%(qty)s · %(label)s',
                               cab=line.sab_cabinet_label, line=line.id, qty=qty, label=labels[usage]))
        return '\n'.join(notes)

    def action_sab_technical_review(self, version):
        company, boms, editable, names, snapshots, _version = self._sab_grid_state(version, lock=True)
        drafts = boms & editable
        if not drafts:
            raise ValidationError(_('Es stehen keine technischen Entwürfe zur Prüfung bereit.'))
        try:
            values = drafts._sab_grid_review_values(names, snapshots)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        reviews = self.env['sab.bom.material.review'].create([
            {'bom_id': bom.id, 'release_kind': 'technical'} for bom in drafts])
        return {'currency': company.currency_id.name, 'cabinets': values, 'review_ids': reviews.ids}

    def action_sab_technical_release(self, version, selected_bom_ids, acknowledge_unknown, review_ids, decisions=None):
        _company, _boms, editable, names, snapshots, _version = self._sab_grid_state(version, lock=True)
        if (not valid_ids(selected_bom_ids) or not valid_ids(review_ids)
                or type(acknowledge_unknown) is not bool or not set(selected_bom_ids) <= set(editable.ids)
                or len(review_ids) != len(editable)):
            raise ValidationError(_('Bitte die geprüften Entwürfe zur Freigabe auswählen.'))
        reviews = self.env['sab.bom.material.review'].browse(review_ids).exists()
        reviews.check_access('write')
        if (set(reviews.bom_id.ids) != set(editable.ids) or any(
                r.create_uid != self.env.user or r.release_kind != 'technical'
                or r.expected_fingerprint != fingerprint(snapshots[r.bom_id.id]) for r in reviews)):
            raise ValidationError(_('Die Kostenprüfung ist abgelaufen. Bitte erneut prüfen.'))
        selected = self.browse(selected_bom_ids)
        selected._sab_check_technical_content()
        try:
            values = selected._sab_grid_review_values(names, snapshots)
            plan = technical_decisions(values, decisions)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if not acknowledge_unknown and any(item['unknown'] for item in values):
            raise ValidationError(_('Bitte die unvollständige Preisbasis ausdrücklich bestätigen.'))
        with self.env.cr.savepoint():
            chosen = reviews.filtered(lambda r: r.bom_id in selected)
            chosen.write({'acknowledge_unknown': acknowledge_unknown})
            for review in chosen.sorted(lambda r: r.bom_id.id):
                review.action_confirm()
            # Each selected cabinet now has its own planned production job.
            # The package neither orders material nor authorizes purchasing.
            wizard = self.env['sab.procurement.package.wizard'].with_context({
                k: v for k, v in self.env.context.items() if not k.startswith('default_')
            }).create({'order_id': selected.order_id.id, 'sab_cabinet_first': True,
                       'require_individual_cabinet_release': True,
                       'cabinet_bom_ids': [Command.set(selected.ids)]})
            package_id = wizard.action_create_procurement_package()['res_id']
            selected.filtered('sab_technical_draft_usage')._sab_material_metadata({'sab_technical_draft_usage': False})
            if plan:
                package = self.browse(package_id)
                notes = package._sab_apply_technical_decisions(plan)
                with _service():
                    self.env['sab.bom.material.change'].sudo().create({
                        'bom_id': package.id, 'reason': notes, 'changed_by_id': self.env.uid,
                        'cabinet_ids': [Command.set(selected.ids)],
                        'before_values': package._sab_material_baseline_rows()[1],
                        'after_values': package._sab_material_rows(),
                        'before_ek': package.sab_material_calculated_ek, 'after_ek': package.sab_material_current_ek})
        return dict(self.action_sab_technical_grid(), released_package_id=package_id)

    def _sab_correction_sources(self):
        """Lock and reconcile the exact source and its copy before any correction."""
        self.ensure_one()
        package = self.sab_handover_package_id
        scope = self | package
        scope._sab_lock_technical_boms()
        scope.invalidate_recordset(['line_ids', 'purchase_release_state', 'sab_handed_over',
                                    'purchase_released_at', 'purchase_released_by_id', 'sab_material_handover_known',
                                    'sab_material_revision', 'sab_technical_package_revision', 'purchase_requirement_ids',
                                    'sab_prepick_state', 'picking_state', 'source_cabinet_bom_ids', 'sab_source_package_ids'])
        scope.line_ids.invalidate_recordset()
        handed_over = bool(package and package.purchase_release_state == 'released')
        if (self.state != 'released' or self.bom_scope != 'cabinet' or not self.sab_cabinet_first
                or self.sab_source_package_ids != package or self.sab_handed_over != handed_over
                or (self if handed_over else scope).filtered(lambda b:
                    b.purchase_release_state != 'not_released'
                    or b.purchase_released_at or b.purchase_released_by_id or b.sab_material_handover_known
                    or b.sab_prepick_state not in (False, 'none') or b.picking_state != 'not_assigned')):
            raise ValidationError(_('Der Freigabestand hat sich geändert. Bitte die Matrix neu öffnen.'))
        # Check existence only, even when the engineer cannot read the downstream documents.
        check_boms = self if handed_over else scope
        movements = [('source_cabinet_bom_id', '=', self.id)]
        if handed_over:
            movements.append(('movement_type', 'not in', ['reserve', 'release']))
        if (scope._sab_production_blocked_bom_ids(lock=True)
                or self.env['sab.purchase.requirement'].sudo().search_count([('bom_id', 'in', check_boms.ids)])
                or self.env['sab.stock.movement'].sudo().search_count(movements)):
            raise ValidationError(_('Für diese Stückliste bestehen bereits Folgebelege. Bitte die Änderung abstimmen.'))
        if not package:
            return package, {}
        if (package.bom_scope != 'procurement' or not package.sab_cabinet_first or package.state != 'released'
                or package.order_id != self.order_id or package.project_id != self.project_id
                or self not in package.source_cabinet_bom_ids):
            raise ValidationError(_('Die Zuordnung zur Gesamtstückliste stimmt nicht mehr.'))
        if handed_over:
            blocked = package._sab_handover_correction_block(lock=True)
            if blocked:
                raise ValidationError(blocked)
        active = self.line_ids.filtered(lambda line: not line.sab_material_removed)
        linked = package.line_ids.filtered(lambda line: line.source_cabinet_bom_id == self
                                            and not line.sab_material_removed)
        copies = {line.source_cabinet_line_id.id: line for line in linked}
        keys = ('product_id', 'odoo_product_id', 'quantity', 'unit', 'optional',
                'unit_purchase_price', 'supplier_product_id', 'sab_material_removed')
        if (len(copies) != len(linked) or set(copies) != set(active.ids)
                or any(line[k] != copies[line.id][k] for line in active for k in keys)):
            raise ValidationError(_('Einzelstückliste und Gesamtstückliste stimmen nicht überein. Bitte die Zuordnung prüfen.'))
        return package, copies

    def action_sab_technical_correct(self, version, cabinet_id, changes, confirmed, token=None,
                                     acknowledge_unknown=False, decisions=None):
        """Preview, then atomically reapprove a single cabinet. Never temporarily unlock persisted lines."""
        company, boms, _editable, names, snapshots, current = self._sab_grid_state(version, lock=True)
        if (type(cabinet_id) is not int or cabinet_id not in boms.ids or confirmed is not True
                or type(acknowledge_unknown) is not bool):
            raise ValidationError(_('Bitte die Korrektur des gewählten Verteilers ausdrücklich bestätigen.'))
        cabinet = self.browse(cabinet_id)
        package, copies = cabinet._sab_correction_sources()
        try:
            validate_edits(changes, {cabinet_id}, snapshots)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        before = snapshots[cabinet_id]
        proposed = {r['id']: dict(r) for r in before}
        available = {material_key(r) for rows in snapshots.values() for r in rows if not r.get('removed')}
        numbers = {material_key(line._sab_material_row()): _number(
            line.odoo_product_id or line.product_id.odoo_product_id or line.product_id) for line in cabinet.line_ids}
        updates, additions = {}, []
        for change in changes:
            lid, qty, key = change['line_id'], change['qty'], change['key']
            if lid:
                if proposed[lid]['quantity'] != qty:
                    updates[lid] = {'quantity': qty} if qty else {'sab_material_removed': True}
                    proposed[lid].update({'quantity': qty} if qty else {'removed': True})
                continue
            values = dict(self._sab_grid_add_values(key, available, company), quantity=qty)
            product = (self.env['product.product'].browse(values['odoo_product_id']) if values['odoo_product_id']
                       else self.env['sab.product'].browse(values['product_id']))
            additions.append(values)
            numbers[key] = _number(product)
            proposed[-len(additions)] = dict(values, id=-len(additions), product=product.display_name, removed=False)
        after = list(proposed.values())
        if not updates and not additions:
            raise ValidationError(_('Es gibt keine geänderte Position.'))
        if package and any(copies[lid].sab_extra_material_usage == 'ntg' for lid in updates):
            raise ValidationError(_('Nachtragsmaterial bitte über die Einkaufsmatrix mit dem Nachtragsentwurf abstimmen.'))
        if not any(not row.get('removed') for row in after):
            raise ValidationError(_('Der Verteiler muss mindestens einen Artikel enthalten.'))
        prior = package._sab_material_rows() if package else []
        check = fingerprint([{'user': self.env.uid, 'version': current, 'cabinet': cabinet_id,
                              'proposal': after, 'package': prior}])
        try:
            review = cabinet_review(cabinet_id, names[cabinet_id], before, after, numbers,
                                    linked_ids=(set(cabinet.line_ids.filtered(lambda line: line._sab_quantity_eligible()).ids)
                                                if package else None),
                                    offered=cabinet.sab_material_baseline if cabinet.sab_material_baseline_known else None)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        for item in review['changes']:
            if item['label'].startswith('Nr. -'):
                item['label'] = _('Neue Position')
        if token is None:
            return {'currency': company.currency_id.name, 'cabinets': [review], 'token': check}
        if token != check:
            raise ValidationError(_('Die Korrektur oder die Preise haben sich geändert. Bitte nochmals prüfen.'))
        if review['unknown'] and not acknowledge_unknown:
            raise ValidationError(_('Bitte fehlende Preise ausdrücklich bestätigen.'))
        try:
            plan = technical_decisions([review], decisions)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        # The public CRUD guards stay in force. Only quantity/removal and validated
        # catalogue additions reach the allocation service. Original EK snapshots stay frozen.
        lines = {line.id: line for line in cabinet.line_ids}
        Line = self.env['sab.project.bom.line'].with_context({
            k: v for k, v in self.env.context.items() if not k.startswith('default_')})
        handed_over = bool(package and package.purchase_release_state == 'released')
        changed = Line.browse([copies[lid].id for lid in updates] if package else [])
        new_ids = {}
        with self.env.cr.savepoint(), _service():
            if handed_over:
                # Only reconcile the selected lines of the locked package. Engineers
                # retain their normal BOM rights and cannot write arbitrary demands.
                sync = package.with_context({}, allowed_company_ids=[company.id]).sudo()
                affected = sync.env[Line._name].browse(changed.ids)
                sync._sab_check_changeable_material(affected)._release_project_reservation()
            for lid, values in updates.items():
                previous = lines[lid].quantity
                updated = values.get('quantity', 0)
                if package and updated < previous and lines[lid].sab_source_calculation_line_id:
                    package._sab_add_offer_quantity(copies[lid], round(updated - previous, 3))
                lines[lid]._sab_apply_controlled_values(values)
                if package:
                    copies[lid]._sab_apply_controlled_values(values)
            seq = max(cabinet.line_ids.mapped('sequence'), default=0)
            pseq = max(package.line_ids.mapped('sequence'), default=0)
            for i, values in enumerate(additions, 1):
                source = Line._sab_create_controlled_values(dict(values, bom_id=cabinet.id, sequence=seq + 10*i))
                new_ids[-i] = source.id
                source._sab_validate_material_values()
                if package:
                    changed |= Line._sab_create_controlled_values(dict(values, bom_id=package.id, sequence=pseq + 10*i,
                        source_cabinet_bom_id=cabinet.id, source_cabinet_line_id=source.id))
            notes = package._sab_apply_technical_decisions(plan, new_ids) if package else ''
            (cabinet | package)._sab_check_technical_content()
            for bom in cabinet | package:
                old = before if bom == cabinet else prior
                new = bom._sab_material_rows()
                metadata = {'sab_material_revision': bom.sab_material_revision + 1,
                    'sab_material_reviewed_by_id': self.env.uid, 'sab_material_reviewed_at': fields.Datetime.now()}
                if bom == package:
                    metadata['sab_technical_package_revision'] = metadata['sab_material_revision']
                bom._sab_material_metadata(metadata)
                reason = (_('Technische Korrektur vor Einkaufsbearbeitung freigegeben') if handed_over
                          else _('Technische Korrektur vor Einkaufsübergabe freigegeben'))
                self.env['sab.bom.material.change'].sudo().create({
                    'bom_id': bom.id, 'reason': reason + ('\n' + notes if notes else ''),
                    'changed_by_id': self.env.uid, 'cabinet_ids': [Command.set(cabinet.ids)],
                    'before_values': old, 'after_values': new,
                    'before_ek': totals(old)['normal'], 'after_ek': totals(new)['normal']})
            if package:
                package._sab_sync_material_groups()
            if handed_over:
                sync._sab_sync_changed_material_requirements(sync.env[Line._name].browse(changed.ids))
                if sync._sab_worklist_scope_issue_ids():
                    raise ValidationError(_('Der Einkaufsbedarf stimmt nicht mit der Korrektur überein.'))
        return dict(self.action_sab_technical_grid(), released_package_id=package.id,
                    updated_handover=handed_over)
