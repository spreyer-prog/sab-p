"""Review released material costs and the exact RFQ scope before creating drafts."""
from contextlib import closing

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sab_bom_material_comparison import _money, _table
from .sab_bom_material_control import _purchaser, _window
from .sab_material_cost_visibility import known_amount, visible_delta
from .sab_material_logic import fingerprint, row_cost
from .sab_minimum_stock_native_ordering import apply_native_shared_topup


def _change(current, reference, currency):
    delta = visible_delta(current, reference)['delta']
    if delta is None:
        return currency.env._('Nicht erfasst')
    delta = currency.round(delta)
    if not delta:
        return currency.env._('Unverändert')
    return Markup('<strong class="%s">%s %s</strong>') % (
        'text-danger' if delta > 0 else 'text-success', _money(abs(delta), currency),
        currency.env._('höher') if delta > 0 else currency.env._('niedriger'))


class PurchaseCostPackage(models.Model):
    _inherit = 'sab.project.bom'

    def action_sab_review_order_costs(self):
        return self.env['sab.purchase.cost.review']._open(self)


class PurchaseCostGroups(models.Model):
    _inherit = 'sab.bom.material.group'

    def action_sab_review_order_costs(self):
        return self.env['sab.purchase.cost.review']._open(self)


class PurchaseCostRequirements(models.Model):
    _inherit = 'sab.purchase.requirement'

    def action_sab_review_order_costs(self):
        if self and not any(self.bom_id.mapped('sab_cabinet_first')):
            # Old orders have no technical price snapshot. Preserve the existing
            # supplier workflow for those released records only.
            self.check_access('read')
            if any(not b.sab_handed_over for b in self.bom_id):
                raise ValidationError(_('Die Auswahl enthält nicht freigegebene Stücklisten.'))
            return self.action_create_standard_purchase_orders_from_selection()
        return self.env['sab.purchase.cost.review']._open(self)


class PurchaseCostReview(models.TransientModel):
    _name = 'sab.purchase.cost.review'
    _description = 'Kostenvergleich vor dem Bestellen'

    selection = fields.Json(readonly=True, required=True)
    expected_fingerprint = fields.Char(readonly=True, required=True)
    review_rows = fields.Json(readonly=True, required=True)
    comparison_html = fields.Html(readonly=True, sanitize=True)
    eligible_product_ids = fields.Many2many('product.product', compute='_compute_eligible')
    topup_ids = fields.Many2many('product.product', 'sab_cost_review_topup_product_rel', string='Ja, Mindestbestand wieder auffüllen')
    review_html = fields.Html(string='Kosten und Bestellumfang', compute='_compute_review', sanitize=True)
    can_order = fields.Boolean(compute='_compute_review')

    @api.depends('review_rows')
    def _compute_eligible(self):
        for review in self:
            review.eligible_product_ids = self.env['product.product'].browse([
                row['product_id'] for row in review.review_rows or [] if row['extra'] > 0])

    @api.constrains('topup_ids')
    def _check_topup(self):
        for review in self:
            if review.topup_ids - review.eligible_product_ids:
                raise ValidationError(_('Nur angebotene Lagerauffüllungen sind zulässig.'))

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(_('Bitte den Kostenvergleich aus der Einkaufsauswahl öffnen.'))

    def write(self, vals):
        _purchaser(self.env)
        if set(vals) != {'topup_ids'} or any(
                not isinstance(command, (list, tuple)) or not command or command[0] not in (3, 4, 5, 6)
                for command in vals['topup_ids']):
            raise AccessError(_('Nur die Auswahl der Lagerauffüllungen darf geändert werden.'))
        return super().write(vals)

    @api.model
    def _requirements(self, selected, *, allow_covered=False):
        _purchaser(self.env)
        if not selected or selected != selected.exists():
            raise ValidationError(_('Bitte eine gültige Einkaufsauswahl markieren.'))
        selected.check_access('read')
        packages = selected if selected._name == 'sab.project.bom' else selected.bom_id
        for package in packages.sorted(lambda b: (b.order_id.id, b.id)):
            package._sab_purchase_workflow_order()._sab_lock_bom_order()
        packages.invalidate_recordset(['purchase_requirement_ids', 'line_ids', 'sab_material_revision'])
        requirements = packages.purchase_requirement_ids
        requirements._sab_check_standard_purchase_user()
        requirements._sab_lock_material_ordering()
        if any(not b.sab_cabinet_first or b.bom_scope != 'procurement'
               or b.state != 'released' or b.purchase_release_state != 'released' for b in packages):
            raise ValidationError(_('Bitte nur für den Einkauf freigegebene Gesamtstücklisten auswählen.'))
        if selected._name == 'sab.bom.material.group':
            selected.invalidate_recordset(['active', 'line_ids'])
            if any(not g.active for g in selected):
                raise ValidationError(_('Die Artikelauswahl hat sich geändert. Bitte neu öffnen.'))
            lines = selected.line_ids
            requirements = requirements.filtered(lambda r: r.bom_line_id in lines)
        elif selected._name == 'sab.purchase.requirement':
            requirements &= selected
        # A previous matrix revision may have left unbound extras behind an
        # existing draft or receipt. Reconcile *only* automatic, unassigned
        # extra demand. Existing orders, picked quantities, manually excluded
        # rows and the user's explicit minimum-stock choices remain intact.
        extras = requirements.filtered(
            lambda r: r.state == 'open' and not r.optional and not r.bom_line_id.sab_material_removed
            and r.bom_line_id.sab_extra_material_usage in ('internal', 'ntg')
            and not r.quantity_to_order_manual and not r.odoo_purchase_line_id and not r.purchase_order_line_id)
        if extras:
            extras._sab_check_native_purchase_company()
            extras._sab_prepick_lock_stock()
            extras.filtered(lambda r: r.sab_prepick_line_state == 'none')._reserve_available_stock()
            extras.filtered(lambda r: abs(r.quantity_to_order - r._sab_policy_order_quantity()) > 1e-8
                            )._sab_prepare_order_quantities()
        requirements = requirements.filtered(
            lambda r: r.state == 'open' and not r.optional and not r.bom_line_id.sab_material_removed
            and (r.quantity_to_order > 0 or (
                not r.quantity_to_order_manual and r.supplier_product_id and r.minimum_stock_below))
            and (not r.odoo_purchase_line_id or r.odoo_purchase_order_id.state == 'cancel')
            and (not r.purchase_order_line_id or r.purchase_order_id.state == 'cancel'))
        if (allow_covered and not requirements and selected._name == 'sab.project.bom'
                and extras and all(r.shortage_quantity <= 1e-9 for r in extras)):
            return requirements
        if not requirements or (selected._name == 'sab.purchase.requirement' and requirements != selected):
            raise ValidationError(_('Keine gültige offene Bestellmenge für die Auswahl. Bitte die Liste aktualisieren.'))
        requirements._sab_check_native_purchase_company()
        return requirements.sorted('id')

    @api.model
    def _topup_plan(self, requirements):
        """One verified extra per variant. Roll back even the temporary opt-in."""
        extras, blocked = {}, []
        candidates = requirements.filtered(
            lambda r: not r.quantity_to_order_manual and r.minimum_stock_below)
        for product in candidates.odoo_product_id:
            group = requirements.filtered(lambda r: r.odoo_product_id == product)
            automatic = group & candidates
            try:
                with closing(self.env.cr.savepoint()):
                    automatic.write({'include_minimum_stock_replenishment': True})
                    apply_native_shared_topup(group.filtered(lambda r: r.quantity_to_order > 0))
                    for req in automatic:
                        extra = round(req.quantity_to_order - req.shortage_quantity, 3)
                        if extra > 0:
                            extras[req.id] = extra
            except (ValidationError, AccessError):
                # An unverifiable stock history must not block ordinary project demand.
                blocked.append(product.display_name)
        return extras, blocked

    @api.model
    def _snapshot(self, requirements):
        from .sab_buyer_matrix import extra_drafts

        currency = self.env.company.currency_id
        extras, blocked = self._topup_plan(requirements)
        state, comparisons, details = [], [], []
        targets = {}
        for package in requirements.bom_id.sorted('id'):
            pending = requirements.filtered(
                lambda r: r.bom_id == package and r.bom_line_id.sab_extra_material_usage in ('internal', 'ntg')
                and not r.quantity_to_order_manual and not r.odoo_purchase_line_id and not r.purchase_order_line_id
                and not r.minimum_stock_below and not r.include_minimum_stock_replenishment)
            drafts = extra_drafts(package, pending.supplier_product_id, lock=True)
            for req in pending:
                draft = drafts.get(req.supplier_product_id.supplier_id.id)
                if draft:
                    targets[req.id] = draft
                    state.append(dict(demand=req.id, draft=draft.id, revision=draft.sab_purchase_membership_revision,
                                      modified=draft.write_date))
            rows = package._sab_material_rows()
            known, baseline = package._sab_material_baseline_rows()
            offer = known_amount(baseline if known else None, False)
            current = known_amount(rows, False)
            tech_known, tech = package._sab_material_technical_cost()
            if not tech_known or any(c.sab_material_release_rows_known and
                    known_amount(c.sab_material_release_rows or [], False) is None
                    for c in package.source_cabinet_bom_ids):
                tech = None
            state.append({'package': package.id, 'revision': package.sab_material_revision,
                          'rows': fingerprint(rows), 'offer': offer, 'tech': tech})
            comparisons.append((package.procurement_reference or package.name, _money(offer, currency),
                                _money(tech, currency), _money(current, currency),
                                _change(current, offer, currency), _change(current, tech, currency)))
        for req in requirements:
            supplier = req.supplier_product_id.supplier_id
            base = (req.shortage_quantity if req.include_minimum_stock_replenishment
                    and not req.quantity_to_order_manual else req.quantity_to_order)
            row = {'id': req.id, 'product_id': req.odoo_product_id.id,
                   'product': req.odoo_product_id.display_name, 'supplier_id': supplier.id,
                   'supplier': supplier.name, 'unit': req._sab_expected_odoo_uom().name,
                   'base': base, 'extra': extras.get(req.id, 0), 'minimum': req.minimum_stock_quantity,
                   'shortage': req.shortage_quantity, 'unit_purchase_price': req.unit_purchase_price}
            details.append(row)
            state.append(dict(req._sab_supplier_selection_state(), planned=row,
                              partner=supplier.partner_id.id, article=req.supplier_product_id.supplier_article_number))
        summary = _table([_('Gesamtstückliste'), _('Angebots-EK'), _('Technik-EK'), _('Aktueller EK'),
                          _('Zum Angebot'), _('Zur Technik')], comparisons)
        if targets:
            summary += Markup('<p>%s</p>') % (
                _('Offene Zusatzpositionen ergänzen die Bestellentwürfe %s. Es erfolgt kein Versand.')
                % ', '.join(sorted({order.name for order in targets.values()})))
        if blocked:
            summary += Markup('<p class="text-warning">%s</p>') % (
                _('Lagerauffüllung nicht eindeutig prüfbar. Bitte Lager und offene Bestellungen prüfen für %s.')
                % ', '.join(blocked))
        return fingerprint(state), details, summary, targets

    @api.depends('review_rows', 'comparison_html', 'topup_ids')
    def _compute_review(self):
        currency = self.env.company.currency_id
        for review in self:
            selected = set(review.topup_ids.ids)
            choices, details, totals = [], [], {}
            incomplete = False
            for row in review.review_rows or []:
                if row['extra']:
                    choices.append((row['product'], row['supplier'], '%g %s' % (row['minimum'], row['unit']),
                                    '+%g %s' % (row['extra'], row['unit'])))
                qty = row['base'] + (row['extra'] if row['product_id'] in selected else 0)
                if qty <= 0:
                    continue
                stock = max(0.0, qty - row['shortage'])
                cost = row_cost({'quantity': qty, 'unit_purchase_price': row['unit_purchase_price']})
                key = (row['supplier_id'], row['supplier'])
                totals[key] = totals.get(key, 0) + cost
                incomplete |= not row['unit_purchase_price']
                details.append((row['supplier'], row['product'], '%g' % (qty - stock), '%g' % stock,
                                '%g %s' % (qty, row['unit']), _money(row['unit_purchase_price'], currency),
                                _money(cost, currency)))
            html = Markup(review.comparison_html or '')
            if choices:
                html += _table([_('Artikel'), _('Lieferant'), _('Mindestbestand'), _('Optional für Lager')], choices)
            html += Markup('<h4>%s %s</h4>') % (
                _('Bestellwert der Auswahl netto'), _money(sum(totals.values()), currency))
            if incomplete:
                html += Markup('<p class="text-danger">%s</p>') % _(
                    'Die Auswahl enthält Positionen mit EK 0,00. Der Bestellwert ist unvollständig.')
            if details:
                html += _table([_('Lieferant'), _('Bestellwert netto')],
                               [(key[1], _money(cost, currency)) for key, cost in totals.items()])
                html += _table([_('Lieferant'), _('Artikel'), _('Projekt'), _('Freies Lager'),
                                _('Bestellmenge'), _('Einzel-EK'), _('Gesamt-EK')], details)
            review.review_html = html
            review.can_order = bool(details)

    @api.model
    def _open(self, selected):
        requirements = self._requirements(selected, allow_covered=True)
        if not requirements:
            return {'type': 'ir.actions.client', 'tag': 'display_notification',
                    'params': {'type': 'info', 'message': _(
                        'Zusatzmaterial ist durch Lagerbestand gedeckt. Keine offene Bestellmenge.'),
                               'next': {'type': 'ir.actions.client', 'tag': 'reload'}}}
        missing = requirements.filtered(lambda r: not r.supplier_product_id)
        if missing:
            # Assignment may change EK. Require a fresh comparison afterwards.
            action = missing.action_sab_matrix_review_supplier()
            wizard = self.env[action['res_model']].browse(action['res_id'])
            wizard._resume_cost_review(requirements.ids)
            return action
        digest, rows, summary, _targets = self._snapshot(requirements)
        if not any(row['base'] or row['extra'] for row in rows):
            raise ValidationError(_('Keine offene Bestellmenge. Bitte vor einer Lagerauffüllung den Bestand prüfen.'))
        review = super().create({'selection': [selected._name, selected.ids],
                                 'expected_fingerprint': digest, 'review_rows': rows,
                                 'comparison_html': summary, 'topup_ids': [fields.Command.clear()]})
        return _window(self._name, review, _('Kostenvergleich vor dem Bestellen'),
                       'sab_project.view_sab_purchase_cost_review')

    def action_order(self):
        self.ensure_one()
        self.check_access('read')
        model, ids = self.selection
        with self.env.cr.savepoint():
            requirements = self._requirements(self.env[model].browse(ids))
            digest, rows, _summary, targets = self._snapshot(requirements)
            if digest != self.expected_fingerprint:
                raise ValidationError(_('Material, Lieferant oder Menge geändert. Bitte den Kostenvergleich neu öffnen.'))
            self._check_topup()
            selected_products = set(self.topup_ids.ids)
            quantities = {}
            for req, row in zip(requirements, rows, strict=True):
                include = bool(row['extra'] and row['product_id'] in selected_products)
                quantities[req.id] = row['base'] + (row['extra'] if include else 0)
                if not req.quantity_to_order_manual and req.include_minimum_stock_replenishment != include:
                    req.write({'include_minimum_stock_replenishment': include})
            if not any(quantities.values()):
                raise ValidationError(_('Bitte eine Lagerauffüllung auswählen oder den Dialog schließen.'))
            # No supplier auto-selection, confirmation or dispatch. Native validation,
            # shared planning, supplier grouping and allocation remain authoritative.
            selected = requirements.filtered(lambda r: quantities[r.id] > 0)
            append = selected.filtered(lambda r: r.id in targets)
            if append:
                from .sab_buyer_matrix import append_extra_shortages
                append_extra_shortages(append, targets)
            fresh = selected - append
            if fresh:
                fresh.action_create_standard_purchase_orders()
            orders = selected.odoo_purchase_order_id
            if (not orders or any(o.state != 'draft' or not o.sab_is_suite_order for o in orders)
                    or any(abs(r.quantity_to_order - quantities[r.id]) > 1e-8 for r in requirements)
                    or fresh.odoo_purchase_order_id.order_line._sab_material_requirements() != fresh):
                raise ValidationError(_('Bestellumfang geändert. Bitte den Kostenvergleich neu öffnen.'))
            action = self.env['ir.actions.actions']._for_xml_id('sab_project.action_sab_order_dashboard')
            action['context'] = {'create': False, 'sab_order_dashboard': True}
            action['domain'] = [('id', 'in', sorted(orders.ids)), ('sab_is_suite_order', '=', True)]
            return action
