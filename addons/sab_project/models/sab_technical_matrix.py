"""One quantity grid over the actual cabinet BOMs, then explicit cost review."""
from collections import Counter, defaultdict
import re

from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.fields import Command

from .sab_bom_material_control import _engineer
from .sab_bom_material_technical_audit import _technical_edit
from .sab_material_logic import fingerprint, material_key
from .sab_material_matrix import matrix_data
from .sab_material_matrix_add import _matrix_add_unit, _matrix_add_suggested_price
from .sab_sale_order_bom_navigation import _order_matrix_cabinets
from .sab_technical_matrix_diff import allocation_label, cabinet_review, valid_ids, validate_edits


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
            self.invalidate_recordset(['line_ids', 'sab_material_revision', 'sab_material_baseline_known'])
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
        } for b in boms])
        if lock and version != current:
            raise ValidationError(_('Die Stücklisten wurden inzwischen geändert. Bitte die Matrix neu öffnen und erneut prüfen.'))
        return order.company_id, boms, editable, names, snapshots, current

    def action_sab_technical_grid(self):
        company, boms, editable, names, snapshots, version = self._sab_grid_state()
        columns = [{'id': b.id, 'name': names[b.id], 'editable': b in editable,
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
                rows[key]['cells'].setdefault(str(bom.id), []).append({
                    'id': line.id, 'qty': line.quantity, 'label': allocation_label(entry)})
        for key, values in suppliers.items():
            if values - {''}:
                rows[key]['supplier'] = ', '.join(sorted(values - {''})) + (_(' / offen') if '' in values else '')
        return {'columns': columns, 'rows': list(rows.values()), 'version': version,
                'order_name': boms.order_id.sab_offer_reference or boms.order_id.name}

    def action_sab_technical_search(self, query):
        order, editable = self._sab_grid_scope()
        if not editable or not isinstance(query, str) or not query.strip():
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
        try:
            validate_edits(changes, set(editable.ids), snapshots)
            available = {material_key(r) for rows in snapshots.values() for r in rows if not r.get('removed')}
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        lines = {line.id: line for line in editable.line_ids}
        sequences = {b.id: max(b.line_ids.mapped('sequence'), default=0) for b in editable}
        creates, updates, removals, additions = [], [], [], {}
        for change in changes:
            cid, key, line_id, qty = (change[k] for k in ('bom_id', 'key', 'line_id', 'qty'))
            if not line_id:
                if key not in additions:
                    additions[key] = self._sab_grid_add_values(key, available, company)
                sequences[cid] += 10
                creates.append(dict(additions[key], bom_id=cid, quantity=qty, sequence=sequences[cid]))
            elif not qty:
                removals.append(line_id)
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
                Line.create(creates)._sab_validate_material_values()
        return self.action_sab_technical_grid()

    def _sab_grid_review_values(self, names, snapshots):
        numbers = {}
        for line in self.line_ids:
            product = line.odoo_product_id or line.product_id.odoo_product_id or line.product_id
            numbers[material_key(line._sab_material_row())] = _number(product)
        return [cabinet_review(b.id, names[b.id],
                               b.sab_material_baseline if b.sab_material_baseline_known else None,
                               snapshots[b.id], numbers) for b in self]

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

    def action_sab_technical_release(self, version, selected_bom_ids, acknowledge_unknown, review_ids):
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
        if not acknowledge_unknown and any(
                item['unknown'] for item in selected._sab_grid_review_values(names, snapshots)):
            raise ValidationError(_('Bitte die unvollständige Preisbasis ausdrücklich bestätigen.'))
        with self.env.cr.savepoint():
            chosen = reviews.filtered(lambda r: r.bom_id in selected)
            chosen.write({'acknowledge_unknown': acknowledge_unknown})
            for review in chosen.sorted(lambda r: r.bom_id.id):
                review.action_confirm()
            # The checked selection is already the explicit technical handover.
            # Reuse the locked, permission-checked package workflow; never
            # create an order or grant the commercial purchase authorization.
            wizard = self.env['sab.procurement.package.wizard'].with_context({
                k: v for k, v in self.env.context.items() if not k.startswith('default_')
            }).create({'order_id': selected.order_id.id, 'sab_cabinet_first': True,
                       'require_individual_cabinet_release': True,
                       'cabinet_bom_ids': [Command.set(selected.ids)]})
            wizard.action_create_procurement_package()
        return self.action_sab_technical_grid()
