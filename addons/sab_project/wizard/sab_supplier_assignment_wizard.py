"""Assign missing supplier master records from purchasing, without repricing it.

Only the established supplier-choice or material-edit dialog may apply supplier/price changes.
This dialog prepares master data and hands the original selection to an explicit cost review.
"""
from contextvars import ContextVar
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command

from ..models.sab_material_logic import fingerprint, number


_BUILD = ContextVar('sab_supplier_assignment_build', default=False)
_MASTER_CREATE = ContextVar('sab_supplier_assignment_master_create', default=False)
_UNITS = {'pcs': 'uom.product_uom_unit', 'm': 'uom.product_uom_meter',
          'kg': 'uom.product_uom_kgm', 'set': 'uom.product_uom_unit',
          'pack': 'uom.product_uom_unit', 'other': 'uom.product_uom_unit'}
_PROTECTED = {'state', 'requirement_ids', 'group_ids', 'company_id', 'currency_id',
              'resume_order', 'review_only', 'can_review_material', 'expected_fingerprint', 'product_ids', 'product_summary',
              'review_group_scope', 'review_supplier_snapshot', 'cost_review_scope',
              'wizard_id', 'odoo_product_id', 'unit', 'sab_purchase_price_explicit'}


def _check_purchaser(env):
    # Do not import the final material model extensions here: wizard modules
    # load earlier and such an import would change Odoo's inheritance order.
    if not (env.is_superuser() or env.user.has_group('base.group_system')
            or env.user.has_group('sab_project.group_sab_purchasing')):
        raise AccessError(env._('Die Lieferantenzuordnung ist dem Einkauf vorbehalten.'))


def _check_defaults(env):
    if any('default_' + name in env.context for name in _PROTECTED):
        raise ValidationError(env._('Die Artikel und Ursprungsdaten der Lieferantenzuordnung werden vom Server festgelegt.'))


def _material_review_values(lines, selected, candidates, company):
    """Plan supplier prefill only; preserve a negotiated EK for an unchanged supplier."""
    if not lines or {line.odoo_product_id.id for line in lines} != set(selected):
        raise ValidationError(_('Die Materialauswahl stimmt nicht mehr mit der Lieferantenzuordnung überein.'))
    plan = []
    for line in lines:
        product = line.odoo_product_id
        candidate = selected.get(product.id)
        if not candidate or candidate not in candidates(product, company):
            raise ValidationError(_('Der gewählte Lieferantenartikel ist nicht mehr gültig. Bitte neu auswählen.'))
        if candidate != line.supplier_product_id:
            price = candidate.net_purchase_price
            if not math.isfinite(price) or price < 0:
                raise ValidationError(_('Der Lieferanten-EK ist ungültig.'))
            plan.append((line, {'supplier_product_id': candidate.id, 'unit_purchase_price': price}))
    return plan


def _material_review_group_fingerprint(row):
    # Another article in the same package may be reviewed first. Only the
    # package-wide revision is excluded; every allocation and status remains bound.
    return fingerprint([{key: value for key, value in row.items() if key != 'revision'}])


def _material_review_group_selection(row, scopes, selection, product_ids):
    if (row.get('kind') != 'group'
            or scopes.get(str(row['id'])) != _material_review_group_fingerprint(row)):
        raise ValidationError(_('Die Artikelgruppe wurde inzwischen geändert. Bitte die Lieferantenzuordnung neu öffnen.'))
    keys = {str(product_id) for product_id in product_ids}
    if not keys or not keys.issubset(selection):
        raise ValidationError(_('Für diese Artikelgruppe fehlt eine eindeutige Lieferantenauswahl.'))
    return {int(key): selection[key] for key in keys}


class SabSupplierAssignmentWizard(models.TransientModel):
    _name = 'sab.supplier.assignment.wizard'
    _description = 'SAB-P fehlende Lieferanten direkt zuordnen'

    state = fields.Selection([('confirm', 'Zuordnung anbieten'), ('assign', 'Lieferanten zuordnen'),
                              ('done', 'Übernommen')], required=True, readonly=True, default='confirm')
    requirement_ids = fields.Many2many('sab.purchase.requirement', readonly=True)
    group_ids = fields.Many2many('sab.bom.material.group', readonly=True)
    product_ids = fields.Many2many('product.product', readonly=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id', readonly=True)
    resume_order = fields.Boolean(readonly=True)
    review_only = fields.Boolean(readonly=True, copy=False, default=False)
    cost_review_scope = fields.Json(readonly=True, copy=False)

    def _resume_cost_review(self, ids):
        self.ensure_one()
        return super().write({'cost_review_scope': ids})

    can_review_material = fields.Boolean(compute='_compute_can_review_material')
    review_group_scope = fields.Json(readonly=True, copy=False)
    review_supplier_snapshot = fields.Json(readonly=True, copy=False)
    expected_fingerprint = fields.Char(required=True, readonly=True)
    product_summary = fields.Text(string='Betroffene Artikel', readonly=True)
    line_ids = fields.One2many('sab.supplier.assignment.wizard.line', 'wizard_id', string='Lieferantenzuordnung')

    @api.depends('group_ids', 'requirement_ids', 'resume_order')
    def _compute_can_review_material(self):
        for wizard in self:
            wizard.can_review_material = not wizard.resume_order and bool(wizard.group_ids) and not wizard.requirement_ids

    def _open_material_review(self, group, selected, company):
        # The existing material editor owns the actual changes, baseline protection,
        # audit and reservation handling. Only prefill its transient rows here.
        group.ensure_one()
        group = group.with_company(company).with_context(allowed_company_ids=[company.id])
        action = group.action_edit_allocations()
        editor = group.env['sab.bom.material.edit'].browse(action['res_id'])
        if (editor.group_id != group or not editor.line_ids
                or len(editor.line_ids) != len(group.line_ids)
                or set(editor.line_ids.mapped('package_line_id').ids) != set(group.line_ids.ids)):
            raise ValidationError(_('Die Materialzuordnungen sind nicht mehr eindeutig. Bitte Matrix neu laden.'))
        for line, vals in _material_review_values(editor.line_ids, selected, self._candidates, company):
            line.write(vals)
        editor.write({'reason': _('Lieferantenzuordnung aus Materialmatrix / Einkauf')})
        action['name'] = _('Lieferant und Material-EK prüfen')
        action['context'] = {**action.get('context', {}), 'allowed_company_ids': [company.id]}
        return action

    def _open_completed_group_review(self, group):
        """Open a fresh material editor for exactly one originally selected group."""
        self.ensure_one()
        _check_purchaser(self.env)
        self.check_access('read')
        group.ensure_one()
        group.check_access('read')
        if (self.state != 'done' or self.resume_order or not self.review_group_scope
                or not self.review_supplier_snapshot or group not in self.group_ids):
            raise ValidationError(_('Diese Artikelgruppe gehört nicht zu einer abgeschlossenen Lieferantenzuordnung.'))
        company, rows = self._sources(self.env['sab.purchase.requirement'], group, False, lock=True)
        if company != self.company_id:
            raise AccessError(_('Die Artikelgruppe gehört nicht zum ursprünglichen Unternehmen.'))
        group.bom_id._sab_check_changeable_material(group.line_ids)
        values = self._product_values(self.env['sab.purchase.requirement'], group, company)
        selected_snapshot = _material_review_group_selection(
            rows[0], self.review_group_scope, self.review_supplier_snapshot, values)
        selected = {}
        SupplierProduct = self.env['sab.supplier.product'].with_company(company).with_context(
            allowed_company_ids=[company.id])
        for product_id, (supplier_id, price) in selected_snapshot.items():
            supplier = SupplierProduct.browse(supplier_id).exists()
            supplier.check_access('read')
            if (not supplier or supplier not in self._candidates(values[product_id]['product'], company)
                    or supplier.net_purchase_price != price):
                raise ValidationError(_('Lieferant oder Lieferanten-EK wurde inzwischen geändert. Bitte die Lieferantenzuordnung neu öffnen.'))
            selected[product_id] = supplier
        return self._open_material_review(group, selected, company)

    def _open_material_review_queue(self, groups, rows, selected, company):
        # Persist only the transient, exact source and supplier selection. No
        # material changes until the existing editor explicitly confirms a group.
        scope = {str(row['id']): _material_review_group_fingerprint(row) for row in rows}
        selection = {}
        for product_id, supplier in selected.items():
            price = supplier.net_purchase_price
            if not math.isfinite(price) or price < 0:
                raise ValidationError(_('Der Lieferanten-EK ist ungültig.'))
            selection[str(product_id)] = [supplier.id, price]
        super().write({'review_group_scope': scope, 'review_supplier_snapshot': selection})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Lieferanten-EK je Artikelgruppe prüfen'),
            'res_model': 'sab.bom.material.group', 'view_mode': 'list',
            'views': [(self.env.ref('sab_project.sab_supplier_material_review_group_list').id, 'list')],
            'domain': [('id', 'in', sorted(groups.ids))],
            'context': {'create': False, 'allowed_company_ids': [company.id],
                        'sab_supplier_review_assignment_id': self.id},
            'target': 'current',
        }

    @api.model
    def _sources(self, requirements, groups, resume_order, lock=False):
        """Return checked source records, company and complete source snapshot."""
        if bool(requirements) == bool(groups):
            raise ValidationError(_('Bitte genau eine Material- oder Bedarfsauswahl übergeben.'))
        if requirements._name != 'sab.purchase.requirement' or groups._name != 'sab.bom.material.group':
            raise ValidationError(_('Unzulässige Quelle der Lieferantenzuordnung.'))
        if requirements != requirements.exists() or groups != groups.exists():
            raise ValidationError(_('Eine ursprüngliche Materialposition existiert nicht mehr. Bitte die Auswahl neu öffnen.'))
        requirements.check_access('read')
        groups.check_access('read')
        boms = requirements.mapped('bom_id') | groups.mapped('bom_id')
        if groups and lock:
            for bom in boms.sorted(lambda b: (b._sab_purchase_workflow_order().id, b.id)):
                bom._sab_purchase_workflow_order()._sab_lock_bom_order()
            self.env.cr.execute('SELECT id FROM sab_project_bom WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(sorted(boms.ids))])
            boms.invalidate_recordset()
            groups.invalidate_recordset()
            lines = groups.mapped('line_ids')
            if lines:
                self.env.cr.execute('SELECT id FROM sab_project_bom_line WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(sorted(lines.ids))])
                lines.invalidate_recordset()
        company = self.env['res.company']
        for bom in boms.sorted('id'):
            company |= bom._sab_purchase_workflow_order().company_id
        if len(company) != 1 or company not in self.env.companies:
            raise AccessError(_('Bitte nur Material desselben aktiven Unternehmens auswählen.'))
        if resume_order:
            if not requirements or groups:
                raise ValidationError(_('Ein Bestellvorschlag benötigt die ursprüngliche Bedarfsauswahl.'))
            requirements._sab_lock_material_ordering()
            if requirements.filtered(lambda r: r.state != 'open' or r.optional
                    or r.quantity_to_order <= 0 or r.odoo_purchase_line_id or r.purchase_order_line_id
                    or r.bom_id.purchase_release_state != 'released'):
                raise ValidationError(_('Bestellbedarf oder Freigabe wurde geändert. Bitte die Auswahl neu öffnen.'))
        if groups.filtered(lambda g: not g.active or not g.line_ids):
            raise ValidationError(_('Eine ausgewählte Artikelgruppe ist nicht mehr verfügbar.'))
        rows = []
        if requirements:
            for requirement in requirements.sorted('id'):
                rows.append({'id': requirement.id, 'kind': 'requirement',
                             'state': requirement._sab_supplier_selection_state()})
        else:
            for group in groups.sorted('id'):
                group.line_ids.check_access('read')
                rows.append({'id': group.id, 'kind': 'group', 'bom_id': group.bom_id.id,
                    'active': group.active, 'revision': group.bom_id.sab_material_revision,
                    'bom_state': group.bom_id.state,
                    'purchase_release_state': group.bom_id.purchase_release_state,
                    'lines': [line._sab_material_row() for line in group.line_ids.sorted('id')]})
        return company, rows

    @api.model
    def _product_values(self, requirements, groups, company):
        values = {}
        source_rows = ([{'odoo_product_id': row.odoo_product_id.id, 'unit': row.unit,
                        'quantity': row.quantity, 'unit_purchase_price': row.unit_purchase_price}
                       for row in requirements]
                      if requirements else [line._sab_material_row() for line in groups.mapped('line_ids')])
        for row in source_rows:
            if row.get('removed'):
                continue
            product = self.env['product.product'].browse(row.get('odoo_product_id')).exists()
            if not product or len(product) != 1:
                raise ValidationError(_('Für eine ausgewählte Materialposition fehlt das Odoo-Produkt.'))
            product.check_access('read')
            if not product.active or (product.company_id and product.company_id != company):
                raise ValidationError(_('Ein Materialprodukt ist archiviert oder gehört zu einem anderen Unternehmen.'))
            unit = row['unit']
            if unit not in _UNITS:
                raise ValidationError(_('Die Materialeinheit von %s kann keinem Lieferantenartikel zugeordnet werden. Bitte die Einheit zuerst fachlich klären.') % product.display_name)
            expected_uom = self.env.ref(_UNITS[unit])
            if product.uom_id != expected_uom or (product.uom_po_id and product.uom_po_id != expected_uom):
                raise ValidationError(_('Bedarfs- und Produkteinheit von %s stimmen nicht überein. Die Lieferantenzuordnung ändert keine Produkteinheiten.') % product.display_name)
            try:
                quantity, price = number(row['quantity']), number(row['unit_purchase_price'])
                if quantity < 0 or price < 0:
                    raise ValueError()
            except (TypeError, ValueError):
                raise ValidationError(_('Materialmenge und Einkaufspreis müssen endlich und nicht negativ sein.')) from None
            value = values.setdefault(product.id, {'product': product, 'unit': unit,
                                                  'quantity': 0.0, 'cost': 0.0, 'first_price': price})
            if value['unit'] != unit:
                raise ValidationError(_('Derselbe Artikel wurde mit unterschiedlichen Einheiten ausgewählt.'))
            value['quantity'] += quantity
            value['cost'] += quantity * price
        return values

    @api.model
    def _supplierinfo_available_in_company(self, supplier, company):
        # Mirror the native synchronization guard without reading prices or
        # writing master data. A local pointer alone is not a valid match.
        info = supplier.odoo_supplierinfo_id.sudo()
        partner_id = supplier.supplier_id.partner_id.id
        product_id = supplier.odoo_product_id.id
        code = supplier.supplier_article_number
        if info and info.company_id == company:
            return (info.partner_id.id == partner_id and info.product_id.id == product_id
                    and info.product_code == code)
        count = self.env['product.supplierinfo'].search_count([
            ('partner_id', '=', partner_id),
            ('product_id', '=', product_id),
            ('product_code', '=', code),
            ('company_id', '=', company.id),
        ], limit=2)
        if not info or not info.company_id:
            return count <= 1
        return count == 1

    @api.model
    def _candidates(self, product, company, expected_uom=None):
        """One eligibility rule for assignment and the native order selector."""
        SupplierProduct = self.env['sab.supplier.product']
        if (not company or company not in self.env.companies or not product.active
                or (product.company_id and product.company_id != company)):
            return SupplierProduct.browse()
        today = fields.Date.context_today(self)
        expected_uom = expected_uom or product.uom_id
        return SupplierProduct.search([
            ('active', '=', True), ('odoo_product_id', '=', product.id),
            ('supplier_id.partner_id', '!=', False),
        ]).filtered(lambda s: s.supplier_id.active and s.supplier_id.partner_id.active
            and (not s.supplier_id.partner_id.company_id or s.supplier_id.partner_id.company_id == company)
            and (not s.valid_from or s.valid_from <= today)
            and (not s.valid_until or s.valid_until >= today)
            and bool((s.supplier_article_number or '').strip())
            and s._sab_odoo_uom() == expected_uom
            and self._supplierinfo_available_in_company(s, company))

    @api.model
    def _snapshot(self, rows, values, company):
        return fingerprint([{'id': 0, 'company_id': company.id, 'sources': rows,
            'products': [{'id': product_id, 'unit': value['unit'],
                'company_id': value['product'].company_id.id,
                'uom_id': value['product'].uom_id.id,
                'uom_po_id': value['product'].uom_po_id.id}
                for product_id, value in sorted(values.items())]}])

    @api.model
    def _open(self, requirements=None, groups=None, ask_confirmation=True, resume_order=False, review_only=False):
        _check_purchaser(self.env)
        _check_defaults(self.env)
        if review_only and not resume_order:
            raise ValidationError(_('Die separate EK-Prüfung benötigt die ursprüngliche Bedarfsauswahl.'))
        requirements = requirements if requirements is not None else self.env['sab.purchase.requirement']
        groups = groups if groups is not None else self.env['sab.bom.material.group']
        company, rows = self._sources(requirements, groups, resume_order)
        values = self._product_values(requirements, groups, company)
        selected = {key: value for key, value in values.items()
                    if not resume_order or not self._candidates(value['product'], company)}
        if not selected:
            raise ValidationError(_('Für diese Artikel sind bereits gültige Lieferanten vorhanden. Bitte die Lieferantenauswahl erneut öffnen.'))
        commands = [Command.create({'odoo_product_id': product_id, 'unit': value['unit'],
            'purchase_price': value['cost'] / value['quantity'] if value['quantity'] else value['first_price']})
            for product_id, value in sorted(selected.items())]
        token = _BUILD.set(True)
        try:
            wizard = self.create({'state': 'confirm' if ask_confirmation else 'assign',
                'company_id': company.id, 'resume_order': resume_order, 'review_only': review_only,
                'requirement_ids': [Command.set(requirements.ids)], 'group_ids': [Command.set(groups.ids)],
                'product_ids': [Command.set(sorted(selected))], 'line_ids': commands,
                'product_summary': '\n'.join(value['product'].display_name for _, value in sorted(selected.items())),
                'expected_fingerprint': self._snapshot(rows, values, company)})
        finally:
            _BUILD.reset(token)
        return wizard._action()

    def _action(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Lieferanten jetzt zuordnen?') if self.state == 'confirm'
                else _('Lieferanten zuordnen'), 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'views': [(self.env.ref('sab_project.view_sab_supplier_assignment_wizard_form').id, 'form')],
                'target': 'new'}

    @api.model_create_multi
    def create(self, vals_list):
        _check_purchaser(self.env)
        if not _BUILD.get():
            raise AccessError(_('Die Lieferantenzuordnung muss aus der Material- oder Bedarfsauswahl geöffnet werden.'))
        _check_defaults(self.env)
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        if set(vals) - {'line_ids'}:
            raise ValidationError(_('Die ursprüngliche Artikel- und Bedarfsauswahl darf nicht verändert werden.'))
        if self.filtered(lambda wizard: wizard.state != 'assign'):
            raise ValidationError(_('Die Lieferantenzuordnung ist nicht zur Eingabe geöffnet.'))
        for command in vals.get('line_ids', []):
            if command[0] != Command.UPDATE or command[1] not in self.line_ids.ids:
                raise ValidationError(_('Vorbelegte Artikel dürfen weder ergänzt noch entfernt oder ausgetauscht werden.'))
        return super().write(vals)

    def _lock(self):
        self.ensure_one()
        _check_purchaser(self.env)
        self.check_access('write')
        self.env.cr.execute('SELECT id FROM sab_supplier_assignment_wizard WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        if self.state == 'done':
            raise ValidationError(_('Die Lieferantenzuordnung wurde bereits übernommen.'))

    def action_start_assignment(self):
        self._lock()
        if self.state == 'confirm':
            super().write({'state': 'assign'})
        return self._action()

    def action_apply(self):
        return self._apply_assignment(review_material=False)

    def action_apply_and_review_material(self):
        return self._apply_assignment(review_material=True)

    def _apply_assignment(self, review_material=False):
        self.ensure_one()
        with self.env.cr.savepoint():
            self._lock()
            if self.state != 'assign':
                raise ValidationError(_('Bitte zuerst „Lieferanten jetzt zuordnen“ wählen.'))
            requirements, groups = self.requirement_ids, self.group_ids
            company, rows = self._sources(requirements, groups, self.resume_order, lock=True)
            if review_material:
                if self.resume_order or not groups or requirements:
                    raise ValidationError(_('Bitte Materialgruppen für die Material-EK-Prüfung auswählen.'))
                for group in groups:
                    group.bom_id._sab_check_changeable_material(group.line_ids)
            values = self._product_values(requirements, groups, company)
            if company != self.company_id or self.expected_fingerprint != self._snapshot(rows, values, company):
                raise ValidationError(_('Material oder Bestellbedarf wurde inzwischen geändert. Bitte die Lieferantenzuordnung neu öffnen.'))
            if (len(self.line_ids) != len(self.product_ids)
                    or set(self.line_ids.mapped('odoo_product_id').ids) != set(self.product_ids.ids)
                    or any(line.odoo_product_id.id not in values
                           or line.unit != values[line.odoo_product_id.id]['unit'] for line in self.line_ids)):
                raise ValidationError(_('Die vorbelegte Artikelauswahl ist unvollständig oder verändert.'))
            # Lock selected products before checking their existing master-data
            # relationships; the wizard row lock prevents duplicate clicks.
            products = self.product_ids.sorted('id')
            self.env.cr.execute('SELECT id FROM product_product WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(products.ids)])
            products.invalidate_recordset()
            prepared = [line._prepare_assignment(company) for line in self.line_ids.sorted('id')]
            selected = {}
            for line, master_values in zip(self.line_ids.sorted('id'), prepared):
                if master_values is None:
                    selected[line.odoo_product_id.id] = line.existing_supplier_product_id
                    continue
                selected[line.odoo_product_id.id] = line._create_assignment(company, master_values)
            if self.resume_order:
                # Always show the established, audited cost dialog. Never use
                # the single-supplier fast path to create an order here.
                context = {'active_ids': requirements.ids, 'sab_requirement_ids': requirements.ids}
                Choice = self.env['sab.supplier.choice.wizard'].with_company(company).with_context(**context)
                choice_values = Choice.default_get(['line_ids'])
                for command in choice_values.get('line_ids', []):
                    row = command[2]
                    requirement = requirements.filtered(lambda r: r.id == row['requirement_id'])
                    candidate = selected.get(requirement.odoo_product_id.id)
                    candidates = self._candidates(requirement.odoo_product_id, company)
                    if candidate and candidate not in candidates:
                        raise ValidationError(_('Der gerade gewählte Lieferant ist nicht mehr gültig. Bitte die Zuordnung erneut prüfen.'))
                    if not candidate:
                        candidate = self.env['sab.supplier.product'].browse(row.get('supplier_product_id'))
                        if candidate not in candidates:
                            candidate = candidates.filtered('preferred')[:1] or candidates[:1]
                    if not candidate:
                        raise ValidationError(_('Für einen ursprünglich ausgewählten Artikel ist inzwischen kein gültiger Lieferant mehr vorhanden. Bitte die Auswahl neu öffnen.'))
                    row['supplier_product_id'] = candidate.id
                    managed = requirement.bom_id.sab_cabinet_first and requirement.bom_id.bom_scope == 'procurement'
                    row['selected_unit_purchase_price'] = (requirement.unit_purchase_price
                        if managed and candidate == requirement.supplier_product_id else candidate.net_purchase_price)
                choice_values['review_only'] = self.review_only
                choice = Choice.create(choice_values)
                if self.cost_review_scope:
                    choice._resume_cost_review(self.cost_review_scope)
                action = choice._choice_action(_('Lieferant und Einkaufspreis prüfen'), context)
            elif review_material:
                if len(groups) == 1:
                    action = self._open_material_review(groups, selected, company)
                else:
                    action = self._open_material_review_queue(groups, rows, selected, company)
            else:
                action = {'type': 'ir.actions.act_window_close'}
            super().write({'state': 'done'})
            return action


class SabSupplierAssignmentWizardLine(models.TransientModel):
    _name = 'sab.supplier.assignment.wizard.line'
    _description = 'Vorbelegter Materialartikel zur Lieferantenzuordnung'

    wizard_id = fields.Many2one('sab.supplier.assignment.wizard', required=True, ondelete='cascade', readonly=True)
    odoo_product_id = fields.Many2one('product.product', string='Artikel', required=True, readonly=True)
    unit = fields.Selection([('pcs', 'Stück'), ('m', 'Meter'), ('kg', 'Kilogramm'),
                             ('set', 'Satz'), ('pack', 'Packung'), ('other', 'Sonstiges')], required=True, readonly=True)
    supplier_id = fields.Many2one('sab.supplier', string='Lieferant', domain="[('active', '=', True), ('partner_id', '!=', False)]")
    supplier_article_number = fields.Char(string='Lieferantenartikelnummer')
    purchase_price = fields.Float(string='Lieferanten-EK je Einheit', digits=(16, 4), required=True)
    existing_supplier_product_id = fields.Many2one('sab.supplier.product', string='Vorhandenen Lieferantenartikel verwenden',
        domain="[('active', '=', True), ('odoo_product_id', '=', odoo_product_id), ('supplier_id.partner_id', '!=', False)]")

    @api.model_create_multi
    def create(self, vals_list):
        _check_purchaser(self.env)
        _check_defaults(self.env)
        if not _BUILD.get():
            raise AccessError(_('Artikelzeilen werden ausschließlich aus der ursprünglichen Materialauswahl erzeugt.'))
        return super().create(vals_list)

    def write(self, vals):
        _check_purchaser(self.env)
        self.check_access('write')
        if set(vals) - {'supplier_id', 'supplier_article_number', 'purchase_price', 'existing_supplier_product_id'}:
            raise ValidationError(_('Die vorbelegte Artikelidentität und Einheit dürfen nicht verändert werden.'))
        if self.mapped('wizard_id').filtered(lambda wizard: wizard.state != 'assign'):
            raise ValidationError(_('Die Lieferantenzuordnung ist nicht zur Eingabe geöffnet.'))
        return super().write(vals)

    @api.onchange('existing_supplier_product_id')
    def _onchange_existing_supplier(self):
        for line in self.filtered('existing_supplier_product_id'):
            supplier = line.existing_supplier_product_id
            line.supplier_id = supplier.supplier_id
            line.supplier_article_number = supplier.supplier_article_number
            line.purchase_price = supplier.net_purchase_price

    def _create_assignment(self, company, values):
        """Use only the values validated by _prepare_assignment, never RPC defaults."""
        self.ensure_one()
        _check_purchaser(self.env)
        token = _MASTER_CREATE.set(True)
        try:
            return self.env['sab.supplier.product'].with_company(company).create(values)
        finally:
            _MASTER_CREATE.reset(token)

    def _prepare_assignment(self, company):
        self.ensure_one()
        product = self.odoo_product_id
        product.check_access('read')
        expected_uom = self.env.ref(_UNITS[self.unit])
        if (not product.active or (product.company_id and product.company_id != company)
                or product.uom_id != expected_uom or (product.uom_po_id and product.uom_po_id != expected_uom)):
            raise ValidationError(_('Produkt, Unternehmen oder Mengeneinheit wurde geändert. Bitte die Auswahl neu öffnen.'))
        existing = self.existing_supplier_product_id.exists()
        supplier = existing.supplier_id if existing else self.supplier_id.exists()
        if not supplier or len(supplier) != 1:
            raise ValidationError(_('Bitte für jeden vorbelegten Artikel einen Lieferanten auswählen.'))
        supplier.check_access('read')
        partner = supplier.partner_id
        partner.check_access('read')
        if (not supplier.active or not partner or not partner.active
                or (partner.company_id and partner.company_id != company)):
            raise ValidationError(_('Der Lieferant benötigt einen aktiven Kontakt desselben Unternehmens oder einen unternehmensübergreifenden Kontakt.'))
        if existing:
            existing.check_access('read')
            if existing not in self.wizard_id._candidates(product, company) or existing.unit != self.unit:
                raise ValidationError(_('Der vorhandene Lieferantenartikel ist für dieses Produkt, diese Einheit oder das heutige Datum nicht gültig.'))
            # _candidates already checks the exact company price row. The
            # last-synchronized pointer alone is not the company identity.
            return None
        code = (self.supplier_article_number or '').strip()
        if not code:
            raise ValidationError(_('Bitte die tatsächliche Lieferantenartikelnummer eingeben. Es wird keine Nummer automatisch erfunden.'))
        if not isinstance(self.purchase_price, (int, float)) or not math.isfinite(self.purchase_price) or self.purchase_price < 0:
            raise ValidationError(_('Der Lieferanten-EK muss endlich und nicht negativ sein.'))
        duplicate = self.env['sab.supplier.product'].with_context(active_test=False).search([
            ('odoo_product_id', '=', product.id), ('supplier_id', '=', supplier.id),
            ('supplier_article_number', '=', code)], limit=1)
        if duplicate:
            raise ValidationError(_('Dieser Lieferantenartikel existiert bereits. Bitte „Vorhandenen Lieferantenartikel verwenden“ wählen; bestehende Stammdaten werden nicht überschrieben.'))
        info = self.env['product.supplierinfo'].search([
            ('partner_id', '=', partner.id), ('product_id', '=', product.id),
            ('product_code', '=', code), ('company_id', '=', company.id)], limit=1)
        if info:
            raise ValidationError(_('Für diesen Artikel und diese Lieferantenartikelnummer besteht bereits eine Odoo-Lieferantenpreisliste. Die bestehende Verknüpfung muss zuerst geprüft werden; sie wird nicht überschrieben.'))
        return {'supplier_id': supplier.id, 'odoo_product_id': product.id,
                'supplier_article_number': code, 'purchase_price': self.purchase_price,
                'unit': self.unit, 'sab_purchase_price_explicit': True}


class SabSupplierProductExplicitAssignmentPrice(models.Model):
    """Only newly registered assignment prices opt out of legacy fallbacks.

    Kept with the new entry point so existing supplier records retain their
    previous bridge behavior. The flag must persist across later normal syncs.
    """
    _inherit = 'sab.supplier.product'

    sab_purchase_price_explicit = fields.Boolean(readonly=True, copy=False, default=False)

    @api.model_create_multi
    def create(self, vals_list):
        if ('default_sab_purchase_price_explicit' in self.env.context
                or (any('sab_purchase_price_explicit' in values for values in vals_list) and not _MASTER_CREATE.get())):
            raise AccessError(_('Die explizite Lieferantenpreisbasis wird ausschließlich bei der kontrollierten Zuordnung festgelegt.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'sab_purchase_price_explicit' in vals:
            raise ValidationError(_('Die explizite Lieferantenpreisbasis darf nicht zurückgesetzt werden.'))
        return super().write(vals)

    def _sab_supplierinfo_values(self):
        values = super()._sab_supplierinfo_values()
        if values and self.sab_purchase_price_explicit:
            values['price'] = self.purchase_price
        return values
